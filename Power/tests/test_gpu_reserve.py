import unittest
from configuration import DEFAULTS, validate
from gpu_reserve import evaluate, BLOCKED

class GPUReserveTests(unittest.TestCase):
    def test_thresholds(self):
        for capacity, stage in [(21,"normal"),(20,"warning"),(15,"urgent"),(10,"block"),(5,"critical"),(0,"critical")]:
            self.assertEqual(evaluate(DEFAULTS, False, capacity), stage)
    def test_ac(self):
        for status in ("Charging", "Full", "Not charging"):
            self.assertEqual(evaluate(DEFAULTS, True, 1, status=status), "ac")
        self.assertEqual(evaluate(DEFAULTS, True, 1, status="Discharging"), "critical")
    def test_unknown(self):
        self.assertIn(evaluate(DEFAULTS, None, 50), BLOCKED)
        self.assertIn(evaluate(DEFAULTS, False, None), BLOCKED)
        self.assertEqual(evaluate(DEFAULTS, False, None, False), "detached")
    def test_disabled(self):
        self.assertEqual(evaluate(dict(DEFAULTS,gpu_reserve_enabled=False), False, 0), "disabled")
    def test_invalid_settings(self):
        with self.assertRaises(ValueError):
            validate(dict(DEFAULTS,gpu_critical_percent=10))
        with self.assertRaises(ValueError):
            validate(dict(DEFAULTS,gpu_warn_percent=True))
