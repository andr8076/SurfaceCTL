import unittest
from unittest.mock import patch
from battery_policy import decide, attached, BatteryPolicy
from configuration import DEFAULTS,validate

def batteries(t=65,b=60):
    return [{"id":"BAT1","capacity":t},{"id":"BAT2","capacity":b}]

class BatteryPolicyTests(unittest.TestCase):
    def test_default(self):
        self.assertEqual(decide("default",False,batteries(),True)[0],"release")
    def test_balanced(self):
        self.assertEqual(decide("balanced",False,batteries(),True)[0],"balance")
    def test_charge(self):
        self.assertEqual(decide("balanced",True,batteries(),True)[0],"release")
    def test_detached(self):
        self.assertEqual(decide("balanced",False,batteries(),False)[0],"release")
        self.assertEqual(decide("detach",False,batteries(),False)[0],"release")
    def test_missing(self):
        self.assertEqual(decide("balanced",None,batteries(),True)[0],"release")
        self.assertEqual(decide("balanced",False,batteries(None,60),True)[0],"release")
    def test_floor(self):
        self.assertEqual(decide("balanced",False,batteries(19,60),True)[0],"release")
        self.assertEqual(decide("balanced",False,batteries(20,60),True)[0],"balance")
        self.assertEqual(decide("balanced",False,batteries(15,60),True,"balance")[0],"balance")
        self.assertEqual(decide("balanced",False,batteries(14,60),True,"balance")[0],"release")
    def test_auto(self):
        self.assertEqual(decide("automatic",False,batteries(55,70),True)[0],"preserve")
        self.assertEqual(decide("automatic",False,batteries(55,70),True,gpu_active=True)[0],"balance")
    def test_legacy_detach_releases(self):
        self.assertEqual(decide("detach",False,batteries(),True)[0],"release")
        self.assertEqual(validate({"battery_mode":"detach"})["battery_mode"],"default")
    def test_config(self):
        self.assertEqual(validate({})["battery_mode"],"default")
        with self.assertRaises(ValueError):validate({"battery_mode":"arbitrary"})
    def test_attachment(self):
        with patch("battery_policy.run",return_value='(ssy) "attached" "ssh" 13\ns "closed"\ns "laptop"'):
            self.assertTrue(attached())
        with patch("battery_policy.run",return_value=None):self.assertFalse(attached())
    def test_default_no_request(self):
        with patch("battery_policy.INSTALLED") as installed,patch("battery_policy.status",return_value={}),patch("battery_policy.subprocess.run") as run:
            installed.is_file.return_value=True
            BatteryPolicy().sync(DEFAULTS,False,batteries())
            run.assert_not_called()


    def test_failed_helper_backoff(self):
        p = BatteryPolicy()
        bad = dict(managed=False,verified=False,preference=None)
        with patch("battery_policy.INSTALLED") as installed, patch("battery_policy.status",return_value=bad), patch("battery_policy.attached",return_value=True), patch("battery_policy.subprocess.run") as run, patch("battery_policy.time.monotonic") as clock:
            installed.is_file.return_value=True
            run.return_value.returncode=0
            attempts=[]
            for now in range(100, 1000, 5):
                clock.return_value=now
                count=run.call_count
                p.sync(dict(DEFAULTS,battery_mode="balanced"),False,batteries())
                if run.call_count!=count: attempts.append(now)
            self.assertEqual(attempts,[100,130,190,310,550,850])

    def test_release_bypasses_balance_backoff(self):
        p=BatteryPolicy()
        with patch("battery_policy.INSTALLED") as installed, patch("battery_policy.status") as status, patch("battery_policy.attached",return_value=True), patch("battery_policy.subprocess.run") as run, patch("battery_policy.time.monotonic") as clock:
            installed.is_file.return_value=True
            run.return_value.returncode=0
            status.return_value=dict(managed=True,verified=False,preference=1)
            clock.return_value=100
            p.sync(dict(DEFAULTS,battery_mode="balanced"),False,batteries())
            clock.return_value=101
            p.sync(dict(DEFAULTS,battery_mode="balanced"),True,batteries())
            self.assertEqual(run.call_count,2)
            self.assertEqual(run.call_args.args[0][-1],"surfacectl-battery@release.service")

    def test_verified_balance_recheck(self):
        p=BatteryPolicy()
        with patch("battery_policy.INSTALLED") as installed, patch("battery_policy.status") as status, patch("battery_policy.attached",return_value=True), patch("battery_policy.subprocess.run") as run, patch("battery_policy.time.monotonic") as clock:
            installed.is_file.return_value=True
            run.return_value.returncode=0
            status.return_value=dict(managed=False,verified=False,preference=None)
            clock.return_value=100
            p.sync(dict(DEFAULTS,battery_mode="balanced"),False,batteries())
            status.return_value=dict(managed=True,verified=True,preference=1)
            clock.return_value=105
            p.sync(dict(DEFAULTS,battery_mode="balanced"),False,batteries())
            self.assertEqual(run.call_count,1)
            clock.return_value=160
            p.sync(dict(DEFAULTS,battery_mode="balanced"),False,batteries())
            self.assertEqual(run.call_count,2)

    def test_custom_range(self):
        settings=dict(DEFAULTS,battery_balance_min_percent=30,battery_balance_hysteresis_percent=7,battery_tablet_reserve_percent=40)
        self.assertEqual(decide("balanced",False,batteries(46,37),True,settings=settings)[0],"release")
        self.assertEqual(decide("balanced",False,batteries(47,37),True,settings=settings)[0],"balance")
        self.assertEqual(decide("balanced",False,batteries(40,30),True,"balance",settings=settings)[0],"balance")
        self.assertEqual(decide("balanced",False,batteries(39,30),True,"balance",settings=settings)[0],"release")
        self.assertEqual(decide("balanced",False,batteries(40,29),True,"balance",settings=settings)[0],"release")

    def test_no_user_limit_still_has_emergency_floor(self):
        s=dict(DEFAULTS,battery_balance_min_percent=0,battery_balance_hysteresis_percent=0,battery_tablet_reserve_percent=0)
        self.assertEqual(decide("balanced",False,batteries(6,6),True,settings=s)[0],"balance")
        self.assertEqual(decide("balanced",False,batteries(5,6),True,"balance",settings=s)[0],"release")
        self.assertEqual(decide("balanced",False,batteries(6,5),True,"balance",settings=s)[0],"release")
        self.assertEqual(decide("balanced",True,batteries(6,6),True,settings=s)[0],"release")
        self.assertEqual(decide("balanced",False,batteries(6,6),False,settings=s)[0],"release")

    def test_preserve_hysteresis(self):
        self.assertEqual(decide("automatic",False,batteries(17,30),True,"preserve")[0],"preserve")
        self.assertEqual(decide("automatic",False,batteries(17,30),True)[0],"release")

    def test_settings_validation(self):
        for key,value in (("battery_balance_min_percent",-1),("battery_balance_min_percent",101),("battery_balance_hysteresis_percent",21),("battery_balance_hysteresis_percent",True),("battery_tablet_reserve_percent",101)):
            with self.assertRaises(ValueError):validate({key:value})
        self.assertEqual(validate({})["battery_balance_min_percent"],15)

    def test_entry_saturates(self):
        from battery_limits import limits
        self.assertEqual(limits(dict(DEFAULTS,battery_balance_min_percent=98,battery_balance_hysteresis_percent=10)),(100,100))

    def test_threshold_change_releases_immediately(self):
        p=BatteryPolicy()
        with patch("battery_policy.INSTALLED") as installed, patch("battery_policy.status",return_value=dict(managed=True,verified=True,preference=1)), patch("battery_policy.attached",return_value=True), patch("battery_policy.subprocess.run") as run, patch("battery_policy.time.monotonic") as clock:
            installed.is_file.return_value=True;run.return_value.returncode=0
            clock.return_value=100
            p.sync(dict(DEFAULTS,battery_mode="balanced"),False,batteries(30,30))
            clock.return_value=101
            p.sync(dict(DEFAULTS,battery_mode="balanced",battery_balance_min_percent=40),False,batteries(30,30))
            self.assertEqual(run.call_args.args[0][-1],"surfacectl-battery@release.service")
