import unittest
from unittest.mock import patch
from configuration import DEFAULTS
import gpu_reserve as g
from battery_explanation import explain_status

class DetachmentTests(unittest.TestCase):
    def test_explicit_detach_overrides_stale_battery(self):
        for batteries in ([], [{"id":"BAT2","capacity":None}], [{"id":"BAT2","capacity":2}]):
            self.assertEqual(g.from_snapshot(DEFAULTS,False,batteries,"detached"),"detached")
    def test_attached_missing_is_not_detached(self):
        self.assertEqual(g.from_snapshot(DEFAULTS,False,[],"attached"),"unknown")
        self.assertEqual(g.from_snapshot(DEFAULTS,False,[{"id":"BAT2","capacity":5}],"attached"),"critical")
    def test_dtx_authoritative(self):
        with patch("gpu_reserve.run",return_value='(ssy) "detached" "unknown" 0'):
            self.assertEqual(g.attachment(),"detached")
        with patch("gpu_reserve.run",return_value='(ssy) "attached" "ssh" 13'):
            self.assertEqual(g.attachment(),"attached")
    def test_transient_unknown(self):
        n=g.ReserveNotifications()
        self.assertFalse(n.update("unknown",0))
        self.assertFalse(n.update("unknown",19))
        self.assertFalse(n.update("detached",20))
        self.assertFalse(n.update("detached",100))
        self.assertFalse(n.update("unknown",101))
        self.assertTrue(n.update("unknown",121))
        self.assertFalse(n.update("unknown",150))
        self.assertTrue(n.update("critical",151))
    def test_detached_explanation(self):
        for mode in ("default","balanced","automatic"):
            self.assertIn("keyboard detached",explain_status(mode,{"verified":False},False,[],base_state="detached")[1])
