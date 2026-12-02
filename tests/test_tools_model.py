import json,unittest
from _isolate import ROOT
from Cores.Services.tools import catalog,model,registry
def base(**changes):
    record={"name":"My tool","alias":"mytool","kind":"cli","target":"kali","binary":"mytool","arguments":"-v {IPv4}","category":"custom"}
    record.update(changes)
    return record
def fields(errors):return [error["field"] for error in errors]
class AliasTests(unittest.TestCase):
    def test_alias_is_lowercased_and_checked(self):
        record,errors=model.normalize_record(base(alias="@My.Tool_2"))
        self.assertEqual(([],"my.tool_2"),(errors,record["alias"]))
        for bad in ("","-x","a b","x"*33,"x;y","\u00e9t\u00e9"):
            with self.subTest(alias=bad):self.assertIn("alias",fields(model.normalize_record(base(alias=bad))[1]))
    def test_reserved_aliases_are_refused(self):
        for alias in sorted(model.RESERVED_ALIASES):
            with self.subTest(alias=alias):
                errors=model.normalize_record(base(alias=alias))[1]
                self.assertIn("alias",fields(errors))
                self.assertIn("reserved",errors[0]["message"])
        self.assertTrue({"echo","rem","set","call","if","for","goto","cls","exit","cd","start","help","loya","tools","all"}<=model.RESERVED_ALIASES)
class BinaryTests(unittest.TestCase):
    def test_kali_binary_rules(self):
        for good in ("nmap","theHarvester","aircrack-ng","python3.11","g++","/usr/bin/nmap","/opt/my tool/run"):
            with self.subTest(binary=good):self.assertEqual([],model.normalize_record(base(binary=good))[1])
        for bad in ("","-rf","nmap;id","$(id)","a b","/usr/../bin/sh","usr/bin/nmap","/x\nid","/"+"a"*300,"C:\\Tools\\x.exe"):
            with self.subTest(binary=bad):self.assertIn("binary",fields(model.normalize_record(base(binary=bad))[1]))
    def test_windows_binary_rules(self):
        for good,kind in (("putty","gui"),("putty.exe","gui"),("C:\\Tools\\putty.exe","gui"),("C:\\Tools\\run.cmd","cli"),("ipconfig","cli")):
            with self.subTest(binary=good):self.assertEqual([],model.normalize_record(base(target="windows",kind=kind,binary=good,working_dir=""))[1])
        for bad in ("run.bat","tool.cmd","x.ps1","x.vbs","x.js","link.lnk","C:\\Tools\\run.bat","C:\\Tools\\putty","C:\\Tools\\..\\x.exe","C:\\100%\\x.exe","/usr/bin/x"):
            with self.subTest(binary=bad):self.assertIn("binary",fields(model.normalize_record(base(target="windows",kind="gui",binary=bad))[1]))
    def test_windows_target_is_refused_on_linux(self):
        self.assertIn("target",fields(model.normalize_record(base(target="windows",binary="putty"),platform="linux")[1]))
        self.assertEqual([],model.normalize_record(base(target="windows",binary="putty"),platform="windows")[1])
    def test_working_folder_rules(self):
        for good,target in (("","kali"),("~","kali"),("~/work","kali"),("/home/kali","kali"),("~","windows"),("D:\\Work","windows")):
            with self.subTest(folder=good):self.assertEqual([],model.normalize_record(base(target=target,binary="tool",working_dir=good))[1])
        for bad,target in (("work","kali"),("C:\\Work","kali"),("/home/kali","windows"),("relative","windows")):
            with self.subTest(folder=bad):self.assertIn("working_dir",fields(model.normalize_record(base(target=target,binary="tool",working_dir=bad))[1]))
