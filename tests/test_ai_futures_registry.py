import json,os,re,sys,tempfile,shutil,unittest
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData,ROOT
from Cores import common_db,doc_store
from Cores.Services import cve_index,reports_service,work_export
from Cores.Services.ai_futures import models,registry
MINIMUM_EXCLUSIONS=("db:TargetLoot","doc:Targets.json","doc:Targes.json","doc:Profiles/abc123/Targets.json","doc:terminal_sessions.json","db:ReportEvidenceEvents","db:TerminalJobs","db:ChainRuns","db:ChainRunLogs","dir:job_output","file:job_output/job-1.log","file:settings.json","settings:portable","settings:mini_window.favorites","db:Secrets","keyring","db:AuditEvents","file:security_audit.jsonl","dir:external_agents","file:external_agents/connections/claude.json","doc:external_agents/usage.json","file:Note_LOYA_V1.db","file:Note_LOYA_V1.db-wal","file:Note_LOYA_V1.key","db:AppDocs","db:CommandRuns","db:RecycleBin","doc:profiles.json","dir:_backups","external:Backups","external:Logs","doc:note_draft_recovery.json")
LONG_DASHES="["+chr(0x2013)+chr(0x2014)+"]"
_CREATE_RX=re.compile(r"CREATE\s+(?:VIRTUAL\s+)?TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?([A-Za-z_][A-Za-z0-9_]*)",re.I)
def _top_fields(fields):return {str(field).split(".",1)[0].replace("[]","") for field in fields}
class DenyByDefaultTests(unittest.TestCase):
    def test_unregistered_sources_are_denied(self):
        for key in ("db:BrandNewTable","doc:brand_new.json","file:brand_new.bin","dir:brand_new","cveindex:brand_new","asset:attack/LICENSE.txt","builtin:something","nonsense",""):
            source=registry.decision(key)
            self.assertEqual(registry.EXCLUDED,source.classification,key)
            self.assertFalse(source.registered,key)
            self.assertFalse(registry.is_readable(key,include_review=True),key)
            self.assertEqual({},registry.project(key,{"a":1}),key)
            with self.assertRaises(registry.SourceDenied):registry.require_readable(key,include_review=True)
    def test_minimum_exclusions(self):
        for key in MINIMUM_EXCLUSIONS:
            source=registry.decision(key)
            self.assertTrue(source.registered,key)
            self.assertEqual(registry.EXCLUDED,source.classification,key)
            self.assertFalse(registry.is_readable(key,include_review=True),key)
            self.assertEqual("",source.adapter,key)
    def test_review_sources_need_explicit_selection(self):
        for key in ("db:NotesHistory","doc:ai_sessions/abc.json","doc:QuicSpace.json","db:ReportEvidence","dir:Attachments","derived:Profiles/p1/Targets.json#services"):
            self.assertEqual(registry.REVIEW,registry.decision(key).classification,key)
            self.assertFalse(registry.is_readable(key),key)
            with self.assertRaises(registry.SourceDenied):registry.require_readable(key)
            self.assertTrue(registry.require_readable(key,include_review=True).readable,key)
            self.assertEqual(registry.APPROVAL_RECORD,registry.decision(key).approval,key)
        self.assertEqual(registry.APPROVAL_BULK,registry.decision("db:Notes").approval)
    def test_selectable_sources(self):
        default={source.key for source in registry.selectable_sources()}
        everything={source.key for source in registry.selectable_sources(include_review=True)}
        self.assertIn("db:Notes",default);self.assertNotIn("db:NotesHistory",default);self.assertIn("db:NotesHistory",everything)
        for source in registry.selectable_sources(include_review=True):
            self.assertFalse(source.relationship_only or source.parent,source.key);self.assertTrue(source.readable,source.key)
        self.assertTrue(default<=everything)
        self.assertFalse(everything&{key for key in MINIMUM_EXCLUSIONS})
class LookupTests(unittest.TestCase):
    def test_patterns_and_enclosing_folders(self):
        cases={"doc:Profiles/abc/Targets.json":"doc:Profiles/*/Targets.json","doc:Profiles/abc/target_values.json":"doc:Profiles/*/target_values.json","doc:Profiles/abc/other.json":"dir:Profiles","file:Attachments/7/a.png":"dir:Attachments","file:Attachments/_pending/x.png":"dir:Attachments/_pending","doc:ai_sessions/abc.json":"doc:ai_sessions/*.json","doc:ai_sessions/nested/abc.json":"dir:ai_sessions","cveindex:cve_fts_data":"cveindex:cve_fts_*","cveindex:cve_fts":"cveindex:cve_fts","asset:cve/cve-index.sqlite.xz":"asset:cve","derived:Profiles/p1/Targets.json#services":"derived:Profiles/*/Targets.json#services","doc:\\Profiles\\abc\\Targets.json":"doc:Profiles/*/Targets.json","doc:Profiles/../Targets.json":"dir:Profiles"}
        for key,expected in cases.items():self.assertEqual(expected,registry.decision(key).key,key)
    def test_review_folder_does_not_open_docs_inside_it(self):
        self.assertFalse(registry.decision("doc:Attachments/x.json").registered)
    def test_key_helpers(self):
        self.assertEqual("db:Notes",registry.table_key("Notes"));self.assertEqual("doc:Profiles/a/Targets.json",registry.doc_key("Profiles\\a\\Targets.json"))
        self.assertEqual("cveindex:cve",registry.cve_index_key("cve"));self.assertTrue(registry.is_table_registered("Notes"));self.assertFalse(registry.is_table_registered("Nope"))
