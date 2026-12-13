import unittest
from unittest.mock import patch
from daemon import sleep_config_matches, blockers
from sleep_setup import generate
from pathlib import Path
from tempfile import TemporaryDirectory
from configuration import DEFAULTS

class DaemonTests(unittest.TestCase):
    def test_config(self):
        with patch("daemon.run", return_value="[Sleep]\nHibernateDelaySec=30min\nHibernateOnACPower=no\n"):
            self.assertTrue(sleep_config_matches(30))
            self.assertFalse(sleep_config_matches(20))
    def test_config_defaults_not_enough(self):
        with patch("daemon.run", return_value="[Sleep]\n#HibernateDelaySec=30min\n"):
            self.assertFalse(sleep_config_matches(30))
    def test_inhibitor(self):
        with patch("daemon.logind", return_value='{"data":[[["sleep","app","busy","block",1000,1]]]}'), patch("daemon.run", return_value="false"):
            self.assertIn("app: busy", blockers())
    def test_unknown_inhibitor(self):
        with patch("daemon.logind", return_value=None):
            self.assertTrue(blockers())
    def test_setup(self):
        with TemporaryDirectory() as d:
            p = generate(dict(DEFAULTS, unplug_delay_minutes=15), Path(d)/"sleep.conf")
            self.assertIn("HibernateDelaySec=15min", p.read_text())
