"""Agent 3: builds tomorrow's schedule. Plain rules, so every choice can be explained."""
from app.models import SLOTS, Decision

SETTLED = {"confirmed", "rescheduled"}


def decide_visit(visit: dict, call: dict | None) -> Decision:
    """Decide what happens to one booked visit after its call."""
    slot = visit["slot"]
    human_reasons = call["human_reasons"] if call else ["Not called: customer asked for no calls"]
    urgent = bool(call and call["urgent"])
    settled = bool(call and call["slot"] and visit["status"] in SETTLED)
    decision: Decision = {
        "case_id": visit["id"], "customer": visit["customer_name"], "from_waiting_list": False,
        "slot": slot, "technician_id": visit["technician_id"], "action": "human",
        "needs_human": bool(human_reasons), "urgent": urgent, "reason": "",
    }
    notes = "; ".join(human_reasons)

    if visit["status"] == "cancelled":
        decision["action"] = "cancelled"
        decision["reason"] = f"Customer cancelled, so {SLOTS[visit['booked_slot']]} is free"
    elif settled and not urgent and not visit["do_not_call"]:
        decision["action"] = "schedule"
        verb = "Confirmed" if visit["status"] == "confirmed" else "Moved by customer to"
        decision["reason"] = f"{verb} {SLOTS[slot]}"
        if notes:
            decision["reason"] += f"; human follow-up: {notes}"
    else:
        decision["needs_human"] = True
        held = f"{SLOTS[slot]} held until a human decides" if slot else "old slot released"
        decision["reason"] = f"{notes or 'Visit was not settled'}; {held}"
    return decision


def build_schedule(visits: list[dict], waiting: list[dict], technicians: list[dict],
                   calls: dict[str, dict]) -> list[Decision]:
    """Settle the booked visits first, then fill free places from the waiting list."""
    decisions = [decide_visit(visit, calls.get(visit["id"])) for visit in visits]

    # Held slots count as taken, so nobody is double booked while a human decides.
    taken = {(v["technician_id"], v["slot"]) for v in visits if v["slot"]}

    for person in waiting:  # longest wait first
        place = next(((tech["id"], slot) for slot in person["preferred_slots"]
                      for tech in technicians if (tech["id"], slot) not in taken), None)
        decision: Decision = {
            "case_id": person["id"], "customer": person["customer_name"],
            "from_waiting_list": True, "slot": None, "technician_id": None, "action": "wait",
            "needs_human": False, "urgent": False,
            "reason": "Stays on the waiting list: no preferred slot is free",
        }
        if place:
            taken.add(place)
            decision |= {
                "technician_id": place[0], "slot": place[1], "action": "schedule",
                "reason": f"Waiting since {person['waiting_since']:%d %b}, "
                          f"longest wait that fits the free {SLOTS[place[1]]} slot"}
        decisions.append(decision)
    return decisions
