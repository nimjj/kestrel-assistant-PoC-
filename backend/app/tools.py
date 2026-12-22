"""Fixed, parameterised, read-only tools. No free-form SQL, all arithmetic in code.

Every tool returns a dict with at least: tool, found (bool), source (str shown under the answer).
"""
from __future__ import annotations

import csv
import re
from datetime import date
from typing import Any, Callable

import httpx
import psycopg
from psycopg.rows import dict_row

from . import config

MAX_ARG_LEN = 200
_ORDER_RE = re.compile(r"^[A-Za-z]{2}-\d{1,8}$")
_PO_RE = re.compile(r"\bPO-\d{1,8}\b", re.I)


class ToolError(ValueError):
    """Bad arguments from the model. The message is safe to show to the model."""


def _db() -> psycopg.Connection:
    return psycopg.connect(config.conninfo(), row_factory=dict_row)


def human_date(d: date) -> str:
    return f"{d.day} {d:%B %Y}"


def _clean(value: Any, name: str, max_len: int = MAX_ARG_LEN) -> str:
    if not isinstance(value, str):
        raise ToolError(f"'{name}' must be text")
    value = value.strip()
    if not value:
        raise ToolError(f"'{name}' must not be empty")
    if len(value) > max_len:
        raise ToolError(f"'{name}' is too long")
    return value


def _singular(word: str) -> str:
    w = word.lower()
    if len(w) > 3 and w.endswith("ies"):
        return w[:-3] + "y"
    if len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
        return w[:-1]
    return w


_FILLER = {"the", "a", "an", "our", "any", "of", "do", "we", "have", "in", "stock", "item", "items", "product", "products"}


def _find_products(conn: psycopg.Connection, query: str) -> list[dict]:
    """Match by exact SKU first, then by every meaningful word appearing in the name."""
    q = query.strip()
    rows = conn.execute("SELECT * FROM products WHERE upper(sku) = upper(%s)", (q,)).fetchall()
    if rows:
        return rows
    words = [_singular(w) for w in re.findall(r"[A-Za-z0-9][A-Za-z0-9\-]*", q) if w.lower() not in _FILLER]
    if not words:
        return []
    clauses = " AND ".join(["(lower(name) LIKE %s OR lower(sku) LIKE %s)"] * len(words))
    params: list[str] = []
    for w in words:
        params += [f"%{w}%", f"%{w}%"]
    return conn.execute(f"SELECT * FROM products WHERE {clauses} ORDER BY sku", params).fetchall()  # noqa: S608


def _product_view(p: dict) -> dict:
    return {
        "sku": p["sku"],
        "name": p["name"],
        "stock": p["stock"],
        "reorder_level": p["reorder_level"],
        "unit_price_usd": float(p["unit_price_usd"]),
        "below_reorder_level": p["stock"] < p["reorder_level"],
    }


def _not_found(tool: str, what: str, source: str) -> dict:
    """`what` is a complete plain sentence fragment; the model is told to repeat `message`."""
    return {"tool": tool, "found": False, "source": source, "message": f"{what[0].upper()}{what[1:]}."}


# --------------------------------------------------------------------------- tools

def get_product(sku_or_name: str) -> dict:
    q = _clean(sku_or_name, "sku_or_name")
    src = "Tool: get_product (products table)"
    with _db() as conn:
        rows = _find_products(conn, q)
    if not rows:
        return _not_found("get_product", f"there's no such product in our catalogue. I looked for '{q}' and nothing came up", src)
    views = [_product_view(r) for r in rows]
    summary = " ".join(
        f"{v['sku']} {v['name']}: {v['stock']} in stock, reorder level {v['reorder_level']}, ${v['unit_price_usd']:.2f} each"
        + (" (below reorder level)." if v["below_reorder_level"] else ".")
        for v in views
    )
    return {"tool": "get_product", "found": True, "source": src, "summary": summary, "products": views}


def product_names() -> list[str]:
    """Names only, for small conversational questions like 'what do you sell?'. Not a model-callable tool."""
    try:
        with _db() as conn:
            return [r["name"] for r in conn.execute("SELECT name FROM products ORDER BY sku").fetchall()]
    except psycopg.Error:
        return []


