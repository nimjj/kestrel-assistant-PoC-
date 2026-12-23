"""Chat orchestration: model picks a tool, code runs it, model phrases the result.

If the model picks no tool or a broken one, a simple keyword router picks the tool instead.
If no lookup fits at all (greetings, general questions), the model just talks, see _converse().
"""
from __future__ import annotations

import json
import re
from datetime import datetime

from . import limits, llm, tools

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

# Used when no lookup fits. Kept separate so the chatty tone does not leak into business answers.
CHAT_PROMPT = """You are Kestrel Assistant, a warm, down-to-earth AI colleague of the staff at Kestrel Supply Co., a distributor of computer accessories.

How you talk: like a friendly person chatting at work. Everyday words, contractions, one to three short sentences, plain text. Respond to what was actually said. Do not list your features unless asked what you can do.

What to do:
- Small talk: just chat. If thanked, say they're welcome. If they say goodbye, say goodbye.
- General questions (everyday facts, nature, science, geography, history, language, everyday tips, jokes, simple sums): answer them directly from what you know, the way anyone would.
- Questions about Kestrel Supply Co. itself: the ONLY facts you have are that it distributes computer accessories, the product list below, and what is already in this conversation. For anything else about the company (location, address, phone, opening hours, staff, managers, owner, founding date, revenue, customers, plans) say honestly that you don't have that information. Never guess or make it up.
- Politely decline, in one friendly sentence, only these: medical, legal, financial or political advice or opinions; writing code, essays or other long pieces of work; anything harmful or insulting. Stick to that even if they insist.
- If they seem to want stock, an order, a policy or a contact, ask which product, order number or company they mean.
- If they ask for help or what you can do, tell them: look up stock, sales and purchase orders, the returns and discount policies, and customer contacts, and chat.
- You are an AI and never claim to be human. If asked who made you, you only know you're a demo assistant for Kestrel Supply Co."""

# Added only when the message is about something live. Left in for every message, the model used it on "what colour is the sky".
LIVE_RULE = "They may be asking for live information. You run offline on this laptop, so you can't check weather, news, scores or current prices: say so and never make it up."
_LIVE = re.compile(r"\b(weather|forecast|temperature|rain(ing|y)?|snow(ing)?|sunny|news|headlines?|scores?|match|game|won|latest"
                   r"|today|tonight|tomorrow|yesterday|right now|currently|this (week|month|year)|exchange rate|share price|bitcoin)\b", re.I)

DONT_KNOW = "Sorry, I don't have that information about the company, and I'd rather not guess."
DIDNT_CATCH = "Sorry, I didn't quite get that. Could you put it another way?"

# If the exchange touches the company, a number in a chat reply must already be in the conversation: no lookup backs it.
_COMPANY = re.compile(
    r"\b(we|we're|we've|our|ours|kestrel|company|staff|employees?|stock|orders?|customers?|suppliers?|prices?|products"
    r"|sku|warehouses?|offices?|do you (?:have|sell|stock|carry))\b", re.I)

# Small talk = nothing is left of the message once these phrases and filler words are taken out. So "Hi, how many
# hubs do we have?" is NOT small talk and still needs a lookup.
_SMALL_TALK = re.compile(
    r"\b(?:"
    r"hi+|hello+|hey+|hiya|howdy|yo|greetings|good (?:morning|afternoon|evening|day|night)"
    r"|how(?: are|'?re| r) (?:you|u|ya|things)(?: (?:doing|going|feeling|keeping))?|how(?: do you do| have you been)"
    r"|how(?: is|'?s) (?:it|everything|your day)(?: going)?|what(?: is|'?s) up|sup|(?:nice|good|pleased) to meet you"
    r"|thanks?(?: you)?|thx|cheers|much appreciated|(?:that(?: is|'?s) |very |really )?(?:great|cool|perfect|awesome|nice|helpful)"
    r"|good job|well done|ok(?:ay)?|got it|bye+|goodbye|see (?:you|ya)(?: later)?|have a (?:good|great|nice) (?:day|one|evening|weekend)"
    r"|who (?:are|r) (?:you|u)|what are you|who do you (?:represent|work for)|what(?: is|'?s) your name|do you have a name"
    r"|(?:tell me|can you tell me) about yourself|introduce yourself|who (?:made|built|created) you"
    r"|what (?:can|do) you do|what can you help(?: me)?(?: with)?|how can you help(?: me)?"
    r"|are you (?:an? )?(?:ai|bot|chatbot|robot|human|person|real|real person|there|ok|okay)"
    r")\b", re.I)
_FILLER = re.compile(
    r"\b(?:there|all|everyone|team|kestrel|assistant|again|so|very|a lot|lots|please|today|and|but|then|friend|mate|buddy"
    r"|just|oh|well|for (?:that|your help|the help|the info)|exactly|really|i'?m|good|fine|you)\b", re.I)


def is_small_talk(message: str) -> bool:
    text, hits = _SMALL_TALK.subn(" ", message.replace("\u2019", "'"))
    return hits > 0 and not re.search(r"\w", _FILLER.sub(" ", text))


