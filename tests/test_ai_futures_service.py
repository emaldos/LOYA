import importlib.util,inspect,json,os,shutil,sys,tempfile,threading,unittest
from unittest import mock
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData,ROOT
from Cores import common_db
from Cores.Services.ai_futures import contracts,jobs,layout,models,profiles,registry,service
from Cores.Services.ai_futures.quality import validate as quality_validate
from Cores.Services.ai_futures.writers import package
VALIDATOR=os.path.join(ROOT,"tools","ai_futures","validate_dataset.py")
def load_validator():
    spec=importlib.util.spec_from_file_location("test_service_validate_dataset",VALIDATOR)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
def config(**changes):
    value={"sources":["db:Notes"],"profiles":["rag"]}
    value.update(changes)
    return value
class IsolatedCase(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData();self.dir=self.isolated.start()
        common_db.set_locked(False)
        with common_db.connection() as connection:common_db.ensure_schema(connection)
        self.output=tempfile.mkdtemp(prefix="loya_test_output_")
    def tearDown(self):
        common_db.set_locked(False)
        service.forget_session_keys()
        shutil.rmtree(self.output,ignore_errors=True)
        self.isolated.stop()
class ConfigTests(IsolatedCase):
    def test_defaults_are_filled_in(self):
        settings=service.normalize_config(config(output={"folder":self.output}))
        self.assertEqual(("adhoc","LOYA dataset","1.0.0",None),(settings["dataset_key"],settings["dataset_name"],settings["dataset_version"],settings["base_version"]))
        self.assertEqual((42,(0.8,0.1,0.1),800,100),(settings["split_seed"],settings["split_ratios"],settings["chunk_tokens"],settings["chunk_overlap"]))
        self.assertEqual(service.DEFAULT_LIMITS,settings["limits"])
        self.assertEqual({"mode":"folder","folder":os.path.realpath(self.output)},settings["output"])
        self.assertEqual({"cve_scope":"all"},settings["options"])
        self.assertFalse(settings["include_utilities"])
    def test_denied_and_unknown_sources_are_refused(self):
        for key in ("db:TargetLoot","file:settings.json","doc:Targets.json","db:AppDocs","db:NoSuchTable","keyring","db:AiReviewApprovals","dir:job_output"):
            with self.subTest(key):
                with self.assertRaises(ValueError) as caught:service.normalize_config(config(sources=[key]),require_output=False)
                self.assertIn("never reads",str(caught.exception))
    def test_review_sources_need_explicit_opt_in(self):
        with self.assertRaises(ValueError) as caught:service.normalize_config(config(sources=["db:ReportFindings"],profiles=["evidence"]),require_output=False)
        self.assertIn("explicit selection and review",str(caught.exception))
        settings=service.normalize_config(config(sources=["db:ReportFindings","db:ReportTargets"],profiles=["evidence"],include_review=True),require_output=False)
        self.assertEqual(["db:ReportFindings","db:ReportTargets"],settings["sources"])
    def test_child_sources_need_their_parent(self):
        with self.assertRaises(ValueError) as caught:service.normalize_config(config(sources=["db:NoteTargets"]),require_output=False)
        self.assertIn("db:Notes",str(caught.exception))
    def test_bad_settings_are_refused(self):
        bad=[config(dataset_version="1.0"),config(base_version="v2"),config(profiles=["nope"]),config(profiles=[]),config(sources=[]),config(unknown=1),config(options={"unknown":1}),config(options={"cve_scope":"some"}),config(options={"cve_scope":"selected"}),config(options={"cve_ids":["CVE-12"]}),config(options={"rag":{"chunk_mode":"heading","bad":1}}),config(options={"excluded_licenses":["gpl"]}),config(options={"cve_published_from":"2024-02-01","cve_published_to":"2024-01-01"}),config(options={"cve_published_from":"yesterday"}),config(options={"sft":{"frameworks":["text_only"]}}),config(split={"ratios":[0.5,0.5,0.5]}),config(split={"seed":-1}),config(chunk={"tokens":800,"overlap":700}),config(limits={"max_rows":0}),config(limits={"max_threads":2}),config(dataset_key="bad key!"),config(output={"mode":"cloud"})]
        for value in bad:
            with self.subTest(value):
                with self.assertRaises(ValueError):service.normalize_config(value,require_output=False)
    def test_output_folder_rules(self):
        with self.assertRaises(ValueError):service.normalize_config(config())
        with self.assertRaises(ValueError):service.normalize_config(config(output={"folder":os.path.join(self.output,"missing")}))
        inside=os.path.join(self.dir,"exports");os.makedirs(inside)
        with self.assertRaises(ValueError) as caught:service.normalize_config(config(output={"folder":inside}))
        self.assertIn("outside the LOYA data folder",str(caught.exception))
        with self.assertRaises(ValueError):service.normalize_config(config(output={"folder":"relative/path"}))
    def test_options_are_normalized_and_reach_the_context(self):
        settings=service.normalize_config(config(sources=["db:CveRecords","cveindex:cve"],profiles=["vulnerability","cpt","rag"],include_utilities=True,options={"cve_scope":"referenced","cve_products":"Example, CMS","excluded_licenses":["nvd-terms"],"evidence_max_chars":"5000","optional_formats":["parquet","yaml"],"cpt":{"txt":"false","min_tokens":4,"frameworks":"text_only"},"rag":{"chunk_mode":"token","markdown_files":False}}),require_output=False)
        options=settings["options"]
        self.assertEqual(["Example","CMS"],options["cve_products"])
        self.assertEqual(5000,options["evidence_max_chars"])
        self.assertEqual({"cpt":["parquet"],"methodology":["yaml"],"vulnerability":["parquet"]},options["optional_formats"])
        self.assertEqual({"txt":False,"min_tokens":4,"frameworks":["text_only"]},options["cpt"])
        context=service.build_context(settings,bytearray(32))
        self.assertTrue(context.options["include_utilities"])
        self.assertEqual(set(),context.options["referenced_cve_ids"])
        self.assertEqual(("db:CveRecords","cveindex:cve"),context.source_keys)
        self.assertEqual(("vulnerability","cpt","rag"),context.profile_ids)
        self.assertIs(common_db.is_locked,context.is_locked)
    def test_validate_config_reports_errors_warnings_and_name(self):
        report=service.validate_config(config(sources=["db:Notes","db:FindingLibrary"],profiles=["rag","evidence"],dataset_name="Fake Lab",dataset_version="2.1.0"))
        self.assertTrue(report["valid"]);self.assertEqual("fake-lab-v2.1.0",report["package_name"])
        self.assertTrue(any("Commands" in item for item in report["warnings"]))
        self.assertTrue(any("Evidence analysis" in item for item in report["warnings"]))
        self.assertFalse(report["needs_pin"]);self.assertFalse(report["needs_password"])
        self.assertNotIn("folder",report["settings"]["output"])
        broken=service.validate_config(config(sources=["db:TargetLoot"]))
        self.assertFalse(broken["valid"]);self.assertIn("never reads",broken["errors"][0])
        zipped=service.validate_config(config(output={"mode":"encrypted","folder":os.path.join(self.output,"missing")}))
        self.assertFalse(zipped["valid"]);self.assertTrue(zipped["needs_password"])
    def test_catalog_lists_only_readable_sources_and_installed_profiles(self):
        catalog=service.catalog()
        keys={item["key"] for item in catalog["sources"]}
        self.assertIn("db:Notes",keys);self.assertIn("db:ReportFindings",keys)
        for key in ("db:TargetLoot","doc:Targets.json","db:NoteTargets","file:settings.json"):self.assertNotIn(key,keys)
        notes=[item for item in catalog["sources"] if item["key"]=="db:Notes"][0]
        self.assertEqual(["db:NoteTargets"],notes["children"]);self.assertFalse(notes["opt_in"])
        self.assertEqual(list(profiles.PROFILE_IDS),[item["id"] for item in catalog["profiles"]])
        self.assertTrue(all(item["installed"] for item in catalog["profiles"]))
        self.assertEqual(["folder","zip","encrypted"],catalog["output_modes"])
        self.assertEqual(contracts.CONTRACT_VERSION,catalog["contract_version"])
        json.dumps(catalog)
class MappingTests(unittest.TestCase):
    def record(self,record_type,attributes,source_key):
        return models.Record(id=models.stable_id(record_type,source_key,"1"),record_type=record_type,title="Fake",content="Fake test content",source=models.source_info(source_key,"1",{"id":1}),attributes=attributes).finalized()
    def test_chain_steps_get_the_command_source_converters_read(self):
        record=self.record("chain",{"steps":[{"position":0,"command_id":1,"src":"CommandsNotes"}]},"db:Playbooks")
        mapped=service.map_attributes(record)
        self.assertEqual("CommandsNotes",mapped.attributes["steps"][0]["command_src"])
        self.assertEqual(models.content_hash(mapped),mapped.content_hash)
        self.assertEqual([],models.validate_record(mapped.to_dict()))
        from Cores.Services.ai_futures.converters import methodology
        workflow=methodology.MethodologyConverter().linear_workflow(mapped)
        self.assertEqual(models.stable_id("command","db:CommandsNotes","1"),workflow["steps"][0]["uses_command"])
    def test_cve_products_come_from_affected_entries(self):
        record=self.record("cve",{"affected":[{"vendor":"Example","product":"CMS"},{"product":"Lib"}]},"db:CveRecords")
        self.assertEqual(["Example CMS","Lib"],service.map_attributes(record).attributes["products"])
        same=self.record("note",{"x":1},"db:Notes")
        self.assertIs(same,service.map_attributes(same))
    def test_reason_codes_are_cleaned(self):
        self.assertEqual("removed_password",service.strip_stage("secrets.removed_password"))
        self.assertEqual("source_skipped_bad_row",service.clean_code("source skipped: Bad-Row"))
        self.assertEqual("x_9lives",service.clean_code("9lives"))
        self.assertEqual({"license":2},dict(service.skipped_counts(type("C",(),{"skipped":{"license":2,"filter":0}})())))
        self.assertEqual({"no_content":2},dict(service.skipped_counts(type("C",(),{"skipped":[{"reason":"no_content"},{"reason":"no_content"}]})())))
class PackageSchemaTests(IsolatedCase):
    def test_profile_schemas_are_declared_per_file(self):
        context=contracts.ExportContext(export_id="test",dataset_name="Fake Lab",profile_ids=("rag",),pseudonym_key=b"fake-test-key-0123456789")
        writer=package.PackageWriter(self.output)
        writer.begin(context)
        with self.assertRaises(ValueError):writer.write_schema("knowledge/x.schema.json",{"type":"object"})
        with self.assertRaises(ValueError):writer.write_schema(layout.RECORD_SCHEMA_PATH,{"type":"object"})
        with self.assertRaises(ValueError):writer.write_schema("schemas/../x.schema.json",{"type":"object"})
        writer.write_schema("schemas/rag.document.schema.json",{"type":"object","required":["id"]},("knowledge/documents.jsonl",))
        with self.assertRaises(ValueError):writer.write_schema("schemas/rag.document.schema.json",{"type":"object"})
        record_id=models.stable_id("note","db:Notes","1")
        writer.write_rows([contracts.OutputRow("rag","knowledge/documents.jsonl","jsonl",{"id":record_id,"title":"Fake"},(record_id,))],context)
        result=writer.finalize({},context)
        entries={item["path"]:item for item in result["manifest"]["files"]}
        self.assertEqual("schemas/rag.document.schema.json",entries["knowledge/documents.jsonl"]["schema"])
        self.assertNotIn("schema",entries["schemas/record.schema.json"])
        report=load_validator().validate_package(result["path"])
        self.assertEqual(0,report.exit_code,report.as_dict()["issues"])
class ValidatorDetectionTests(unittest.TestCase):
    def test_converter_rows_are_not_mistaken_for_full_records(self):
        validator=load_validator()
        document={"schema_version":"1.0","id":models.stable_id("note","db:Notes","1"),"record_type":"note","title":"Fake","content":"Fake","content_hash":"sha256:"+"0"*64}
        self.assertFalse(validator.looks_like_record(document))
        self.assertTrue(validator.looks_like_record(dict(document,review_status="approved")))
        self.assertEqual([],quality_validate.SchemaCheck().row_issues(contracts.OutputRow("rag","knowledge/documents.jsonl","jsonl",document,(document["id"],))))
    def test_training_layouts_in_subfolders_keep_their_own_shape(self):
        validator=load_validator()
        self.assertEqual([],validator.profile_shape_errors("sft",{"conversations":[]},"training/sft/sharegpt/train.jsonl","train"))
        self.assertTrue(validator.profile_shape_errors("sft",{"conversations":[]},"training/sft/train.jsonl","train"))
class NoMcpExposureTests(unittest.TestCase):
    def test_no_ai_futures_tool_is_listed(self):
        from Cores.Services import ai_chat_service as chat
        from Cores.Services import ai_service as ai
        from Cores.Bridge import mcp_app_tools
        names=[tool.name for tool in chat._list_tools()]+[tool for tools in ai.PERMISSION_TOOL_MAP.values() for tool in tools]+list(mcp_app_tools.all_tool_names())
        self.assertTrue(names)
        for name in names:
            lowered=name.lower()
            self.assertFalse(any(part in lowered for part in ("ai_futures","aifutures","dataset","futures")),name)
        for key in ai.PERMISSION_TOOL_MAP:self.assertNotIn("futures",key.lower())
    def test_mcp_modules_never_import_the_export(self):
        for relative in ("Cores/Bridge/mcp_server.py","Cores/Bridge/mcp_app_tools.py","Cores/Bridge/mcp_cli_bridge.py","Cores/Services/ai_chat_service.py","Cores/Services/mcp_local_service.py"):
            with open(os.path.join(ROOT,*relative.split("/")),encoding="utf-8") as handle:text=handle.read()
            self.assertNotIn("ai_futures",text,relative);self.assertNotIn("aiFutures",text,relative)
class FakeWindow:
    def __init__(self,result):self.result=result;self.calls=0
    def create_file_dialog(self,*arguments,**keywords):
        self.calls+=1
        return self.result
class BridgeTests(IsolatedCase):
    def test_api_exposes_the_module_and_guards_it_while_locked(self):
        from Cores.Bridge import api
        bridge=api.Api()
        self.assertIsInstance(bridge.aiFutures,api.AiFuturesAPI)
        self.assertEqual(False,getattr(bridge.aiFutures.bind,"_serializable",True))
        self.assertIn("db:Notes",{item["key"] for item in bridge.aiFutures.catalog()["sources"]})
        common_db.set_locked(True)
        for name in ("catalog","validate","preview","start","poll","cancel","review_queue","decide","approve_source","pick_output_folder","validate_package"):
            with self.subTest(name):
                with self.assertRaises(ValueError) as caught:getattr(bridge.aiFutures,name)({})
                self.assertIn("locked",str(caught.exception))
        self.assertNotIn("aiFutures",api._LOCK_OPEN)
    def test_start_only_writes_to_a_folder_the_user_picked(self):
        from Cores.Bridge.ai_futures_api import AiFuturesAPI
        bridge=AiFuturesAPI()
        with self.assertRaises(ValueError) as caught:bridge.start(config(output={"folder":self.output}))
        self.assertIn("output folder",str(caught.exception))
        bridge.bind(FakeWindow([self.output]))
        picked=bridge.pick_output_folder()
        self.assertEqual(os.path.realpath(self.output),picked["path"])
        bridge.bind(FakeWindow(None))
        self.assertIsNone(bridge.pick_output_folder())
        with mock.patch.object(jobs.MANAGER,"start",return_value={"job_id":"aif-fake"}) as start:
            self.assertEqual({"job_id":"aif-fake"},bridge.start(config(output={"folder":self.output}),pin="",password=None))
        sent=start.call_args
        self.assertEqual(os.path.realpath(self.output),sent.args[0]["output"]["folder"])
        self.assertIsNone(sent.kwargs["pin"]);self.assertIsNone(sent.kwargs["password"])
        with self.assertRaises(ValueError):bridge.validate_package(self.output)
        bridge.bind(FakeWindow([self.output]))
        self.assertEqual("folder",bridge.pick_package("folder")["kind"])
        report=bridge.validate_package(self.output)
        self.assertFalse(report["valid"])
    def test_bridge_methods_match_the_service(self):
        from Cores.Bridge.ai_futures_api import AiFuturesAPI
        names={name for name,value in inspect.getmembers(AiFuturesAPI,inspect.isfunction) if not name.startswith("_")}
        self.assertEqual({"bind","catalog","validate","preview","review_queue","decide","approve_source","review_counts","forget_reviews","pick_output_folder","start","poll","cancel","pick_package","validate_package","profiles_list","profile_get","profile_save","profile_delete","start_from_profile","history_list","history_get","history_forget","history_repeat","drafting_status","drafting_preview","drafting_run","drafting_list","drafting_discard"},names)
class JobManagerTests(IsolatedCase):
    def test_idle_poll_and_unknown_jobs(self):
        manager=jobs.JobManager()
        self.assertEqual("idle",manager.poll()["state"])
        self.assertEqual({"cancelled":False,"state":"idle"},manager.cancel())
        with self.assertRaises(ValueError):manager.poll("aif-unknown")
    def test_start_is_refused_while_locked_or_busy(self):
        manager=jobs.JobManager()
        common_db.set_locked(True)
        with self.assertRaises(ValueError) as caught:manager.start(config(output={"folder":self.output}))
        self.assertIn("locked",str(caught.exception))
        common_db.set_locked(False)
        busy=jobs.Job("aif-busy",{});busy.state=jobs.RUNNING
        manager.jobs[busy.job_id]=busy
        with self.assertRaises(ValueError) as caught:manager.start(config(output={"folder":self.output}))
        self.assertIn("already running",str(caught.exception))
    def test_progress_maps_stages_to_a_rising_percent(self):
        job=jobs.Job("aif-test",{})
        job.progress("review",50,100)
        self.assertEqual((jobs.RUNNING,27),(job.state,job.percent))
        job.progress("review",10,100)
        self.assertEqual(27,job.percent)
        job.progress("write",1,2)
        self.assertEqual(88,job.percent)
        job.finish(jobs.DONE,result={"name":"x"})
        snapshot=job.snapshot()
        self.assertEqual((jobs.DONE,100,False),(snapshot["state"],snapshot["percent"],snapshot["active"]))
        self.assertEqual({"name":"x"},snapshot["result"])
    def test_finished_jobs_are_trimmed(self):
        manager=jobs.JobManager()
        for number in range(jobs.KEEP_FINISHED+3):
            job=jobs.Job(f"aif-{number}",{});job.state=jobs.DONE
            manager.jobs[job.job_id]=job
            manager._trim()
        self.assertEqual(jobs.KEEP_FINISHED,len(manager.jobs))
        self.assertEqual("aif-"+str(jobs.KEEP_FINISHED+2),manager.poll()["job_id"])
    def test_app_lock_hook_reaches_the_jobs_module(self):
        from Cores.Services import security_service
        with mock.patch.object(jobs.MANAGER,"on_app_lock") as hook:
            security_service._stop_ai_futures()
        hook.assert_called_once_with()
        service.session_pseudonym_key("adhoc")
        self.assertEqual(0,jobs.on_app_lock())
        self.assertEqual({},service._session_keys)
class SessionKeyTests(unittest.TestCase):
    def tearDown(self):service.forget_session_keys()
    def test_session_keys_are_copies_and_are_wiped(self):
        first=service.session_pseudonym_key("adhoc");second=service.session_pseudonym_key("adhoc")
        self.assertEqual(first,second);self.assertIsNot(first,second)
        self.assertEqual(service.PSEUDONYM_KEY_BYTES,len(first))
        self.assertNotEqual(first,service.session_pseudonym_key("other"))
        stored=service._session_keys["adhoc"]
        service.forget_session_keys("adhoc")
        self.assertEqual(bytes(len(stored)),bytes(stored))
        self.assertNotIn("adhoc",service._session_keys);self.assertIn("other",service._session_keys)
        service.forget_session_keys()
        self.assertEqual({},service._session_keys)
if __name__=="__main__":unittest.main()
