# 3-minute demo recording guide

Record your own voice and screen. Keep the terminal and tabs free of API keys or personal email.

**0:00–0:25 — Problem and architecture**
"Hi, I'm Jaswanth, an undergraduate at IIT Kharagpur. I built a text simulation of the repair visit confirmation system. It starts with ten visits, three technicians and a four-person waiting list. LangGraph connects calling, detail extraction and scheduling. The LLM only talks/extracts; deterministic code controls booking."

Show the flow diagram or operator console.

**0:25–1:10 — Working live path**
Start Live LLM + DB in the local console. Load a Hindi or English confirmation; run and show the validated JSON, reason and confirmed slot. Explain the distinction between a validated schema and verifying a time against the customer's words.

**1:10–1:55 — Edge cases that matter**
Run a full-slot case or opt-out; show human review and unchanged slot. Ask the inspection fee (supported FAQ with source) and the unspecified repair price (abstention). Show explicit cancellation plus waiting-list allocation, or explain the logged example from the verified batch.

**1:55–2:35 — Integrity and genuine evidence**
Show the terminal's live 10/10 result, PostgreSQL uniqueness rejection and MongoDB escalations. Replay a prior event ID to show no second mutation. Point out the SQL transaction with the outbox.

**2:35–3:00 — Observability and honest limits**
Open the successful and failed public LangSmith traces (one actual model call and intentional timeout fault injection). Explain that this is a single-process mock-data simulation, not live telephony or a distributed booking platform. The integration design shows the production API, queue, webhooks and rejection/ retry behavior. Finish with the repo and reproducible setup.

Avoid promising unverified functionality. Keep the recording within approximately three minutes.