class ProjectionTests(unittest.TestCase):
    def test_unknown_and_denied_fields_are_dropped(self):
        row={"id":1,"report_id":2,"uid":"u","title":"T","severity":"high","brand_new_column":"x","data":json.dumps({"description":"d","affected":[{"name":"dc01","value":"10.0.0.5"}],"cves":[{"id":"CVE-2024-1234"}],"new_key":"y"})}
        out=registry.project("db:ReportFindings",row)
        self.assertEqual({"id":1,"report_id":2,"uid":"u","title":"T","severity":"high","data":{"description":"d","cves":[{"id":"CVE-2024-1234"}]}},out)
        self.assertNotIn("10.0.0.5",json.dumps(out))
    def test_nested_lists_and_pseudonym_inputs(self):
        snapshot={"v":1,"title":"R","profile_id":"p1","meta":{"client":"ACME","report_type":"Web"},"targets":[{"name":"dc01"}],"findings":[{"title":"F","affected":[{"value":"10.0.0.5"}],"targets":[{"name":"dc01"}],"cves":[]}]}
        out=registry.project("db:ReportVersions",{"id":1,"report_id":1,"snapshot":json.dumps(snapshot)})
        self.assertEqual({"v":1,"title":"R","meta":{"report_type":"Web"},"findings":[{"title":"F","cves":[]}]},out["snapshot"])
        self.assertEqual({"profile_id":"p1"},registry.pseudonym_inputs("db:Reports",{"profile_id":"p1","title":"x"}))
        target={"id":"t1","name":"dc01","values":{"IPv4":"10.0.0.5"},"services":[{"port":445,"proto":"tcp","service":"microsoft-ds","version":"","state":"open"}]}
        self.assertEqual({"services":[{"port":445,"proto":"tcp","service":"microsoft-ds","version":""}]},registry.project("derived:Targets.json#services",target))
        self.assertEqual({"id":"t1"},registry.pseudonym_inputs("derived:Targets.json#services",target))
    def test_broken_json_is_dropped_not_passed_through(self):
        self.assertEqual({"id":1},registry.project("db:Reports",{"id":1,"meta":"{not json"}))
        self.assertEqual({},registry.project("db:TargetLoot",{"secret":"Winter2024!"}))
    def test_row_filter_keeps_recordings_out(self):
        self.assertTrue(registry.row_allowed("db:ReportEvidence",{"kind":"command"}))
        self.assertFalse(registry.row_allowed("db:ReportEvidence",{"kind":"recording"}))
        self.assertFalse(registry.row_allowed("db:TargetLoot",{"kind":"password"}))
class RegistryShapeTests(unittest.TestCase):
    def test_entries_are_well_formed(self):
        self.assertEqual(len(registry.SOURCES),len(registry.BY_KEY))
        for source in registry.SOURCES:
            self.assertIn(source.classification,registry.CLASSIFICATIONS,source.key)
            self.assertIn(source.kind,registry.KEY_KINDS,source.key)
            self.assertIn(source.origin,registry.ORIGINS,source.key)
            self.assertTrue(source.reason.strip(),source.key)
            self.assertNotRegex(source.reason,LONG_DASHES,source.key)
            if source.classification==registry.EXCLUDED:
                self.assertEqual(("",(),(),(),""),(source.adapter,source.record_types,source.allowed_fields,source.pseudonymized_fields,source.parent),source.key)
                continue
            self.assertTrue(source.licenses,source.key)
            for license_id in source.licenses:self.assertIn(license_id,registry.LICENSES,source.key)
            self.assertTrue(source.allowed_fields,source.key)
            self.assertFalse(set(source.allowed_fields)&set(source.denied_fields),source.key)
            self.assertFalse(set(source.allowed_fields)&set(source.pseudonymized_fields),source.key)
            for record_type in source.record_types:self.assertIn(record_type,models.RECORD_TYPES,source.key)
            if source.parent or source.relationship_only:
                self.assertEqual(("",()),(source.adapter,source.record_types),source.key)
                self.assertTrue(registry.decision(source.parent).readable,source.key)
            else:
                self.assertTrue(source.adapter.startswith(registry.ADAPTER_PACKAGE+"."),source.key)
                self.assertRegex(source.adapter,r"^[A-Za-z_.]+:[A-Z][A-Za-z]+Adapter$",source.key)
                self.assertTrue(source.record_types,source.key)
    def test_licenses_have_a_notice(self):
        for license_id,info in registry.LICENSES.items():
            self.assertRegex(license_id,r"^[a-z0-9-]{2,40}$");self.assertTrue(info["name"] and info["notice"],license_id)
    def test_reserved_schema_steps(self):
        steps=sorted(registry.RESERVED_SCHEMA_STEPS)
        self.assertGreaterEqual(steps[0],22)
        self.assertFalse(set(steps)&set(registry.SPARE_SCHEMA_STEPS))
        for step,(table,session) in registry.RESERVED_SCHEMA_STEPS.items():
            self.assertEqual(registry.EXCLUDED,registry.decision("db:"+table).classification,table)
            self.assertRegex(session,r"^S\d{2}$")
