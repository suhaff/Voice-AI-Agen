"""Run one simulated customer call.

  uv run python main.py                      you play the customer
  uv run python main.py --replies 1 "..."    scripted customer
  add --offline to test the flow without an AI model
"""
import argparse
import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).parent


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stdin.reconfigure(encoding="utf-8")
    load_dotenv(ROOT / ".env")

    parser = argparse.ArgumentParser(description="Run one simulated customer call.")
    parser.add_argument("--replies", nargs="+", help="customer replies in order; '' = no answer")
    parser.add_argument("--offline", action="store_true", help="simple phrase matching, no AI")
    args = parser.parse_args()

    if args.offline:
        os.environ["OFFLINE"] = "1"
        print("OFFLINE TEST MODE: simple phrase matching, not the real AI model.\n")
    elif not os.getenv("OPENROUTER_API_KEY"):
        sys.exit("OPENROUTER_API_KEY is missing. Add it to .env, or use --offline to test.")

    from app.simulator import run_call

    scripted = iter(args.replies) if args.replies else None

    def customer(agent_says: str) -> str:
        print(f"AGENT:    {agent_says}")
        if scripted is None:
            return input("CUSTOMER: ")
        reply = next(scripted, "")  # a script that runs out means silence
        print(f"CUSTOMER: {reply or '(silence)'}")
        return reply

    visit = json.loads((ROOT / "data" / "sample_visit.json").read_text(encoding="utf-8"))
    result = run_call(visit, customer)
    print(f"AGENT:    {result['transcript'][-1]['text']}\n")

    output = ROOT / "output" / "last_call.json"
    output.parent.mkdir(exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    summary = {key: value for key, value in result.items() if key != "transcript"}
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"\nFull record with transcript: {output.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
