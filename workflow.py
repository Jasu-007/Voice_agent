"""LangGraph orchestration. Scheduler is deterministic; extraction is injectable."""
from typing import TypedDict, Literal
from langgraph.graph import StateGraph, START, END
from scheduler import Scheduler, Status
from details import Details, Extractor, retrieve_faq, opt_out_signal, urgent_signal, explicit_cancel_signal, time_supported

class CallState(TypedDict, total=False):
    event_id: str
    customer_id: str
    key: str | None
    reply: str
    route: str
    extracted: dict
    outcome: str
    reason: str
    messages: list[str]
    handoff: bool
    faq: dict

def build_graph(scheduler: Scheduler, extract: Extractor):
    def calling(s: CallState) -> dict:
        c = scheduler.visits[s["customer_id"]]
        if c.opted_out:
            return {"route": "human", "reason": "contact suppressed: customer opted out",
                    "messages": ["Contact suppressed."], "handoff": True}
        key = s.get("key")
        opening = "Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule."
        if key is None:
            return {"route": "finish", "outcome": "no_answer", "reason": "no answer; original slot retained",
                    "messages": ["No answer recorded."], "handoff": False}
        if key not in ("1", "2", "3"):
            return {"route": "finish", "outcome": "invalid_key", "reason": "invalid selection; original slot retained",
                    "messages": [opening, "Invalid key. Please try again.", opening], "handoff": False}
        if key == "2":
            return {"route": "decision", "reason": "explicit cancellation via key 2", "messages": [opening, "Cancellation requested."]}
        return {"route": "detail", "messages": [opening, "Please tell us the appliance problem, landmark and preferred time."]}

    def detail(s: CallState) -> dict:
        r = s.get("reply", "")
        if opt_out_signal(r):
            scheduler.opt_out(s["customer_id"])
            return {"route": "human", "reason": "customer opted out; no further calls", "outcome": "opt_out"}
        if urgent_signal(r):
            return {"route": "human", "reason": "urgent appliance safety concern", "outcome": "urgent"}
        try:
            d = Details.model_validate(extract(r, s["key"]))
        except Exception as exc:
            print(f"Extraction failure: {type(exc).__name__}")
            # No guessed details and no raw provider error/secrets in logs.
            return {"route": "human", "reason": "structured extraction failed; human must review", "outcome": "extraction_failed"}
        fields = d.model_dump()
        if d.intent == "opt_out":
            scheduler.opt_out(s["customer_id"])
            return {"route": "human", "extracted": fields, "reason": "customer opted out", "outcome": "opt_out"}
        if d.urgent:
            return {"route": "human", "extracted": fields, "reason": "urgent appliance safety concern", "outcome": "urgent"}
        if d.question is not None or d.intent == "question":
            faq = retrieve_faq(d.question or r)
            if faq:
                # Keep booking unchanged; ask for confirmation/details separately.
                return {"route": "finish", "extracted": fields, "faq": faq, "outcome": "faq_answer",
                        "reason": "retrieved source-backed answer; original booking unchanged",
                        "messages": s.get("messages", []) + [faq["answer"] + f" [{faq['source']}]"]}
            return {"route": "human", "extracted": fields, "reason": "FAQ has no supported answer; no price invented",
                    "outcome": "unknown_faq"}
        if d.intent == "cancel" and not explicit_cancel_signal(r):
            return {"route": "human", "extracted": fields, "reason": "cancellation lacks explicit customer evidence",
                    "outcome": "clarification_needed"}
        if d.preferred_time is not None and not time_supported(r,d.preferred_time):
            return {"route": "human", "extracted": fields, "reason": "extracted clock time lacks explicit customer evidence",
                    "outcome": "clarification_needed"}
        if d.intent in ("unavailable", "unknown"):
            return {"route": "human", "extracted": fields, "reason": "availability unclear; ask to clarify cancel or reschedule",
                    "outcome": "clarification_needed"}
        if d.intent != "cancel" and not all([d.appliance_problem, d.landmark, d.preferred_time]):
            return {"route": "human", "extracted": fields, "reason": "missing or ambiguous visit details",
                    "outcome": "clarification_needed"}
        return {"route": "decision", "extracted": fields}

    def decision(s: CallState) -> dict:
        cid = s["customer_id"]
        d = s.get("extracted", {})
        intent = d.get("intent")
        v = scheduler.visits[cid]
        if s["key"] == "2" or intent == "cancel":
            scheduler.cancel(cid)
            return {"outcome": "cancelled", "reason": v.reason, "messages": s.get("messages", []) + ["Your visit is cancelled."]}
        time = d.get("preferred_time")
        old = scheduler.slots.get(v.slot_id) if v.slot_id else None
        if intent == "confirm" and old and time == old.time:
            scheduler.confirm(cid)
            return {"outcome": "confirmed", "reason": v.reason, "messages": s.get("messages", []) + ["Your original visit is confirmed."]}
        if intent == "reschedule" or (intent == "confirm" and old and time != old.time):
            # Do not silently change time for someone who confirmed a different slot.
            if intent != "reschedule":
                scheduler.review(cid, "asked for different time; confirm reschedule explicitly")
                return {"outcome": "clarification_needed", "reason": v.reason, "handoff": True}
            if old and time == old.time:
                scheduler.confirm(cid)
                return {"outcome": "confirmed", "reason": "requested time matches existing slot", "messages": s.get("messages", []) + ["Your existing time is confirmed."]}
            candidates = sorted(x.slot_id for x in scheduler.slots.values()
                                if x.time == time and x.slot_id not in scheduler.occupied())
            if not candidates:
                scheduler.review(cid, "requested time is full; offer available alternatives")
                alternatives = sorted({x.time for x in scheduler.slots.values() if x.slot_id not in scheduler.occupied()})
                return {"outcome": "slot_full", "reason": v.reason, "handoff": True,
                        "messages": s.get("messages", []) + [f"Available alternatives: {', '.join(alternatives) or 'none'}"]}
            if scheduler.reschedule(cid, candidates[0]):
                return {"outcome": "rescheduled", "reason": v.reason, "messages": s.get("messages", []) + [f"Your visit is rescheduled to {time}."]}
        scheduler.review(cid, "unresolved booking intent")
        return {"outcome": "clarification_needed", "reason": v.reason, "handoff": True}

    def human(s: CallState) -> dict:
        scheduler.review(s["customer_id"], s.get("reason", "human attention needed"))
        return {"outcome": s.get("outcome", "human_review"), "handoff": True,
                "messages": s.get("messages", []) + ["A human will review this case."]}

    g = StateGraph(CallState)
    g.add_node("calling_agent", calling)
    g.add_node("detail_agent", detail)
    g.add_node("decision_agent", decision)
    g.add_node("human_handoff", human)
    g.add_edge(START, "calling_agent")
    g.add_conditional_edges("calling_agent", lambda s: s["route"],
        {"detail": "detail_agent", "decision": "decision_agent", "human": "human_handoff", "finish": END})
    g.add_conditional_edges("detail_agent", lambda s: s["route"],
        {"decision": "decision_agent", "human": "human_handoff", "finish": END})
    g.add_conditional_edges("decision_agent", lambda s: "human" if s.get("handoff") else "finish",
        {"human": "human_handoff", "finish": END})
    g.add_edge("human_handoff", END)
    return g.compile()
