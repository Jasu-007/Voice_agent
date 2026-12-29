"""Event boundary: replay protection and commit-before-memory semantics."""
from copy import deepcopy
from hashlib import sha256
import json
from typing import Protocol
from scheduler import Scheduler
from details import Extractor
from workflow import build_graph

class EventConflict(ValueError):
    """Same event ID used for different payload; never execute it."""

def fingerprint(request: dict) -> str:
    # Only fields identifying the synthetic incoming call, not transient graph state.
    identity={k:request.get(k) for k in ("customer_id","event_id","key","reply")}
    return sha256(json.dumps(identity,sort_keys=True,ensure_ascii=False).encode("utf-8")).hexdigest()

class Store(Protocol):
    def lookup(self,event_id: str) -> tuple[str,dict] | None: ...
    def record(self,request:dict,result:dict,scheduler:Scheduler,request_hash:str) -> None: ...
    def flush_pending(self) -> tuple[int,int]: ...

class EventProcessor:
    """Single-process transaction boundary. Persistent event lookup handles replays.
    Multi-worker deployment must load and lock current SQL state inside its transaction.
    """
    def __init__(self,scheduler:Scheduler,extractor:Extractor,store:Store|None=None):
        self.scheduler=scheduler
        self.extractor=extractor
        self.store=store
        self.cache:dict[str,tuple[str,dict]]={}

    def process(self,request:dict,run_name:str="call_event")->dict:
        event_id=request["event_id"]
        f=fingerprint(request)
        previous=self.cache.get(event_id)
        if previous is None and self.store:
            previous=self.store.lookup(event_id)
        if previous:
            previous_hash,result=previous
            if previous_hash!=f:
                raise EventConflict(f"Event ID {event_id} has conflicting payload")
            if self.store:
                self.store.flush_pending()
            return {**deepcopy(result),"replayed":True}

        # Work on a candidate state. A failed SQL commit never mutates current state.
        candidate=deepcopy(self.scheduler)
        result=build_graph(candidate,self.extractor).invoke(request,config={"run_name":run_name})
        if self.store:
            self.store.record(request,result,candidate,f)
        self.scheduler=candidate
        self.cache[event_id]=(f,deepcopy(result))
        if self.store:
            self.store.flush_pending()
        return {**result,"replayed":False}
