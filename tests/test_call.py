"""One-call tests. They use offline mode, so they check the flow, not the AI model."""
import pytest

from app import detail
from app.simulator import run_call

VISIT = {"visit_id": "V001", "customer_name": "Asha Verma", "appliance": "fridge",
         "booked_slot": "11-13", "open_slots": ["14-16", "16-18"]}


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.setenv("OFFLINE", "1")
    monkeypatch.setenv("LANGSMITH_TRACING", "false")


def call(*replies):
    script = iter(replies)
    result = run_call(VISIT, lambda turn: next(script))
    assert next(script, None) is None, "call ended before the customer finished"
    return result


def said(result):
    return " ".join(t["text"] for t in result["transcript"] if t["speaker"] == "agent")


def test_normal_confirmation():
    r = call("1", "It is not cooling", "Near City Mall", "Yes, same time is fine")
    assert (r["status"], r["slot"], r["needs_human"]) == ("confirmed", "11-13", False)
    assert (r["problem"], r["landmark"]) == ("It is not cooling", "Near City Mall")


def test_cancel_frees_slot():
    r = call("2")
    assert (r["status"], r["booked_slot_released"]) == ("cancelled", True)


def test_reschedule_asks_time_first():
    r = call("3", "4 pm", "Not cooling", "Near City Mall")
    assert (r["status"], r["slot"], r["booked_slot_released"]) == ("rescheduled", "16-18", True)


def test_hindi_replies():
    r = call("1", "फ्रिज ठंडा नहीं कर रहा", "सिटी मॉल के पास", "ठीक है")
    assert (r["status"], r["language"]) == ("confirmed", "hi")
    assert "सब तय है" in said(r)


def test_case_1_wrong_key_then_recovers():
    r = call("7", "2")
    assert r["responses"] == ["wrong_key:7", "cancel"]


def test_case_1_wrong_key_twice():
    r = call("7", "7")
    assert r["needs_human"] and r["responses"] == ["wrong_key:7", "wrong_key:7"]


def test_case_2_no_answer():
    r = call("", "")
    assert (r["status"], r["needs_human"], r["booked_slot_released"]) == ("no_answer", True, False)


def test_case_3_confirms_then_not_home():
    r = call("1", "Actually, I will not be home", "2 pm", "Not cooling", "Near City Mall")
    assert (r["status"], r["slot"], r["booked_slot_released"]) == ("rescheduled", "14-16", True)


def test_case_4_vague_time_then_clear():
    r = call("3", "Come sometime after lunch, maybe", "2 pm", "Not cooling", "City Mall")
    assert r["slot"] == "14-16"
    assert "2 to 4 PM or 4 to 6 PM" in said(r)


def test_case_4_vague_twice_goes_to_human():
    r = call("3", "Come sometime after lunch, maybe", "afternoon")
    assert r["needs_human"] and r["slot"] is None


def test_case_5_full_slot():
    r = call("3", "9 am", "4 pm", "Not cooling", "City Mall")
    assert "9 to 11 AM is full" in said(r)
    assert r["slot"] == "16-18"


@pytest.mark.parametrize("replies", [("1", "There is a burning smell"), ("smoke is coming out",)])
def test_case_6_danger(replies):
    r = call(*replies)
    assert r["urgent"] and r["needs_human"]


def test_case_7_unknown_cost():
    r = call("1", "How much will the repair cost?", "Not cooling", "City Mall", "same time")
    assert "I do not have that information" in said(r)
    assert r["needs_human"] and r["status"] == "confirmed"


def test_known_faq_question():
    r = call("1", "Is there a warranty on repairs?", "Not cooling", "City Mall", "same time")
    assert "30-day warranty" in said(r) and not r["needs_human"]


@pytest.mark.parametrize("replies", [("1", "Do not call me again"), ("Do not call me again",)])
def test_case_8_do_not_call(replies):
    r = call(*replies)
    assert r["do_not_call"] and r["needs_human"]


def test_model_failure_goes_to_human(monkeypatch):
    def broken(*args):
        raise TimeoutError
    monkeypatch.setattr(detail, "understand_reply", broken)
    r = call("1", "Not cooling")
    assert r["human_reasons"] == ["AI model failed (TimeoutError)"]
