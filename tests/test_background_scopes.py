import json,os,shutil,tempfile,unittest
from unittest import mock
from _isolate import ROOT
from Cores.Theme import tokens
try:
    from Cores.Bridge import api
except Exception:
    api=None
class BackgroundScopeTests(unittest.TestCase):
    def setUp(self):
        self.dir=tempfile.mkdtemp(prefix="loya_background_scope_")
        self._paths=(tokens.SETTINGS_PATH,tokens.BOOT_JS_PATH)
        tokens.SETTINGS_PATH=os.path.join(self.dir,"settings.json")
        tokens.BOOT_JS_PATH=os.path.join(self.dir,"appearance-boot.js")
    def tearDown(self):
        tokens.SETTINGS_PATH,tokens.BOOT_JS_PATH=self._paths
        shutil.rmtree(self.dir,ignore_errors=True)
    def _write(self,d):
        with open(tokens.SETTINGS_PATH,"w",encoding="utf-8") as f:json.dump(d,f)
    def _read(self):
        with open(tokens.SETTINGS_PATH,encoding="utf-8") as f:return json.load(f)
    def test_nothing_is_pinned_by_default(self):
        self.assertEqual({},tokens.background_scopes())
        self._write({"appearance":{"background":{"style":"grid"}}})
        self.assertEqual({},tokens.background_scopes())
    def test_a_workspace_and_a_project_pin_their_own_style_and_tint(self):
        self.assertTrue(tokens.set_background_scope("workspace","default",{"style":"Aurora","tint":"#3B82F6"}))
        self.assertTrue(tokens.set_background_scope("project","pj_0123456789abcdef",{"style":"grid","tint":"#ef4444"}))
        expected={"workspace:default":{"style":"aurora","tint":"#3b82f6"},"project:pj_0123456789abcdef":{"style":"grid","tint":"#ef4444"}}
        self.assertEqual(expected,tokens.background_scopes())
        self.assertEqual(expected,self._read()["appearance"]["background_scopes"])
    def test_a_pin_may_hold_only_a_style_or_only_a_tint(self):
        self.assertTrue(tokens.set_background_scope("workspace","lab",{"style":"matrix"}))
        self.assertTrue(tokens.set_background_scope("project","pj_1",{"tint":"#22c55e","style":""}))
        self.assertEqual({"workspace:lab":{"style":"matrix","tint":""},"project:pj_1":{"style":"","tint":"#22c55e"}},tokens.background_scopes())
    def test_the_global_background_and_the_boot_script_are_untouched(self):
        self.assertTrue(tokens.set_background({"style":"constellation","intensity":40}))
        with open(tokens.BOOT_JS_PATH,encoding="utf-8") as f:before=f.read()
        self.assertTrue(tokens.set_background_scope("workspace","default",{"style":"grid","tint":"#ef4444"}))
        with open(tokens.BOOT_JS_PATH,encoding="utf-8") as f:self.assertEqual(before,f.read())
        self.assertEqual("constellation",tokens.current_background()["style"])
        self.assertEqual(40,self._read()["appearance"]["background"]["intensity"])
    def test_clearing_a_pin_removes_it_and_the_empty_map(self):
        tokens.set_background_scope("workspace","default",{"style":"grid"})
        tokens.set_background_scope("project","pj_1",{"style":"noise"})
        self.assertTrue(tokens.set_background_scope("workspace","default",None))
        self.assertEqual({"project:pj_1":{"style":"noise","tint":""}},tokens.background_scopes())
        self.assertTrue(tokens.set_background_scope("project","pj_1",{"style":"","tint":""}))
        self.assertEqual({},tokens.background_scopes())
        self.assertNotIn("background_scopes",self._read()["appearance"])
        self.assertTrue(tokens.set_background_scope("project","never_pinned",None))
    def test_bad_values_are_refused_and_change_nothing(self):
        tokens.set_background_scope("workspace","default",{"style":"grid","tint":"#ef4444"})
        before=self._read()
        for kind,scope_id,value in (("team","default",{"style":"grid"}),("workspace","",{"style":"grid"}),("workspace","a b",{"style":"grid"}),("workspace","../x",{"style":"grid"}),("workspace","x"*81,{"style":"grid"}),("workspace",True,{"style":"grid"}),("workspace",None,{"style":"grid"}),("workspace","default",{"style":"plasma"}),("workspace","default",{"style":7}),("workspace","default",{"tint":"red"}),("workspace","default",{"tint":"#ef44"}),("workspace","default",{"tint":"#ef4444;x"}),("workspace","default","grid"),("workspace","default",["grid"])):
            self.assertFalse(tokens.set_background_scope(kind,scope_id,value),(kind,scope_id,value))
        self.assertEqual(before,self._read())
    def test_a_damaged_file_reads_as_clean_pins(self):
        self._write({"appearance":{"background_scopes":{"workspace:default":{"style":"grid","tint":"#EF4444","extra":1},"workspace:bad id":{"style":"grid"},"team:x":{"style":"grid"},"project:pj_1":{"style":"plasma","tint":"oops"},"project:pj_2":"grid",7:{"style":"grid"}}}})
        self.assertEqual({"workspace:default":{"style":"grid","tint":"#ef4444"}},tokens.background_scopes())
        self._write({"appearance":{"background_scopes":["grid"]}})
        self.assertEqual({},tokens.background_scopes())
    def test_the_number_of_pins_is_bounded(self):
        self._write({"appearance":{"background_scopes":{f"project:pj_{index}":{"style":"grid","tint":""} for index in range(tokens.BACKGROUND_SCOPE_LIMIT)}}})
        self.assertFalse(tokens.set_background_scope("project","one_more",{"style":"grid"}))
        self.assertTrue(tokens.set_background_scope("project","pj_0",{"style":"noise"}))
        self.assertTrue(tokens.set_background_scope("project","pj_1",None))
        self.assertTrue(tokens.set_background_scope("project","one_more",{"style":"grid"}))
        self.assertEqual(tokens.BACKGROUND_SCOPE_LIMIT,len(tokens.background_scopes()))
    @unittest.skipIf(api is None,"bridge not importable here")
    def test_the_bridge_saves_reads_and_refuses(self):
        theme=api.ThemeAPI()
        with mock.patch.object(api._common_db,"is_locked",return_value=False):
            self.assertEqual({},theme.background_scopes()["scopes"])
            self.assertEqual(["workspace","project"],theme.background_scopes()["kinds"])
            saved=theme.set_background_scope("project","pj_1",{"style":"grid","tint":"#ef4444"})
            self.assertEqual({"project:pj_1":{"style":"grid","tint":"#ef4444"}},saved["scopes"])
            with self.assertRaises(ValueError):theme.set_background_scope("project","pj_1",{"style":"plasma"})
            self.assertEqual({},theme.set_background_scope("project","pj_1")["scopes"])
    @unittest.skipIf(api is None,"bridge not importable here")
    def test_the_pins_are_closed_while_the_app_is_locked(self):
        theme=api.ThemeAPI()
        tokens.set_background_scope("project","pj_1",{"style":"grid"})
        with mock.patch.object(api._common_db,"is_locked",return_value=True):
            with self.assertRaises(ValueError):theme.background_scopes()
            with self.assertRaises(ValueError):theme.set_background_scope("project","pj_1",{"style":"noise"})
            with self.assertRaises(ValueError):theme.set_background_scope("project","pj_1")
        self.assertEqual({"project:pj_1":{"style":"grid","tint":""}},tokens.background_scopes())
if __name__=="__main__":
    unittest.main()