def list_low_stock() -> dict:
    src = "Tool: list_low_stock (products table)"
    with _db() as conn:
        rows = conn.execute("SELECT * FROM products WHERE stock < reorder_level ORDER BY sku").fetchall()
    items = [{**_product_view(r), "units_below_reorder_level": r["reorder_level"] - r["stock"]} for r in rows]
    if not items:
        return _not_found("list_low_stock", "no product is below its reorder level", src)
    summary = f"{len(items)} products are below reorder level: " + "; ".join(
        f"{i['sku']} {i['name']} ({i['stock']} in stock, reorder level {i['reorder_level']})" for i in items
    ) + "."
    return {"tool": "list_low_stock", "found": True, "source": src, "summary": summary, "products": items}


def check_order(order_no: str) -> dict:
    o = _clean(order_no, "order_no")
    if not _ORDER_RE.match(o):
        raise ToolError("'order_no' must look like SO-1003")
    src = "Tool: check_order (sales_orders + products tables)"
    with _db() as conn:
        row = conn.execute(
            """SELECT s.order_no, s.customer, s.sku, s.qty, s.status, p.name, p.stock
               FROM sales_orders s JOIN products p USING (sku) WHERE upper(s.order_no) = upper(%s)""",
            (o,),
        ).fetchone()
    if not row:
        return _not_found("check_order", f"I can't find {o.upper()}. There's no such sales order in our records", src)
    available, required = row["stock"], row["qty"]
    shortfall = max(0, required - available)
    verdict = ("can be fulfilled in full" if shortfall == 0
               else f"CANNOT be fulfilled in full: {shortfall} units short")
    return {
        "summary": (f"{row['order_no']} ({row['customer']}, status {row['status']}) needs {required} x {row['name']} ({row['sku']}); "
                    f"{available} available; shortfall {shortfall}. The order {verdict}."),
        "tool": "check_order", "found": True, "source": src,
        "order_no": row["order_no"], "customer": row["customer"], "status": row["status"],
        "sku": row["sku"], "product": row["name"],
        "required": required, "available": available, "shortfall": shortfall,
        "can_fulfil": shortfall == 0,
    }


def incoming_stock(sku_or_name: str) -> dict:
    q = _clean(sku_or_name, "sku_or_name")
    src = "Tool: incoming_stock (purchase_orders + products tables)"
    with _db() as conn:
        po = _PO_RE.search(q)
        if po:  # asked by purchase order number: resolve it to its product
            products = conn.execute(
                "SELECT p.* FROM products p JOIN purchase_orders o USING (sku) WHERE upper(o.po_no) = upper(%s)", (po.group(0),)
            ).fetchall()
            if not products:
                return _not_found("incoming_stock", f"I can't find {po.group(0).upper()}. There's no such purchase order in our records", src)
        else:
            products = _find_products(conn, q)
        if not products:
            return _not_found("incoming_stock", f"there's no such product in our catalogue. I looked for '{q}' and nothing came up", src)
        out = []
        for p in products:
            pos = conn.execute(
                "SELECT po_no, qty, due_date FROM purchase_orders WHERE sku = %s ORDER BY due_date", (p["sku"],)
            ).fetchall()
            out.append({
                "sku": p["sku"], "name": p["name"], "current_stock": p["stock"],
                "incoming": [
                    {"po_no": r["po_no"], "qty": r["qty"], "due_date": human_date(r["due_date"])}
                    for r in pos
                ],
                "total_incoming": sum(r["qty"] for r in pos),
            })
    if all(not x["incoming"] for x in out):
        return {"tool": "incoming_stock", "found": False, "source": src, "products": out,
                "message": "There's nothing on order for that product at the moment."}
    parts = []
    for x in out:
        if x["incoming"]:
            po = "; ".join(f"{i['qty']} units on {i['po_no']} due {i['due_date']}" for i in x["incoming"])
            parts.append(f"{x['sku']} {x['name']}: currently {x['current_stock']} in stock; incoming: {po}.")
        else:
            parts.append(f"{x['sku']} {x['name']}: currently {x['current_stock']} in stock; no purchase orders due.")
    return {"tool": "incoming_stock", "found": True, "source": src, "summary": " ".join(parts), "products": out}


