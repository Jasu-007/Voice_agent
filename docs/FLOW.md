# Agent graph
```mermaid
flowchart TD
  Start([Start]) --> Call[Calling agent: keypad + state]
  Call -->|key 1 or 3| Detail[Detail Agent: validated JSON + FAQ]
  Call -->|key 2| Decision[Decision Agent: deterministic scheduling]
  Call -->|invalid / no answer| End([Record result])
  Call -->|already opted out| Human[Human handoff]
  Detail -->|supported FAQ only| End
  Detail -->|urgent / unknown / ambiguous / opt-out| Human
  Detail -->|complete validated intent| Decision
  Decision -->|confirmed / cancelled / rescheduled| End
  Decision -->|conflict / unclear| Human
  Human --> End
```
PostgreSQL stores visit/slot status and call responses; MongoDB stores complete transcript, JSON and decision events. A batch phase fills explicitly released slots from the FIFO waiting list.
