import subprocess
import unittest
from unittest.mock import patch, Mock
from types import SimpleNamespace
import cache_resources as r
import cache_planner as p
from cache_controller import CacheController, learn
from configuration import DEFAULTS

class AdaptiveCacheTests(unittest.TestCase):
    def test_recency_over_lifetime(self):
        s=r.new_state()
        now=10*r.HALF_LIFE
        for i in range(10):
            r.record_launch(s,"chrome",i*4+10)
        r.record_launch(s,"vscode",now)
        self.assertEqual(r.predictions(s,now=now)[0],"vscode")
        self.assertEqual(s["launches"]["chrome"],10)

    def test_transition_decay_and_legacy_compatibility(self):
        s=r.new_state()
        s["launches"]={"chrome":5,"vscode":2}
        s["files"]={"chrome":{"file":{"last_seen":1000}}}
        s["last"]={"app":"vscode","time":1000}
        self.assertEqual(r.predictions(s,now=1000)[0],"chrome")
        r.record_launch(s,"chrome",1010)
        self.assertEqual(s["recent_transitions"]["vscode"]["chrome"]["weight"],1)
        self.assertAlmostEqual(r.transition_weight(s,"vscode","chrome",1010+r.HALF_LIFE),0.5)

    def test_planner_prediction_and_budget(self):
        s=r.new_state()
        for i in range(5): r.record_launch(s,"chrome",100+i*4)
        r.record_launch(s,"vscode",130)
        sizes={"/opt/google/chrome/chrome":300, "/usr/share/code/code":220}
        def identity(app,path):
            if path not in sizes:return None
            return path,dict(size=sizes[path],dev=1,ino=sizes[path],mtime_ns=1)
        with patch("cache_resources.identity",side_effect=identity),patch("cache_resources.time.time",return_value=130),patch("cache_resources.jw_seeds",return_value=set()):
            rows,used,_=p.plan(s,512,{"jw-library"},probe=False)
            self.assertEqual([x["app"] for x in rows],["chrome"])
            self.assertEqual(used,300)
            rows,used,_=p.plan(s,512,{"chrome","jw-library"},probe=False)
            self.assertEqual([x["app"] for x in rows],["vscode"])

    def test_plan_deadline(self):
        with patch("cache_planner.time.monotonic",return_value=10):
            rows,used,skips=p.plan(r.new_state(),512,{"jw-library"},probe=False,deadline=9)
        self.assertEqual((rows,used),([],0))
        self.assertGreater(skips.get("time",0),0)

    def test_residency_probe_timeout(self):
        with patch("cache_planner.subprocess.run",side_effect=subprocess.TimeoutExpired("fincore",0.25)):
            self.assertIsNone(p.residency("/file",100))

    def test_waydroid_failure_is_uncertain(self):
        with patch("cache_planner.processes",return_value={}),patch("cache_planner.subprocess.run",side_effect=FileNotFoundError):
            self.assertEqual(p.running_state(),(set(),{"jw-library"}))
            self.assertEqual(p.running(),{"jw-library"})

    def test_battery_learning_is_sparse_and_not_prefetch(self):
        c=CacheController(); c.message=Mock(); c.launch=Mock()
        snap=SimpleNamespace(ac=False,locked=False,display_off=False)
        d=SimpleNamespace(action="none",remaining=None)
        with patch("cache_controller.time.monotonic",side_effect=[0,60,120]):
            for i in range(3):c.tick(DEFAULTS,snap,d,[])
        self.assertEqual([call.args for call in c.launch.call_args_list],[("learn",0),("learn",120)])

    def test_low_battery_does_not_observe(self):
        with patch("cache_controller.load",return_value=DEFAULTS),patch("cache_controller.power",return_value=(False,[{"id":"BAT1","capacity":19}])),patch("cache_controller.state_dir"),patch("cache_controller.resources.load",return_value=r.new_state()),patch("cache_controller.planner.running_state") as scan:
            learn()
            scan.assert_not_called()
