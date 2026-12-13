import runpy
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

class HelperTests(unittest.TestCase):
    def setUp(self):
        self.m=runpy.run_path(str(Path(__file__).resolve().parents[1]/"battery/surfacectl-battery.py"),run_name="mock_helper")
        self.g=self.m["apply"].__globals__
        self.record={}
        self.pref=2
        self.writes=[]
        self.g["state"]=lambda:dict(self.record)
        self.g["publish"]=self.publish
        self.g["supported"]=lambda:True
        self.g["eligible"]=lambda minimum=50:True
        self.g["controller"]=self.controller
        self.g["request"]=lambda *a,**kw:2
        self.g["get"]=lambda dev:self.pref
        self.g["set_verified"]=self.set_pref
    @contextmanager
    def controller(self):
        yield None
    def publish(self,managed,preference,verified,message,sleeping=False,original_preference=None):
        self.record=dict(managed=managed,preference=preference,verified=verified,message=message,sleeping=sleeping,original_preference=original_preference)
    def set_pref(self,dev,v):
        self.writes.append(v);self.pref=v
    def apply(self,op):self.m["apply"](op)
    def test_default_no_access(self):
        self.g["controller"]=lambda: self.fail("No controller should be opened")
        self.apply("release");self.assertFalse(self.record["managed"])
    def test_balance_release(self):
        self.apply("balance");self.assertEqual(self.pref,1)
        self.assertTrue(self.record["managed"])
        self.apply("release");self.assertEqual(self.pref,2)
        self.assertFalse(self.record["managed"])
    def test_unsupported(self):
        self.g["supported"]=lambda:False
        with self.assertRaises(RuntimeError):self.apply("balance")
        self.assertEqual(self.writes,[])
    def test_unknown_capability(self):
        self.g["request"]=lambda *a,**kw:4
        with self.assertRaises(RuntimeError):self.apply("balance")
        self.assertEqual(self.writes,[])
    def test_unowned_existing_preference(self):
        self.pref=1
        with self.assertRaises(RuntimeError):self.apply("balance")
        self.assertEqual(self.writes,[])
    def test_low_battery(self):
        self.g["eligible"]=lambda minimum=50:False
        self.apply("balance");self.assertEqual(self.writes,[])
    def test_after_delivery_failure(self):
        def set_bad(dev,v):
            self.set_pref(dev,v)
            if v==1:raise OSError("delivered request with failed readback")
        self.g["set_verified"]=set_bad
        with self.assertRaises(OSError):self.apply("balance")
        self.assertEqual(self.writes,[1,2]);self.assertEqual(self.pref,2)
        self.assertFalse(self.record["managed"])
    def test_sleep_guard(self):
        self.apply("balance");self.apply("sleep-pre")
        self.assertEqual(self.pref,2)
        self.assertTrue(self.record["sleeping"])
        self.apply("balance");self.assertEqual(self.pref,2)
        self.apply("sleep-post");self.assertFalse(self.record["sleeping"])
        self.apply("balance");self.assertEqual(self.pref,1)
    def test_detach_during_request(self):
        flags=iter([True,False])
        self.g["eligible"]=lambda minimum=50:next(flags)
        self.apply("balance")
        self.assertEqual(self.writes,[1,2]);self.assertFalse(self.record["managed"])

    def test_zero_original_balance_release(self):
        self.pref=0
        self.apply("balance")
        self.assertEqual(self.record["original_preference"],0)
        self.apply("release")
        self.assertEqual(self.writes,[1,0])
        self.assertFalse(self.record["managed"])
        self.assertTrue(self.record["verified"])

    def test_reset_while_managed(self):
        self.apply("balance")
        self.pref=0
        self.apply("balance")
        self.assertEqual(self.record["original_preference"],0)
        self.apply("release")
        self.assertEqual(self.pref,0)

    def test_zero_original_sleep(self):
        self.pref=0
        self.apply("balance");self.apply("sleep-pre")
        self.assertEqual(self.pref,0)
        self.assertTrue(self.record["sleeping"])
        self.apply("sleep-post");self.apply("balance");self.apply("release")
        self.assertEqual(self.writes,[1,0,1,0])

    def test_zero_original_write_failure(self):
        self.pref=0
        def fail(dev,v):
            self.set_pref(dev,v)
            if v==1:raise OSError("failed readback after delivery")
        self.g["set_verified"]=fail
        with self.assertRaises(OSError):self.apply("balance")
        self.assertEqual(self.writes,[1,0])
        self.assertTrue(self.record["verified"])
        self.assertFalse(self.record["managed"])

    def test_unknown_preference_refused(self):
        self.pref=3
        with self.assertRaises(RuntimeError):self.apply("balance")
        self.assertEqual(self.writes,[])

    def test_preserve_ineligible(self):
        self.pref=0
        self.g["eligible"]=lambda minimum=50:False
        self.apply("preserve")
        self.assertEqual(self.writes,[])

    def test_independent_emergency_floor(self):
        checks=[]
        self.g["eligible"]=lambda minimum=50: checks.append(minimum) or True
        self.apply("balance")
        self.assertEqual(checks,[6,6])
        self.assertEqual(self.pref,1)
