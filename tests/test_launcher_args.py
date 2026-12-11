import unittest
from unittest import mock
from _isolate import ROOT
import RunLOYA
class LauncherArgTests(unittest.TestCase):
    # --version and --help used to be ignored, so they started the app instead of answering.
    def test_informational_flags_are_recognised(self):
        self.assertTrue(RunLOYA._parse_args(["--version"])["version"])
        self.assertTrue(RunLOYA._parse_args(["-V"])["version"])
        self.assertTrue(RunLOYA._parse_args(["--help"])["help"])
        self.assertTrue(RunLOYA._parse_args(["-h"])["help"])
    def test_existing_flags_still_work(self):
        a=RunLOYA._parse_args(["--skip-update","--verbose","--recovery","--reason","broken update"])
        self.assertTrue(a["skip_update"]);self.assertTrue(a["verbose"]);self.assertTrue(a["force_recovery"])
        self.assertEqual("broken update",a["recovery_reason"])
        self.assertFalse(a["version"]);self.assertFalse(a["help"]);self.assertEqual([],a["unknown"])
    def test_unknown_flags_are_collected_not_fatal(self):
        self.assertEqual(["--bogus"],RunLOYA._parse_args(["--bogus","--verbose"])["unknown"])
    def test_usage_lists_every_option(self):
        for opt in ("--skip-update","--verbose","--recovery","--reason","--wait-pid","--version","--help"):
            self.assertIn(opt,RunLOYA._USAGE)
    def test_wait_pid_is_parsed(self):
        self.assertEqual(4321,RunLOYA._parse_args(["--skip-update","--wait-pid","4321"])["wait_pid"])
        self.assertEqual(0,RunLOYA._parse_args(["--verbose"])["wait_pid"])
        self.assertEqual(["--wait-pid abc"],RunLOYA._parse_args(["--wait-pid","abc"])["unknown"])
    def test_wait_for_previous_app_returns_once_it_closed(self):
        answers=iter([True,True,False,False,False,False])
        with mock.patch.object(RunLOYA,"_process_alive",lambda pid:next(answers)),mock.patch.object(RunLOYA,"_check_already_running",lambda:(False,0)),mock.patch.object(RunLOYA.time,"sleep",lambda seconds:None):
            self.assertTrue(RunLOYA._wait_for_previous_app(99,timeout=5))
    def test_wait_also_covers_the_venv_stub_in_the_pid_file(self):
        answers=iter([(True,7),(True,7),(False,0),(False,0)])
        with mock.patch.object(RunLOYA,"_process_alive",lambda pid:False),mock.patch.object(RunLOYA,"_check_already_running",lambda:next(answers)),mock.patch.object(RunLOYA.time,"sleep",lambda seconds:None):
            self.assertTrue(RunLOYA._wait_for_previous_app(99,timeout=5))
    def test_wait_for_previous_app_gives_up_after_the_timeout(self):
        with mock.patch.object(RunLOYA,"_process_alive",lambda pid:True):
            self.assertFalse(RunLOYA._wait_for_previous_app(99,timeout=0))
    def test_any_live_process_counts_not_only_venv_images(self):
        alive=RunLOYA._process_alive(RunLOYA.os.getpid())
        self.assertTrue(alive)
class InstallCliTests(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.home=tempfile.mkdtemp(prefix="loya_cli_home_")
        self.posix=mock.patch.object(RunLOYA,"_is_win",lambda:False);self.posix.start()
        self.shell=mock.patch.dict(RunLOYA.os.environ,{"SHELL":"/usr/bin/zsh"});self.shell.start()
        probe=RunLOYA.Path(self.home)/"Case";probe.write_text("x",encoding="utf-8")
        self.case_sensitive=not (RunLOYA.Path(self.home)/"case").exists();probe.unlink()
    def tearDown(self):
        import shutil
        self.shell.stop();self.posix.stop();shutil.rmtree(self.home,ignore_errors=True)
    def bin(self,name):
        return RunLOYA.Path(self.home)/".local"/"bin"/name
    def test_flags_are_parsed_and_documented(self):
        self.assertTrue(RunLOYA._parse_args(["-ic"])["install_cli"])
        self.assertTrue(RunLOYA._parse_args(["--install-cli"])["install_cli"])
        self.assertTrue(RunLOYA._parse_args(["--uninstall-cli"])["uninstall_cli"])
        for opt in ("--install-cli","-ic","--uninstall-cli"):self.assertIn(opt,RunLOYA._USAGE)
    def test_install_writes_both_commands_and_the_path_line_once(self):
        ok,lines=RunLOYA.install_cli(self.home,path_env="/usr/bin")
        self.assertTrue(ok,lines)
        script=self.bin("loya").read_text(encoding="utf-8")
        self.assertTrue(script.startswith("#!/bin/sh\n"));self.assertIn(RunLOYA.CLI_MARKER,script);self.assertIn('"$@"',script)
        self.assertEqual(script,self.bin("LOYA").read_text(encoding="utf-8"))
        rc=RunLOYA.Path(self.home)/".zshrc"
        RunLOYA.install_cli(self.home,path_env="/usr/bin")
        self.assertEqual(1,rc.read_text(encoding="utf-8").count(RunLOYA.CLI_PATH_LINE))
    def test_existing_foreign_command_is_never_overwritten(self):
        self.bin("loya").parent.mkdir(parents=True)
        self.bin("loya").write_text("#!/bin/sh\necho mine\n",encoding="utf-8")
        ok,lines=RunLOYA.install_cli(self.home,path_env="/usr/bin")
        self.assertFalse(ok)
        self.assertEqual("#!/bin/sh\necho mine\n",self.bin("loya").read_text(encoding="utf-8"))
        if self.case_sensitive:self.assertFalse(self.bin("LOYA").exists())
    def test_paths_with_spaces_are_quoted(self):
        with mock.patch.object(RunLOYA,"_abs",lambda *parts:RunLOYA.os.path.join("/opt/my apps/LOYA's",*parts)):
            script=RunLOYA._cli_script()
        self.assertIn("cd '/opt/my apps/LOYA'\"'\"'s'",script)
    def test_uninstall_removes_only_ours(self):
        if not self.case_sensitive:self.skipTest("loya and LOYA are one file on this file system")
        RunLOYA.install_cli(self.home,path_env=str(self.bin("")))
        self.bin("LOYA").write_text("#!/bin/sh\necho mine\n",encoding="utf-8")
        ok,lines=RunLOYA.uninstall_cli(self.home)
        self.assertTrue(ok)
        self.assertFalse(self.bin("loya").exists());self.assertTrue(self.bin("LOYA").exists())
if __name__=="__main__":unittest.main()
