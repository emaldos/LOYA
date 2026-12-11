import json,os,shutil,subprocess,unittest
from unittest import mock
from _isolate import ROOT,IsolatedData
from _osint_fixture import OsintCase
from Cores import common_db,target_profiles
from Cores.Bridge import scope_api
from Cores.Services.projects import store as projects_store
from Cores.Services.scope import gate as scope_gate
from Cores.Services.scope import store as scope_store
from Cores.Services.tools import model
from Cores.Bridge import api,tools_api
from Cores.Services import evidence_service,scan_import
from Cores.Services.tools import catalog,launch,osint_tools,output,registry,store
FIXTURES=os.path.join(ROOT,"tests","fixtures","importers","osint")
OSINT_KEYS=("theharvester","amass","subfinder","dnsx","sherlock","maigret","holehe","spiderfoot","recon_ng","exiftool","metagoofil","whois","dnsrecon","asnmap","h8mail","gowitness","aquatone","eyewitness")
THIRD_PARTIES=("sherlock","maigret","holehe","h8mail")
FILES={"sherlock":("b_sherlock","sherlock.txt"),"maigret":("b_maigret","maigret.json"),"holehe":("b_holehe","holehe.txt"),"spiderfoot":("b_spiderfoot","spiderfoot.json"),"recon_ng":("b_reconng","recon_ng.json"),"exiftool":("b_exiftool","exiftool.json"),"metagoofil":("b_metagoofil","metagoofil.txt"),"whois":("b_whois","whois.txt"),"dnsrecon":("b_dnsrecon","dnsrecon.json"),"asnmap":("b_asnmap","asnmap.jsonl"),"h8mail":("b_h8mail","h8mail.csv"),"theharvester":("b_theharvester","theharvester.txt")}
NMAP="Nmap scan report for web.example.com (192.0.2.5)\nHost is up.\nPORT   STATE SERVICE\n22/tcp open  ssh\n"
LINUX={"platform":"linux","kali":{"available":True,"reason":"","shell_id":"shell","setup_finished":True,"gui":True,"gui_reason":""},"windows":{"available":False}}
def read(name):
    with open(os.path.join(FIXTURES,name),encoding="utf-8") as handle:return handle.read()
class SpecTests(unittest.TestCase):
    def setUp(self):self.assertEqual([],registry.load_shipped(refresh=True))
    def test_every_osint_tool_ships_an_integration(self):
        listed={item["key"]:item for item in registry.list_integrations()}
        for key in OSINT_KEYS:
            with self.subTest(key=key):
                found=listed[key]
                self.assertTrue(found["parses_output"])
                self.assertTrue(found["touches"])
                self.assertTrue(found["contacts"])
                self.assertTrue(set(found["formats"])<=set(scan_import.FORMATS))
                self.assertNotRegex(json.dumps(found),"[\u2013\u2014]")
    def test_third_party_tools_name_their_inputs(self):
        listed={item["key"]:item for item in registry.list_integrations()}
        self.assertEqual({"sherlock":["username"],"maigret":["username"],"holehe":["email"],"h8mail":["email"]},{key:listed[key]["inputs"] for key in THIRD_PARTIES})
        self.assertEqual(["contacts_third_parties"]*4,[listed[key]["touches"] for key in THIRD_PARTIES])
        self.assertEqual([key for key,item in sorted(listed.items()) if item["touches"]=="contacts_third_parties"],sorted(THIRD_PARTIES))
    def test_key_tools_change_the_launch(self):
        listed={item["key"]:item for item in registry.list_integrations()}
        self.assertEqual({"amass":"-config","subfinder":"-pc","h8mail":"-c"},{key:item["key_flag"] for key,item in listed.items() if item["key_flag"]})
        self.assertEqual(["amass","h8mail","subfinder"],sorted(key for key,item in listed.items() if item["changes_launch"]))
        self.assertTrue(all(listed[key]["key_note"] for key in ("theharvester","spiderfoot","recon_ng","asnmap")))
        self.assertEqual(["aquatone","eyewitness","gowitness"],sorted(key for key,item in listed.items() if item["reads_folder"]))
    def test_spec_rules(self):
        parse=lambda text,config:{"format":"sherlock","hosts":[]}
        for bad in ({"touches":"everyone"},{"inputs":["phone"]},{"inputs":"username"},{"contacts":"x"}):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):registry.validate_spec("owner.y",dict(bad,parse_output=parse,formats=["sherlock"]))
    def test_builtin_catalog_points_at_the_integrations(self):
        tools={tool["id"]:tool for tool in catalog.builtin_tools()}
        for key in OSINT_KEYS:
            with self.subTest(key=key):
                found=[tool for tool in tools.values() if (tool.get("integration") or {}).get("key")==key]
                self.assertEqual(1,len(found))
                self.assertEqual(registry.get(key)["touches"],found[0]["touches"])
        self.assertEqual("enum -passive -d {Domain}",tools["b_amass"]["arguments"])
        self.assertEqual("{Username} --print-found",tools["b_sherlock"]["arguments"])
        self.assertEqual("contacts_third_parties",tools["b_h8mail"]["touches"])
        self.assertEqual("osint",model.CATEGORY_IDS[1])
        self.assertEqual({"osint"},{tools[tool_id]["category"] for tool_id in ("b_amass","b_theharvester","b_reconng","b_maltego","b_dnsrecon","b_sherlock","b_h8mail","b_gowitness")})
        self.assertEqual(("forensics","recon"),(tools["b_exiftool"]["category"],tools["b_nmap"]["category"]))
