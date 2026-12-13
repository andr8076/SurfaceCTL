import json
import tempfile
import unittest
from pathlib import Path
from configuration import load, save, validate, DEFAULTS

class SettingsTests(unittest.TestCase):
    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "settings.json"
            values = dict(DEFAULTS, battery_delay_minutes=15, ac_action="none")
            self.assertEqual(save(values, p), load(p))
    def test_invalid(self):
        for value in (0, 1441, "30", True):
            with self.assertRaises(ValueError):
                validate(dict(DEFAULTS, battery_delay_minutes=value))
    def test_action(self):
        with self.assertRaises(ValueError):
            validate(dict(DEFAULTS, ac_action="reboot"))
    def test_migration(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "settings.json"
            p.write_text(json.dumps({"lock_delay_seconds": 900, "target_charge_percent": 85}))
            s = load(p)
            self.assertEqual(s["battery_delay_minutes"], 15)
            self.assertEqual(s["ac_delay_minutes"], 15)
            self.assertNotIn("base_charge_percent", s)
            self.assertNotIn("tablet_charge_percent", s)
            self.assertNotIn("target_charge_percent", s)
