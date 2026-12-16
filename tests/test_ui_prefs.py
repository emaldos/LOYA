import json,os,unittest
from unittest import mock
from _isolate import IsolatedData,ROOT
from Cores import common_db,settings_lock
from Cores.Bridge import api
from Cores.Bridge.ui_prefs_api import UiPrefsAPI
from Cores.Services import ui_prefs,work_export
from Cores.Update import health_check
NOTE_RECENT={"kind":"note","id":12,"title":"Recon notes","preview":"nmap results for the lab"}
class Case(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        self.path=health_check.settings_path()
        self.forget()
        common_db.set_locked(False)
    def tearDown(self):
        common_db.set_locked(False)
        self.forget()
        self.iso.stop()
    def forget(self):
        for name in ("_GOOD","_BAD"):getattr(settings_lock,name,{}).clear()
    def put(self,content):
        os.makedirs(os.path.dirname(self.path),exist_ok=True)
        with open(self.path,"wb") as handle:handle.write(content if isinstance(content,bytes) else json.dumps(content).encode("utf-8"))
    def raw(self):
        with open(self.path,"rb") as handle:return handle.read()
    def data(self):return json.loads(self.raw().decode("utf-8"))
class StoreTests(Case):
    def test_a_saved_preference_survives_a_new_read(self):
        self.assertFalse(ui_prefs.write("loya.pageTint",False))
        self.forget()
        self.assertEqual({"values":{"loya.pageTint":False},"withheld":[]},ui_prefs.read(["loya.pageTint"]))
        self.assertEqual(False,self.data()["ui_prefs"]["loya.pageTint"])
    def test_every_other_settings_key_is_kept(self):
        self.put({"security":{"app_lock_enabled":True},"theme_note":"kept","ui_prefs":{"loya.old.unknown":1}})
        ui_prefs.write("loya.notes.glossary",False)
        stored=self.data()
        self.assertEqual("kept",stored["theme_note"]);self.assertTrue(stored["security"]["app_lock_enabled"])
        self.assertEqual({"loya.old.unknown":1,"loya.notes.glossary":False},stored["ui_prefs"])
    def test_none_removes_a_preference(self):
        ui_prefs.write("loya.intel.utility","base64")
        self.assertIsNone(ui_prefs.write("loya.intel.utility",None))
        self.assertNotIn("loya.intel.utility",self.data()["ui_prefs"])
    def test_unknown_keys_are_refused(self):
        for key in ("loya.secret",None,7,"ui_prefs"):
            with self.subTest(key=key):
                with self.assertRaisesRegex(ValueError,"Unknown preference"):ui_prefs.write(key,True)
                with self.assertRaisesRegex(ValueError,"Unknown preference"):ui_prefs.write(key,None)
        self.assertFalse(os.path.exists(self.path))
    def test_values_are_checked(self):
        bad={"loya.pageTint":"off","loya.notes.glossary":1,"loya.intel.utility":"rm -rf /","loya.teamchat.drawerWidth":5000,"loya.palette.recent":"x","loya.intel.hardening":{"a":1},"loya.commandBuilder":["bash"]}
        for key,value in bad.items():
            with self.subTest(key=key):
                with self.assertRaises(ValueError):ui_prefs.write(key,value)
        self.assertFalse(os.path.exists(self.path))
    def test_lists_are_capped_and_cleaned(self):
        ticks=["check-"+str(index) for index in range(2500)]+["check-1","bad id",7]
        self.assertEqual(ticks[:2000],ui_prefs.write("loya.intel.hardening",ticks))
        self.assertEqual(["check-1","check-2"],ui_prefs.write("loya.intel.hardening",["check-1","check-1","bad id",None,"check-2"]))
        self.assertEqual(["base64","base64","hex"],ui_prefs.write("loya.intel.utility.recipe",["base64","base64","hex","<script>"]))
        self.assertEqual(50,len(ui_prefs.write("loya.intel.utility.recipe",["hex"]*80)))
        self.assertEqual({"shell":"bash","tool":"nmap"},ui_prefs.write("loya.commandBuilder",{"shell":"bash","tool":"nmap","extra":"x"}))
        self.assertEqual({"tool":"nmap"},ui_prefs.write("loya.commandBuilder",{"shell":"zsh -c evil","tool":"nmap"}))
        self.assertEqual(400,ui_prefs.write("loya.teamchat.drawerWidth",400.2))
    def test_recents_are_capped_short_and_typed(self):
        many=[dict(NOTE_RECENT,id=index) for index in range(40)]
        self.assertEqual(20,len(ui_prefs.write("loya.palette.recent",many)))
        long=ui_prefs.write("loya.palette.recent",[dict(NOTE_RECENT,title="a"*5000,preview="line\none\x00")])[0]
        self.assertEqual(ui_prefs.TEXT_MAX,len(long["title"]));self.assertEqual("line one",long["preview"])
        kept=ui_prefs.write("loya.palette.recent",[{"action":"nav-notes","title":"Go to Notes"},{"kind":"note"},{"id":3},{"kind":"note","id":True},{"kind":"bad kind","id":1},NOTE_RECENT,{"kind":"record","id":"p1","section":"ports","src":"","report_id":None,"title":"x","other":"dropped"}])
        self.assertEqual([{"action":"nav-notes","title":"Go to Notes"},NOTE_RECENT,{"kind":"record","id":"p1","section":"ports","title":"x"}],kept)
    def test_recents_never_keep_a_secret(self):
        secrets=["mysql -u root --password=Hunter2Hunter2","curl -u admin:S3cretPass http://10.0.0.5","token: ghp_"+"a"*36,"AKIA"+"B"*16,"https://bob:pa55word@intranet.lab/","-----BEGIN RSA PRIVATE KEY-----\nabc\n-----END RSA PRIVATE KEY-----"]
        entries=[dict(NOTE_RECENT,id=index,preview=text) for index,text in enumerate(secrets)]+[dict(NOTE_RECENT,id=99,title=secrets[0])]+[NOTE_RECENT]
        self.assertEqual([NOTE_RECENT],ui_prefs.write("loya.palette.recent",entries))
        self.assertNotIn("Hunter2",self.raw().decode("utf-8"))
        with mock.patch("Cores.Services.terminal_service.known_secret_values",return_value=["vault-value-77"]):
            self.assertEqual([],ui_prefs.write("loya.palette.recent",[dict(NOTE_RECENT,title="uses vault-value-77 here")]))
    def test_a_value_too_large_is_refused(self):
        with self.assertRaisesRegex(ValueError,"too large"):ui_prefs.write("loya.intel.hardening",["a"*119]*1000)
    def test_bad_stored_values_are_left_out_on_read(self):
        self.put({"ui_prefs":{"loya.pageTint":"yes","loya.notes.glossary":False,"loya.palette.recent":[{"kind":"note","id":1,"title":"password=abcdef123"},NOTE_RECENT],"loya.unknown":1}})
        self.assertEqual({"loya.notes.glossary":False,"loya.palette.recent":[NOTE_RECENT]},ui_prefs.read()["values"])
        self.put({"ui_prefs":["not","a","dict"]})
        self.assertEqual({},ui_prefs.read()["values"])
    def test_read_takes_a_key_or_a_list(self):
        ui_prefs.write("loya.pageTint",True);ui_prefs.write("loya.notes.glossary",False)
        self.assertEqual({"loya.pageTint":True},ui_prefs.read("loya.pageTint")["values"])
        self.assertEqual({"loya.notes.glossary":False},ui_prefs.read(["loya.notes.glossary","loya.nope",None])["values"])
        self.assertEqual({},ui_prefs.read(5)["values"])
    def test_a_damaged_settings_file_is_not_replaced(self):
        self.put(b'{"security":{"app_lock_enabled":true},"theme')
        before=self.raw()
        with mock.patch.object(settings_lock,"_sleep",lambda _seconds:None):
            with self.assertRaisesRegex(ValueError,"settings.json"):ui_prefs.write("loya.pageTint",False)
            self.assertEqual({"values":{},"withheld":[]},ui_prefs.read(["loya.pageTint"]))
        self.assertEqual(before,self.raw())
    def test_a_failed_write_is_reported(self):
        self.put({"theme_note":"kept"});before=self.raw()
        with mock.patch.object(settings_lock.os,"replace",side_effect=OSError("disk")):
            with self.assertRaisesRegex(ValueError,"could not be saved"):ui_prefs.write("loya.pageTint",False)
        self.assertEqual(before,self.raw())
class BridgeTests(Case):
    def test_set_is_refused_while_locked_and_get_withholds_private_keys(self):
        bridge=UiPrefsAPI()
        bridge.set("loya.palette.recent",[NOTE_RECENT]);bridge.set("loya.pageTint",False)
        common_db.set_locked(True)
        with self.assertRaisesRegex(ValueError,"locked"):bridge.set("loya.pageTint",True)
        result=bridge.get()
        self.assertEqual({"loya.pageTint":False},result["values"]);self.assertEqual(["loya.palette.recent"],result["withheld"])
        self.assertFalse(self.data()["ui_prefs"]["loya.pageTint"])
        common_db.set_locked(False)
        self.assertEqual([NOTE_RECENT],bridge.get(["loya.palette.recent"])["values"]["loya.palette.recent"])
        self.assertEqual({"key":"loya.pageTint","value":True},bridge.set("loya.pageTint",True))
    def test_the_namespace_is_wired_and_only_get_stays_open_while_locked(self):
        self.assertEqual({"get"},api._LOCK_OPEN["prefs"])
        with open(os.path.join(ROOT,"Cores","Bridge","api.py"),encoding="utf-8") as handle:source=handle.read()
        self.assertIn("self.prefs=UiPrefsAPI()",source)
    def test_no_preference_is_a_secret_name(self):
        for key in ui_prefs.SPECS:
            with self.subTest(key=key):self.assertIsNone(work_export._FORBIDDEN_KEY_RX.search(key.replace("loya.","")))
class PortableTests(Case):
    def test_only_appearance_switches_travel_in_a_work_export(self):
        settings={"ui_prefs":{"loya.pageTint":False,"loya.notes.glossary":True,"loya.palette.recent":[NOTE_RECENT],"loya.intel.hardening":["a"],"loya.commandBuilder":{"shell":"bash"},"loya.teamchat.drawerWidth":400}}
        self.assertEqual({"loya.pageTint":False,"loya.notes.glossary":True},work_export.portable_settings(settings)["ui_prefs"])
        self.assertEqual(set(ui_prefs.PORTABLE_KEYS),set(work_export.PORTABLE_SETTINGS["ui_prefs"]))
if __name__=="__main__":unittest.main()
