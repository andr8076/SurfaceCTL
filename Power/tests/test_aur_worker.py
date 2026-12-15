import runpy
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch, Mock
from subprocess import CompletedProcess

W=runpy.run_path(str(Path(__file__).resolve().parents[1]/"aur/aur_worker.py"),run_name="test_aur_worker")
G=W["build"].__globals__

class AURWorkerTests(unittest.TestCase):
    def test_groups_only_installed_newer(self):
        local={"foo":"1","bar":"1","same":"2","local":"5","foo-debug":"1"}
        metadata={n:{"Name":n,"Version":v,"PackageBase":b} for n,v,b in
                  (("foo","2","foo"),("bar","1","foo"),("same","2","same"),("uninstalled","3","other"))}
        with patch.dict(G,{"newer":lambda a,b:int(a)>int(b)}):
            self.assertEqual(set(W["candidates"](local,metadata)),{"foo"})
            self.assertEqual(set(W["candidates"](local,metadata)["foo"]),{"foo","bar"})
    def test_ignorepkg_excludes_group_and_debug(self):
        local={"gaze-bin":"1","gaze-bin-debug":"1","other":"1"}
        metadata={n:{"Name":n,"Version":"2","PackageBase":n} for n in ("gaze-bin","other")}
        with patch.dict(G,{"newer":lambda a,b:int(a)>int(b)}):
            for patterns in (["gaze*"],["gaze-bin"],["gaze-bin-debug"]):
                self.assertEqual(set(W["candidates"](local,metadata,patterns)),{"other"})
    def test_ignored_build_never_starts(self):
        install=Mock()
        with patch.dict(G,{"guard":Mock(),"ignored_patterns":lambda:["gaze*"],"install_deps":install}):
            self.assertEqual(W["build"]("gaze-bin",{"gaze-bin":{"Version":"2"}},{"gaze-bin":"1"}),[])
        install.assert_not_called()
    def test_no_shell_names(self):
        for n in ("-bad","../foo","foo;id","foo/bar","..","foo\nbar"):
            self.assertFalse(W["valid_name"](n),n)
        self.assertTrue(W["valid_name"]("google-chrome"))
    def test_dependency_metadata(self):
        self.assertEqual(W["deps_for"]({"foo":{"Depends":["glibc","foo>=2"],"MakeDepends":["git"]}}),["foo>=2","git","glibc"])
        with self.assertRaises(RuntimeError):W["deps_for"]({"foo":{"Depends":["--overwrite"]}})
    def test_missing_dependency_check(self):
        with patch.dict(G,{"subprocess":Mock(run=Mock(return_value=CompletedProcess([],127,"foo>=2\n","")))}):
            self.assertEqual(W["missing_deps"](["foo>=2"]),["foo>=2"])
    def test_missing_aur_dependency_is_deferred(self):
        fake=Mock(run=Mock(return_value=CompletedProcess([],1,"","not found")))
        install=Mock()
        with patch.dict(G,{"subprocess":fake,"missing_deps":lambda _:["foo>=2"],"run":install}):
            with self.assertRaisesRegex(RuntimeError,"Unavailable official dependency"):
                W["install_deps"]({"foo":{"Depends":["foo>=2"]}})
        install.assert_not_called()
    def test_artifact_copy(self):
        with TemporaryDirectory() as d:
            src=Path(d)/"src";dst=Path(d)/"dst";src.mkdir();dst.mkdir()
            (src/"foo-2-1-any.pkg.tar.zst").write_bytes(b"fixture")
            (src/"not-an-archive.txt").write_text("ignored")
            paths=W["copy_artifacts"](src,dst)
            self.assertEqual(len(paths),1)
            self.assertEqual(paths[0].read_bytes(),b"fixture")
    def test_symlink_rejected(self):
        with TemporaryDirectory() as d:
            root=Path(d);src=root/"src";dst=root/"dst";src.mkdir();dst.mkdir()
            (root/"secret").write_text("unrelated")
            (src/"foo-2-1-any.pkg.tar.zst").symlink_to(root/"secret")
            with self.assertRaises(OSError):W["copy_artifacts"](src,dst)
            self.assertFalse(list(dst.iterdir()))
    def test_archive_selection(self):
        paths=[Path("foo"),Path("foo-debug"),Path("unrelated")]
        rows={"foo":{"Version":"2"}}
        local={"foo":"1","foo-debug":"1","unrelated":"1"}
        with patch.dict(G,{"output":lambda *a: a[-1]+" 2","newer":lambda a,b:int(a)>int(b)}):
            self.assertEqual(set(W["select_archives"](paths,rows,local)),{"foo","foo-debug"})
    def test_wrong_version_rejected(self):
        with patch.dict(G,{"output":lambda *a:"foo 3","newer":lambda a,b:int(a)>int(b)}):
            with self.assertRaisesRegex(RuntimeError,"expected"):
                W["select_archives"]([Path("foo")],{"foo":{"Version":"2"}},{"foo":"1"})
    def test_missing_archive_rejected(self):
        with patch.dict(G,{"newer":lambda a,b:int(a)>int(b)}):
            with self.assertRaisesRegex(RuntimeError,"archive missing"):
                W["select_archives"]([],{"foo":{"Version":"2"}},{"foo":"1"})
    def test_sandbox_properties(self):
        run=Mock()
        with patch.dict(G,{"run":run}):
            W["sandbox"](Path("/tmp/job-a"),Path("/tmp/job-a/work"),"foo")
        args=run.call_args.args[0]
        for prop in ("User=surfacectl-aur","NoNewPrivileges=yes","ProtectHome=yes","ProtectSystem=strict","PrivateDevices=yes","RuntimeMaxSec=35min"):
            self.assertIn("--property="+prop,args)
        self.assertNotIn("sudo",args)
    def test_no_root_package_request_when_guard_fails(self):
        guard=Mock(side_effect=RuntimeError("AC power required"));install=Mock()
        with patch.dict(G,{"guard":guard,"install_deps":install}):
            with self.assertRaisesRegex(RuntimeError,"AC power"):
                W["build"]("foo",{"foo":{"Version":"2"}},{"foo":"1"})
        install.assert_not_called()


class AURBuildTests(unittest.TestCase):
    def test_declared_fingerprints(self):
        b=runpy.run_path(str(Path(__file__).resolve().parents[1]/"aur/aur_build.py"),run_name="test_aur_build")
        fp="A"*40
        self.assertEqual(b["declared_keys"]("pkgbase = foo\nvalidpgpkeys = "+fp+"\nvalidpgpkeys = "+fp.lower()),[fp])
        with self.assertRaises(RuntimeError):b["declared_keys"]("validpgpkeys = 12345678")
