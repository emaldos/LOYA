import importlib,json,os,sqlite3,unittest
from unittest import mock
from _isolate import ROOT,IsolatedData
from Cores import common_db
from Cores.Bridge import tools_api
from Cores.Services import targets_service
from Cores.Services.tools import catalog,launch,output,registry,store
from Cores.Services.tools.integrations import nmap as nmap_integration
ENVIRONMENT={"platform":"windows","kali":{"available":True,"reason":"","shell_id":"wsl:kali-linux","setup_finished":True,"gui":None,"gui_reason":""},"windows":{"available":True},"distros":["kali-linux"]}
NMAP_NORMAL="""Starting Nmap 7.94 ( https://nmap.org )
Nmap scan report for web.acme.test (10.0.0.5)
Host is up (0.010s latency).
PORT    STATE SERVICE VERSION
22/tcp  open  ssh     OpenSSH 9.2p1
80/tcp  open  http    nginx 1.24.0
Nmap done: 1 IP address (1 host up) scanned in 2.10 seconds
"""
NMAP_XML='<?xml version="1.0"?><nmaprun scanner="nmap"><host><status state="up"/><address addr="10.0.0.9" addrtype="ipv4"/><ports><port protocol="tcp" portid="443"><state state="open"/><service name="https"/></port></ports></host></nmaprun>'
MASSCAN_LIST="open tcp 80 10.0.0.5 1700000000\n"
class ContractTests(unittest.TestCase):
    def test_contract_version_and_shipped_modules_are_fixed(self):
        self.assertEqual(1,registry.CONTRACT_VERSION)
        self.assertEqual("nmap",registry.SHIPPED_MODULES[0])
        self.assertEqual(19,len(set(registry.SHIPPED_MODULES)))
        self.assertEqual("Cores.Services.tools.integrations",registry.PACKAGE)
    def test_only_the_repo_package_is_imported(self):
        names=[]
        real=importlib.import_module
        with mock.patch.object(registry.importlib,"import_module",side_effect=lambda name:names.append(name) or real(name)):registry.load_shipped(refresh=True)
        self.assertEqual(["Cores.Services.tools.integrations."+name for name in registry.SHIPPED_MODULES],names)
        self.assertFalse(any(os.sep in name or "/" in name for name in names))
    def test_a_bad_module_name_is_reported_not_imported(self):
        with mock.patch.object(registry,"SHIPPED_MODULES",("../evil","nmap")),mock.patch.object(registry.importlib,"import_module",wraps=importlib.import_module) as imported:
            errors=registry.load_shipped(refresh=True)
        self.assertEqual(["../evil"],[error["module"] for error in errors])
        self.assertEqual(["Cores.Services.tools.integrations.nmap"],[call.args[0] for call in imported.call_args_list])
        registry.load_shipped(refresh=True)
    def test_spec_validation(self):
        parse=lambda text,config:{"format":"nmap","hosts":[]}
        for spec in ({"contract":2},{"before_launch":"text"},{"parse_output":parse},{"parse_output":parse,"formats":["word"]},{"formats":"nmap"},{"version":0},[]):
            with self.subTest(spec=str(spec)[:60]):
                with self.assertRaises(ValueError):registry.validate_spec("owner.x",spec)
        with self.assertRaises(ValueError):registry.validate_spec("Bad Key",{})
        clean=registry.validate_spec("owner.x",{"parse_output":parse,"formats":["nmap_xml"],"label":"x"*99})
        self.assertEqual((1,1,("nmap_xml",),60),(clean["contract"],clean["version"],clean["formats"],len(clean["label"])))
    def test_listing_describes_the_nmap_sample(self):
        found={entry["key"]:entry for entry in registry.list_integrations()}["nmap"]
        self.assertEqual((1,1,True,False,["nmap","nmap_grep","nmap_xml"]),(found["contract"],found["version"],found["parses_output"],found["changes_launch"],found["formats"]))
        self.assertNotIn("parse_output",found)
    def test_newer_slot_version_is_not_applied(self):
        self.assertIsNotNone(registry.spec_for({"integration":{"key":"nmap","version":1,"config":{}}}))
        self.assertIsNone(registry.spec_for({"integration":{"key":"nmap","version":2,"config":{}}}))
        self.assertIsNone(registry.spec_for({"integration":None}))
    def test_builtin_nmap_carries_the_slot(self):
        nmap=catalog.builtin_by_id()["b_nmap"]
        self.assertEqual({"key":"nmap","version":1,"config":{}},nmap["integration"])
