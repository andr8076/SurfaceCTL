import unittest
from unittest.mock import patch
from subprocess import CompletedProcess
from configuration import DEFAULTS,validate
import extra_maintenance as e

class ExtraMaintenanceTests(unittest.TestCase):
    def test_schedule(self):
        s=dict(DEFAULTS,maintenance_aur=True)
        with patch("extra_maintenance.available",return_value=True):
            self.assertTrue(e.due("aur",s,{},100))
            self.assertFalse(e.due("flatpak",s,{},100))
            self.assertTrue(e.due("aur",s,{"aur":{"result":"review","finished":99}},100))
            self.assertTrue(e.due("aur",s,{"aur":{"result":"failed","finished":100}},3701))
    def test_aur_automatic(self):
        import json
        from pathlib import Path
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as d:
            status=Path(d)/"aur.json"
            status.write_text(json.dumps({"started":100,"result":"success","message":"1 AUR package updated","packages":["foo 1 -> 2"]}))
            with patch("extra_maintenance.eligible",return_value=True),patch("extra_maintenance.load",return_value={"maintenance_aur":True}),patch("extra_maintenance.time.time",return_value=100),patch("extra_maintenance.AUR_STATUS",status),patch("extra_maintenance.execute",return_value=CompletedProcess([],0,"","")) as run:
                self.assertEqual(e.update_aur(),("success","1 AUR package updated",["foo 1 -> 2"]))
                run.assert_called_once_with(["/usr/bin/systemctl","--no-ask-password","start",e.AUR_UNIT],6600)
                status.write_text(json.dumps({"started":50,"result":"success","packages":[]}))
                self.assertEqual(e.update_aur()[0],"failed")
                status.write_text(json.dumps({"started":100,"result":"failed","message":"Build failed","packages":[]}))
                self.assertEqual(e.update_aur()[0],"failed")
    def test_aur_guard(self):
        with patch("extra_maintenance.eligible",return_value=False),patch("extra_maintenance.execute") as run:
            self.assertEqual(e.update_aur()[0],"deferred")
            run.assert_not_called()
    def test_no_flatpaks(self):
        with patch("extra_maintenance.eligible",return_value=True),patch("extra_maintenance.execute",return_value=CompletedProcess([],0,"","")) as p:
            self.assertEqual(e.update_flatpak()[0],"success")
            self.assertEqual(p.call_count,2)
    def test_flatpak_updates(self):
        with patch("extra_maintenance.eligible",return_value=True),patch("extra_maintenance.execute",side_effect=[CompletedProcess([],0,"app/test\n",""),CompletedProcess([],0,"",""),CompletedProcess([],0,"runtime/test\n",""),CompletedProcess([],0,"","")]) as p:
            self.assertEqual(e.update_flatpak()[0],"success")
            self.assertIn("--noninteractive",p.call_args.args[0])
    def test_power_guard(self):
        with patch("extra_maintenance.eligible",return_value=False),patch("extra_maintenance.execute") as p:
            self.assertEqual(e.update_flatpak()[0],"failed")
            p.assert_not_called()
    def test_new_settings_validation(self):
        with self.assertRaises(ValueError):
            validate(dict(DEFAULTS,maintenance_aur="yes"))
