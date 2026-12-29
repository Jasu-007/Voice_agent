# Integration with a booking platform (design, not implemented)

```mermaid
flowchart LR
    A[Booking platform] -->|POST visit confirmation job| B[Orchestrator]
    B --> C[Telephony adapter]
    C -->|verified callback event| B
    B --> D[LangGraph calling node]
    D --> E[Detail extraction + FAQ]
    D --> F[Decision]
    E --> F
    E --> H[Human queue]
    F --> H
    F -->|transaction| P[(PostgreSQL)]
    B -->|outbox and logging worker| M[(MongoDB)]
    P --> A
```

**API contract:** POST /confirmation-jobs {visit_id, event_id}; GET /visits/{id}/status;
POST /telephony/events {provider_event_id, visit_id, dtmf, transcript}; POST /human-cases/{id}/resolve.
Authenticate all service requests. Verify webhook signatures and enforce timestamp/replay protection.
Return 202 after durable enqueue, not after completing the call.

**Storage:** PostgreSQL stores customers, technician slots, bookings, waiting list, call outcomes
and an outbox. Technician + date + time is unique; active visit slot is unique. Any proposed
change is confirmed in a transaction with row locking/constraint checks. MongoDB stores
raw transcripts, structured JSON and decision logs with an event ID. Treat transcripts as
sensitive; encrypt, restrict access, redact before LLM/tracing, and retain only as necessary.

**Failure handling:** Deduplicate on provider event ID. Retry delivery errors with bounded
backoff; don't retry opted-out contacts. No answer retains a slot until policy or human releases
it. Unclear, urgent, unavailable or unknown-price cases enter the human queue. Failed model
validation never changes a booking. If schedule allocation conflicts, roll back and re-read.
The demonstration implements a SQL transactional outbox for retryable Mongo logging rather than assuming cross-database
atomicity. The simulator is single-process; production requires database-backed locking, restart recovery and a durable worker queue, not the demo's in-memory scheduler.

**Privacy:** Only synthetic data for this assignment; use real calls only to consenting owners.