class NmapParserTests(unittest.TestCase):
    def view(self,**changes):return dict({"id":"b_nmap","name":"Nmap","integration":{"key":"nmap","version":1,"config":{}}},**changes)
    def test_normal_and_xml_output_parse(self):
        normal=registry.parse_output(self.view(),NMAP_NORMAL)
        self.assertEqual(("nmap","10.0.0.5",2),(normal["format"],normal["hosts"][0]["ip"],len(normal["hosts"][0]["ports"])))
        xml=registry.parse_output(self.view(),NMAP_XML)
        self.assertEqual(("nmap_xml","10.0.0.9"),(xml["format"],xml["hosts"][0]["ip"]))
    def test_other_output_is_refused(self):
        for text in (MASSCAN_LIST,"hello world",'{"a":1}'):
            with self.subTest(text=text[:20]):
                with self.assertRaises(ValueError) as error:registry.parse_output(self.view(),text)
                self.assertIn("not nmap output",str(error.exception))
    def test_tools_without_a_parser_are_refused(self):
        for slot in (None,{"key":"none.here","version":1}):
            with self.assertRaises(ValueError):registry.parse_output(self.view(integration=slot),NMAP_NORMAL)
        with self.assertRaises(ValueError):registry.parse_output(self.view(),"   ")
    def test_output_size_is_capped(self):
        from Cores.Services import scan_import
        with mock.patch.object(scan_import,"SCAN_MAX",10):
            with self.assertRaises(ValueError) as error:registry.parse_output(self.view(),NMAP_NORMAL)
        self.assertIn("larger",str(error.exception))
    def test_a_parser_returning_an_unlisted_format_is_refused(self):
        registry.register("test.liar",{"parse_output":lambda text,config:{"format":"ffuf","hosts":[]},"formats":["nmap"]})
        try:
            with self.assertRaises(ValueError):registry.parse_output({"name":"x","integration":{"key":"test.liar","version":1}},"x")
        finally:registry.unregister("test.liar")
    def test_config_is_a_copy(self):
        seen=[]
        registry.register("test.config",{"parse_output":lambda text,config:seen.append(config) or config.update(x=2) or {"format":"nmap","hosts":[]},"formats":["nmap"]})
        view={"name":"x","integration":{"key":"test.config","version":1,"config":{"x":1}}}
        try:registry.parse_output(view,"x")
        finally:registry.unregister("test.config")
        self.assertEqual(1,view["integration"]["config"]["x"])
class OutputImportTests(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        con=sqlite3.connect(common_db.db_path());common_db.ensure_schema(con);con.close()
        for patch in (mock.patch.object(launch,"environment",side_effect=lambda refresh=False:json.loads(json.dumps(ENVIRONMENT))),mock.patch.object(launch,"default_windows_shell",return_value="powershell"),mock.patch.object(launch,"platform",return_value="windows")):
            patch.start();self.addCleanup(patch.stop)
        self.audit=mock.patch("Cores.Services.security_service.log_audit_event").start();self.addCleanup(mock.patch.stopall)
        ok,message,row=targets_service.Store().create_profile_target("ACME","organization")
        self.assertTrue(ok,message)
        self.target_id=row["id"]
    def tearDown(self):self.iso.stop()
    def test_preview_and_apply_go_through_the_profile_ingest(self):
        plan=output.preview("b_nmap",self.target_id,NMAP_NORMAL)
        self.assertEqual(("profile","nmap","b_nmap","nmap",self.target_id),(plan["destination"],plan["format"],plan["tool_id"],plan["integration"],plan["target_id"]))
        self.assertEqual("Nmap output",plan["label"])
        summary=output.apply(plan["plan_id"],{},None,"b_nmap")
        profile=targets_service.Store().get_target(self.target_id)["profile"]
        hosts=profile["records"].get("hosts") or []
        self.assertEqual(1,len(hosts))
        self.assertGreaterEqual(summary["counts"]["ports_new"],2)
        self.assertEqual("tool_output_import",self.audit.call_args[0][0])
        self.assertNotIn("10.0.0.5",self.audit.call_args[0][1])
    def test_targets_list_for_the_card(self):
        rows=tools_api.ToolsAPI().output_targets()
        self.assertEqual([("ACME",self.target_id)],[(row["name"],row["id"]) for row in rows])
        self.assertEqual({"id","name","status"},set(rows[0]))
    def test_tool_without_integration_and_missing_profile_are_refused(self):
        with self.assertRaises(ValueError):output.preview("b_masscan",self.target_id,MASSCAN_LIST)
        with self.assertRaises(ValueError):output.preview("b_nmap","",NMAP_NORMAL)
        with self.assertRaises(ValueError):output.apply("not-a-plan",{},None,"b_nmap")
    def test_bridge_reads_a_chosen_file_and_handles_cancel(self):
        bridge=tools_api.ToolsAPI()
        path=os.path.join(self.dir,"scan.xml")
        with open(path,"w",encoding="utf-8") as handle:handle.write(NMAP_XML)
        with mock.patch("Cores.Bridge.api._open_dialog",return_value=[path]):plan=bridge.output_preview("b_nmap",self.target_id,"",True)
        self.assertEqual(("nmap_xml","scan.xml"),(plan["format"],plan["file"]))
        self.assertEqual("ok",bridge.output_apply(plan["plan_id"],{},"b_nmap") and "ok")
        with mock.patch("Cores.Bridge.api._open_dialog",return_value=None):self.assertEqual({"cancelled":True},bridge.output_preview("b_nmap",self.target_id,"",True))
    def test_user_tools_can_use_the_nmap_slot(self):
        view=store.save({"name":"My nmap","alias":"mynmap","binary":"nmap","integration":{"key":"nmap","version":1,"config":{}}})
        plan=output.preview(view["id"],self.target_id,NMAP_NORMAL)
        self.assertEqual("My nmap output",plan["label"])
if __name__=="__main__":unittest.main()
