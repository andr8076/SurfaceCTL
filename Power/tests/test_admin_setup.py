import unittest
import runpy
from pathlib import Path
from unittest.mock import patch
from daemon import blockers
from sleep_setup import helper_available
from configuration import DEFAULTS
ROOT = Path(__file__).resolve().parents[1]
class AdminTests(unittest.TestCase):
    def test_fixed_config(self):
        content = runpy.run_path(str(ROOT/"admin/surfacectl-sleep-config"))["content"]
        self.assertIn("HibernateDelaySec=2min",content("2"))
        for bad in ("0","1441","2; reboot","../2","2\n[Sleep]",""):
            with self.assertRaises(ValueError):
                content(bad)
    def test_named_keep_awake(self):
        with patch("daemon.logind",return_value='{"data":[[]]}'), patch("daemon.run",side_effect=["true",'{"data":[["sleep","org.kde.plasmashell","The battery applet has enabled suppressing sleep and screen locking","block",3],["idle","org.kde.plasmashell","same","block",3]]}']):
            self.assertTrue(blockers()[0].startswith("KDE Keep Awake:"))
    def test_unknown_kde(self):
        with patch("daemon.logind",return_value='{"data":[[]]}'), patch("daemon.run",return_value=None):
            self.assertIn("KDE sleep inhibition active or unavailable",blockers())