class FieldTests(unittest.TestCase):
    def test_arguments_must_be_one_line(self):
        for bad in ("-a\n-b","-a\r-b","-a\x00"):
            with self.subTest(arguments=repr(bad)):self.assertIn("arguments",fields(model.normalize_record(base(arguments=bad))[1]))
        self.assertIn("arguments",fields(model.normalize_record(base(arguments="x"*2001))[1]))
    def test_docs_url_scheme(self):
        for good in ("","https://www.kali.org/tools/nmap/","http://example.test/x"):
            with self.subTest(url=good):self.assertEqual([],model.normalize_record(base(docs_url=good))[1])
        for bad in ("javascript:alert(1)","ftp://x.test/","file:///etc/passwd","https://a b","https://"+"a"*300):
            with self.subTest(url=bad):self.assertIn("docs_url",fields(model.normalize_record(base(docs_url=bad))[1]))
    def test_unknown_kind_target_source_category_and_icon_are_refused(self):
        for field,value in (("kind","tui"),("target","mac"),("source","cloud"),("category","nope"),("icon","rocket"),("terminal_mode","raw")):
            with self.subTest(field=field):self.assertIn(field,fields(model.normalize_record(base(**{field:value}))[1]))
        self.assertIn("source",fields(model.normalize_record(base(source="plugin"))[1]))
    def test_defaults_and_view_keys(self):
        record,errors=model.normalize_record(base(installed=True,available=False,shell_id="cmd",builtin=True,extra={"keep":1}))
        self.assertEqual([],errors)
        self.assertTrue(model.USER_ID_RX.match(record["id"]))
        self.assertEqual(("user",1,"line",False,"wrench",None,{"keep":1}),(record["source"],record["schema"],record["terminal_mode"],record["favorite"],record["icon"],record["integration"],record["extra"]))
        for key in model.VIEW_KEYS:self.assertNotIn(key,record)
    def test_existing_record_keeps_id_source_and_protected_fields(self):
        existing,_errors=model.normalize_record(base(extra="old"))
        existing["revision"]=4
        record,errors=model.normalize_record({"id":"t_000000000000","source":"builtin","schema":9,"revision":1,"name":"Renamed"},existing)
        self.assertEqual([],errors)
        self.assertEqual((existing["id"],"user",1,4,"Renamed","old"),(record["id"],record["source"],record["schema"],record["revision"],record["name"],record["extra"]))
class HotkeyTests(unittest.TestCase):
    def test_canonical_forms(self):
        for given,expected in (("alt+shift+n","Alt+Shift+N"),("Shift + Alt + n","Alt+Shift+N"),("control+alt+7","Ctrl+Alt+7"),("shift+ctrl+alt+f5","Ctrl+Alt+Shift+F5"),("F5","F5"),("shift+f12","Shift+F12"),("alt+up","Alt+ArrowUp"),("ctrl+space","Ctrl+Space"),("",""),("  ","")):
            with self.subTest(given=given):self.assertEqual(expected,model.normalize_hotkey(given))
    def test_refused_forms(self):
        for bad in ("N","Shift+N","Meta+N","Win+Alt+N","Ctrl+Alt","Alt+N+M","Alt+;","Ctrl+F13","Alt+Plus","Shift"):
            with self.subTest(combo=bad):
                with self.assertRaises(ValueError):model.normalize_hotkey(bad)
    def test_hotkey_errors_map_to_the_field(self):
        self.assertIn("hotkey",fields(model.normalize_record(base(hotkey="Shift+N"))[1]))
        self.assertEqual("Alt+Shift+M",model.normalize_record(base(hotkey="alt+shift+m"))[0]["hotkey"])
class IntegrationTests(unittest.TestCase):
    def test_integration_is_kept(self):
        slot={"key":"owner.parser","version":2,"config":{"mode":"xml","depth":[1,2]}}
        record,errors=model.normalize_record(base(integration=slot))
        self.assertEqual(([],slot),(errors,record["integration"]))
        again,errors=model.normalize_record({"name":"Other"},record)
        self.assertEqual(([],slot),(errors,again["integration"]))
    def test_integration_size_cap_and_shape(self):
        big={"key":"owner.parser","version":1,"config":{"data":"x"*model.INTEGRATION_MAX_BYTES}}
        for bad in (big,"text",["x"],{"version":1},{"key":"k","version":0},{"key":"k","version":1,"config":[]}):
            with self.subTest(value=str(bad)[:40]):self.assertIn("integration",fields(model.normalize_record(base(integration=bad))[1]))
        self.assertEqual(["nmap"],[entry["key"] for entry in registry.list_integrations()])
    def test_before_launch_returns_the_plan_without_an_integration(self):
        plan={"line":"nmap"}
        self.assertIs(plan,registry.before_launch({"integration":None},plan))
        self.assertIs(plan,registry.before_launch({"integration":{"key":"none.registered","version":1}},plan))
        registry.register("test.hook",{"before_launch":lambda view,current:dict(current,line="changed")})
        try:self.assertEqual("changed",registry.before_launch({"integration":{"key":"test.hook","version":1}},plan)["line"])
        finally:registry.unregister("test.hook")
