import unittest
from scheduler import mock_scheduler, Status

class SchedulerTests(unittest.TestCase):
    def setUp(self):
        self.s = mock_scheduler()

    def test_seed_has_ten_distinct_bookings(self):
        self.assertEqual(len(self.s.occupied()), 10)
        self.assertEqual(len(self.s.slots), 12)
        self.assertEqual(len(self.s.waitlist), 4)

    def test_confirm_and_duplicate_confirmation(self):
        self.s.confirm("C01")
        self.s.confirm("C01")
        self.assertEqual(self.s.visits["C01"].status, Status.CONFIRMED)
        self.assertEqual(len(self.s.occupied()), 10)

    def test_explicit_cancel_and_fifo(self):
        slot = self.s.visits["C01"].slot_id
        self.s.cancel("C01")
        self.s.cancel("C01")
        self.assertEqual(self.s.allocate_waitlist(), [("W01", slot)])
        self.assertEqual(self.s.allocate_waitlist(), [])
        self.assertEqual(len(self.s.occupied()), 10)

    def test_full_slot_never_double_books(self):
        old = self.s.visits["C01"].slot_id
        taken = self.s.visits["C02"].slot_id
        self.assertFalse(self.s.reschedule("C01", taken))
        self.assertEqual(self.s.visits["C01"].slot_id, old)
        self.assertEqual(self.s.visits["C01"].status, Status.REVIEW)
        self.assertEqual(len(self.s.occupied()), 10)

    def test_reschedule_to_free_slot(self):
        old = self.s.visits["C01"].slot_id
        free = next(s for s in self.s.slots if s not in self.s.occupied())
        self.assertTrue(self.s.reschedule("C01", free))
        self.assertEqual(self.s.visits["C01"].slot_id, free)
        self.assertEqual(self.s.allocate_waitlist(), [("W01", old)])
        self.assertEqual(len(self.s.occupied()), 11)

    def test_uncertainty_does_not_free_slot(self):
        old = self.s.visits["C01"].slot_id
        self.s.review("C01", "no answer or ambiguous detail")
        self.assertEqual(self.s.visits["C01"].slot_id, old)
        self.assertEqual(self.s.allocate_waitlist(), [])

    def test_opt_out_preserves_slot_and_prevents_confirmation(self):
        self.s.opt_out("C01")
        self.assertTrue(self.s.visits["C01"].opted_out)
        self.assertEqual(len(self.s.occupied()), 10)
        with self.assertRaises(ValueError):
            self.s.confirm("C01")
        self.assertFalse(self.s.reschedule("C01", "T3-14:00"))

if __name__ == "__main__":
    unittest.main()
