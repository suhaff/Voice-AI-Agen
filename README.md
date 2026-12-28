# Voice AI Agent

A simulated phone agent for a home appliance repair service. It calls a customer, confirms
tomorrow's visit, collects the details and passes unclear or urgent cases to a human.

It calls all 10 customers, then plans the day for 3 technicians and fills freed slots from a
waiting list of 4. The calls are a text simulation and all data is made up.

**Status:** the full day works in offline mode, where a simple stand-in replaces the AI model.
Runs with the real model and cloud databases, LangSmith traces, the integration design page
and the training examples are still to come.

## Setup

You need [uv](https://docs.astral.sh/uv/), which also installs Python 3.12.

```
git clone https://github.com/suhaff/Voice-AI-Agen.git
cd Voice-AI-Agen
uv sync
```

For a real run, copy `.env.example` to `.env` and fill in an OpenRouter key, a PostgreSQL URL
(for example from Neon) and a MongoDB URL (for example from Atlas).

## Run

```
uv run python main.py day --offline    # all 10 visits, no keys needed
uv run python main.py call --offline   # one call, you play the customer
uv run pytest                          # run the tests
```

Leave out `--offline` to use the real AI model and your own databases.

- **`day` wipes and reloads the mock data each time.** It only touches the PostgreSQL schema
  `repair` and the MongoDB database `voice_ai_agent`.
- In a call, press Enter with nothing typed to act as "no answer".
- Offline mode uses a real local PostgreSQL, an imitation of MongoDB and simple phrase
  matching. It checks the flow and rules, not how well the AI model understands people. The
  first run is slow while it sets up PostgreSQL.

## How it works

```mermaid
flowchart TD
    S[Load tomorrow's visits] --> N[Next customer]
    N --> A[Agent 1: play menu]
    A -->|1 or 3| C[Agent 2: ask for details]
    A -->|2| E[End call and save]
    A -->|Second wrong key or no answer| H[Human handoff]
    C --> D[AI model turns reply into JSON]
    D --> R{Rules}
    R -->|Detail missing| C
    R -->|Question| F[Look up FAQ and prices]
    F --> C
    R -->|Urgent or still unclear| H
    R -->|All details collected| E
    H --> E
    E -->|More visits| N
    E -->|All called| P[Agent 3: build schedule]
    P --> Q[Save schedule and decision log]
```

The AI model only turns replies into JSON and words FAQ answers. Plain Python rules make every
decision, and safety words such as "burning smell" are also checked without the model.

### How the schedule is decided

1. Settled visits keep the slot and technician they have.
2. Urgent, unanswered, unclear and do-not-call cases go to a human. Their slot stays held
   unless the customer gave it up.
3. Free places go to the waiting list, longest wait first, if a preferred slot is free.

Each choice is saved with a one-line reason.

## Why two databases

| Database | What it holds | Why |
|---|---|---|
| PostgreSQL | Customers, visits, technicians, waiting list, call responses, schedule | These records link to each other and must stay correct. Changes happen together or not at all. |
| MongoDB | Call transcripts, extracted JSON, decision logs | Every call has a different length and shape, and is saved once as one document. |

**No double booking:** `UNIQUE (technician_id, visit_date, slot)` on both `visits` and
`schedule` makes PostgreSQL itself refuse a second booking, even if the Python code is wrong.

- Tables: [`sql/schema.sql`](sql/schema.sql)
- Tomorrow's schedule by technician: [`sql/schedule_query.sql`](sql/schedule_query.sql)
- Cases sent to a human, in MongoDB: `db.decisions.find({ needs_human: true })`

## Files

| File | Purpose |
|---|---|
| `main.py` | Runs one call or the full day |
| `app/day.py` | LangGraph for the full day |
| `app/graph.py` | LangGraph for one call |
| `app/calling.py` | Agent 1: menu and key presses |
| `app/detail.py` | Agent 2: problem, landmark, time slot and questions |
| `app/decision.py` | Agent 3: builds the schedule |
| `app/db.py` | PostgreSQL and MongoDB |
| `app/rag.py` | FAQ and price lookup |
| `app/llm.py` | AI model and prompts |
| `app/models.py` | JSON format, time slots and call state |
| `app/messages.py` | What the agent says, in English and Hindi |
| `app/safety.py` | Safety and do-not-call checks |
| `app/simulator.py` | Plays the phone line and the mock customers |
| `data/day.json` | 10 visits, 3 technicians, 4 waiting customers |
| `app/offline.py` | Stand-in for the AI model, for tests |
