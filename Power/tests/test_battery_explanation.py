import unittest
from battery_explanation import MODES, explain_status
class ExplanationTests(unittest.TestCase):
    def setUp(self):
        self.batteries=[{"id":"BAT1","capacity":65},{"id":"BAT2","capacity":45}]
        self.state={"verified":True,"managed":False}
    def test_all_modes(self):
        self.assertEqual(set(MODES),{"default","balanced","automatic"})
        self.assertIn("detaching",MODES["default"][3])
        self.assertIn("50/50",MODES["balanced"][2])
    def test_default(self):
        self.assertIn("no SurfaceCTL override",explain_status("default",self.state,False,self.batteries)[1])
    def test_charge_floor(self):
        self.assertIn("55%",explain_status("balanced",self.state,False,self.batteries,settings={"battery_balance_min_percent":50})[1])
    def test_charger(self):
        self.assertIn("charger connected",explain_status("automatic",self.state,True,self.batteries)[1])
    def test_managed(self):
        for pref,word in ((1,"balancing"),(2,"preservation")):
            s={"verified":True,"managed":True,"preference":pref}
            self.assertIn(word,explain_status("automatic",s,False,self.batteries)[1])
    def test_error(self):
        self.assertIn("not verified",explain_status("balanced",{"verified":False,"message":"read error"},False,self.batteries)[1])
        self.assertIn("not reporting",explain_status("balanced",self.state,False,self.batteries,service_live=False)[1])
    def test_missing_battery(self):
        self.assertIn("readings required",explain_status("balanced",self.state,False,[])[1])

    def test_dynamic_range(self):
        from battery_limits import range_note
        self.assertIn("tablet 20%, keyboard 20%",range_note())
        self.assertNotIn("validated",range_note({"battery_balance_min_percent":0}))
        self.assertIn("No user cutoff",range_note({"battery_balance_min_percent":0}))
        self.assertIn("tablet must reach 75%",explain_status("balanced",self.state,False,self.batteries,settings={"battery_tablet_reserve_percent":70})[1])