class ParseTests(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        registry.load_shipped(refresh=True)
        self.env=mock.patch.object(launch,"environment",lambda refresh=False:LINUX);self.env.start()
    def tearDown(self):
        self.env.stop();self.iso.stop()
    def test_fixtures_parse_through_their_tool(self):
        for key,(tool_id,name) in FILES.items():
            with self.subTest(key=key):
                view=store.get(tool_id)
                parsed=registry.parse_output(view,read(name),{"file_name":name})
                self.assertIn(parsed["format"],registry.get(key)["formats"])
                shown=scan_import.without_secrets(parsed)
                for item in shown.get("credentials") or []:self.assertEqual("[removed]",item["secret"])
    def test_files_with_a_byte_order_mark_or_utf16_parse_like_plain_files(self):
        folder=IsolatedData();base=folder.start()
        try:
            for key,name,encoding in (("sherlock","sherlock.csv","utf-8-sig"),("maigret","maigret.json","utf-8-sig"),("sherlock","sherlock.txt","utf-16"),("maigret","maigret.json","utf-16-be")):
                with self.subTest(name=name,encoding=encoding):
                    path=os.path.join(base,encoding+"_"+name)
                    with open(path,"w",encoding=encoding,newline="") as handle:handle.write(("﻿" if encoding=="utf-16-be" else "")+read(name))
                    text=scan_import.read_file(path)
                    self.assertEqual(read(name),text)
                    parsed=registry.parse_output(store.get("b_"+key),text,{"file_name":name})
                    self.assertIn(parsed["format"],registry.get(key)["formats"])
        finally:folder.stop()
    def test_wrong_output_is_refused_with_a_plain_message(self):
        for tool_id in ("b_sherlock","b_holehe","b_whois","b_h8mail","b_asnmap"):
            with self.subTest(tool=tool_id):
                with self.assertRaises(ValueError) as caught:registry.parse_output(store.get(tool_id),NMAP)
                self.assertTrue(str(caught.exception).startswith("This is not"),str(caught.exception))
    def test_amass_reads_a_plain_name_list(self):
        parsed=registry.parse_output(store.get("b_amass"),"www.example.com\nmail.example.com\n")
        self.assertEqual("amass",parsed["format"])
    def test_screenshot_tools_read_their_report_folder(self):
        for key,folder in (("b_gowitness","gowitness"),("b_aquatone","aquatone"),("b_eyewitness","eyewitness")):
            with self.subTest(tool=key):
                parsed=registry.parse_output(store.get(key),"",{"folder":os.path.join(FIXTURES,folder)})
                self.assertEqual(folder,parsed["format"])
                self.assertTrue(parsed["screenshots"])
        with self.assertRaises(ValueError):registry.parse_output(store.get("b_sherlock"),"",{"folder":os.path.join(FIXTURES,"gowitness")})
class ImportTests(OsintCase):
    def setUp(self):
        super().setUp()
        registry.load_shipped(refresh=True)
        self.env=mock.patch.object(launch,"environment",lambda refresh=False:LINUX);self.env.start()
    def tearDown(self):
        self.env.stop();super().tearDown()
    def test_sherlock_output_lands_unchecked_with_the_raw_output_sealed(self):
        result=output.preview("b_sherlock",self.target_id,read("sherlock.txt"),self.store())
        self.assertEqual((True,True,"sherlock"),(result["osint_review"],result["raw_kept"],result["integration"]))
        self.assertIn("osint",result)
        before=len(evidence_service.list_evidence({}))
        summary=output.apply(result["plan_id"],{},self.store(),"b_sherlock")
        self.assertTrue(summary)
        texts=[item for item in evidence_service.list_evidence({}) if item.get("kind")=="text"]
        self.assertEqual(before+1,len(evidence_service.list_evidence({})))
        self.assertTrue(any("OSINT output" in str(item.get("title")) for item in texts))
    def test_h8mail_credentials_never_show_a_secret(self):
        parsed=registry.parse_output(store.get("b_h8mail"),read("h8mail.csv"))
        secrets=[item["secret"] for item in parsed.get("credentials") or [] if len(str(item.get("secret") or ""))>3]
        self.assertTrue(secrets)
        result=output.preview("b_h8mail",self.target_id,read("h8mail.csv"),self.store(),"h8mail.csv")
        self.assertEqual(len(parsed["credentials"]),result["credential_count"])
        for secret in secrets:self.assertNotIn(secret,json.dumps(result))
    def test_gowitness_folder_attaches_sealed_screenshots(self):
        result=output.preview("b_gowitness",self.target_id,"",self.store(),"gowitness",{"folder":os.path.join(FIXTURES,"gowitness")})
        self.assertEqual(2,result["screenshot_count"])
        token=result["screenshots_token"]
        summary=output.apply(result["plan_id"],{},self.store(),"b_gowitness",token)
        self.assertEqual((2,0),(summary["screenshots"]["saved"],summary["screenshots"]["skipped"]))
        images=[item for item in evidence_service.list_evidence({}) if item.get("kind")=="image"]
        self.assertEqual(2,len(images))
        for item in images:self.assertEqual("ok",evidence_service.verify(item["uid"])["state"])
        self.assertEqual(0,output.attach_screenshots(token)["saved"])
    def test_scan_preview_screenshots_can_be_staged_and_attached(self):
        plan=scan_import.preview("","gowitness",self.store(),{"folder":os.path.join(FIXTURES,"gowitness"),"destination":"per_host"})
        staged=output.stage_screenshots(plan["plan_id"])
        self.assertEqual(2,staged["count"])
        result=output.attach_screenshots(staged["token"],"","gowitness")
        self.assertEqual(2,result["saved"])
    def test_a_changed_screenshot_is_skipped(self):
        token=output.stash_screenshots([{"path":os.path.join(FIXTURES,"gowitness","screenshots","http---192.0.2.20-80.png"),"sha256":"0"*64,"url":"http://192.0.2.20"}])
        result=output.attach_screenshots(token)
        self.assertEqual((0,1),(result["saved"],result["skipped"]))
    def test_bridge_folder_import_uses_the_dialog_only(self):
        bridge=tools_api.ToolsAPI()
        with mock.patch.object(api,"_folder_dialog",lambda window:os.path.join(FIXTURES,"gowitness")):
            result=bridge.output_preview("b_gowitness",self.target_id,"","folder",{"folder":"C:\\Windows"})
        self.assertEqual(("gowitness",2),(result["file"],result["screenshot_count"]))
        with mock.patch.object(api,"_folder_dialog",lambda window:None):
            self.assertEqual({"cancelled":True},bridge.output_preview("b_gowitness",self.target_id,"","folder"))
            self.assertEqual({"cancelled":True},bridge.choose_folder())
        with self.assertRaises(ValueError):bridge.output_preview("b_gowitness",self.target_id,"",False,{"folder":os.path.join(FIXTURES,"gowitness")})
class ScopeBridgeTests(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.iso.start()
        scope_gate.reset()
        rows=[{"id":"t-free","name":"free","status":"live","schema":2,"kind":"organization","values":{},"profile":{"fields":{},"records":{}}}]
        with open(target_profiles.profile_targets_json_path(target_profiles.active_profile_id()),"w",encoding="utf-8") as handle:json.dump(rows,handle)
        self.project=projects_store.create({"name":"Atlas OSINT","target_ids":["t-free"],"start_date":"2020-01-01","end_date":"2099-12-31"})
        self.secrets=mock.patch("Cores.Services.terminal_service.known_secret_values",return_value=[]);self.secrets.start()
    def tearDown(self):
        self.secrets.stop();scope_gate.reset();common_db.set_locked(False);self.iso.stop()
    def test_context_keeps_the_inputs(self):
        self.assertEqual(["username"],scope_api._context({"inputs":["username"]})["inputs"])
        self.assertEqual({"kinds":["email"],"program":"mytool"},scope_api._context({"inputs":{"kinds":["email"],"program":"mytool"}})["inputs"])
        self.assertEqual(10,len(scope_api._context({"inputs":["username"]*30})["inputs"]))
        self.assertNotIn("inputs",scope_api._context({"inputs":"username"}))
    def test_a_username_outside_the_scope_is_blocked_end_to_end(self):
        scope_store.save("project",self.project["uid"],{"rules":[{"type":"cidr","value":"192.0.2.0/24"},{"type":"username","value":"jexample"}],"settings":{"enforcement":"block"}})
        context={"project_uid":self.project["uid"],"path":"terminal","inputs":{"kinds":["username"],"program":"mytool"}}
        self.assertEqual("blocked",scope_api.check(["mytool --verbose someoneelse"],context)["status"])
        self.assertEqual("in_scope",scope_api.check(["mytool --verbose jexample"],context)["status"])
        self.assertEqual("blocked",scope_api.check(["sherlock someoneelse"],{"project_uid":self.project["uid"],"path":"terminal","inputs":["username"]})["status"])
        self.assertEqual("in_scope",scope_api.check(["mytool --verbose someoneelse"],{"project_uid":self.project["uid"],"path":"terminal"})["status"])
class ConsentTests(OsintCase):
    def setUp(self):
        super().setUp()
        registry.load_shipped(refresh=True)
        self.env=mock.patch.object(launch,"environment",lambda refresh=False:LINUX);self.env.start()
    def tearDown(self):
        self.env.stop();super().tearDown()
    def test_first_run_per_profile_is_confirmed_once(self):
        state=osint_tools.ack_state("b_sherlock",self.target_id)
        self.assertEqual((True,"contacts_third_parties",True),(state["needed"],state["touches"],state["remembered"]))
        self.assertTrue(state["contacts"])
        osint_tools.acknowledge("b_sherlock",self.target_id)
        self.assertFalse(osint_tools.ack_state("b_sherlock",self.target_id)["needed"])
        self.assertTrue(osint_tools.ack_state("b_maigret",self.target_id)["needed"])
        self.assertTrue(osint_tools.ack_state("b_sherlock","t_other_profile")["needed"])
        self.assertTrue(osint_tools.ack_state("b_sherlock","")["needed"])
        osint_tools.acknowledge("b_holehe","")
        self.assertTrue(osint_tools.ack_state("b_holehe","")["needed"])
        self.assertFalse(osint_tools.ack_state("b_amass",self.target_id)["needed"])
        self.assertTrue(osint_tools.ack_state("b_h8mail",self.target_id)["needed"])
        self.assertFalse(osint_tools.ack_state("b_nmap",self.target_id)["needed"])
        self.assertEqual(1,osint_tools.forget_target(self.target_id))
        self.assertTrue(osint_tools.ack_state("b_sherlock",self.target_id)["needed"])
        with self.assertRaises(ValueError):osint_tools.ack_state("b_sherlock","bad id <x>")
    def test_result_toast_is_off_until_chosen(self):
        self.assertEqual({},osint_tools.toast_settings())
        self.assertEqual({"sherlock":True},osint_tools.set_result_toast("b_sherlock",True))
        self.assertEqual({},osint_tools.set_result_toast("b_sherlock",False))
        with self.assertRaises(ValueError):osint_tools.set_result_toast("b_masscan",True)
    def test_privacy_panel_lists_what_each_tool_contacts(self):
        info=osint_tools.privacy_info()
        rows={row["key"]:row for row in info["rows"]}
        self.assertEqual(set(OSINT_KEYS),set(rows))
        self.assertTrue(rows["sherlock"]["confirm"])
        self.assertFalse(rows["amass"]["confirm"])
        self.assertTrue(rows["h8mail"]["confirm"])
        self.assertIn("api.shodan.io",[provider["host"] for provider in rows["amass"]["providers"]])
        self.assertEqual("-c",rows["h8mail"]["key_flag"])
        self.assertTrue(rows["theharvester"]["key_note"])
        self.assertEqual("Local only",rows["exiftool"]["touches_label"])
        self.assertNotRegex(json.dumps(info),"[\u2013\u2014]")
class JsRunnerTests(unittest.TestCase):
    def run_node(self,name):
        done=subprocess.run(["node",os.path.join(ROOT,"tests","js",name)],cwd=ROOT,capture_output=True,text=True,encoding="utf-8",timeout=120)
        self.assertEqual(done.returncode,0,done.stdout+done.stderr)
        self.assertIn(", 0 failed",done.stdout)
    @unittest.skipUnless(shutil.which("node"),"needs node")
    def test_tools_osint_runner_passes(self):self.run_node("tools_osint.js")
    @unittest.skipUnless(shutil.which("node"),"needs node")
    def test_terminal_osint_import_runner_passes(self):self.run_node("terminal_osint_import.js")
if __name__=="__main__":unittest.main()
