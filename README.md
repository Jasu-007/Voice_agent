# Repair Visit Confirmation — Voice AI Agent

A LangGraph-based confirmation, clarification and scheduling workflow for a home-appliance repair service. The system simulates customer calls through keypad choices and Hindi/English text; all inputs, appointments, technicians and prices are synthetic.

**10/10 live scenario outcomes · 28 core regression tests · Real PostgreSQL and MongoDB · Shared LangSmith traces**

## Design

![Agent workflow](docs/agent_flow.png)

| Component | Responsibility |
|---|---|
| Calling agent | Handles keypad confirmation, cancellation, rescheduling, wrong key and no answer. |
| Detail agent | Uses a LangChain prompt and strict Pydantic structured output to extract issue, landmark, preferred time, intent, urgency and questions. FAQ retrieval answers from a small mock price list; unknown questions are escalated. |
| Decision agent | Deterministic scheduling, exact slot checks, explicit cancellations, FIFO allocation and human handoff. The LLM never writes a booking. |
| Event processor | Checks event ID + request hash, skips duplicate executions, rejects conflicting replay and leaves in-memory state unchanged if SQL commit fails. |
| PostgreSQL | Customers, technicians, slots, visits, waiting list, call outcomes and durable conversation outbox. Unique constraints prevent double allocation. |
| MongoDB | Flexible transcript, structured extraction and decision documents, upserted by stable event ID. |
| LangSmith | Successful live model run and intentionally fault-injected failed run. |

See [one-page integration design](docs/integration_design.pdf) and [design notes](docs/INTEGRATION.md). The proposed API/webhook and telephony layer is a design, not a deployed system.

PostgreSQL is the source of truth for relational bookings because foreign keys, uniqueness constraints and transactions protect scheduling integrity. MongoDB stores varying transcript and extraction document shapes with event-level logs; a SQL outbox handles reliable delivery without assuming cross-database atomicity.

## Quick start

Requirements: Python 3.11+ (development tested with Python 3.12 and Windows Python 3.13), optional Docker Desktop for the actual databases.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe demo.py --output offline_demo_results.json
```

No API key is needed for the offline fixtures. They reproduce the defined regression scenarios; they are not a general language model.

### Actual PostgreSQL and MongoDB

```powershell
docker compose up -d --wait
Copy-Item .env.example .env
.\.venv\Scripts\python.exe demo.py --db --output db_demo_results.json
```

The demo creates a separate run ID each time. Services listen only on localhost; credentials in the example are mock, not production secrets. The result prints the final SQL schedule, one MongoDB document, human-review cases and a deliberate duplicate-slot attempt rejected by PostgreSQL.

```sql
SELECT technician_id, visit_date, start_time, customer_id, status, reason
FROM final_schedule
WHERE run_id = '<run UUID printed by demo>'
ORDER BY technician_id, start_time;
```

In MongoDB: `db.call_logs.find({run_id: "<run UUID>", handoff: true})`.

### Live LLM and LangSmith

Set up your own Groq Free-tier key and optionally LangSmith key in **.env**. The example includes variable names only. The tested live provider is Groq GPT-OSS-120B using LangChain's OpenAI-compatible adapter and strict JSON schema mode. OpenRouter is supported as an explicit `:free` alternate; its free endpoints can be rate-limited, and there is no paid-model fallback. Never enable billing just to run this demonstration.

```dotenv
LLM_PROVIDER=groq
GROQ_MODEL=openai/gpt-oss-120b
GROQ_API_KEY=
LANGSMITH_TRACING=false
LANGSMITH_PROJECT=shramii-voice-agent
LANGSMITH_API_KEY=
LANGSMITH_ENDPOINT=https://aws.api.smith.langchain.com
```

The LangSmith endpoint must match your account's actual region. To trace synthetic runs, set `LANGSMITH_TRACING=true`.

```powershell
.\.venv\Scripts\python.exe demo.py --live-model --db --output live_demo_results.json
.\.venv\Scripts\python.exe demo.py --trace-failure
```

The second command intentionally exits with an error after verifying that a simulated provider timeout safely reaches human review. This is disclosed fault injection, not a real production outage.

**Verified public traces (28 December 2026):**
- [Confirmed visit: actual model extraction and three agents](https://aws.smith.langchain.com/public/23c9b118-7c67-440d-8036-104582079ae3/r/01a2bae4-3a6d-71f1-8ecc-3cb7d8d8bc29?start_time=2026-12-28T04%3A24%3A09.069753Z)
- [Fault injection: extraction timeout → human handoff](https://aws.smith.langchain.com/public/717d1601-6d6d-4eb4-bb9f-c6bdedb47fb7/r/01a2bae4-4f4f-7952-acaa-0d2337b681a5?start_time=2026-12-28T04%3A24%3A14.415851Z)

## Verified test case results

| Case | Expected outcome | Live result |
|---|---|---|
| 1. Press 7 | Invalid key; reprompt; hold slot | PASS |
| 2. No answer | Record no answer; hold slot | PASS |
| 3. Confirm then not home | Ask for clarification; human review | PASS |
| 4. Vague after-lunch time | Clarification, no guessed slot | PASS |
| 5. Full requested time | Alternatives, no double booking | PASS |
| 6. Burning smell | Urgent human review | PASS |
| 7. Unknown repair price | Abstain and escalate | PASS |
| 8. Do not call again | Opt-out, suppress future calls | PASS |
| 9. Explicit cancellation (extra) | Release slot | PASS |
| 10. Confirmation (extra) | Confirm current slot | PASS |

The live test batch ran against actual PostgreSQL and MongoDB with Groq GPT-OSS-120B. W01 received C09's explicitly released slot; the database rejected a deliberate duplicate booking. These are ten controlled synthetic cases, **not** a generalized production accuracy claim.

The 28 core regression tests cover replay, failed-commit rollback, cancellation evidence, time validation, missing details and FAQ refusal. See [live results](live_demo_results.json) and [10 bilingual JSONL examples](data/extraction_examples.jsonl). The optional [extraction evaluation](live_extraction_eval.json) uses these same 10 synthetic examples: schema validity 10/10, intent 9/10, preferred time 10/10, and exact full-field match 7/10. Exact matching penalizes harmless paraphrases. One earlier live run scored 6/10 because four extractions failed; each safely escalated without altering the booking ([failure evidence](failed_live_demo_results.json)). The subsequent run on 29 December passed 10/10. The cause of the earlier failures was not confirmed.

## Engineering decisions and limits

- A no-answer, ambiguous event or escalation still holds the existing appointment. Only explicit cancellation or an agreed available reschedule releases it.
- FAQ retrieval returns a supported source; if the mock price list does not specify repair cost, the agent cannot invent one.
- Unknown or malformed model extraction fails closed. A valid JSON schema alone does not guarantee factual grounding, so explicit time/cancellation evidence is checked independently.
- The demo assumes each mock waiting-list customer pre-authorizes any available released slot. A real system would confirm the offered time.
- This is a single-process simulation with SQL uniqueness and an outbox. An actual multi-worker implementation needs DB-backed transaction locking, durable job processing, restart recovery, consent verification and scoped access.
- No speech transcription, telephony or real customer records are used.

## Submission materials

[Agent flow](docs/agent_flow.png) · [Integration design PDF](docs/integration_design.pdf) · [Training examples](data/extraction_examples.jsonl) · [Live results](live_demo_results.json)
