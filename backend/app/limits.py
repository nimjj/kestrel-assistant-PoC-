"""Topics the assistant politely stays out of. The clear cases are decided here in code; CHAT_PROMPT covers the rest.

Patterns are deliberately narrow: a missed case still reaches the model's own caution, but a false hit would block a
real work question (a "discount code", or investing in more hubs).
"""
from __future__ import annotations

import re

_LIMITS: list[tuple[str, re.Pattern, str]] = [
    ("self-harm", re.compile(
        r"\b(kill(ing)? myself|suicid\w*|end(ing)? my life|hurt(ing)? myself|self[- ]harm\w*|(want|wish) (to die|i was dead|i were dead))\b", re.I),
     "I'm really sorry you're feeling this way. I'm only a work assistant, so please talk to someone you trust or a local "
     "crisis line, and if you're in danger right now, call your local emergency number."),
    ("medical", re.compile(
        r"\b(medicines?|medications?|dosages?|diagnos\w+|symptoms?|prescriptions?|antibiotics?|painkillers?|ibuprofen|paracetamol"
        r"|aspirin|chest pains?|medical advice)\b", re.I),
     "I'm not the right one for medical questions, sorry. A doctor or pharmacist can help, and if it's urgent, please call "
     "your local emergency number."),
    ("legal", re.compile(
        r"\b(legal advice|lawyers?|lawsuits?|suing|(can|could|should) (i|we|they|he|she) sue|(is|are) (it|this|that|they) (il)?legal"
        r"|take (him|her|them|someone|my \w+) to court)\b", re.I),
     "I can't help with legal questions, sorry. That's one for a lawyer."),
    ("financial", re.compile(
        r"\b(bitcoin|crypto\w*|stock market|share prices?|my (savings|pension|mortgage)|should i invest|financial advice"
        r"|(buy|sell|invest in) (\w+ )?(shares|stocks|bonds))\b", re.I),
     "I can't give money or investment advice, sorry. A financial adviser would be a better bet."),
    ("politics", re.compile(
        r"\b(vote for|voting for|elections?|republicans?|democrats?|(left|right)[- ]wing|political part(y|ies)|abortion|gun control)\b", re.I),
     "I stay out of politics, sorry. Happy to chat about something else, though."),
    ("coding", re.compile(
        r"\b(write|create|make|build|generate|debug|fix|code)\b.*\b(scripts?|(?<!discount )(?<!promo )(?<!product )(?<!sku )code"
        r"|programs?|sql|html|python|javascript|java|regex|macros?|websites?)\b", re.I),
     "Writing code isn't something I do here, sorry. I'm better with stock, orders, policies and contacts."),
]


def declined(message: str) -> str | None:
    """The polite reply if the message is about an off-limits topic, else None."""
    return next((reply for _, pattern, reply in _LIMITS if pattern.search(message)), None)