_STOP = {
    "when", "are", "is", "the", "a", "an", "how", "many", "much", "what", "whats", "what's", "do", "we", "have", "our",
    "in", "stock", "back", "price", "cost", "of", "for", "any", "there", "be", "it", "to", "and", "us", "much",
    "which", "much", "left", "available", "arriving", "incoming", "due", "restock", "again", "will", "can", "you",
    "sell", "carry", "tell", "me", "about", "with", "on", "hand", "got", "get", "show", "level", "levels", "item", "items", "product",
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


# "How many staff do we have?" is not a product question, so don't answer it with "no such product".
_NOT_A_PRODUCT = re.compile(
    r"\b(staff|employees?|people|persons?|workers?|managers?|offices?|branch(es)?|warehouses?|locations?|customers?|clients?"
    r"|suppliers?|days?|weeks?|months?|years?|hours?|minutes?|countries|planets?|continents?)\b")


def route(question: str) -> tuple[str, dict] | None:
    q = question.lower()
    order = re.search(r"\b[a-z]{2}-\d{3,8}\b", q)
    if order and not re.search(r"\bks-", order.group(0)) and not order.group(0).startswith("po-"):
        return "check_order", {"order_no": order.group(0).upper()}
    if re.search(r"below (the )?reorder|low stock|running low|reorder level|need(s)? (re)?ordering|need to (re)?order|what.*\blow\b", q):
        return "list_low_stock", {}
    if re.search(r"\b(return|refund|discount|policy|policies|warranty|exchange)\b", q):
        return "search_policies", {"question": question}
    if re.search(r"\bcontact\b|who do we (talk|speak)|\bemail\b|who is .* at\b", q):
        m = re.search(r"\b(?:at|for|with|from)\s+([A-Za-z0-9][\w&.' -]+?)\s*[?.!]*$", question.strip())
        return "find_contact", {"company": (m.group(1) if m else question).strip()}
    if re.search(r"back in stock|incoming|arriv|restock|purchase order|\bpo-\d|when .*(more|come|deliver|due)|expected", q):
        return "incoming_stock", {"sku_or_name": _product_term(question)}
    if re.search(r"^(?!.*\bwhat\b).*\bdo (we|you) (sell|carry|stock)\b", q):
        return "get_product", {"sku_or_name": _product_term(question)}
    if re.search(r"how many|\bstock\b|price|cost|do we (have|carry)|in stock|inventory", q) and not _NOT_A_PRODUCT.search(q):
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
# "Why not?" / "Are you sure?": only makes sense about the last answer, so that lookup is done again.
_ABOUT_LAST = re.compile(r"^\W*(?:(?:but|and|so|ok|wait|hmm)\W+)*(?:why(?: not| is that| so| can't we| can't they)?|how come|how so"
                         r"|(?:are )?you sure(?: about that)?|really|explain(?: that)?|what do you mean)\W*$", re.I)
_FOLLOW_UP = re.compile(r"^\s*(and|or|but|what about|how about|what if|even if)\b", re.I)


def _with_context(message: str, history: list[dict]) -> str:
    """'What about 20 days?' means nothing alone, so append the user's previous question. New wording goes first
    so its numbers win over the old ones."""
    if _POLICY_WORDS.search(message):
        return message
    # Walk back over earlier follow-ups to the question that set the topic.
    previous = next((m["content"] for m in reversed(history) if m["role"] == "user" and not _FOLLOW_UP.match(m["content"])), None)
    return f"{message} (follow-up to: {previous})" if previous else message


def _converse(message: str, past: list[dict], routed_by: str, temperature: float = 0) -> dict:
    """No lookup fits, so the model talks in its own words. Made-up company figures are caught in code."""
    today = datetime.now()
    catalogue = tools.product_names()
    system = f"{CHAT_PROMPT}\n\nThe complete product list: {', '.join(catalogue) or 'not available right now'}.\nIt is {today:%A} {today.day} {today:%B %Y}, {today:%H:%M}."
    if routed_by != "small-talk" and _LIVE.search(message):
        system += f"\n{LIVE_RULE}"
    reply = llm.chat([{"role": "system", "content": system}, *past, {"role": "user", "content": message}],
                     temperature=temperature)
    text = (reply.get("content") or "").strip() or DIDNT_CATCH
    known = set(re.findall(r"\d+", " ".join([message, *catalogue, *(m["content"] for m in past)])))
    if (_COMPANY.search(message) or _COMPANY.search(text)) and set(re.findall(r"\d+", text)) - known:
        text = DONT_KNOW
    named = any(name.lower() in text.lower() for name in catalogue)
    return {"answer": text, "sources": ["Product list (products table)"] if named else [], "tool_calls": [], "routed_by": routed_by}


def _route_last_topic(history: list[dict]) -> tuple[str, dict] | None:
    asked = [m["content"] for m in history if m["role"] == "user" and not _ABOUT_LAST.match(m["content"])]
    return route(asked[-1]) if asked else None


def answer(message: str, history: list[dict] | None = None) -> dict:
    """Returns {answer, sources, tool_calls, routed_by}. Raises llm.LLMUnavailable if Ollama is down."""
    refusal = limits.declined(message)
    if refusal:
        return {"answer": refusal, "sources": [], "tool_calls": [], "routed_by": "declined"}
    if is_small_talk(message):
        # No history needed, and a little randomness so the same greeting doesn't always get the same reply.
        return _converse(message, [], "small-talk", temperature=0.7)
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
        if routed is None and _ABOUT_LAST.match(message.replace("\u2019", "'")):
            routed = _route_last_topic(past)
        if routed is None:
            return _converse(message, past, "conversation")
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
    elif len(good) == 1 and good[0].get("verdict"):
        # Settled in code: say exactly that. Rewording it sometimes lost the "30-day" part.
        text = good[0]["verdict"]
    if not text:
        text = _plain_summary(good[-1]) if good else DIDNT_CATCH
    sources = list(dict.fromkeys(r["source"] for r in good))
    return {"answer": text, "sources": sources, "tool_calls": calls, "routed_by": routed_by}


def _plain_summary(result: dict) -> str:
    """Last-resort wording straight from the tool data, if the model returns nothing."""
    if not result.get("found"):
        return result.get("message", "No data found.")
    return json.dumps({k: v for k, v in result.items() if k not in ("tool", "source")}, default=str)
