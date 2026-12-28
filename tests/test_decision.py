"""Agent 3's rules on their own, without databases."""
from datetime import date

from app.decision import build_schedule

TECHS = [{"id": "T1", "name": "Ravi"}]


def visit(**changes):
    return {"id": "V1", "customer_name": "A", "slot": "09-11", "technician_id": "T1",
            "booked_slot": "09-11", "status": "confirmed", "do_not_call": False} | changes


def call(**changes):
    return {"slot": "09-11", "urgent": False, "human_reasons": []} | changes


def waiting(case_id, slots, day):
    return {"id": case_id, "customer_name": case_id, "preferred_slots": slots,
            "waiting_since": date(2026, 12, day)}


def test_confirmed_visit_is_scheduled():
    [d] = build_schedule([visit()], [], TECHS, {"V1": call()})
    assert (d["action"], d["technician_id"], d["needs_human"]) == ("schedule", "T1", False)


def test_question_for_human_does_not_block_the_visit():
    [d] = build_schedule([visit()], [], TECHS, {"V1": call(human_reasons=["Cost?"])})
    assert (d["action"], d["needs_human"]) == ("schedule", True)


def test_urgent_visit_goes_to_human_and_keeps_its_slot():
    decisions = build_schedule([visit()], [waiting("W1", ["09-11"], 20)], TECHS,
                               {"V1": call(urgent=True, human_reasons=["Safety risk"])})
    assert [d["action"] for d in decisions] == ["human", "wait"]


def test_confirmed_but_details_unclear_goes_to_human():
    [d] = build_schedule([visit()], [], TECHS, {"V1": call(slot=None, human_reasons=["Unclear"])})
    assert d["action"] == "human"


def test_visit_never_called_goes_to_human():
    [d] = build_schedule([visit(status="pending", do_not_call=True)], [], TECHS, {})
    assert (d["action"], d["needs_human"]) == ("human", True)


def test_longest_wait_gets_the_freed_slot():
    cancelled = visit(status="cancelled", slot=None, technician_id=None)
    people = [waiting("W1", ["09-11"], 20), waiting("W2", ["09-11"], 22)]
    decisions = build_schedule([cancelled], people, TECHS, {"V1": call(slot=None)})
    assert [d["action"] for d in decisions] == ["cancelled", "schedule", "wait"]
    assert all(d["reason"] and "\n" not in d["reason"] for d in decisions)
