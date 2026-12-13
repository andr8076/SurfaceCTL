import os
import unittest
from unittest.mock import patch
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from PySide6.QtWidgets import QApplication,QWidget,QVBoxLayout
from configuration import DEFAULTS
from power_widgets import CompactLabel,ResponsiveGrid,Card,ModeSelector,TouchSpinBox
from settings_ui import SettingsPanel

class VisualControlsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])
    def settle(self):
        for _ in range(10):self.app.processEvents()
    def test_all_settings_preserved(self):
        with patch("daemon.sleep_config_matches",return_value=True),patch("settings_ui.INSTALLED") as installed:
            installed.is_file.return_value=True
            panel=SettingsPanel(dict(DEFAULTS),lambda _:None)
            self.assertEqual(set(panel.controls),set(DEFAULTS))
            mode=panel.controls["battery_mode"]
            self.assertEqual(mode.count(),3)
            for name in ("default","balanced","automatic"):
                panel.populate(dict(DEFAULTS,battery_mode=name))
                self.assertEqual(mode.currentData(),name)
            with patch.object(panel,"finish_save") as saved:
                panel.apply()
                saved.assert_called_once_with(dict(DEFAULTS,battery_mode="automatic"))
            panel.populate(DEFAULTS)
            self.assertEqual(mode.currentData(),"default")
            panel.show_section("gpu")
            self.assertEqual(panel.pages.currentIndex(),panel.page_indices["battery"])
            self.settle()
            panel.close()
    def test_responsive_grid(self):
        grid=ResponsiveGrid([Card("One"),Card("Two")],600)
        grid.resize(850,240);grid.show();self.settle()
        self.assertEqual(grid.columns,2)
        grid.resize(350,240);self.settle()
        self.assertEqual(grid.columns,1)
        grid.resize(850,240);self.settle()
        self.assertEqual(grid.columns,2)
        grid.close()
    def test_text_rewrap(self):
        parent=QWidget();layout=QVBoxLayout(parent)
        text=CompactLabel("A long description of battery protection and its discharge policy. "*3)
        layout.addWidget(text)
        parent.resize(680,100);parent.show();self.settle()
        wide=text.height()
        parent.resize(280,100);self.settle()
        self.assertGreater(text.height(),wide)
        self.assertGreaterEqual(text.height(),text.heightForWidth(text.width()))
        parent.resize(680,100);self.settle()
        self.assertEqual(text.height(),wide)
        parent.close()

    def test_touch_spin(self):
        spin=TouchSpinBox()
        spin.setRange(1,5);spin.setValue(3)
        spin.increase.click();self.assertEqual(spin.value(),4)
        spin.decrease.click();self.assertEqual(spin.value(),3)
        spin.setValue(5);self.assertFalse(spin.increase.isEnabled())
        spin.setEnabled(False);self.assertFalse(spin.decrease.isEnabled())
        spin.setEnabled(True);self.assertTrue(spin.decrease.isEnabled())
        spin.setValue(1);self.assertFalse(spin.decrease.isEnabled())

    def test_advanced_battery_settings(self):
        with patch("daemon.sleep_config_matches",return_value=True),patch("settings_ui.INSTALLED") as installed:
            installed.is_file.return_value=True
            panel=SettingsPanel(dict(DEFAULTS,battery_mode="balanced"),lambda _:None)
            panel.battery_advanced_button.setChecked(True)
            self.assertFalse(panel.battery_advanced.isHidden())
            panel.controls["battery_balance_min_percent"].setValue(0)
            panel.controls["battery_balance_hysteresis_percent"].setValue(0)
            panel.controls["battery_tablet_reserve_percent"].setValue(0)
            self.assertIn("6%",panel.battery_range.text())
            self.assertNotIn("validated",panel.battery_range.text())
            with patch.object(panel,"finish_save") as saved:
                panel.apply()
                saved.assert_called_once_with(dict(DEFAULTS,battery_mode="balanced",battery_balance_min_percent=0,battery_balance_hysteresis_percent=0,battery_tablet_reserve_percent=0))
            panel.battery_advanced_button.setChecked(False)
            self.assertTrue(panel.battery_advanced.isHidden())
            panel.close()
