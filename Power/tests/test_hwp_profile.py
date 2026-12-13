import unittest
from unittest.mock import patch, Mock
import runpy
from pathlib import Path
from hwp_profile import desired, HwpProfile

class HwpTests(unittest.TestCase):
    def test_only_performance(self):
        self.assertEqual(desired("performance"), "1")
        for value in ("balanced", "power-saver", "", None, "unknown"):
            self.assertEqual(desired(value), "0")

    def test_root_mapping(self):
        ns = runpy.run_path(str(Path(__file__).resolve().parents[1] / "hwp/surfacectl-hwp-profile.py"))
        main = ns["main"]
        with patch.dict(main.__globals__, {"HWP": Mock(exists=lambda: True), "profile": Mock(return_value="performance"), "apply": Mock()}):
            main()
            main.__globals__["apply"].assert_called_once_with("1")
        for name in ("balanced", "power-saver"):
            with patch.dict(main.__globals__, {"HWP": Mock(exists=lambda: True), "profile": Mock(return_value=name), "apply": Mock()}):
                main()
                main.__globals__["apply"].assert_called_once_with("0")

    def test_root_failure_disables(self):
        ns = runpy.run_path(str(Path(__file__).resolve().parents[1] / "hwp/surfacectl-hwp-profile.py"))
        main = ns["main"]
        with patch.dict(main.__globals__, {"HWP": Mock(exists=lambda: True), "profile": Mock(side_effect=RuntimeError("unavailable")), "apply": Mock()}):
            with self.assertRaises(RuntimeError):
                main()
            main.__globals__["apply"].assert_called_once_with("0")
