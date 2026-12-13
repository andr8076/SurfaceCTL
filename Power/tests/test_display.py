import unittest
from backend import parse_dpms
from policy import PowerPolicy, Snapshot
from configuration import DEFAULTS

class DisplayTests(unittest.TestCase):
    def test_on(self):
        self.assertIs(parse_dpms("dpms mode for screen eDP-1: on"),False)
    def test_off(self):
        self.assertIs(parse_dpms("dpms mode for screen eDP-1: off"),True)
    def test_multiple(self):
        self.assertIs(parse_dpms("dpms mode for screen eDP-1: off\ndpms mode for screen HDMI-A-1: on"),False)
    def test_unknown(self):
        self.assertIsNone(parse_dpms("error"))
        self.assertIsNone(parse_dpms("dpms mode for screen eDP-1: unknown"))
    def setUp(self):
        self.p=PowerPolicy(dict(DEFAULTS,battery_delay_minutes=1))
    def sample(self,t,locked=False,off=True):
        return self.p.evaluate(Snapshot(locked,False,t,True,True,True,off))
    def test_off_countdown(self):
        for t in range(0,61,5): d=self.sample(t)
        self.assertEqual(d.action,"hibernate")
    def test_screen_on_reset(self):
        self.sample(0); self.sample(20)
        self.assertEqual(self.sample(25,off=False).action,"none")
        self.assertEqual(self.sample(30).remaining,60)
    def test_lock_transition_keeps_timer(self):
        self.sample(0); self.sample(20)
        self.assertEqual(self.sample(25,locked=True,off=False).remaining,35)
    def test_unknown_not_off(self):
        self.assertEqual(self.sample(0,off=None).action,"none")
    def test_opt_out(self):
        self.p.settings["count_screen_off"]=False
        self.assertEqual(self.sample(0).action,"none")
        self.assertEqual(self.sample(5,locked=True).action,"wait")
    def test_unknown_session(self):
        self.assertEqual(self.sample(0,locked=None).action,"none")