class LibraryTests(unittest.TestCase):
    def test_migrate_old_library(self):
        library,read_only=model.migrate({"tools":[{"id":"t_aaaaaaaaaaaa","name":"x"}],"settings":{"confirm_mode":"bogus"},"future":{"a":1}})
        self.assertFalse(read_only)
        self.assertEqual((model.LIBRARY_FORMAT,model.LIBRARY_VERSION,1,"risky",{"a":1}),(library["format"],library["version"],library["tools"][0]["schema"],library["settings"]["confirm_mode"],library["future"]))
        self.assertEqual((model.empty_library(),False),model.migrate(None))
    def test_newer_version_is_read_only_and_untouched(self):
        library,read_only=model.migrate({"format":"loya-tools","version":model.LIBRARY_VERSION+1,"tools":[],"new_field":True})
        self.assertTrue(read_only)
        self.assertEqual((model.LIBRARY_VERSION+1,True),(library["version"],library["new_field"]))
    def test_settings(self):
        settings=model.normalize_settings({"hotkeys_enabled":False,"confirm_mode":"never","other":1},model.DEFAULT_SETTINGS)
        self.assertEqual({"hotkeys_enabled":False,"confirm_mode":"never","show_hidden":False},settings)
        with self.assertRaises(ValueError):model.normalize_settings({"confirm_mode":"sometimes"},settings)
    def test_check_unique(self):
        records=[{"id":"a","name":"A","alias":"x","hotkey":"Alt+Shift+N"},{"id":"b","name":"B","alias":"X","hotkey":"Alt+Shift+N"},{"id":"c","name":"C","alias":"y","hotkey":""},{"id":"d","name":"D","alias":"z","hotkey":""}]
        problems=model.check_unique(records)
        self.assertEqual({("alias","a"),("alias","b"),("hotkey","a"),("hotkey","b")},{(problem["field"],problem["id"]) for problem in problems})
        self.assertIn("used by A",next(problem for problem in problems if problem["id"]=="b" and problem["field"]=="hotkey")["message"])
class CatalogTests(unittest.TestCase):
    def test_catalog_is_valid_and_complete(self):
        tools=catalog.builtin_tools()
        self.assertEqual(40,len(tools))
        with open(catalog.BUILTIN_FILE,encoding="utf-8") as handle:self.assertEqual(catalog.CATALOG_VERSION,json.load(handle)["catalog_version"])
        for tool in tools:
            with self.subTest(tool=tool["id"]):
                self.assertEqual(("builtin","kali","",model.CATEGORY_ICONS[tool["category"]]),(tool["source"],tool["target"],tool["hotkey"],tool["icon"]))
                self.assertEqual("https://www.kali.org/tools/%s/"%tool["package"],tool["docs_url"])
                self.assertTrue(tool["description"])
                self.assertNotRegex(tool["description"],"[\u2013\u2014]")
        by_id={tool["id"]:tool for tool in tools}
        self.assertEqual(("-sV -Pn {IPv4}","line",False),(by_id["b_nmap"]["arguments"],by_id["b_nmap"]["terminal_mode"],by_id["b_nmap"]["needs_root"]))
        self.assertEqual(("gui","burp"),(by_id["b_burpsuite"]["kind"],by_id["b_burpsuite"]["alias"]))
        self.assertEqual(("full",True,"aircrack-ng"),(by_id["b_airodump"]["terminal_mode"],by_id["b_airodump"]["needs_root"],by_id["b_airodump"]["package"]))
        self.assertEqual(catalog.builtin_ids(),set(by_id))
        tools[0]["name"]="changed"
        self.assertNotEqual("changed",catalog.builtin_tools()[0]["name"])
if __name__=="__main__":unittest.main()
