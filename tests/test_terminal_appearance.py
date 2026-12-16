import unittest
from _isolate import IsolatedData
from Cores.Services import terminal_service as terminal
class TerminalAppearanceTests(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData()
        self.isolated.start()
    def tearDown(self):
        self.isolated.stop()
    def test_defaults_follow_the_app(self):
        self.assertEqual({"font_family":"app","line_height":145,"cursor_style":"block","color_scheme":"app"},terminal.get_settings()["appearance"])
    def test_every_choice_round_trips(self):
        for font in terminal.APPEARANCE_FONTS:
            for cursor in terminal.APPEARANCE_CURSORS:
                for scheme in terminal.APPEARANCE_SCHEMES:
                    saved=terminal.set_panel_layout({"appearance":{"font_family":font,"cursor_style":cursor,"color_scheme":scheme,"line_height":160}})["appearance"]
                    self.assertEqual({"font_family":font,"line_height":160,"cursor_style":cursor,"color_scheme":scheme},saved)
        self.assertEqual("phosphor",terminal.get_settings()["appearance"]["color_scheme"])
    def test_unknown_values_are_ignored(self):
        terminal.set_panel_layout({"appearance":{"font_family":"consolas","cursor_style":"bar","color_scheme":"paper"}})
        saved=terminal.set_panel_layout({"appearance":{"font_family":"https://fonts.example/x.woff2","cursor_style":"beam","color_scheme":"<script>"}})["appearance"]
        self.assertEqual({"font_family":"consolas","line_height":145,"cursor_style":"bar","color_scheme":"paper"},saved)
    def test_line_height_is_clamped(self):
        self.assertEqual(100,terminal.set_panel_layout({"appearance":{"line_height":10}})["appearance"]["line_height"])
        self.assertEqual(200,terminal.set_panel_layout({"appearance":{"line_height":999}})["appearance"]["line_height"])
        self.assertEqual(145,terminal.set_panel_layout({"appearance":{"line_height":"tall"}})["appearance"]["line_height"])
    def test_partial_update_keeps_the_rest(self):
        terminal.set_panel_layout({"font_size":15,"appearance":{"font_family":"dejavu","color_scheme":"midnight"}})
        settings=terminal.set_panel_layout({"appearance":{"cursor_style":"underline"}})
        self.assertEqual({"font_family":"dejavu","line_height":145,"cursor_style":"underline","color_scheme":"midnight"},settings["appearance"])
        self.assertEqual(15,settings["font_size"])
    def test_other_layout_saves_leave_it_alone(self):
        terminal.set_panel_layout({"appearance":{"color_scheme":"solarized"}})
        terminal.set_panel_layout({"width":500,"font_size":14})
        terminal.set_panel_layout({"appearance":"solarized"})
        self.assertEqual("solarized",terminal.get_settings()["appearance"]["color_scheme"])
    def test_a_damaged_stored_value_falls_back(self):
        with terminal._settings_lock:
            data=terminal._load_settings()
            extensions=terminal._extensions(data)
            extensions["terminal_appearance"]=["not","a","dict"]
            data["extensions"]=extensions
            terminal._write_settings(data)
        self.assertEqual("app",terminal.get_settings()["appearance"]["font_family"])
if __name__=="__main__":unittest.main()