def search_policies(question: str) -> dict:
    from . import llm  # local import: only this tool needs the embedding model

    q = _clean(question, "question", max_len=5000)  # the user's own wording, not a model-made argument
    vec = llm.embed(q)
    literal = "[" + ",".join(f"{x:.6f}" for x in vec) + "]"
    with _db() as conn:
        rows = conn.execute(
            """SELECT source, content, 1 - (embedding <=> %s::vector) AS score
               FROM doc_chunks ORDER BY embedding <=> %s::vector LIMIT 3""",
            (literal, literal),
        ).fetchall()
        # Every section of the best-matching document, so no condition is missed when a rule is applied.
        sections = conn.execute(
            "SELECT content FROM doc_chunks WHERE source = %s ORDER BY chunk_no", (rows[0]["source"],)
        ).fetchall() if rows else []
    if not rows:
        return _not_found("search_policies", "no policy documents are loaded", "Tool: search_policies")
    sources = sorted({r["source"] for r in rows[:2]})
    result = {
        "tool": "search_policies", "found": True,
        "source": "Document: " + ", ".join(sources),
        "passages": [{"document": r["source"], "text": r["content"], "score": round(float(r["score"]), 3)} for r in rows],
    }
    checks, decided = _policy_checks(q, [r["content"] for r in [*rows, *sections]])
    if checks:
        result["computed_checks"] = checks
        del result["passages"]  # raw text tempts the model to quote it instead of the verdict
        result["summary"] = " ".join(checks)
        if decided:
            result["verdict"] = result["summary"]
        else:
            # Passing the time limit is not a yes: hand over the document's other conditions too.
            result["summary"] += " Other conditions in the policy: " + " ".join(
                c["content"].split(" - ", 1)[-1] for c in sections if not re.search(r"within\s+\d+\s+days", c["content"], re.I)
            )
    return result


def _policy_checks(question: str, passages: list[str]) -> tuple[list[str], bool]:
    """Do the numeric comparisons in code so the model only has to quote them.

    Returns (checks, decided). decided=False means the number is fine but other conditions could still say no.
    """
    text = " ".join(passages)
    decided = True
    checks: list[str] = []
    days = re.search(r"(\d+)\s*days?", question, re.I)
    limit = re.search(r"within\s+(\d+)\s+days", text, re.I)
    if days and limit and re.search(r"return|refund", question, re.I):
        n, lim = int(days.group(1)), int(limit.group(1))
        if n <= lim:
            decided = False
            checks.append(f"{n} days after delivery is within the {lim}-day return limit, but timing alone does not decide it: "
                          "the return is accepted only if every other condition is also met.")
        else:
            checks.append(f"No, {n} days after delivery is {n - lim} days beyond our {lim}-day return limit, so we can't accept it.")
    # An opened or used item is refused whatever the day count, so decide that here too, not in the model.
    if (re.search(r"\breturn|refund", question, re.I) and re.search(r"\b(opened|used)\b", question, re.I)
            and not re.search(r"\b(not|never|un)[ -]?(been )?(opened|used)\b|faulty|defective|broken|damaged", question, re.I)
            and re.search(r"opened or used items cannot be returned", text, re.I)):
        decided = True
        checks = [c for c in checks if "beyond our" in c]
        checks.append(f"{'Also' if checks else 'No'}, opened or used items can't be returned unless they're faulty.")
    qty = re.search(r"(\d+)\s*(?:x|units?|pcs|pieces)\b", question, re.I)
    thr = re.search(r"(\d+)\s+or\s+more\s+units", text, re.I)
    pct = re.search(r"(\d+)%", text)
    if qty and thr and pct and re.search(r"discount|off", question, re.I):
        q_, t_ = int(qty.group(1)), int(thr.group(1))
        if q_ >= t_:
            checks.append(f"{q_} units of one SKU meets our {t_}-unit threshold, so {pct.group(1)}% off applies.")
        else:
            checks.append(f"{q_} units of one SKU is {t_ - q_} short of our {t_}-unit threshold, so there's no volume discount.")
    return checks, decided


def _hubspot_lookup(company: str) -> list[dict]:
    """Read-only HubSpot contact search by company name. Used only when HUBSPOT_SERVICE_KEY is set."""
    resp = httpx.post(
        "https://api.hubapi.com/crm/v3/objects/contacts/search",
        headers={"Authorization": f"Bearer {config.HUBSPOT_SERVICE_KEY}"},
        json={
            "filterGroups": [{"filters": [{"propertyName": "company", "operator": "CONTAINS_TOKEN", "value": company}]}],
            "properties": ["firstname", "lastname", "email", "company"],
            "limit": 5,
        },
        timeout=15,
    )
    resp.raise_for_status()
    return [r.get("properties", {}) for r in resp.json().get("results", [])]


def _csv_lookup(company: str) -> list[dict]:
    if not config.CONTACTS_CSV.exists():
        return []
    want = re.sub(r"[^a-z0-9]+", " ", company.lower()).strip()
    with config.CONTACTS_CSV.open(newline="", encoding="utf-8") as f:
        return [
            r for r in csv.DictReader(f)
            if want and (want in re.sub(r"[^a-z0-9]+", " ", r["company"].lower()))
        ]


