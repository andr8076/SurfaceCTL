import importlib.util
import pathlib
import tempfile
import unittest
from unittest.mock import patch,Mock
spec=importlib.util.spec_from_file_location("worker",pathlib.Path(__file__).resolve().parents[1]/"gpu-recovery/worker.py")
w=importlib.util.module_from_spec(spec);spec.loader.exec_module(w)
class RecoveryTests(unittest.TestCase):
    def state(self,**changes):
        args=dict(base="attached",drv="unbound",fatal=False,blocked=False,ac=True,users=[],stable=True,attempted=False,link=True)
        args.update(changes);return w.decision(**args)
    def test_idle_repair(self):self.assertEqual(self.state(),"repair")
    def test_clients(self):self.assertEqual(self.state(users=["Jan"]),"clients")
    def test_fatal(self):
        for drv in ("nvidia","unbound","missing"):
            self.assertEqual(self.state(drv=drv,fatal=True),"reboot-required")
    def test_wait_power(self):self.assertEqual(self.state(ac=False),"await-power")
    def test_detached(self):self.assertEqual(self.state(base="detached"),"detached")
    def test_transition(self):self.assertEqual(self.state(base="transition"),"transition")
    def test_blocked(self):self.assertEqual(self.state(blocked=True),"blocked")
    def test_missing(self):self.assertEqual(self.state(drv="missing"),"missing")
    def test_link(self):self.assertEqual(self.state(link=False),"missing")
    def test_foreign(self):self.assertEqual(self.state(drv="nouveau"),"unknown")
    def test_healthy(self):self.assertEqual(self.state(drv="nvidia"),"ready")
    def test_settle(self):self.assertEqual(self.state(stable=False),"settling")
    def test_no_retry(self):self.assertEqual(self.state(attempted=True),"repair-failed")
    def test_fatal_persist(self):
        with tempfile.TemporaryDirectory() as d:
            mark=pathlib.Path(d)/"reboot-required"
            with patch.object(w,"MARK",mark),patch.object(w,"call",return_value=Mock(returncode=0,stdout="NVRM: Xid (PCI:0000:02:00): 154, GPU recovery action changed from 0x0 (None) to 0x2 (OS Reboot)")) as call:
                self.assertTrue(w.fault());self.assertTrue(mark.exists());self.assertTrue(w.fault());self.assertEqual(call.call_count,1)
    def test_clean_journal(self):
        with tempfile.TemporaryDirectory() as d,patch.object(w,"MARK",pathlib.Path(d)/"reboot-required"),patch.object(w,"call",side_effect=[Mock(returncode=1,stdout="",stderr=""),Mock(returncode=0,stdout="Linux boot")]):
            self.assertFalse(w.fault())
    def test_bad_journal(self):
        with tempfile.TemporaryDirectory() as d,patch.object(w,"MARK",pathlib.Path(d)/"reboot-required"),patch.object(w,"call",return_value=Mock(returncode=1,stdout="",stderr="Permission denied")):
            with self.assertRaises(RuntimeError):w.fault()
    def test_fatal_never_probes(self):
        with patch.object(w,"prior",return_value={}),patch.object(w,"fault",return_value=True),patch.object(w,"attached",return_value="attached"),patch.object(w,"driver",return_value="unbound"),patch.object(w,"policy_block",return_value=False),patch.object(w,"clients",return_value=["Jan"]),patch.object(w,"publish") as pub,patch.object(w,"ensure_nodes") as nodes,patch.object(w,"call") as call:
            w.main_locked();self.assertEqual(pub.call_args.args[0],"reboot-required");nodes.assert_not_called();call.assert_not_called()
