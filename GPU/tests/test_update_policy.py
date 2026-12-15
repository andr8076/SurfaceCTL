import importlib.util
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("policy", Path(__file__).resolve().parents[1]/"system/surface-gpu-update-policy.py")
p = importlib.util.module_from_spec(spec)
spec.loader.exec_module(p)

class UpdatePolicyTests(unittest.TestCase):
    def test_tab_boot_options_and_idempotence(self):
        original = "title\tSurface\nlinux\t/vmlinuz-linux-surface\noptions root=UUID=x quiet\n"
        armed = p.with_rtd3(original, True)
        self.assertIn(p.PARAM, p.options(armed))
        self.assertEqual(p.with_rtd3(armed, True), armed)
        self.assertEqual(p.with_rtd3(armed, False), original)
    def test_replace_conflicting_param(self):
        text = "options quiet "+p.PREFIX+"0x00 "+p.PARAM+"\n"
        self.assertEqual(p.options(p.with_rtd3(text, True)), ["quiet",p.PARAM])
    def test_bad_options_rejected(self):
        for text in ("title x\n", "options a\noptions b\n"):
            with self.assertRaises(RuntimeError):p.with_rtd3(text,True)
    def test_restore_only_exact_stack(self):
        old = dict(state="pending",boot="boot",fingerprint={"driver":"old"},entry_hash="safe",restore=True)
        self.assertTrue(p.decide(old,{"driver":"old"},"safe","boot"))
        self.assertFalse(p.decide(old,{"driver":"new"},"safe","boot"))
        self.assertFalse(p.decide(old,{"driver":"old"},"edited","boot"))
        self.assertFalse(p.decide(old,{"driver":"old"},"safe","rebooted"))
        self.assertFalse(p.decide(dict(old,restore=False),{"driver":"old"},"safe","boot"))
        self.assertFalse(p.decide(dict(old,state="review"),{"driver":"old"},"safe","boot"))
    def test_post_changed_build_stays_disarmed(self):
        with TemporaryDirectory() as d:
            entry=Path(d)/"entry"; entry.write_text("options quiet\n")
            old=dict(state="pending",boot="boot",fingerprint={"driver":"old"},entry_hash=p.digest(entry),restore=True)
            with patch.object(p,"ENTRY",entry),patch.object(p,"read_status",return_value=old),patch.object(p,"fingerprint",return_value={"driver":"new"}),patch.object(p,"boot_id",return_value="boot"),patch.object(p,"publish") as publish:
                p.post()
                self.assertEqual(entry.read_text(),"options quiet\n")
                self.assertEqual(publish.call_args.args[0],"review")
    def test_post_same_build_restores_and_clears_own_marker(self):
        with TemporaryDirectory() as d:
            entry=Path(d)/"entry";entry.write_text("options quiet\n")
            marker=Path(d)/"marker";marker.touch()
            old=dict(state="pending",boot="boot",fingerprint={"driver":"old"},entry_hash=p.digest(entry),restore=True,marker_existed=False)
            with patch.object(p,"ENTRY",entry),patch.object(p,"MARK",marker),patch.object(p,"read_status",return_value=old),patch.object(p,"fingerprint",return_value={"driver":"old"}),patch.object(p,"boot_id",return_value="boot"),patch.object(p,"publish") as publish,patch.object(p.os,"sync"):
                p.post()
                self.assertIn(p.PARAM,p.options(entry.read_text()))
                self.assertFalse(marker.exists())
                self.assertEqual(publish.call_args.args[0],"armed")

if __name__ == "__main__":unittest.main()