def find_contact(company: str) -> dict:
    c = _clean(company, "company")
    if config.HUBSPOT_SERVICE_KEY:
        rows, src = _hubspot_lookup(c), "HubSpot"
    else:
        rows, src = _csv_lookup(c), "local sample data"
    if not rows:
        return _not_found("find_contact", f"I don't have a contact on file for '{c}'", src)
    contacts = [
        {"name": f"{r.get('firstname', '')} {r.get('lastname', '')}".strip(), "email": r.get("email"), "company": r.get("company")}
        for r in rows
    ]
    summary = "; ".join(f"{c_['name']}, {c_['email']}, {c_['company']}" for c_ in contacts)
    return {"tool": "find_contact", "found": True, "source": src, "summary": "Contact: " + summary + ".", "contacts": contacts}


# --------------------------------------------------------------------------- registry

REGISTRY: dict[str, Callable[..., dict]] = {
    "get_product": get_product,
    "list_low_stock": list_low_stock,
    "check_order": check_order,
    "incoming_stock": incoming_stock,
    "search_policies": search_policies,
    "find_contact": find_contact,
}

_ARG_NAMES = {
    "get_product": ["sku_or_name"], "list_low_stock": [], "check_order": ["order_no"],
    "incoming_stock": ["sku_or_name"], "search_policies": ["question"], "find_contact": ["company"],
}


def _fn(name: str, description: str, props: dict[str, str]) -> dict:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": {k: {"type": "string", "description": v} for k, v in props.items()},
                "required": list(props),
            },
        },
    }


TOOL_SCHEMAS = [
    _fn("get_product",
        "Look up one product's current stock level, reorder level and price by SKU or product name. "
        "Use for 'how many X do we have', 'price of X', 'stock of X'.",
        {"sku_or_name": "A SKU like KS-HUB-003 or a product name or keyword such as 'hub' or 'webcam'"}),
    _fn("list_low_stock",
        "List every product whose stock is below its reorder level. Takes no arguments. "
        "Use for 'what is low', 'what needs reordering', 'below reorder level'.", {}),
    _fn("check_order",
        "Check whether a customer sales order can be fulfilled from current stock. Returns required, available and shortfall. "
        "Use for 'can we fulfil SO-1003' or any question about a sales order number.",
        {"order_no": "Sales order number such as SO-1003"}),
    _fn("incoming_stock",
        "Find purchase orders (stock on the way from suppliers) for a product: quantity and due date. "
        "Use for 'when is X back in stock', 'what is arriving', 'restock date', or any purchase order number like PO-2001.",
        {"sku_or_name": "A SKU like KS-HUB-003, a product name such as 'hub', or a purchase order number like PO-2001"}),
    _fn("search_policies",
        "Search company policy documents (returns policy, discount policy). "
        "Use for questions about returns, refunds, time limits, discounts, or any 'what is the policy' question.",
        {"question": "The policy question in plain words, with any details such as number of days"}),
    _fn("find_contact",
        "Find the contact person (name and email) at a customer company. Use for 'who is our contact at X'.",
        {"company": "Company name such as 'Bluepeak Retail'"}),
]


def call_tool(name: str, args: Any) -> dict:
    """Validate and run a tool. Never raises for bad model output: returns an error result instead."""
    fn = REGISTRY.get(name)
    if fn is None:
        return {"tool": name, "found": False, "error": True, "source": "Tool call rejected",
                "message": f"Unknown tool '{name}'. Valid tools: {', '.join(REGISTRY)}."}
    if args is None:
        args = {}
    if not isinstance(args, dict):
        return {"tool": name, "found": False, "error": True, "source": f"Tool: {name}", "message": "Arguments must be an object."}
    allowed = _ARG_NAMES[name]
    # Models sometimes use a near-miss key for a single-argument tool; accept it if unambiguous.
    if len(allowed) == 1 and allowed[0] not in args and len(args) == 1:
        args = {allowed[0]: next(iter(args.values()))}
    args = {k: v for k, v in args.items() if k in allowed}
    missing = [a for a in allowed if a not in args]
    if missing:
        return {"tool": name, "found": False, "error": True, "source": f"Tool: {name}",
                "message": f"Missing argument(s): {', '.join(missing)}."}
    try:
        return fn(**args)
    except ToolError as e:
        return {"tool": name, "found": False, "error": True, "source": f"Tool: {name}", "message": str(e)}
