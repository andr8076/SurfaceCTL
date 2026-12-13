import unittest
from policy import PowerPolicy, Snapshot
from configuration import DEFAULTS

class PolicyTests(unittest.TestCase):
    def setUp(self):
        self.settings = dict(DEFAULTS)
        self.p = PowerPolicy(self.settings)

    def advance(self, ac, seconds=1800):
        for t in range(0, seconds + 1, 5):
            d = self.p.evaluate(Snapshot(True, ac, t, True, True, True))
        return d

    def test_unlocked(self):
        self.assertEqual(self.p.evaluate(Snapshot(False, False, 0)).action, "none")

    def test_battery(self):
        self.assertEqual(self.advance(False).action, "hibernate")

    def test_ac(self):
        self.assertEqual(self.advance(True).action, "suspend_then_hibernate")

    def test_maintenance(self):
        self.settings["maintenance_enabled"] = True
        self.assertEqual(self.advance(True).action, "maintenance_then_suspend_then_hibernate")

    def test_before_timeout(self):
        self.assertEqual(self.advance(False, 1795).remaining, 5)

    def test_unknown_ac(self):
        self.assertEqual(self.advance(None).action, "none")

    def test_unlock_resets(self):
        self.advance(False, 1795)
        self.p.evaluate(Snapshot(False, False, 1800))
        self.assertEqual(self.p.evaluate(Snapshot(True, False, 1805)).remaining, 1800)

    def test_resume_gap(self):
        self.advance(False, 1795)
        self.assertEqual(self.p.evaluate(Snapshot(True, False, 1900, True, True)).remaining, 1800)

    def test_capability_missing(self):
        self.advance(False, 1795)
        self.assertEqual(self.p.evaluate(Snapshot(True, False, 1800)).action, "none")

    def test_power_changes(self):
        self.advance(True, 1795)
        self.assertEqual(self.p.evaluate(Snapshot(True, False, 1800, True, True)).action, "hibernate")

    def test_independent_delays(self):
        self.settings["battery_delay_minutes"] = 2
        self.settings["ac_delay_minutes"] = 5
        self.assertEqual(self.advance(False, 120).action, "hibernate")
        self.assertEqual(self.p.evaluate(Snapshot(True, True, 125, True, True)).remaining, 175)

    def test_disable(self):
        self.settings["enabled"] = False
        self.assertEqual(self.advance(False).action, "none")

    def test_none_action(self):
        self.settings["battery_action"] = "none"
        self.assertIsNone(self.advance(False).remaining)

    def test_sleep_action(self):
        self.settings["battery_action"] = "suspend"
        self.assertEqual(self.advance(False).action, "suspend")

if __name__ == "__main__":
    unittest.main()
