import unittest
from unittest.mock import patch,Mock
from types import SimpleNamespace
from configuration import DEFAULTS,validate
from cache_controller import CacheController,eligible_apps,safety
class CacheTests(unittest.TestCase):
    def test_config(self):
        for key,val in (("cache_budget_mib",513),("cache_min_ram_gib",7),("cache_enabled",1)):
            with self.assertRaises(ValueError):validate(dict(DEFAULTS,**{key:val}))
        self.assertNotIn("jw-library",eligible_apps(dict(DEFAULTS,cache_jw=False)))
    def test_safety(self):
        with patch("cache_controller.power",return_value=(False,[])):
            self.assertEqual(safety(DEFAULTS),"Waiting for AC power")
        with patch("cache_controller.power",return_value=(True,[])),patch("cache_controller.run",return_value="balanced"):
            self.assertEqual(safety(DEFAULTS),"Waiting for Performance mode")
    def test_schedule(self):
        c=CacheController();c.message=Mock();c.launch=Mock()
        settings=dict(DEFAULTS,cache_learning=False)
        snap=SimpleNamespace(ac=True,locked=True)
        d=SimpleNamespace(action="wait",remaining=500)
        with patch("cache_controller.run",return_value="performance"),patch("cache_controller.time.monotonic",side_effect=[0,15,30,45,59,60,65]):
            for i in range(5):c.tick(settings,snap,d,[])
            c.launch.assert_not_called()
            c.tick(settings,snap,d,[])
            c.launch.assert_called_once_with("prefetch",60)
            c.tick(settings,snap,d,[])
            c.launch.assert_called_once()
    def test_sleep_priority_and_unlock(self):
        c=CacheController();c.message=Mock();c.stop=Mock();c.child=Mock();c.child.poll.return_value=None;c.child_mode="prefetch";c.child_started=0
        with patch("cache_controller.time.monotonic",return_value=10):
            c.tick(DEFAULTS,SimpleNamespace(ac=True,locked=True),SimpleNamespace(action="wait",remaining=10),[])
            c.stop.assert_called_once()
            self.assertIsNone(c.lock_since)
    def test_gap_resets_lock(self):
        c=CacheController();c.message=Mock();c.launch=Mock()
        with patch("cache_controller.time.monotonic",side_effect=[0,100]):
            for i in range(2):c.tick(dict(DEFAULTS,cache_learning=False),SimpleNamespace(ac=True,locked=True),SimpleNamespace(action="wait",remaining=500),[])
        c.launch.assert_not_called()
        self.assertEqual(c.lock_since,100)
