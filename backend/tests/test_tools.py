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
    checks, decided = tools._policy_checks("return an opened hub after 10 days", text)
    assert not decided and "timing alone does not decide" in checks[0]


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


@pytest.mark.parametrize("reply", [
    {"content": "Hello! We have 210 mice."}, {"content": ""}, {},
])
def test_small_talk_reply_with_unbacked_facts_is_dropped(monkeypatch, reply):
    from app import chat
    monkeypatch.setattr(chat.llm, "chat", lambda *a, **k: reply)
    assert chat.answer("Hello")["answer"] == chat.NO_TOOL_ANSWER
