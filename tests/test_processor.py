import unittest
from scheduler import mock_scheduler,Status
from fixtures import fixture_extract
from processor import EventProcessor,EventConflict,fingerprint

class FakeStore:
    def __init__(self): self.events={};self.fail=False;self.pending=0
    def lookup(self,event_id): return self.events.get(event_id)
    def record(self,request,result,scheduler,request_hash):
        if self.fail: raise ConnectionError("simulated SQL transaction failure")
        self.events[request["event_id"]]=(request_hash,result.copy())
        self.pending+=1
    def flush_pending(self): n=self.pending;self.pending=0;return n,0

class ProcessorTests(unittest.TestCase):
    def setUp(self):
        self.requests=[]
        def extract(reply,key):
            self.requests.append(reply)
            return fixture_extract(reply,key)
        self.store=FakeStore()
        self.p=EventProcessor(mock_scheduler(),extract,self.store)
    def test_replay_skips_extraction(self):
        req={"event_id":"1","customer_id":"C01","key":"1","reply":"Fridge not cooling, near market, 09:00 works"}
        first=self.p.process(req)
        second=self.p.process(req)
        self.assertEqual(len(self.requests),1)
        self.assertTrue(second["replayed"])
        self.assertEqual(first["outcome"],second["outcome"])
        self.assertEqual(len(self.store.events),1)
    def test_conflicting_event(self):
        req={"event_id":"1","customer_id":"C01","key":"2","reply":""}
        self.p.process(req)
        with self.assertRaises(EventConflict): self.p.process({**req,"key":"1"})
        self.assertEqual(self.p.scheduler.visits["C01"].status,Status.CANCELLED)
    def test_failed_commit_does_not_mutate_memory(self):
        self.store.fail=True
        req={"event_id":"1","customer_id":"C01","key":"2","reply":""}
        with self.assertRaises(ConnectionError): self.p.process(req)
        self.assertEqual(self.p.scheduler.visits["C01"].status,Status.PENDING)
        self.assertEqual(len(self.p.scheduler.occupied()),10)
    def test_persistent_replay_lookup_avoids_execution(self):
        req={"event_id":"1","customer_id":"C01","key":"2","reply":""}
        self.p.process(req)
        self.p.cache.clear()
        result=self.p.process(req)
        self.assertTrue(result["replayed"])
        self.assertEqual(len(self.store.events),1)
if __name__=="__main__": unittest.main()
