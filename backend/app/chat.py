"""Chat orchestration: model picks a tool, code runs it, model phrases the result.

If the model picks no tool or a broken one, a simple keyword router picks the tool instead.
"""
from __future__ import annotations

import json
import re

from . import llm, tools

MAX_HISTORY_TURNS = 4  # last N user+assistant pairs
MAX_TOOL_ROUNDS = 3

SYSTEM_PROMPT = """You are Kestrel Assistant, an internal helper for Kestrel Supply Co., a distributor of computer accessories.
Answer staff questions about stock, orders, policies and customer contacts.

Rules:
- ALWAYS call a tool to get facts. Never answer from memory and never guess.
- Base your answer on the tool result's "summary" field (or "message" when found=false). Keep every number, name and date exactly as written there, and always include the key quantity or date. Do not convert dates and do not do your own arithmetic.
- If found=false, reply with the tool's "message" in your own words. Never give a number for something that was not found, and do not invent products, orders or people.
- For yes/no questions, start with "Yes" or "No", then give the reason using the facts from the tool. If the user's details break any condition in the summary, the answer is "No". If a condition is not mentioned by the user, say it must be met.
- Refer to contacts by name or as "they"; never guess "he" or "she".
- Be brief: one to three short sentences, plain text, no markdown headings.
- Do not mention tool names or JSON in your answer."""

NO_TOOL_ANSWER = (
    "I can help with stock levels, sales and purchase orders, returns and discount policy, and customer contacts. "
    "Try asking about one of those."
)

_STOP = {
    "when", "are", "is", "the", "a", "an", "how", "many", "much", "what", "whats", "what's", "do", "we", "have", "our",
    "in", "stock", "back", "price", "cost", "of", "for", "any", "there", "be", "it", "to", "and", "us", "much",
    "which", "much", "left", "available", "arriving", "incoming", "due", "restock", "again", "will", "can", "you",
    "tell", "me", "about", "with", "on", "hand", "got", "get", "show", "level", "levels", "item", "items", "product",
    "products", "number", "count", "currently", "now", "right",
}


# --------------------------------------------------------------------------- fallback router

def _product_term(question: str) -> str:
    """Pick the word(s) most likely naming a product; defer to get_product's matcher."""
    words = [w for w in re.findall(r"[A-Za-z0-9][A-Za-z0-9\-]*", question)]
    sku = next((w for w in words if re.fullmatch(r"KS-[A-Za-z]{3}-\d{3}", w, re.I)), None)
    if sku:
        return sku
    content = [w for w in words if w.lower() not in _STOP]
    # Prefer a word that matches a known product name, otherwise the last content word.
    for w in content:
        s = tools._singular(w)
        if len(s) >= 3 and _known_term(s):
            return w
    return content[-1] if content else question


def _known_term(term: str) -> bool:
    try:
        with tools._db() as conn:
            return bool(conn.execute(
                "SELECT 1 FROM products WHERE lower(name) LIKE %s OR lower(sku) LIKE %s LIMIT 1", (f"%{term}%", f"%{term}%")
            ).fetchone())
    except Exception:  # noqa: BLE001
        return False


def route(question: str) -> tuple[str, dict] | None:
    q = question.lower()
    order = re.search(r"\b[a-z]{2}-\d{3,8}\b", q)
    if order and not re.search(r"\bks-", order.group(0)) and not order.group(0).startswith("po-"):
        return "check_order", {"order_no": order.group(0).upper()}
    if re.search(r"below (the )?reorder|low stock|running low|reorder level|need(s)? (re)?ordering|need to (re)?order|what.*low", q):
        return "list_low_stock", {}
    if re.search(r"\b(return|refund|discount|policy|policies|warranty|exchange)\b", q):
        return "search_policies", {"question": question}
    if re.search(r"\bcontact\b|who do we (talk|speak)|\bemail\b|who is .* at\b", q):
        m = re.search(r"\b(?:at|for|with|from)\s+([A-Za-z0-9][\w&.' -]+?)\s*[?.!]*$", question.strip())
        return "find_contact", {"company": (m.group(1) if m else question).strip()}
    if re.search(r"back in stock|incoming|arriv|restock|purchase order|\bpo-\d|when .*(more|come|deliver|due)|expected", q):
        return "incoming_stock", {"sku_or_name": _product_term(question)}
    if re.search(r"how many|\bstock\b|price|cost|do we (have|carry)|in stock|inventory", q):
        return "get_product", {"sku_or_name": _product_term(question)}
    return None


