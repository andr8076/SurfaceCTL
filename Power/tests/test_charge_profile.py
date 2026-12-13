import unittest
from unittest.mock import Mock
from configuration import DEFAULTS, validate
from charge_profile import ChargeProfile, APP, charge_percent

def battery(name, full, now):
    return dict(id=name, energy_full=full, energy_now=now)

class FakeBus:
    def __init__(self):
        self.holds=[]
        self.profile="performance"
        self.original=None
        self.sets=[]
        self.calls=0
    def get(self, name):
        return self.holds[:] if name=="ActiveProfileHolds" else self.profile
    def hold(self):
        self.calls+=1
        self.original=self.profile
        self.holds.append(dict(ApplicationId=APP,Profile="power-saver"))
        self.profile="power-saver"
        return self.calls
    def release(self, cookie):
        self.holds=[h for h in self.holds if h["ApplicationId"]!=APP]
        self.profile=self.original
    def set(self, profile):
        self.sets.append(profile)
        self.profile=profile

class ChargingTests(unittest.TestCase):
    def setUp(self):
        self.bus=FakeBus()
        self.guard=ChargeProfile(self.bus, lambda ac:"performance" if ac else "power-saver")
        self.settings=dict(DEFAULTS,charge_profile_percent=30)
    def sync(self, charge, ac=True, base="attached"):
        self.guard.sync(self.settings, ac, [battery("BAT1",100,charge)] if charge is not None else [], base)
    def test_threshold_and_no_override_above(self):
        self.sync(29); self.assertEqual(self.bus.profile,"power-saver")
        self.sync(29); self.assertEqual(self.bus.calls,1)
        self.sync(30); self.assertEqual(self.bus.profile,"performance")
        self.assertFalse(self.bus.holds)
        self.bus.profile="balanced"
        self.sync(40); self.assertEqual(self.bus.profile,"balanced")
        self.sync(29); self.assertEqual(self.bus.profile,"power-saver")
    def test_restore_configured_default_even_if_original_saver(self):
        self.bus.profile="power-saver"
        self.sync(25); self.sync(30)
        self.assertEqual(self.bus.profile,"performance")
    def test_unplug(self):
        self.sync(20); self.sync(20,False)
        self.assertEqual(self.bus.profile,"power-saver")
        self.assertFalse(self.bus.holds)
    def test_disable(self):
        self.sync(20)
        self.settings["charge_profile_enabled"]=False
        self.sync(20); self.assertFalse(self.bus.holds)
        self.assertEqual(self.bus.profile,"performance")
    def test_missing_data_does_not_release_existing_hold(self):
        self.sync(None); self.assertFalse(self.bus.holds)
        self.sync(20); self.sync(None)
        self.assertTrue(self.bus.holds)
        self.sync(20,None); self.assertTrue(self.bus.holds)
        self.sync(None,False); self.assertFalse(self.bus.holds)
    def test_cancelled_hold_reacquired(self):
        self.sync(20)
        self.bus.holds=[]; self.bus.profile="performance"
        self.sync(20); self.assertEqual(self.bus.calls,2)
        self.assertEqual(self.bus.profile,"power-saver")
    def test_other_hold_not_overridden(self):
        self.sync(20)
        self.bus.holds.append(dict(ApplicationId="other",Profile="power-saver"))
        self.sync(30); self.assertFalse(self.bus.sets)
    def test_weighted_and_detached(self):
        batteries=[battery("BAT1",20,18),battery("BAT2",40,6)]
        self.assertEqual(charge_percent(batteries,"attached"),40)
        self.assertEqual(charge_percent(batteries,"detached"),90)
    def test_validation(self):
        for x in (0,101,True,"30"):
            with self.assertRaises(ValueError):
                validate(dict(DEFAULTS,charge_profile_percent=x))
        with self.assertRaises(ValueError):
            validate(dict(DEFAULTS,charge_profile_enabled=1))
