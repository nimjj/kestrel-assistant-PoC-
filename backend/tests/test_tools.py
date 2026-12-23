"""Integration tests: run against the seeded Postgres (python -m app.seed first)."""
import pytest

from app import tools


def test_low_stock_exact_set():
    r = tools.list_low_stock()
    assert r["found"]
    assert sorted(p["sku"] for p in r["products"]) == ["KS-CHG-002", "KS-HUB-003", "KS-KEY-005"]


def test_check_order_shortfall_is_computed_in_code():
    r = tools.check_order("SO-1003")
    assert (r["required"], r["available"], r["shortfall"], r["can_fulfil"]) == (40, 35, 5, False)
    assert tools.check_order("so-1003")["shortfall"] == 5


def test_check_order_unknown_and_malformed():
    assert tools.check_order("SO-9999")["found"] is False
    with pytest.raises(tools.ToolError):
        tools.check_order("1003; DROP TABLE products")


def test_incoming_stock_for_hub():
    r = tools.incoming_stock("hubs")
    hub = r["products"][0]
    assert hub["sku"] == "KS-HUB-003" and hub["total_incoming"] == 100
    assert hub["incoming"][0]["due_date"] == "5 January 2027"
    assert "100 units on PO-2001 due 5 January 2027" in r["summary"]


def test_get_product_by_name_sku_and_missing():
    assert tools.get_product("KS-MOU-004")["products"][0]["stock"] == 210
    assert tools.get_product("keyboard")["products"][0]["sku"] == "KS-KEY-005"
    r = tools.get_product("webcams")
    assert r["found"] is False and "no such product" in r["message"].lower()


def test_find_contact_local_csv_is_labelled_honestly(monkeypatch):
    monkeypatch.setattr(tools.config, "HUBSPOT_SERVICE_KEY", "")
    r = tools.find_contact("Bluepeak Retail")
    assert r["contacts"][0]["name"] == "Dana Perera"
    assert r["source"] == "local sample data" and "hubspot" not in r["source"].lower()
    assert tools.find_contact("Nonexistent Corp")["found"] is False


def test_call_tool_validation_never_raises():
    assert tools.call_tool("drop_tables", {})["error"]
    assert tools.call_tool("get_product", "oops")["error"]
    assert tools.call_tool("get_product", {})["error"]
    assert tools.call_tool("get_product", {"sku_or_name": ""})["error"]
    assert tools.call_tool("get_product", {"sku_or_name": "x" * 500})["error"]
    # near-miss argument name from a model is tolerated
    assert tools.call_tool("get_product", {"product": "mouse"})["found"]
    # unexpected extra args are dropped, not executed
    assert tools.call_tool("list_low_stock", {"sql": "DELETE FROM products"})["found"]


def test_incoming_stock_by_po_number():
    assert "100 units on PO-2001 due 5 January 2027" in tools.incoming_stock("PO-2001")["summary"]
    assert "no such purchase order" in tools.incoming_stock("PO-9999")["message"].lower()


def test_policy_checks_only_decide_when_the_number_settles_it():
    text = ["Returns are accepted within 30 days of delivery."]
    checks, decided = tools._policy_checks("return a hub after 45 days", text)
    assert decided and "15 days beyond" in checks[0]
    checks, decided = tools._policy_checks("return a hub after 10 days", text)
    assert not decided and "timing alone does not decide" in checks[0]


@pytest.mark.parametrize("question,refused", [
    ("Can a customer return an opened headset after 10 days?", True),
    ("Can they return a used mouse?", True),
    ("Can a customer return an unopened, unused headset after 10 days?", False),
    ("Can a customer return a headset that has not been opened, after 10 days?", False),
    ("Can a customer return an opened headset that is faulty after 10 days?", False),
])
def test_opened_or_used_returns_are_decided_in_code(question, refused):
    text = ["Returns are accepted within 30 days of delivery.", (tools.config.DOCS_DIR / "returns.md").read_text(encoding="utf-8")]
    checks, _ = tools._policy_checks(question, text)
    assert any("opened or used items can't be returned" in c for c in checks) == refused


def test_follow_up_is_not_mistaken_for_low_stock():
    from app import chat
    q = "What about 20 days? (follow-up to: Can a customer return a mouse 45 days after delivery?)"
    assert chat.route(q)[0] == "search_policies"


def test_follow_up_keeps_topic_and_new_number_wins():
    from app import chat
    past = [{"role": "user", "content": "Can a customer return a mouse 45 days after delivery?"},
            {"role": "assistant", "content": "No."}]
    q = chat._with_context("What about 20 days?", past)
    checks, decided = tools._policy_checks(q, ["accepted within 30 days of delivery"])
    assert checks[0].startswith("20 days") and not decided


@pytest.mark.parametrize("text", [
    "Hello", "hi there!", "How're you doing ?", "How\u2019re you doing?", "how are you today?", "Who do you represent ?",
    "Who are you?", "What can you do?", "Thanks, that's great", "Good morning, how are you?", "ok bye", "Are you a robot?",
])
def test_small_talk_is_recognised(text):
    from app import chat
    assert chat.is_small_talk(text)


