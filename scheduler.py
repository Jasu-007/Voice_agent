"""Step 1: deterministic booking rules. No model calls or external services."""
from dataclasses import dataclass, field
from enum import StrEnum

class Status(StrEnum):
    PENDING = "pending"
    CONFIRMED = "confirmed"
    CANCELLED = "cancelled"
    REVIEW = "human_review"
    WAITLISTED = "waitlisted"

@dataclass(frozen=True)
class Slot:
    slot_id: str
    technician: str
    time: str

@dataclass
class Visit:
    customer_id: str
    slot_id: str | None
    status: Status = Status.PENDING
    opted_out: bool = False
    reason: str = "awaiting confirmation"

@dataclass
class Scheduler:
    slots: dict[str, Slot]
    visits: dict[str, Visit]
    waitlist: list[str]
    freed_slots: set[str] = field(default_factory=set)

    def occupied(self) -> dict[str, str]:
        """A pending or escalated visit still owns its slot."""
        result = {}
        for v in self.visits.values():
            if v.slot_id is not None and v.status != Status.CANCELLED:
                if v.slot_id in result:
                    raise ValueError(f"duplicate slot {v.slot_id}")
                result[v.slot_id] = v.customer_id
        return result

    def confirm(self, customer_id: str) -> None:
        v = self.visits[customer_id]
        if v.opted_out or v.status == Status.CANCELLED or v.slot_id is None:
            raise ValueError("cannot confirm opted-out or unbooked customer")
        v.status, v.reason = Status.CONFIRMED, "customer explicitly confirmed"

    def cancel(self, customer_id: str) -> None:
        v = self.visits[customer_id]
        if v.slot_id is not None:
            self.freed_slots.add(v.slot_id)
        v.slot_id, v.status, v.reason = None, Status.CANCELLED, "customer explicitly cancelled"

    def review(self, customer_id: str, reason: str) -> None:
        v = self.visits[customer_id]
        if v.status != Status.CANCELLED:
            v.status, v.reason = Status.REVIEW, reason

    def opt_out(self, customer_id: str) -> None:
        v = self.visits[customer_id]
        v.opted_out = True
        self.review(customer_id, "do not call again; human review of existing booking")

    def reschedule(self, customer_id: str, requested_slot: str) -> bool:
        v = self.visits[customer_id]
        if v.opted_out or v.status == Status.CANCELLED:
            return False
        owner = self.occupied().get(requested_slot)
        if requested_slot not in self.slots or (owner and owner != customer_id):
            self.review(customer_id, "requested slot unavailable; offer alternatives")
            return False
        old = v.slot_id
        v.slot_id = requested_slot
        v.status, v.reason = Status.CONFIRMED, "customer agreed to available new slot"
        if old is not None and old != requested_slot:
            self.freed_slots.add(old)
        self.freed_slots.discard(requested_slot)
        self.occupied()  # verify invariant
        return True

    def allocate_waitlist(self) -> list[tuple[str, str]]:
        """Deterministic FIFO; only slots explicitly released are offered.
        Mock waiting-list customers have agreed to any freed slot.
        """
        appointments = []
        for slot_id in sorted(self.freed_slots, key=lambda s: (self.slots[s].time, s)):
            if slot_id in self.occupied():
                continue
            while self.waitlist:
                customer_id = self.waitlist.pop(0)
                v = self.visits[customer_id]
                if v.opted_out or v.slot_id is not None or v.status != Status.WAITLISTED:
                    continue
                v.slot_id = slot_id
                v.status, v.reason = Status.CONFIRMED, "allocated released slot from pre-authorized FIFO waiting list"
                appointments.append((customer_id, slot_id))
                break
        self.freed_slots.difference_update(s for _, s in appointments)
        self.occupied()
        return appointments

def mock_scheduler() -> Scheduler:
    slots = {
        f"{tech}-{time}": Slot(f"{tech}-{time}", tech, time)
        for tech in ("T1", "T2", "T3")
        for time in ("09:00", "11:00", "14:00", "16:00")
    }
    visits = {
        f"C{i:02d}": Visit(f"C{i:02d}", slot_id)
        for i, slot_id in enumerate(list(slots)[:10], 1)
    }
    waitlist = [f"W{i:02d}" for i in range(1, 5)]
    visits.update({w: Visit(w, None, Status.WAITLISTED, reason="agreed to any available slot") for w in waitlist})
    return Scheduler(slots, visits, waitlist)
