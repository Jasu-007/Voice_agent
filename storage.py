"""Real PostgreSQL and MongoDB adapter for an isolated synthetic demonstration.
Each demo has a unique run ID. This is a single-process simulator, not a distributed booking service.
"""
from pathlib import Path
from datetime import date, timedelta
from zoneinfo import ZoneInfo
from datetime import datetime
from uuid import uuid4
from scheduler import Scheduler
import psycopg
from pymongo import MongoClient
from pymongo.errors import PyMongoError
from psycopg.types.json import Jsonb

class DemoStores:
    def __init__(self, postgres_dsn: str, mongo_uri: str, scheduler: Scheduler):
        self.sql = psycopg.connect(postgres_dsn)
        self.mongo = MongoClient(mongo_uri, serverSelectionTimeoutMS=4000)
        self.mongo.admin.command("ping")
        self.logs = self.mongo["shramii_voice_demo"]["call_logs"]
        self.logs.create_index([("run_id", 1), ("handoff", 1)])
        self.run_id = uuid4()
        tomorrow = datetime.now(ZoneInfo("Asia/Kolkata")).date() + timedelta(days=1)
        with self.sql.transaction():
            self.sql.execute(Path(__file__).with_name("schema.sql").read_text())
            self.sql.execute("INSERT INTO demo_runs(run_id) VALUES (%s)", (self.run_id,))
            for tech in sorted({s.technician for s in scheduler.slots.values()}):
                self.sql.execute("INSERT INTO technicians VALUES (%s,%s)", (self.run_id,tech))
            for v in scheduler.visits.values():
                self.sql.execute("INSERT INTO customers VALUES (%s,%s,%s)", (self.run_id,v.customer_id,v.opted_out))
            for s in scheduler.slots.values():
                self.sql.execute("INSERT INTO slots VALUES (%s,%s,%s,%s,%s)", (self.run_id,s.slot_id,s.technician,tomorrow,s.time))
            for v in scheduler.visits.values():
                self.sql.execute("INSERT INTO visits VALUES (%s,%s,%s,%s,%s)", (self.run_id,v.customer_id,v.slot_id,str(v.status),v.reason))
            for i,c in enumerate(scheduler.waitlist,1):
                self.sql.execute("INSERT INTO waiting_list VALUES (%s,%s,%s)",(self.run_id,c,i))

    def lookup(self,event_id: str) -> tuple[str,dict] | None:
        with self.sql.transaction():
            row=self.sql.execute("SELECT request_hash,result FROM call_responses WHERE run_id=%s AND event_id=%s",
                                 (self.run_id,event_id)).fetchone()
        if row is None:
            return None
        if row[0] is None or row[1] is None:
            raise RuntimeError("legacy event lacks replay metadata")
        return row[0],row[1]

    def record(self, request: dict, result: dict, scheduler: Scheduler, request_hash: str) -> None:
        v = scheduler.visits[request["customer_id"]]
        payload={"_id":f"{self.run_id}:{request['event_id']}", "run_id":str(self.run_id),
                 "customer_id":v.customer_id, "keypad_choice":request.get("key"),
                 "transcript":request.get("reply",""), "extracted":result.get("extracted"),
                 "outcome":result["outcome"],"reason":result["reason"],
                 "handoff":bool(result.get("handoff")), "messages":result.get("messages",[]),
                 "faq":result.get("faq")}
        with self.sql.transaction():
            self.sql.execute("INSERT INTO call_responses(run_id,event_id,customer_id,keypad_choice,outcome,reason,request_hash,result) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                (self.run_id,request["event_id"],v.customer_id,request.get("key"),result["outcome"],result["reason"],request_hash,Jsonb(result)))
            self.sql.execute("UPDATE customers SET opted_out=%s WHERE run_id=%s AND customer_id=%s",
                             (v.opted_out,self.run_id,v.customer_id))
            self.sql.execute("UPDATE visits SET slot_id=%s,status=%s,reason=%s WHERE run_id=%s AND customer_id=%s",
                             (v.slot_id,str(v.status),v.reason,self.run_id,v.customer_id))
            # Atomically keep an event to deliver to Mongo even if Mongo is unavailable.
            self.sql.execute("INSERT INTO conversation_outbox(run_id,event_id,payload) VALUES (%s,%s,%s)",
                             (self.run_id,request["event_id"],Jsonb(payload)))

    def flush_pending(self) -> tuple[int,int]:
        with self.sql.transaction():
            pending=self.sql.execute("SELECT event_id,payload FROM conversation_outbox WHERE run_id=%s AND NOT delivered ORDER BY event_id",(self.run_id,)).fetchall()
        done=0
        for event_id,payload in pending:
            try:
                self.logs.replace_one({"_id":payload["_id"]},payload,upsert=True)
            except PyMongoError:
                continue # retain durable outbox entry for retry
            with self.sql.transaction():
                self.sql.execute("UPDATE conversation_outbox SET delivered=true WHERE run_id=%s AND event_id=%s",(self.run_id,event_id))
            done+=1
        return done,len(pending)-done

    def save_allocations(self, allocations: list[tuple[str,str]], scheduler: Scheduler) -> None:
        with self.sql.transaction():
            for customer_id, slot_id in allocations:
                v=scheduler.visits[customer_id]
                self.sql.execute("UPDATE visits SET slot_id=%s,status=%s,reason=%s WHERE run_id=%s AND customer_id=%s",
                                 (slot_id,str(v.status),v.reason,self.run_id,customer_id))
                self.sql.execute("DELETE FROM waiting_list WHERE run_id=%s AND customer_id=%s",
                                 (self.run_id,customer_id))

    def schedule_query(self) -> list[tuple]:
        with self.sql.transaction():
            return self.sql.execute(
                "SELECT technician_id,visit_date,start_time,customer_id,status,reason FROM final_schedule "
                "WHERE run_id=%s ORDER BY technician_id,start_time",(self.run_id,)).fetchall()

    def escalations_query(self) -> list[dict]:
        return list(self.logs.find({"run_id":str(self.run_id), "handoff":True},
                                   {"_id":0,"customer_id":1,"outcome":1,"reason":1}))

    def sample_document(self) -> dict | None:
        return self.logs.find_one({"run_id":str(self.run_id)},{"_id":0})

    def prove_unique_constraint(self) -> bool:
        """Try to occupy an existing slot inside a rollback-only transaction."""
        try:
            with self.sql.transaction():
                existing=self.sql.execute("SELECT customer_id,slot_id FROM visits WHERE run_id=%s AND slot_id IS NOT NULL LIMIT 1",(self.run_id,)).fetchone()
                other=self.sql.execute("SELECT customer_id FROM visits WHERE run_id=%s AND customer_id<>%s LIMIT 1",(self.run_id,existing[0])).fetchone()
                self.sql.execute("UPDATE visits SET slot_id=%s,status='confirmed' WHERE run_id=%s AND customer_id=%s",
                                 (existing[1],self.run_id,other[0]))
                # Never commit a faulty write.
                raise AssertionError("duplicate slot was permitted")
        except psycopg.errors.UniqueViolation:
            return True

    def close(self) -> None:
        self.sql.close()
        self.mongo.close()
