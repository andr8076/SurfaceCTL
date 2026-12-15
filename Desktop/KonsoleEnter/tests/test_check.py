import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("check", Path(__file__).resolve().parents[1]/"check.py")
c = importlib.util.module_from_spec(spec)
spec.loader.exec_module(c)

class CheckTests(unittest.TestCase):
    def setUp(self):
        self.plugin = Path("/plugin.so")
        self.receipt = {"package":"konsole 26.12.0-1","version":"26.12.0",
                        "plugin":"plugin-hash","libraries":{
                        "/usr/lib/libkonsoleapp.so.26.12.0":"app-hash",
                        "/usr/lib/libkonsoleprivate.so.26.12.0":"private-hash"}}
        self.hashes = {str(self.plugin):self.receipt["plugin"],**self.receipt["libraries"]}

    def test_exact_abi(self):
        with patch.object(c.subprocess,"check_output",return_value=self.receipt["package"]),patch.object(c,"digest",side_effect=lambda p:self.hashes[str(p)]):
            c.check(self.plugin,self.receipt)

    def test_updated_package(self):
        with patch.object(c.subprocess,"check_output",return_value="konsole 26.12.0-2"):
            with self.assertRaisesRegex(RuntimeError,"package version"):
                c.check(self.plugin,self.receipt)

    def test_rebuilt_library(self):
        self.hashes["/usr/lib/libkonsoleprivate.so.26.12.0"]="different"
        with patch.object(c.subprocess,"check_output",return_value=self.receipt["package"]),patch.object(c,"digest",side_effect=lambda p:self.hashes[str(p)]):
            with self.assertRaisesRegex(RuntimeError,"library changed"):
                c.check(self.plugin,self.receipt)

    def test_changed_plugin(self):
        self.hashes[str(self.plugin)]="different"
        with patch.object(c.subprocess,"check_output",return_value=self.receipt["package"]),patch.object(c,"digest",side_effect=lambda p:self.hashes[str(p)]):
            with self.assertRaisesRegex(RuntimeError,"plugin checksum"):
                c.check(self.plugin,self.receipt)
