"""Pin the v7 behaviour for comparison with future order delivery rules."""
import unittest

from tests.command_trials import trial


class ReversalTests(unittest.TestCase):
    def test_near_and_remote_orders_at_dusk(self):
        for forward in (True,False):
            continuation = trial(forward,False)
            reversal = trial(forward,True)
            with self.subTest(forward=forward):
                self.assertEqual(continuation["start"],(7,2))
                self.assertEqual(reversal["start"],continuation["start"])
                self.assertEqual(reversal["hq"],7 if forward else 0)
                self.assertEqual(continuation["first_move"],(60,8))
                self.assertEqual(reversal["wait"],0 if forward else 30)
                self.assertEqual(reversal["first_move"],(180+reversal["wait"],6))

    def test_long_delay_currently_stops_the_old_march_immediately(self):
        # At 60 minutes the previous march would enter hex 8. Under v7
        # it is already cancelled even while the new message is en route.
        reversal = trial(False,True,delay_ticks=3)
        self.assertEqual(reversal["wait"],90)
        self.assertEqual(reversal["first_move"],(270,6))
