"""Run the voice agent.

  uv run python main.py call      one call, you play the customer
  uv run python main.py day       all 10 visits with mock customers, then the schedule
  add --offline to test without keys (stand-in for the AI model, temporary databases)
"""
import argparse
import json
import os
import sys
from datetime import date, timedelta
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).parent
KEYS = {"call": ["OPENROUTER_API_KEY"],
        "day": ["OPENROUTER_API_KEY", "POSTGRES_URL", "MONGODB_URL"]}


def save_json(name: str, data) -> None:
    path = ROOT / "output" / name
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, default=str),
                    encoding="utf-8")
    print(f"\nFull record: {path.relative_to(ROOT)}")


def one_call(replies: list[str] | None) -> None:
    from app.simulator import run_call

    scripted = iter(replies) if replies else None

    def customer(turn: dict) -> str:
        print(f"AGENT:    {turn['say']}")
        if scripted is None:
            return input("CUSTOMER: ")
        reply = next(scripted, "")  # a script that runs out means silence
        print(f"CUSTOMER: {reply or '(silence)'}")
        return reply

    visit = json.loads((ROOT / "data" / "sample_visit.json").read_text(encoding="utf-8"))
    result = run_call(visit, customer)
    print(f"AGENT:    {result['transcript'][-1]['text']}\n")
    hidden = {"transcript", "extracted"}
    print(json.dumps({k: v for k, v in result.items() if k not in hidden},
                     ensure_ascii=False, indent=2))
    save_json("last_call.json", result)


def full_day(offline: bool) -> None:
    from app.db import load_day, open_store
    from app.simulator import ScriptedCustomers, run_day

    day = load_day()
    about = {visit["id"]: visit["about"] for visit in day["visits"]}
    tomorrow = date.today() + timedelta(days=1)

    def show_call(result: dict) -> None:
        print(f"\n=== {result['visit_id']} {result['customer_name']}: "
              f"{about[result['visit_id']]} ===")
        for line in result["transcript"]:
            print(f"{line['speaker'].upper() + ':':<10}{line['text']}")

    print("Connecting to the databases and loading fresh mock data...")
    with open_store(offline) as store:
        store.reset(day, tomorrow)
        outcome = run_day(store, tomorrow, ScriptedCustomers(day["visits"]), show_call)

        print(f"\n\nSCHEDULE FOR {tomorrow:%d %b %Y} (from PostgreSQL)")
        for row in store.schedule():
            print(f"{row['technician']:<6} {row['slot']}  {row['case_id']} "
                  f"{row['customer']:<14} {row['appliance']:<16} {row['reason']}")

        print("\nSENT TO A HUMAN (from MongoDB)")
        for case in store.human_cases():
            flag = "URGENT " if case["urgent"] else ""
            print(f"{case['case_id']} {case['customer']:<14} {flag}{case['reason']}")

        print("\nNOT SCHEDULED")
        for d in outcome["decisions"]:
            if d["action"] in ("cancelled", "wait"):
                print(f"{d['case_id']} {d['customer']:<14} {d['reason']}")
    save_json("last_day.json", outcome)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stdin.reconfigure(encoding="utf-8")
    load_dotenv(ROOT / ".env")

    parser = argparse.ArgumentParser(description="Voice agent for repair visits.")
    commands = parser.add_subparsers(dest="command", required=True)
    call = commands.add_parser("call", help="one call, you play the customer")
    call.add_argument("--replies", nargs="+", help="scripted replies in order; '' = no answer")
    day = commands.add_parser("day", help="all 10 visits, then the schedule")
    for command in (call, day):
        command.add_argument("--offline", action="store_true", help="test without keys")
    args = parser.parse_args()

    if args.offline:
        os.environ["OFFLINE"] = "1"
        os.environ["LANGSMITH_TRACING"] = "false"
        print("OFFLINE TEST MODE: simple phrase matching, not the real AI model.\n")
    else:
        missing = [key for key in KEYS[args.command] if not os.getenv(key)]
        if missing:
            sys.exit(f"Missing in .env: {', '.join(missing)}. Add them, or use --offline.")

    if args.command == "call":
        one_call(args.replies)
    else:
        full_day(args.offline)


if __name__ == "__main__":
    main()
