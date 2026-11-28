import json,os,re,shutil,subprocess,sys,tempfile,unittest
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData,ROOT
from Cores import common_db
from Cores.Services.ai_futures import registry,service
PAYLOAD_SCRIPT=os.path.join(ROOT,"tests","fixtures","ai_futures","ui_payloads.js")
def read_ui(*parts):
    with open(os.path.join(ROOT,"UI",*parts),encoding="utf-8") as handle:return handle.read()
class IsolatedCase(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData();self.dir=self.isolated.start()
        common_db.set_locked(False)
        with common_db.connection() as connection:common_db.ensure_schema(connection)
    def tearDown(self):
        common_db.set_locked(False)
        service.forget_session_keys()
        self.isolated.stop()
class CatalogTests(IsolatedCase):
    def test_the_bridge_catalog_lists_every_excluded_source_with_its_reason(self):
        from Cores.Bridge.ai_futures_api import AiFuturesAPI
        catalog=AiFuturesAPI().catalog()
        excluded={entry["key"]:entry["reason"] for entry in catalog["excluded"]}
        self.assertEqual({source.key for source in registry.sources(registry.EXCLUDED) if source.registered},set(excluded))
        self.assertIn("db:TargetLoot",excluded)
        self.assertIn("db:Secrets",excluded)
        self.assertTrue(all(reason.strip() for reason in excluded.values()))
        self.assertFalse(set(excluded)&{source["key"] for source in catalog["sources"]})
        self.assertEqual({"key","reason"},{name for entry in catalog["excluded"] for name in entry})
        self.assertNotIn("excluded",service.catalog())
    def test_the_catalog_is_refused_while_locked(self):
        from Cores.Bridge import api
        bridge=api.Api()
        common_db.set_locked(True)
        with self.assertRaises(ValueError) as caught:bridge.aiFutures.catalog()
        self.assertIn("locked",str(caught.exception))
class WiringTests(unittest.TestCase):
    def test_settings_has_the_ai_futures_sub_tab_inside_import_and_export(self):
        html=read_ui("pages","settings.html")
        start=html.index('data-tab-panel="importexport"')
        panel=html[start:html.index('data-tab-panel=',start+10)]
        tab=re.search(r'<button type="button" class="set-subtab"[^>]*data-ie-tab="aifutures">([^<]*)</button>',panel)
        self.assertIsNotNone(tab)
        self.assertEqual("AI Futures",tab.group(1))
        self.assertIn('aria-controls="setIePanelAiFutures"',tab.group(0))
        self.assertIn('role="tab"',tab.group(0))
        self.assertIn('id="setIePanelAiFutures" data-ie-panel="aifutures" role="tabpanel"',panel)
        self.assertIn('id="setAiFuturesRoot"',panel)
        self.assertLess(panel.index('id="setIeOpenExportBtn"'),panel.index('id="setIePanelAiFutures"'))
    def test_the_main_window_loads_the_component_once_and_before_settings(self):
        html=read_ui("windows","main.html")
        script='<script src="../js/components/ai-futures.js"></script>'
        style='<link rel="stylesheet" href="../css/ai-futures.css">'
        self.assertEqual(1,html.count(script))
        self.assertEqual(1,html.count(style))
        self.assertLess(html.index(style),html.index("</head>"))
        self.assertLess(html.index(script),html.index('<script src="../js/pages/settings.js"></script>'))
        for relative in ("css/ai-futures.css","js/components/ai-futures.js","pages/ai-futures.html"):self.assertTrue(os.path.isfile(os.path.join(ROOT,"UI",*relative.split("/"))),relative)
    def test_the_fragment_has_every_element_the_script_uses(self):
        fragment=read_ui("pages","ai-futures.html")
        script=read_ui("js","components","ai-futures.js")
        ids=re.findall(r'\sid="([^"]+)"',fragment)
        self.assertEqual(len(ids),len(set(ids)))
        used=set(re.findall(r'aif(?:El|SetText|SetHtml|Show|SetBusy)\("([A-Za-z]+)"',script))|set(re.findall(r'"(aif[A-Z][A-Za-z]+(?:Btn|Status|Row))"',script))
        rendered={"aifReviewAll","aifResultCheckBtn"}
        self.assertGreater(len(used),30)
        self.assertEqual(set(),{item for item in used if item not in ids and item not in rendered})
        actions=re.findall(r'[{,](aif[A-Za-z]+):\(\)=>',re.findall(r'^const AIF_ACTIONS=\{.*\}$',script,re.M)[0])
        self.assertGreater(len(actions),15)
        for name in actions:self.assertTrue(name in ids or name in rendered,name)
        self.assertIn("../pages/ai-futures.html",script)
    def test_the_fragment_is_plain_markup_with_local_icons(self):
        fragment=read_ui("pages","ai-futures.html")
        self.assertNotRegex(fragment,r"(?i)<script|<style|\sstyle=|\son[a-z]+=")
        self.assertNotRegex(fragment,r"https?://")
        self.assertNotIn("\n\n",fragment)
        for name in set(re.findall(r"icon-([a-z-]+)",fragment)):self.assertTrue(os.path.isfile(os.path.join(ROOT,"Assets","icons",name+".svg")),name)
class PayloadTests(IsolatedCase):
    @unittest.skipUnless(shutil.which("node"),"needs node")
    def test_every_payload_the_page_builds_passes_the_service(self):
        from Cores.Bridge.ai_futures_api import AiFuturesAPI
        catalog=AiFuturesAPI().catalog()
        folder=tempfile.mkdtemp(prefix="loya_test_ui_")
        try:
            catalog_path=os.path.join(folder,"catalog.json")
            with open(catalog_path,"w",encoding="utf-8") as handle:json.dump(catalog,handle)
            completed=subprocess.run(["node",PAYLOAD_SCRIPT,catalog_path],capture_output=True,text=True,encoding="utf-8",timeout=120,cwd=ROOT)
            self.assertEqual(0,completed.returncode,completed.stderr)
            output=json.loads(completed.stdout)
            self.assertGreaterEqual(len(output["scenarios"]),10)
            for name,settings in output["scenarios"].items():
                with self.subTest(name):
                    checked=service.validate_config(settings)
                    self.assertTrue(checked["valid"],checked["errors"])
                    self.assertEqual([],checked["errors"])
                    normalized=service.normalize_config(dict(settings,output=dict(settings["output"],folder=folder)))
                    self.assertEqual(settings["profiles"],normalized["profiles"])
                    self.assertEqual(settings["sources"],normalized["sources"])
                    self.assertEqual(settings["output"]["mode"],normalized["output"]["mode"])
                    self.assertEqual(settings,output["roundTrip"][name])
            complete=service.normalize_config(output["scenarios"]["complete with options"],require_output=False)
            self.assertEqual("referenced",complete["options"]["cve_scope"])
            self.assertTrue(complete["options"]["include_watchlist"])
            self.assertEqual((0.7,0.15,0.15),tuple(complete["split_ratios"]))
            self.assertEqual("token",complete["options"]["rag"]["chunk_mode"])
            self.assertTrue(complete["include_utilities"])
            encrypted=service.validate_config(output["scenarios"]["selected CVEs encrypted"])
            self.assertTrue(encrypted["needs_password"])
            self.assertEqual("acme-web-v1.2.0.loyaai",encrypted["package_name"])
            self.assertEqual(["CVE-2024-1234","CVE-2023-4567"],encrypted["settings"]["options"]["cve_ids"])
        finally:shutil.rmtree(folder,ignore_errors=True)
PROFILE_SCRIPT=os.path.join(ROOT,"tests","fixtures","ai_futures","ui_profile_payloads.js")
class ProfilePayloadTests(IsolatedCase):
    def tearDown(self):
        from Cores.Services.ai_futures import history,incremental,jobs
        for job in list(jobs.MANAGER.jobs.values()):
            if job.thread is not None:job.thread.join(60)
        jobs.MANAGER.jobs.clear();incremental._trackers.clear();history.forget_unsaved()
        super().tearDown()
    @unittest.skipUnless(shutil.which("node"),"needs node")
    def test_profile_and_history_payloads_work_against_the_real_bridge(self):
        from unittest import mock
        from Cores.Bridge import api as bridge_api
        from Cores.Bridge.ai_futures_api import AiFuturesAPI
        from Cores.Services.ai_futures import jobs,saved_profiles
        with common_db.connection() as connection:connection.execute("INSERT INTO Notes(id,note_name,group_name,tags,content,created_at,updated_at) VALUES(1,'SMB signing','AD','smb','<p>Signing stops NTLM relay.</p>',NULL,NULL)")
        folder=os.path.realpath(tempfile.mkdtemp(prefix="loya_test_ui_"))
        patches=[mock.patch.object(saved_profiles,"keyring_module",lambda:None),mock.patch.object(bridge_api,"_folder_dialog",lambda window:folder)]
        for patcher in patches:patcher.start()
        try:
            bridge=AiFuturesAPI()
            catalog_path=os.path.join(folder,"catalog.json")
            with open(catalog_path,"w",encoding="utf-8") as handle:json.dump(bridge.catalog(),handle)
            completed=subprocess.run(["node",PROFILE_SCRIPT,catalog_path,folder],capture_output=True,text=True,encoding="utf-8",timeout=120,cwd=ROOT)
            self.assertEqual(0,completed.returncode,completed.stderr)
            os.remove(catalog_path)
            self.assertEqual(folder,bridge.pick_output_folder()["path"])
            raw=json.loads(completed.stdout)
            self.assertEqual("aiFutures.profile_save",raw["create"]["method"])
            created=bridge.profile_save(*raw["create"]["args"])
            uid=created["id"]
            payloads=json.loads(json.dumps(raw).replace("0000000000000000",uid))
            self.assertEqual(("UI test profile","profile-"+uid,folder,True),(created["name"],created["dataset_key"],created["settings"]["output"]["folder"],created["valid"]))
            self.assertFalse(created["pseudonyms_stable"])
            saved=bridge.profile_save(*payloads["save"]["args"])
            self.assertEqual(folder,saved["settings"]["output"]["folder"])
            self.assertEqual(1,service.approve_source(saved["settings"],"db:Notes")["approved"])
            for name in ("effectiveFull","effectiveIncremental"):
                checked=service.validate_config(payloads[name])
                self.assertTrue(checked["valid"],checked["errors"])
                self.assertEqual("profile-"+uid,checked["settings"]["dataset_key"])
            def run(method,arguments):
                poll=getattr(bridge,method)(*arguments)
                return jobs.wait(poll["job_id"],120)
            first=run("start_from_profile",payloads["fullStart"]["args"])
            self.assertEqual("done",first["state"],first.get("message"))
            self.assertEqual(("1.0.0",None),(first["result"]["dataset_version"],first["result"]["changes"]))
            self.assertEqual(["1.0.0"],[item["dataset_version"] for item in bridge.history_list(*payloads["history"]["args"])["items"]])
            second=run("start_from_profile",payloads["incrementalStart"]["args"])
            self.assertEqual("done",second["state"],second.get("message"))
            self.assertEqual({"base_version":"1.0.0","added":0,"changed":0,"unchanged":1,"deleted":0},second["result"]["changes"])
            self.assertEqual(("1.1.0","zip"),(second["result"]["dataset_version"],second["result"]["mode"]))
            repeat_arguments=[first["job_id"]]+payloads["repeat"]["args"][1:]
            third=run("history_repeat",repeat_arguments)
            self.assertEqual(("done","1.1.1",None),(third["state"],third["result"]["dataset_version"],third["result"]["changes"]))
            listed=bridge.history_list(*payloads["historyAll"]["args"])
            self.assertEqual(["1.1.1","1.1.0","1.0.0"],[item["dataset_version"] for item in listed["items"]])
            self.assertEqual({"added":0,"changed":0,"unchanged":1,"deleted":0,"base_version":"1.0.0"},listed["items"][1]["changes"])
            summary=bridge.profiles_list()["profiles"][0]
            self.assertEqual(("1.1.2","1.1.1"),(summary["next_version"],summary["next_base_version"]))
            report=bridge.validate_package(listed["items"][1]["output_path"])
            self.assertTrue(report["valid"],report)
            forget_arguments=[first["job_id"],None]
            self.assertEqual(payloads["forget"]["args"][1:],forget_arguments[1:])
            self.assertEqual({"forgotten":1,"split_assignments":0},bridge.history_forget(*forget_arguments))
            self.assertEqual(2,bridge.history_forget(*payloads["forgetDataset"]["args"])["forgotten"])
            removed=bridge.profile_delete(*payloads["remove"]["args"])
            self.assertTrue(removed["deleted"]);self.assertEqual(1,removed["reviews_forgotten"])
            self.assertEqual([],bridge.profiles_list()["profiles"])
        finally:
            for patcher in patches:patcher.stop()
            shutil.rmtree(folder,ignore_errors=True)
