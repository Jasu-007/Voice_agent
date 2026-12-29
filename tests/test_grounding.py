import unittest
from details import Details,time_supported
from scheduler import mock_scheduler,Status
from workflow import build_graph
from pydantic import ValidationError

class GroundingTests(unittest.TestCase):
    def test_clock_supported(self):
        self.assertTrue(time_supported("Come at 4 pm", "16:00"))
        self.assertTrue(time_supported("शाम 4 बजे कर दीजिए", "16:00"))
        self.assertTrue(time_supported("09:00 works", "09:00"))
        self.assertFalse(time_supported("Maybe after lunch","14:00"))
        self.assertFalse(time_supported("11:00 works","09:00"))
    def test_model_guessed_time_does_not_change_booking(self):
        s=mock_scheduler()
        d=Details(intent="reschedule",appliance_problem="leak",landmark="bank",
                  preferred_time="14:00",urgent=False,question=None)
        r=build_graph(s,lambda a,b:d).invoke({"event_id":"1","customer_id":"C01","key":"3","reply":"sometime after lunch maybe","handoff":False})
        self.assertEqual(r["outcome"],"clarification_needed")
        self.assertEqual(s.visits["C01"].slot_id,"T1-09:00")
    def test_model_guessed_cancellation_does_not_release_slot(self):
        s=mock_scheduler()
        d=Details(intent="cancel",appliance_problem=None,landmark=None,preferred_time=None,urgent=False,question=None)
        r=build_graph(s,lambda a,b:d).invoke({"event_id":"1","customer_id":"C01","key":"1","reply":"I may have to go out","handoff":False})
        self.assertEqual(r["outcome"],"clarification_needed")
        self.assertEqual(s.visits["C01"].status,Status.REVIEW)
        self.assertEqual(len(s.occupied()),10)
    def test_schema_rejects_bad_clock(self):
        with self.assertRaises(ValidationError):
            Details(intent="reschedule",appliance_problem=None,landmark=None,preferred_time="sometime",urgent=False,question=None)
if __name__=="__main__": unittest.main()
