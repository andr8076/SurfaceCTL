import unittest
from maintenance_client import decide
class MaintenanceTests(unittest.TestCase):
    def setUp(self): self.idle={"LoadState":"loaded","ActiveState":"inactive"}
    def test_not_installed(self): self.assertEqual(decide({}, {}, 100)[0],"blocked")
    def test_running(self): self.assertEqual(decide(dict(self.idle, ActiveState="activating"), {},100)[0],"running")
    def test_first_run(self): self.assertEqual(decide(self.idle,{},100)[0],"due")
    def test_recent(self): self.assertEqual(decide(self.idle,{"result":"success","last_success":100},101)[0],"ready")
    def test_due(self): self.assertEqual(decide(self.idle,{"result":"success","last_success":100},90000)[0],"due")
    def test_failed(self): self.assertEqual(decide(self.idle,{"result":"failed","finished":100},101)[0],"ready")
    def test_interrupted(self): self.assertEqual(decide(self.idle,{"result":"running"},101)[0],"blocked")
    def test_interval(self): self.assertEqual(decide(self.idle,{"result":"success","last_success":100},3800,1)[0],"due")
    def test_clock_rollback(self): self.assertEqual(decide(self.idle,{"result":"success","last_success":100},99)[0],"due")
