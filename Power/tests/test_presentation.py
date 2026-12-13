import unittest
from presentation import combined_charge, duration, policy_summary
from configuration import DEFAULTS
class PresentationTests(unittest.TestCase):
    def test_weighted(self):
        self.assertEqual(combined_charge([{"energy_full":20,"energy_now":20},{"energy_full":60,"energy_now":0}]),25)
    def test_detached(self):
        self.assertEqual(combined_charge([{"energy_full":20,"capacity":72}]),72)
    def test_missing(self):
        self.assertIsNone(combined_charge([]))
        self.assertIsNone(combined_charge([{"capacity":72}]))
    def test_fallback(self):
        self.assertEqual(combined_charge([{"energy_full":20,"capacity":70},{"energy_full":60,"capacity":50}]),55)
    def test_duration(self):
        self.assertEqual(duration(3661),"1h 01m 01s")
        self.assertEqual(duration(None),"—")
    def test_summary(self):
        self.assertIn("Hibernate after 30 min",policy_summary(DEFAULTS,False))
        self.assertIn("disabled",policy_summary(dict(DEFAULTS,enabled=False),True))
