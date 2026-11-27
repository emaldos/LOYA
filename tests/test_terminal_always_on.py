import json,os,unittest
from unittest import mock
from _isolate import IsolatedData
from Cores.Services import terminal_service as terminal
class TerminalAlwaysOnTests(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData()
        self.isolated.start()
    def tearDown(self):
        self.isolated.stop()
    def store_extensions(self,extensions):
        path=terminal._settings_path()
        os.makedirs(os.path.dirname(path),exist_ok=True)
        with open(path,"w",encoding="utf-8") as handle:json.dump({"extensions":extensions},handle)
    def stored_extensions(self):
        with open(terminal._settings_path(),encoding="utf-8") as handle:return json.load(handle).get("extensions",{})
    def test_enabled_without_any_stored_setting(self):
        self.assertTrue(terminal.get_settings()["enabled"])
    def test_an_old_off_switch_is_ignored(self):
        self.store_extensions({"terminal_enabled":False})
        self.assertTrue(terminal.get_settings()["enabled"])
    def test_set_enabled_cannot_turn_it_off_and_drops_the_old_key(self):
        self.store_extensions({"terminal_enabled":False,"terminal_font_size":14})
        self.assertTrue(terminal.set_enabled(False)["enabled"])
        stored=self.stored_extensions()
        self.assertNotIn("terminal_enabled",stored)
        self.assertEqual(14,stored["terminal_font_size"])
    def test_any_terminal_settings_write_drops_the_old_key(self):
        self.store_extensions({"terminal_enabled":False})
        terminal.set_run_behaviour({"confirm_multiline_paste":False})
        stored=self.stored_extensions()
        self.assertNotIn("terminal_enabled",stored)
        self.assertFalse(stored["terminal_confirm_multiline_paste"])
    def test_set_enabled_without_an_old_key_writes_nothing(self):
        self.store_extensions({"terminal_font_size":14})
        with mock.patch.object(terminal,"_write_settings") as write_settings:
            self.assertTrue(terminal.set_enabled(True)["enabled"])
        write_settings.assert_not_called()
if __name__=="__main__":
    unittest.main()
