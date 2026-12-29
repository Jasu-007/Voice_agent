"""Run the synthetic batch and demonstrate the databases if configured."""
import argparse
import json
import os
from pathlib import Path
from dotenv import load_dotenv
from langsmith import traceable, Client
from scheduler import mock_scheduler
from details import build_live_extractor
from fixtures import fixture_extract, CASES
from workflow import build_graph
from processor import EventProcessor, EventConflict

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--live-model",action="store_true",help="use actual LangChain OpenRouter extraction instead of fixtures")
    p.add_argument("--db",action="store_true",help="write to actual configured databases")
    p.add_argument("--trace-failure",action="store_true",help="exercise a deliberately simulated extraction failure; raises after safe handoff")
    p.add_argument("--output",default="demo_results.json")
    args=p.parse_args()
    load_dotenv()
    if os.environ.get("LANGSMITH_TRACING","false").lower()=="true" and not os.environ.get("LANGSMITH_API_KEY"):
        raise RuntimeError("LANGSMITH_API_KEY is needed when tracing is enabled")
    scheduler=mock_scheduler()
    extractor=build_live_extractor() if args.live_model else fixture_extract
    stores=None
    if args.db:
        from storage import DemoStores
        stores=DemoStores(os.environ["POSTGRES_DSN"], os.environ["MONGO_URI"], scheduler)
    processor=EventProcessor(scheduler,extractor,stores)
    try:
        if args.trace_failure:
            # Failure is deliberate and explicitly labeled, after the safety handoff.
            @traceable(name="simulated_extraction_failure",run_type="chain")
            def failure_case():
                def fail(reply, key):
                    raise TimeoutError("simulated provider timeout")
                result=build_graph(scheduler,fail).invoke({
                    "event_id":"fault-injection","customer_id":"C01","key":"1",
                    "reply":"synthetic response","handoff":False})
                print(json.dumps(result,ensure_ascii=False,indent=2))
                if result["outcome"] != "extraction_failed" or not result["handoff"]:
                    raise AssertionError("safe handoff failed")
                raise RuntimeError("intentional failure trace: simulated provider timeout; safe handoff verified")
            failure_case()
        results=[]
        for i,(customer,key,reply,expected) in enumerate(CASES,1):
            req={"event_id":f"case-{i:02d}","customer_id":customer,"key":key,"reply":reply,"handoff":False}
            result=processor.process(req,run_name=f"case-{i:02d}-{expected}")
            # Demonstrate same payload replay does not rerun extraction or booking logic.
            if i==9:
                replay=processor.process(req)
                assert replay["replayed"] and replay["outcome"]==result["outcome"]
                print("Duplicate cancellation replay: PASS (same event, no second mutation)")
                try:
                    processor.process({**req,"key":"1"})
                except EventConflict:
                    print("Conflicting duplicate event: PASS (rejected)")
                else:
                    raise AssertionError("conflicting duplicate accepted")
            row={"case":i,"expected":expected,"actual":result["outcome"],"pass":expected==result["outcome"],
                 "reason":result["reason"],"handoff":result.get("handoff",False),"messages":result.get("messages",[])}
            results.append(row)
            print(f"Case {i:02d} | {'PASS' if row['pass'] else 'FAIL'} | {row['actual']} | {row['reason']}")
        scheduler=processor.scheduler
        allocations=scheduler.allocate_waitlist()
        if stores:
            stores.save_allocations(allocations,scheduler)
            _, remaining=stores.flush_pending()
            if remaining:
                raise RuntimeError(f"{remaining} Mongo outbox records remain pending; retry delivery before claiming complete")
            print("Database run ID:", stores.run_id)
            print("PostgreSQL schedule:",*stores.schedule_query(),sep="\n")
            print("MongoDB sample document:",json.dumps(stores.sample_document(),ensure_ascii=False,default=str,indent=2))
            print("MongoDB human cases:",json.dumps(stores.escalations_query(),ensure_ascii=False,indent=2))
            print("PostgreSQL UNIQUE constraint rejects duplicate:",stores.prove_unique_constraint())
        else:
            print("In-memory schedule (not a DB demonstration):",scheduler.occupied())
        payload={"mode":"live_model" if args.live_model else "offline_fixture",
                 "database":"connected" if stores else "not_connected",
                 "results":results,"waitlist_allocations":allocations,
                 "final_bookings":scheduler.occupied()}
        Path(args.output).write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding="utf-8")
        print("Pass:",sum(r["pass"] for r in results),"/",len(results))
        if not all(r["pass"] for r in results):
            raise SystemExit(1)
    finally:
        if stores:
            stores.close()
        # Flush trace uploads if enabled; no account data is printed.
        if os.environ.get("LANGSMITH_TRACING","false").lower()=="true":
            try:
                Client().flush()
            except Exception:
                print("Trace flush could not be verified; inspect LangSmith dashboard.")
if __name__=="__main__":
    main()