class CoverageTests(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
    def tearDown(self):self.iso.stop()
    def fresh_tables(self):
        from Cores.Services import targets_service
        with common_db.connection() as con:common_db.ensure_schema(con)
        self.assertTrue(targets_service._save_last_seen_map(common_db.db_path(),{}))
        with common_db.connection() as con:
            names=[row[0] for row in con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
            columns={name:[row[1] for row in con.execute('PRAGMA table_info("%s")'%name)] for name in names}
        return names,columns
    def test_every_table_of_a_fresh_database_has_a_decision(self):
        names,_=self.fresh_tables()
        self.assertIn("TargetLoot",names);self.assertIn("NoteTargets",names);self.assertIn("TargetKeyStats",names)
        missing=[name for name in names if not registry.is_table_registered(name)]
        self.assertEqual([],missing,"New tables need an AI Futures registry decision in Cores/Services/ai_futures/registry.py")
    def test_reserved_steps_that_shipped_created_their_table(self):
        names,_=self.fresh_tables()
        with common_db.connection() as con:recorded={row[0] for row in con.execute("SELECT version FROM SchemaMigrations").fetchall()}
        for step,(table,_session) in registry.RESERVED_SCHEMA_STEPS.items():
            if step in recorded:self.assertIn(table,names,f"schema step {step} was reserved for {table}")
        self.assertEqual(set(registry.RESERVED_SCHEMA_STEPS),set(registry.RESERVED_SCHEMA_STEPS)&recorded,"every reserved step has shipped")
    def test_every_column_of_a_readable_table_has_a_decision(self):
        _,columns=self.fresh_tables()
        for source in registry.SOURCES:
            if source.kind!="db" or not source.readable:continue
            self.assertIn(source.name,columns,source.key)
            named=_top_fields(source.allowed_fields)|_top_fields(source.pseudonymized_fields)|_top_fields(source.denied_fields)
            self.assertEqual(set(columns[source.name]),named,f"{source.key}: every column must be allowed, pseudonymized or denied")
    def test_every_create_table_in_the_code_has_a_decision(self):
        found=set()
        for folder,_dirs,files in os.walk(os.path.join(ROOT,"Cores")):
            for name in files:
                if not name.endswith(".py") or name=="cve_index.py":continue
                with open(os.path.join(folder,name),encoding="utf-8") as handle:found.update(_CREATE_RX.findall(handle.read()))
        self.assertIn("TargetLoot",found)
        self.assertEqual([],sorted(name for name in found if not registry.is_table_registered(name)))
    def test_cve_index_tables_have_a_decision(self):
        names=set()
        for sql in cve_index._SCHEMA+(cve_index._FTS_SQL,):names.update(_CREATE_RX.findall(sql))
        if cve_index.has_fts5():
            folder=tempfile.mkdtemp(prefix="loya_ai_cve_")
            try:
                con=cve_index.create(os.path.join(folder,"index.sqlite"))
                try:names.update(row[0] for row in con.execute("SELECT name FROM sqlite_master WHERE type='table'"))
                finally:con.close()
            finally:shutil.rmtree(folder,ignore_errors=True)
        self.assertIn("cve",names)
        self.assertEqual([],sorted(name for name in names if not registry.decision(registry.cve_index_key(name)).registered))
        self.assertEqual(registry.ELIGIBLE,registry.decision("cveindex:cve").classification)
        self.assertEqual(set(cve_index._COLS),set(registry.decision("cveindex:cve").allowed_fields))
    def test_every_doc_store_pattern_has_a_decision(self):
        for pattern in doc_store.DOC_PATTERNS:self.assertIn("doc:"+pattern,registry.BY_KEY,pattern)
    def test_work_export_classification_is_covered_and_never_loosened(self):
        for key,entry in work_export.CLASSIFICATION.items():
            source=registry.lookup(key)
            self.assertIsNotNone(source,key)
            if entry["class"]==work_export.MACHINE:self.assertEqual(registry.EXCLUDED,source.classification,key)
            if entry["class"]==work_export.REBUILDABLE and source.classification!=registry.EXCLUDED:self.assertEqual(registry.ORIGIN_PUBLIC,source.origin,key)
    def test_finding_and_report_keys_have_a_decision(self):
        self.assertEqual(set(reports_service._DATA_KEYS),set(registry.FINDING_DATA_ALLOWED)|set(registry.FINDING_DATA_DENIED))
        self.assertEqual(set(reports_service._META_STR),set(registry.REPORT_META_ALLOWED)|set(registry.REPORT_META_DENIED))
        self.assertIn("affected",registry.FINDING_DATA_DENIED)
        self.assertIn("client",registry.REPORT_META_DENIED)
class BuiltinShapeTests(unittest.TestCase):
    def assert_keys_decided(self,key,items):
        source=registry.decision(key)
        named=_top_fields(source.allowed_fields)|_top_fields(source.denied_fields)
        for item in items:self.assertEqual(set(item),named,key)
    def test_builtin_sources_match_their_data(self):
        from Cores.Services import ai_element_rules,flow_demos,report_templates
        self.assert_keys_decided("builtin:report_templates.BUILTIN",report_templates.BUILTIN)
        self.assert_keys_decided("builtin:report_templates.LIBRARY",report_templates.LIBRARY)
        self.assert_keys_decided("builtin:flow_demos.DEMOS",flow_demos.DEMOS)
        self.assertEqual(("meaning","element","aliases"),registry.decision("builtin:ai_element_rules.ELEMENT_MEANINGS").allowed_fields)
        for item in ai_element_rules.ELEMENT_MEANINGS:self.assertEqual(3,len(item))
    def test_attack_asset_matches_its_data(self):
        with open(os.path.join(ROOT,"Assets","attack","attack-enterprise.json"),encoding="utf-8") as handle:data=json.load(handle)
        self.assert_keys_decided("asset:attack/attack-enterprise.json",[data])
        fields={field.split(".",1)[1] for field in registry.decision("asset:attack/attack-enterprise.json").allowed_fields if field.startswith("techniques[].")}
        for technique in data["techniques"][:50]:self.assertEqual(set(technique),fields)
class DocumentationTests(unittest.TestCase):
    def read(self,name):
        with open(os.path.join(ROOT,"Docs",name),encoding="utf-8") as handle:return handle.read()
    def test_docs_follow_the_house_style(self):
        for name in ("AI-FUTURES-SOURCES.md","AI-FUTURES-CONTRACTS.md"):
            text=self.read(name)
            self.assertNotIn("\n\n",text,name);self.assertNotIn("\r",text,name);self.assertNotRegex(text,LONG_DASHES,name)
    def test_inventory_page_matches_the_registry(self):
        rows=dict(re.findall(r"^\| `([^`]+)` \| (eligible|review|excluded) \|",self.read("AI-FUTURES-SOURCES.md"),re.M))
        self.assertEqual({source.key:source.classification for source in registry.SOURCES},rows)
        counts={name:sum(1 for source in registry.SOURCES if source.classification==name) for name in registry.CLASSIFICATIONS}
        self.assertIn(f"{len(registry.SOURCES)} registered sources: {counts['eligible']} eligible, {counts['review']} review, {counts['excluded']} excluded.",self.read("AI-FUTURES-SOURCES.md"))
    def test_contract_page_matches_the_code(self):
        from Cores.Services.ai_futures import contracts,profiles
        text=self.read("AI-FUTURES-CONTRACTS.md")
        mapped=set(re.findall(r"^\| `adapters/([a-z_]+)\.py` \| `([A-Za-z]+)` \|",text,re.M))
        expected={tuple(source.adapter.split(":",1)[0].rsplit(".",1)[1:]+[source.adapter.split(":",1)[1]]) for source in registry.SOURCES if source.adapter}
        self.assertEqual(expected,mapped)
        for profile in profiles.PROFILES:
            if profile.converter:self.assertIn("`"+profile.converter.split("ai_futures.",1)[1]+"`",text,profile.id)
        for _name,path in contracts.PROCESSORS+contracts.QUALITY_CHECKS:self.assertIn(path.rsplit(":",1)[1],text,path)
        for step,(table,session) in registry.RESERVED_SCHEMA_STEPS.items():self.assertIn(f"| {step} | `{table}` | {session} |",text)
if __name__=="__main__":unittest.main()
