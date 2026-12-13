import json
import unittest
from unittest.mock import Mock
from orientation import enforce_laptop_orientation

class OrientationTests(unittest.TestCase):
    def display(self, rotation=2, enabled=True):
        run = Mock()
        run.return_value.stdout = json.dumps({'outputs': [
            {'name':'DP-4','rotation':2,'enabled':True,'connected':True},
            {'name':'eDP-1','rotation':rotation,'enabled':enabled,'connected':True}]})
        return run
    def test_tablet_untouched(self):
        run = self.display()
        self.assertFalse(enforce_laptop_orientation(lambda: True, run))
        run.assert_not_called()
    def test_laptop_repairs_only_internal(self):
        run = self.display()
        self.assertTrue(enforce_laptop_orientation(lambda: False, run))
        self.assertEqual(run.call_args.args[0], ['kscreen-doctor','output.eDP-1.rotation.none'])
    def test_landscape_no_write(self):
        run = self.display(1)
        self.assertFalse(enforce_laptop_orientation(lambda: False, run))
        self.assertEqual(run.call_count, 1)
    def test_disabled_panel_no_write(self):
        run = self.display(enabled=False)
        self.assertFalse(enforce_laptop_orientation(lambda: False, run))
        self.assertEqual(run.call_count, 1)
    def test_detach_during_query(self):
        run = self.display()
        mode = Mock(side_effect=[False, True])
        self.assertFalse(enforce_laptop_orientation(mode, run))
        self.assertEqual(run.call_count, 1)

if __name__ == '__main__':
    unittest.main()
