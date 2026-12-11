import inspect,json,os,sqlite3,unittest
from unittest import mock
from _isolate import IsolatedData
from Cores import common_db
from Cores.Bridge import api,tools_api
from Cores.Services.tools import launch,registry,store
ENVIRONMENT={"platform":"windows","kali":{"available":True,"reason":"","shell_id":"wsl:kali-linux","setup_finished":True,"gui":None,"gui_reason":""},"windows":{"available":True}}
TABLE={"overview":[],"environment":["refresh"],"get":["tool_id"],"save":["record","revision"],"delete":["tool_id"],"set_hidden":["tool_id","hidden"],"reset_builtin":["tool_id"],"set_favorite":["tool_id","favorite"],"set_hotkey":["tool_id","combo"],"duplicate":["tool_id"],"set_settings":["patch"],"prepare_cli":["tool_id","arguments","shell_id"],"launch_gui":["tool_id","values","arguments","as_root","scope_context"],"detect":[],"add_detected":["items"],"export_file":[],"import_file":[],"import_apply":["token"],"integrations":[],"expand_at":["text","shell_id"],"output_preview":["tool_id","target_id","text","from_file","options"],"output_apply":["plan_id","choices","tool_id","screenshots_token","project_uid"],"output_targets":[],"choose_folder":[],"screenshots_stage":["plan_id"],"screenshots_attach":["token","project_uid","label"],"osint_overview":[],"osint_privacy":[],"osint_key_set":["provider","values"],"osint_key_clear":["provider"],"osint_ack_state":["tool_id","target_id"],"osint_acknowledge":["tool_id","target_id"],"osint_set_result_toast":["tool_id","enabled"],"osint_release":["token"]}
class _Bridge(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        con=sqlite3.connect(common_db.db_path());common_db.ensure_schema(con);con.close()
        for patch in (mock.patch.object(launch,"environment",side_effect=lambda refresh=False:json.loads(json.dumps(ENVIRONMENT))),mock.patch.object(launch,"default_windows_shell",return_value="powershell"),mock.patch.object(launch,"platform",return_value="windows"),mock.patch("Cores.Services.security_service.log_audit_event")):
            patch.start();self.addCleanup(patch.stop)
        self.tools=tools_api.ToolsAPI()
    def tearDown(self):
        common_db.set_locked(False)
        self.iso.stop()
class WiringTests(_Bridge):
    def test_api_has_the_namespace_and_it_is_refused_while_locked(self):
        bridge=api.Api()
        self.assertIsInstance(bridge.tools,tools_api.ToolsAPI)
        self.assertNotIn("tools",api._LOCK_OPEN)
        self.assertEqual(53,len(bridge.tools.overview()["tools"]))
        common_db.set_locked(True)
        for name in TABLE:
            with self.subTest(method=name):
                with self.assertRaises(ValueError) as error:getattr(bridge.tools,name)()
                self.assertIn("locked",str(error.exception))
    def test_method_list_matches_the_plan(self):
        public={name:[parameter for parameter in inspect.signature(member).parameters if parameter!="self"] for name,member in inspect.getmembers(tools_api.ToolsAPI,inspect.isfunction) if not name.startswith("_") and name!="bind"}
        self.assertEqual(TABLE,public)
        self.assertEqual(sorted(registry.SHIPPED_MODULES),[entry["key"] for entry in self.tools.integrations()])
class CoercionTests(_Bridge):
    def test_types_are_coerced(self):
        self.assertTrue(self.tools.set_favorite("b_nmap","true")["favorite"])
        self.assertFalse(self.tools.set_favorite("b_nmap",0)["favorite"])
        view=self.tools.save({"name":"Mine","alias":"mine","binary":"mine"},None)
        self.assertEqual(2,self.tools.save(dict(view,description="x"),"1")["revision"])
        with self.assertRaises(ValueError):self.tools.save("not a dict")
        with self.assertRaises(ValueError):self.tools.save(dict(view,description="y"),"abc")
        with self.assertRaises(ValueError):self.tools.set_settings(["x"])
        with self.assertRaises(ValueError):self.tools.add_detected("dirb")
        self.assertEqual({"a":"1","b":[1]},tools_api._values({"a":"1","b":[1],"c":{"x":1},"d":True}))
    def test_prepare_cli_passes_the_shell(self):
        plan=self.tools.prepare_cli("b_nmap",None,"")
        self.assertEqual(("nmap -sV -Pn {IPv4}","wsl:kali-linux",["IPv4"]),(plan["line"],plan["shell_id"],plan["unresolved"]))
        self.assertEqual("nmap -p 80",self.tools.prepare_cli("b_nmap","-p 80","wsl:kali-linux")["line"])
class TransferTests(_Bridge):
    def test_export_and_import_through_dialogs(self):
        self.tools.save({"name":"Mine","alias":"mine","binary":"mine"})
        path=os.path.join(self.dir,"LOYA tools.loyatools")
        with mock.patch.object(api,"_save_dialog",return_value=path):self.assertEqual({"path":path,"count":1},self.tools.export_file())
        with mock.patch.object(api,"_save_dialog",return_value=None):self.assertEqual({"cancelled":True},self.tools.export_file())
        with open(path,encoding="utf-8") as handle:self.assertEqual("loya-tools-export",json.load(handle)["format"])
        os.remove(store.path())
        with mock.patch.object(api,"_open_dialog",return_value=[path]):preview=self.tools.import_file()
        self.assertEqual((1,"LOYA tools.loyatools"),(preview["count"],preview["file"]))
        self.assertEqual({"added":1},self.tools.import_apply(preview["token"]))
        with self.assertRaises(ValueError):self.tools.import_apply(preview["token"])
        self.assertEqual("mine",store.by_alias("mine")["alias"])
        with mock.patch.object(api,"_open_dialog",return_value=None):self.assertEqual({"cancelled":True},self.tools.import_file())
        big=os.path.join(self.dir,"big.loyatools")
        with open(big,"w",encoding="utf-8") as handle:handle.write(" "*(tools_api.IMPORT_MAX_BYTES+1))
        with mock.patch.object(api,"_open_dialog",return_value=[big]),self.assertRaises(ValueError):self.tools.import_file()
        with open(big,"w",encoding="utf-8") as handle:handle.write("{not json")
        with mock.patch.object(api,"_open_dialog",return_value=[big]),self.assertRaises(ValueError):self.tools.import_file()
if __name__=="__main__":unittest.main()
