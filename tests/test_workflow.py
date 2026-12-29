"""Fixture extraction is not a live model, and deliberately asserts unknown input."""
import unittest
from scheduler import mock_scheduler, Status
from details import Details, retrieve_faq
from workflow import build_graph

def fixture(reply: str, key: str) -> Details:
    fields = dict(intent="unknown", appliance_problem=None, landmark=None, preferred_time=None,
                  urgent=False, question=None)
    if reply == "Actually, I will not be home":
        fields["intent"] = "unavailable"
    elif reply == "Come sometime after lunch, maybe":
        fields["intent"] = "reschedule"
    elif reply == "Please reschedule to 11:00; washer leaks; near market":
        fields.update(intent="reschedule", preferred_time="11:00", appliance_problem="washer leaks", landmark="market")
    elif reply == "How much will the repair cost?":
        fields.update(intent="question", question=reply)
    elif reply == "Fridge not cooling, near market, 09:00 works":
        fields.update(intent="confirm", preferred_time="09:00", appliance_problem="fridge not cooling", landmark="market")
    elif reply == "What is the inspection fee?":
        fields.update(intent="question", question=reply)
    else:
        raise ValueError("unknown fixture")
    return Details(**fields)

class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.s = mock_scheduler()
        self.g = build_graph(self.s, fixture)
    def run_case(self, key, reply=""):
        return self.g.invoke({"customer_id":"C01","event_id":"test","key":key,"reply":reply,"handoff":False})
    def assert_preserved(self):
        self.assertEqual(len(self.s.occupied()), 10)
    def test_1_wrong_key(self):
        self.assertEqual(self.run_case("7")["outcome"],"invalid_key")
        self.assert_preserved()
    def test_2_no_answer(self):
        self.assertEqual(self.run_case(None)["outcome"],"no_answer")
        self.assert_preserved()
    def test_3_changed_mind(self):
        self.assertEqual(self.run_case("1","Actually, I will not be home")["outcome"],"clarification_needed")
        self.assert_preserved()
    def test_4_vague_time(self):
        self.assertEqual(self.run_case("3","Come sometime after lunch, maybe")["outcome"],"clarification_needed")
        self.assert_preserved()
    def test_5_full_time(self):
        self.assertEqual(self.run_case("3","Please reschedule to 11:00; washer leaks; near market")["outcome"],"slot_full")
        self.assert_preserved()
    def test_6_burning_smell(self):
        self.assertEqual(self.run_case("1","There is a burning smell")["outcome"],"urgent")
        self.assert_preserved()
    def test_7_unknown_price(self):
        self.assertEqual(self.run_case("1","How much will the repair cost?")["outcome"],"unknown_faq")
        self.assertIsNone(retrieve_faq("repair cost"))
        self.assert_preserved()
    def test_8_opt_out(self):
        self.assertEqual(self.run_case("1","Do not call me again")["outcome"],"opt_out")
        self.assertTrue(self.s.visits["C01"].opted_out)
        self.assert_preserved()
    def test_happy_confirmation(self):
        self.assertEqual(self.run_case("1","Fridge not cooling, near market, 09:00 works")["outcome"],"confirmed")
        self.assertEqual(self.s.visits["C01"].status,Status.CONFIRMED)
    def test_supported_faq(self):
        result=self.run_case("1","What is the inspection fee?")
        self.assertEqual(result["faq"]["source"],"FAQ-02")
        self.assert_preserved()
    def test_failed_extraction(self):
        self.assertEqual(self.run_case("1","[unknown fixture]")["outcome"],"extraction_failed")
        self.assert_preserved()
    def test_cancel(self):
        self.assertEqual(self.run_case("2")["outcome"],"cancelled")
        self.assertEqual(len(self.s.occupied()),9)
if __name__ == "__main__":
    unittest.main()