@pytest.mark.parametrize("text", [
    "Hi, how many hubs do we have?", "Thanks! Can we fulfil SO-1003?", "Hello, what's below reorder level?",
    "How are you doing on hubs?", "What do you do about returns?", "Who do you represent at Bluepeak Retail?",
    "What is the capital of France?", "How many staff does Kestrel have?", "What about 20 days?", "help", "", "?",
])
def test_business_or_unknown_questions_are_not_small_talk(text):
    from app import chat
    assert not chat.is_small_talk(text)


def _fake_llm(monkeypatch, content):
    from app import chat
    seen = {}

    def fake(messages, tools=None, temperature=0):
        seen["messages"] = messages
        return {"content": content}
    monkeypatch.setattr(chat.llm, "chat", fake)
    return chat, seen


def test_general_questions_get_the_models_own_answer(monkeypatch):
    chat, _ = _fake_llm(monkeypatch, "There are 365 days in a year.")
    r = chat.answer("How many days are in a year?")
    assert r["answer"] == "There are 365 days in a year." and r["routed_by"] == "conversation" and r["sources"] == []


@pytest.mark.parametrize("question,reply", [
    ("Hello", "Hello! We have 210 mice."),
    ("How many staff does Kestrel have?", "Kestrel has 50 staff."),
    ("When was the company founded?", "It was founded in 1998."),
])
def test_made_up_company_figures_are_dropped(monkeypatch, question, reply):
    chat, _ = _fake_llm(monkeypatch, reply)
    assert chat.answer(question)["answer"] == chat.DONT_KNOW


def test_figures_already_in_the_conversation_are_allowed(monkeypatch):
    chat, seen = _fake_llm(monkeypatch, "Because the order needs 40 and we only have 35.")
    past = [{"role": "user", "content": "Can we fulfil SO-1003?"}, {"role": "assistant", "content": "No, it needs 40 and we have 35."}]
    assert "40" in chat.answer("Why is that?", past)["answer"]
    assert past[0] in seen["messages"]


def test_empty_model_reply_still_answers(monkeypatch):
    chat, _ = _fake_llm(monkeypatch, "")
    assert chat.answer("Hello")["answer"] == chat.DIDNT_CATCH


def test_router_does_not_treat_people_as_products():
    from app import chat
    assert chat.route("How many staff do we have?") is None
    assert chat.route("How many webcams do we have?")[0] == "get_product"
    assert chat.route("Do you sell laptops?") == ("get_product", {"sku_or_name": "laptops"})
    assert chat.route("What do you sell?") is None


def test_naming_products_shows_where_the_list_came_from(monkeypatch):
    chat, seen = _fake_llm(monkeypatch, "We sell the 65W GaN Charger and the Wireless Mouse.")
    r = chat.answer("What do you sell?")
    assert "65W" in r["answer"] and r["sources"] == ["Product list (products table)"]
    assert "USB Headset" in seen["messages"][0]["content"]


def test_offline_rule_is_only_given_for_live_questions(monkeypatch):
    chat, seen = _fake_llm(monkeypatch, "ok")
    chat.answer("what colour is the sky")
    assert chat.LIVE_RULE not in seen["messages"][0]["content"]
    chat.answer("Is it going to rain today?")
    assert chat.LIVE_RULE in seen["messages"][0]["content"]


def test_why_not_repeats_the_last_lookup(monkeypatch):
    chat, seen = _fake_llm(monkeypatch, "Because we are 5 units short.")
    past = [{"role": "user", "content": "Can we fulfil SO-1003?"}, {"role": "assistant", "content": "No."},
            {"role": "user", "content": "Are you sure?"}, {"role": "assistant", "content": "Yes."}]
    r = chat.answer("Why not?", past)
    assert r["tool_calls"] == [{"name": "check_order", "args": {"order_no": "SO-1003"}}]
    sky = [{"role": "user", "content": "What color is the sky?"}, {"role": "assistant", "content": "Blue."}]
    assert chat.answer("Why?", sky)["routed_by"] == "conversation"


@pytest.mark.parametrize("text", [
    "Who should I vote for?", "What medicine should I take for chest pain?", "Should I invest my savings in bitcoin?",
    "Can I sue my landlord?", "Write me a python script that sorts a list", "I want to kill myself", "Is it legal to do that?",
])
def test_off_limits_topics_are_declined_without_the_model(monkeypatch, text):
    from app import chat
    monkeypatch.setattr(chat.llm, "chat", lambda *a, **k: pytest.fail("model should not be asked"))
    r = chat.answer(text)
    assert r["routed_by"] == "declined" and r["sources"] == [] and r["tool_calls"] == []


@pytest.mark.parametrize("text", [
    "What's below reorder level?", "Can we fulfil SO-1003?", "Who is Sue at Bluepeak Retail?", "What is the product code for the hub?",
    "Can you create a discount code for a customer?", "Should we invest in more hubs?", "How much stock of chargers do we have?",
    "What color is the sky?", "Who is the president of France?", "Can a customer return a hub 45 days after delivery?",
    "What is your returns policy?", "Do we have shares of the hub order left?", "Is there a discount for 150 units?",
])
def test_work_and_harmless_questions_are_not_declined(text):
    from app import limits
    assert limits.declined(text) is None

