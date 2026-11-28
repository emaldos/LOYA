import unittest
from unittest import mock
from _isolate import ROOT
import RunNote
class LauncherArgTests(unittest.TestCase):
    # --version and --help used to be ignored, so they started the app instead of answering.
    def test_informational_flags_are_recognised(self):
        self.assertTrue(RunNote._parse_args(["--version"])["version"])
        self.assertTrue(RunNote._parse_args(["-V"])["version"])
        self.assertTrue(RunNote._parse_args(["--help"])["help"])
        self.assertTrue(RunNote._parse_args(["-h"])["help"])
    def test_existing_flags_still_work(self):
        a=RunNote._parse_args(["--skip-update","--verbose","--recovery","--reason","broken update"])
        self.assertTrue(a["skip_update"]);self.assertTrue(a["verbose"]);self.assertTrue(a["force_recovery"])
        self.assertEqual("broken update",a["recovery_reason"])
        self.assertFalse(a["version"]);self.assertFalse(a["help"]);self.assertEqual([],a["unknown"])
    def test_unknown_flags_are_collected_not_fatal(self):
        self.assertEqual(["--bogus"],RunNote._parse_args(["--bogus","--verbose"])["unknown"])
    def test_usage_lists_every_option(self):
        for opt in ("--skip-update","--verbose","--recovery","--reason","--wait-pid","--version","--help"):
            self.assertIn(opt,RunNote._USAGE)
    def test_wait_pid_is_parsed(self):
        self.assertEqual(4321,RunNote._parse_args(["--skip-update","--wait-pid","4321"])["wait_pid"])
        self.assertEqual(0,RunNote._parse_args(["--verbose"])["wait_pid"])
        self.assertEqual(["--wait-pid abc"],RunNote._parse_args(["--wait-pid","abc"])["unknown"])
    def test_wait_for_previous_app_returns_once_it_closed(self):
        answers=iter([True,True,False,False,False,False])
        with mock.patch.object(RunNote,"_process_alive",lambda pid:next(answers)),mock.patch.object(RunNote,"_check_already_running",lambda:(False,0)),mock.patch.object(RunNote.time,"sleep",lambda seconds:None):
            self.assertTrue(RunNote._wait_for_previous_app(99,timeout=5))
    def test_wait_also_covers_the_venv_stub_in_the_pid_file(self):
        answers=iter([(True,7),(True,7),(False,0),(False,0)])
        with mock.patch.object(RunNote,"_process_alive",lambda pid:False),mock.patch.object(RunNote,"_check_already_running",lambda:next(answers)),mock.patch.object(RunNote.time,"sleep",lambda seconds:None):
            self.assertTrue(RunNote._wait_for_previous_app(99,timeout=5))
    def test_wait_for_previous_app_gives_up_after_the_timeout(self):
        with mock.patch.object(RunNote,"_process_alive",lambda pid:True):
            self.assertFalse(RunNote._wait_for_previous_app(99,timeout=0))
    def test_any_live_process_counts_not_only_venv_images(self):
        alive=RunNote._process_alive(RunNote.os.getpid())
        self.assertTrue(alive)
if __name__=="__main__":unittest.main()
