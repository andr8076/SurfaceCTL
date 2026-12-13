import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from configuration import DEFAULTS
from extra_maintenance import steam_gate
from steam_maintenance import read_apps, App, fields, update, refresh

class SteamTests(unittest.TestCase):
    def test_existing_games(self):
        with TemporaryDirectory() as d:
            root=Path(d)
            folder=root/"steamapps"
            (folder/"common"/"Game").mkdir(parents=True)
            template='"AppState"\n{\n"appid" "123"\n"name" "Game"\n"installdir" "Game"\n"StateFlags" "%s"\n"BytesDownloaded" "100"\n}'
            manifest=folder/"appmanifest_123.acf"
            manifest.write_text(template%"4")
            self.assertFalse(read_apps(root)["123"].pending)
            manifest.write_text(template%"6")
            self.assertTrue(read_apps(root)["123"].pending)
            (folder/"appmanifest_456.acf").write_text(template%"6")
            self.assertEqual(list(read_apps(root)),["123"])
    def test_missing_install_not_included(self):
        with TemporaryDirectory() as d:
            root=Path(d)
            folder=root/"steamapps"; folder.mkdir()
            (folder/"appmanifest_123.acf").write_text('"appid" "123"\n"installdir" "Missing"\n"StateFlags" "2"\n')
            self.assertEqual(read_apps(root),{})
    def test_priority(self):
        s=dict(DEFAULTS,maintenance_aur=True,maintenance_flatpak=True)
        official={"result":"success","last_success":90}
        h={"aur":{"result":"review","finished":95},"flatpak":{"result":"success","finished":95}}
        with patch("extra_maintenance.available",return_value=True):
            self.assertIn("AUR",steam_gate(s,h,official,100))
            h["aur"]["result"]="success"
            self.assertIsNone(steam_gate(s,h,official,100))
            self.assertIsNotNone(steam_gate(s,h,{"result":"failed","last_success":90},100))
    def test_power_guard(self):
        with patch("steam_maintenance.root_path",return_value=Path("/tmp")),patch("steam_maintenance.client_command") as cmd:
            self.assertEqual(update(lambda:False)[0],"skipped")
            cmd.assert_not_called()
    def test_no_pending_never_installs(self):
        a=App("123","Game",0,4,0,0)
        with patch("steam_maintenance.root_path",return_value=Path("/tmp")),patch("steam_maintenance.read_apps",return_value={"123":a}),patch("steam_maintenance.game_running",return_value=False),patch("steam_maintenance.client_running",return_value=True),patch("steam_maintenance.refresh",return_value=True),patch("steam_maintenance.wait_for",return_value=False),patch("steam_maintenance.client_command") as cmd:
            self.assertEqual(update(lambda:True)[0],"success")
            cmd.assert_not_called()
    def test_existing_pending_requested_and_completed(self):
        a=App("123","Game",2,6,0,0)
        b=App("123","Game",2,4,100,100)
        with patch("steam_maintenance.root_path",return_value=Path("/tmp")),patch("steam_maintenance.read_apps",side_effect=[{"123":a},{"123":a},{"123":a},{"123":b}]),patch("steam_maintenance.game_running",return_value=False),patch("steam_maintenance.client_running",return_value=True),patch("steam_maintenance.refresh",return_value=True),patch("steam_maintenance.wait_for",return_value=False),patch("steam_maintenance.client_command") as cmd:
            self.assertEqual(update(lambda:True)[0],"success")
            cmd.assert_called_once_with("+app_install","123","2")