# --------------------------------------------------------------------------- orchestration

def _clean_history(history: list[dict] | None) -> list[dict]:
    out = []
    for m in history or []:
        role, content = m.get("role"), m.get("content")
        if role in ("user", "assistant") and isinstance(content, str) and content.strip():
            out.append({"role": role, "content": content.strip()[:2000]})
    return out[-(MAX_HISTORY_TURNS * 2):]


def _tool_message(result: dict) -> dict:
    visible = {k: v for k, v in result.items() if k != "source"}
    return {"role": "tool", "tool_name": result.get("tool", ""), "content": json.dumps(visible, default=str)}


def _parse_args(raw) -> dict:
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except json.JSONDecodeError:
            return {}
    return raw if isinstance(raw, dict) else {}


_POLICY_WORDS = re.compile(r"\b(returns?|returned|refunds?|discounts?|policy|policies)\b", re.I)
_FOLLOW_UP = re.compile(r"^\s*(and|or|but|what about|how about|what if|even if)\b", re.I)


def _with_context(message: str, history: list[dict]) -> str:
    """'What about 20 days?' means nothing alone, so append the user's previous question. New wording goes first
    so its numbers win over the old ones."""
    if _POLICY_WORDS.search(message):
        return message
    # Walk back over earlier follow-ups to the question that set the topic.
    previous = next((m["content"] for m in reversed(history) if m["role"] == "user" and not _FOLLOW_UP.match(m["content"])), None)
    return f"{message} (follow-up to: {previous})" if previous else message


def answer(message: str, history: list[dict] | None = None) -> dict:
    """Returns {answer, sources, tool_calls, routed_by}. Raises llm.LLMUnavailable if Ollama is down."""
    past = _clean_history(history)
    messages = [{"role": "system", "content": SYSTEM_PROMPT}, *past, {"role": "user", "content": message}]
    results: list[dict] = []
    calls: list[dict] = []
    routed_by = "model"

    for _ in range(MAX_TOOL_ROUNDS):
        reply = llm.chat(messages, tools.TOOL_SCHEMAS)
        tool_calls = reply.get("tool_calls") or []
        if not tool_calls:
            break
        messages.append({"role": "assistant", "content": reply.get("content", ""), "tool_calls": tool_calls})
        for tc in tool_calls:
            fn = tc.get("function", {})
            name, args = fn.get("name", ""), _parse_args(fn.get("arguments"))
            if name == "search_policies":
                # The model tends to paraphrase and drop details like "45 days"; the code-side checks need them.
                args = {"question": _with_context(message, past)}
            result = tools.call_tool(name, args)
            calls.append({"name": name, "args": args})
            results.append(result)
            messages.append(_tool_message(result))
        # Next loop pass lets the model phrase the answer (or ask for another tool).
    else:
        # Tool calls still pending after the last round: force a plain answer.
        reply = llm.chat(messages)

    good = [r for r in results if not r.get("error")]
    if not good:
        # Model gave no usable tool call: route by keywords, then have the model phrase the result.
        routed = route(message)
        if routed is None and _FOLLOW_UP.match(message):
            routed = route(_with_context(message, past))
        if routed is None:
            # Never let the model answer facts from memory; say what we can do instead.
            return {"answer": NO_TOOL_ANSWER, "sources": [], "tool_calls": calls, "routed_by": "none"}
        name, args = routed
        result = tools.call_tool(name, args)
        calls.append({"name": name, "args": args})
        results.append(result)
        good = [result] if not result.get("error") else []
        messages.append({"role": "assistant", "content": "", "tool_calls": [{"function": {"name": name, "arguments": args}}]})
        messages.append(_tool_message(result))
        reply = llm.chat(messages)
        routed_by = "fallback-router"

    text = (reply.get("content") or "").strip()
    if good and not any(r.get("found") for r in good):
        # "Not found" must be unambiguous, so use the tool's own sentence rather than the model's wording.
        text = " ".join(dict.fromkeys(r["message"] for r in good))
    if not text:
        text = _plain_summary(good[-1]) if good else NO_TOOL_ANSWER
    sources = list(dict.fromkeys(r["source"] for r in good))
    return {"answer": text, "sources": sources, "tool_calls": calls, "routed_by": routed_by}


def _plain_summary(result: dict) -> str:
    """Last-resort wording straight from the tool data, if the model returns nothing."""
    if not result.get("found"):
        return result.get("message", "No data found.")
    return json.dumps({k: v for k, v in result.items() if k not in ("tool", "source")}, default=str)
