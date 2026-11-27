import copy,json,os,subprocess,sys,unittest
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import ROOT
from Cores.Services.ai_futures import contracts,layout,models,profiles,registry,schema_lite
KEY=b"fake-test-pseudonym-key-0001"
OTHER_KEY=b"fake-test-pseudonym-key-0002"
def note_record(**changes):
    fields={"content":"<p>Request a TGS for every SPN.</p>","note_name":"Kerberoasting","group_name":"AD/Kerberos"}
    values=dict(id=models.stable_id("note","db:Notes","7"),record_type="note",title="Kerberoasting",content=fields["content"],content_format="html",source=models.source_info("db:Notes","7",fields,adapter="Cores.Services.ai_futures.adapters.notes:NotesAdapter"),category_path=["AD","Kerberos"],tags=["kerberos","ad"],platform=["windows"],technology=["Active Directory"],relationships=[models.relationship("links_to",models.stable_id("note","db:Notes","8")),models.relationship("tied_to_target",models.target_entity("default","a1b2c3",KEY))],created_at="2026-01-02T10:00:00+00:00",updated_at="2026-01-03 11:00:00")
    values.update(changes)
    return models.Record(**values).finalized()
def finding_record():
    cve=models.entity_id("cve","CVE-2024-1234")
    return models.Record(id=models.stable_id("finding","db:ReportFindings","rpt1/f1"),record_type="finding",title="SMB signing not required",content="Signing is disabled on the file server.",source=models.source_info("db:ReportFindings","rpt1/f1",{"title":"SMB signing not required"}),severity="medium",confidence="high",assessment="confirmed",observations=[models.observation("service","445/tcp microsoft-ds",state="observed",observed_at="2026-01-02")],interpretation="Relay attacks are possible inside the network.",scores={"cvss":[models.cvss_entry("4.0","CVSS:4.0/AV:N/AC:L/AT:N/PR:N/UI:N/VC:H/VI:H/VA:N/SC:N/SI:N/SA:N",8.8,"high"),models.cvss_entry("3.1","CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:N",9.1,"critical")],"epss":models.epss_entry(0.42,["CVE-2024-1234"]),"kev":False},references=[models.reference("cwe","CWE-311",url="https://cwe.mitre.org/data/definitions/311.html")],relationships=[models.relationship("references_cve",cve,epss=0.42,kev=False),models.relationship("maps_to_attack",models.entity_id("attack","t1557.001")),models.relationship("has_cwe",models.entity_id("cwe","311")),models.relationship("affects_target",models.target_entity("default","a1b2c3",KEY)),models.relationship("part_of",models.stable_id("report","db:Reports","rpt1")),models.relationship("derived_from",models.stable_id("finding_template","db:FindingLibrary","lib1"))]).finalized()
class StableIdTests(unittest.TestCase):
    def test_stable_id_is_deterministic_and_scoped(self):
        first=models.stable_id("note","db:Notes","7")
        self.assertEqual(first,models.stable_id("note","db:Notes","7"))
        self.assertEqual(first,models.stable_id("note"," db:Notes ","7 "))
        self.assertRegex(first,models.RECORD_ID_PATTERN);self.assertTrue(first.startswith("note:"))
        self.assertEqual("note:"+models.sha256_text("loya-ai-record-v1\x1fnote\x1fdb:Notes\x1f7")[:24],first)
        others={models.stable_id("note","db:Notes","8"),models.stable_id("note_revision","db:Notes","7"),models.stable_id("note","db:NotesHistory","7")}
        self.assertNotIn(first,others);self.assertEqual(3,len(others))
        with self.assertRaises(ValueError):models.stable_id("bogus","db:Notes","7")
    def test_unicode_forms_give_the_same_id(self):
        self.assertEqual(models.stable_id("note","db:Notes","caf\u00e9"),models.stable_id("note","db:Notes","cafe\u0301"))
    def test_derived_id(self):
        parent=models.stable_id("note","db:Notes","7")
        chunk=models.derived_id(parent,"chunk:0")
        self.assertEqual(chunk,models.derived_id(parent,"chunk:0"));self.assertNotEqual(chunk,models.derived_id(parent,"chunk:1"))
        self.assertTrue(chunk.startswith("note:"));self.assertTrue(models.derived_id(parent,"x","generated_example").startswith("generated_example:"))
        with self.assertRaises(ValueError):models.derived_id("not-an-id","x")
class HashTests(unittest.TestCase):
    def test_content_hash_is_deterministic(self):
        self.assertEqual(note_record().content_hash,note_record().content_hash)
        self.assertRegex(note_record().content_hash,models.HASH_PATTERN)
    def test_hash_ignores_identity_review_time_and_provenance(self):
        base=note_record().content_hash
        self.assertEqual(base,note_record(id=models.stable_id("note","db:Notes","99")).content_hash)
        self.assertEqual(base,note_record(review_status=models.REVIEW_APPROVED,updated_at="2030-01-01").content_hash)
        self.assertEqual(base,note_record(source=models.source_info("db:Notes","99",{"other":1})).content_hash)
    def test_hash_follows_content(self):
        base=note_record()
        self.assertNotEqual(base.content_hash,note_record(content="<p>Changed</p>").content_hash)
        self.assertNotEqual(base.content_hash,note_record(tags=["kerberos"]).content_hash)
        self.assertNotEqual(base.content_hash,note_record(category_path=["Kerberos","AD"]).content_hash)
        self.assertEqual(base.content_hash,note_record(relationships=list(reversed(base.relationships))).content_hash)
        self.assertEqual(base.content_hash,note_record(interpretation="",platform=["windows"]).content_hash)
        self.assertNotEqual(base.content_hash,note_record(interpretation="Only on old domains.").content_hash)
    def test_line_endings_and_unicode_are_normalized(self):
        self.assertEqual(note_record(content="a\r\nb\u00e9").content_hash,note_record(content="a\nbe\u0301").content_hash)
    def test_source_hash_tracks_the_source_row(self):
        first=models.source_hash({"content":"x","note_name":"A"})
        self.assertEqual(first,models.source_hash({"note_name":"A","content":"x"}))
        self.assertNotEqual(first,models.source_hash({"content":"y","note_name":"A"}))
    def test_hash_matches_the_dict_form(self):
        record=finding_record()
        self.assertEqual(record.content_hash,models.content_hash(record.to_dict()))
    def test_nan_is_refused(self):
        with self.assertRaises(ValueError):models.canonical_json({"score":float("nan")})
        with self.assertRaises(ValueError):models.canonical_json({"value":object()})
class PseudonymTests(unittest.TestCase):
    def test_target_entity(self):
        first=models.target_entity("default","a1b2c3",KEY)
        self.assertEqual(first,models.target_entity("default","a1b2c3",KEY))
        self.assertRegex(first,models.ENTITY_ID_PATTERNS["target"])
        self.assertNotIn("a1b2c3",first)
        self.assertNotEqual(first,models.target_entity("default","a1b2c3",OTHER_KEY))
        self.assertNotEqual(first,models.target_entity("other","a1b2c3",KEY))
        with self.assertRaises(ValueError):models.target_entity("default","a1b2c3",b"short")
        with self.assertRaises(ValueError):models.target_entity("default","",KEY)
        with self.assertRaises(ValueError):models.entity_id("target","a1b2c3")
    def test_context_uses_its_key(self):
        context=contracts.ExportContext(export_id="x",pseudonym_key=KEY)
        self.assertEqual(models.target_entity("p","t",KEY),context.target_entity("p","t"))
        self.assertNotIn(KEY.decode(),repr(context))
class EntityTests(unittest.TestCase):
    def test_entity_ids_are_normalized(self):
        self.assertEqual("cve:CVE-2024-1234",models.entity_id("cve"," cve-2024-1234 "))
        self.assertEqual("attack:T1110.003",models.entity_id("attack","t1110.003"))
        self.assertEqual("cwe:CWE-79",models.entity_id("cwe","79"))
        for namespace,value in (("cve","2024-1234"),("attack","T11"),("cwe","XSS"),("nope","x")):
            with self.assertRaises(ValueError):models.entity_id(namespace,value)
    def test_relationship_targets(self):
        with self.assertRaises(ValueError):models.relationship("links_to","10.0.0.5")
        with self.assertRaises(ValueError):models.relationship("made_up",models.stable_id("note","db:Notes","1"))
        index=models.relationship("indexes",models.stable_id("note","db:Notes","8"),rule="group",position=0)
        self.assertEqual({"rule":"group","position":0},index["attributes"])
class RecordTests(unittest.TestCase):
    def test_round_trip(self):
        record=finding_record()
        data=record.to_dict()
        self.assertEqual(list(data),[name for name in models.FIELD_ORDER if name in data])
        again=models.Record.from_dict(json.loads(json.dumps(data)))
        self.assertEqual(data,again.to_dict())
        self.assertNotIn("platform",data);self.assertNotIn("entity_id",data)
        self.assertIn("platform",record.to_dict(omit_empty=False))
    def test_from_dict_is_strict(self):
        data=finding_record().to_dict();data["target_value"]="10.0.0.5"
        with self.assertRaises(ValueError):models.Record.from_dict(data)
        with self.assertRaises(ValueError):models.Record.from_dict({"id":"x"})
    def test_timestamps_are_normalized(self):
        record=note_record()
        self.assertEqual("2026-01-02T10:00:00Z",record.created_at);self.assertEqual("2026-01-03T11:00:00",record.updated_at)
        self.assertIsNone(models.normalize_timestamp("yesterday"));self.assertEqual("2026-01-01",models.normalize_timestamp("2026-01-01"))
    def test_adapters_start_pending(self):
        self.assertEqual(models.REVIEW_PENDING,note_record().review_status)
class ValidationTests(unittest.TestCase):
    def test_valid_records_pass(self):
        for record in (note_record(),finding_record()):self.assertEqual([],models.validate_record(record),record.record_type)
    def test_tampering_is_caught(self):
        data=note_record().to_dict()
        broken=copy.deepcopy(data);broken["content"]="changed after hashing"
        self.assertTrue(any("content_hash" in error for error in models.validate_record(broken)))
        cases=[("record_type","secret"),("severity","urgent"),("review_status","maybe"),("content_hash","md5:abc"),("id","note:XYZ"),("extra_field",1)]
        for name,value in cases:
            broken=copy.deepcopy(data);broken[name]=value
            self.assertTrue(models.validate_record(broken),name)
        broken=copy.deepcopy(data);del broken["source"]
        self.assertTrue(models.validate_record(broken))
        broken=copy.deepcopy(data);broken["id"]=models.stable_id("command","db:Notes","7")
        self.assertIn("$.id: the id prefix must be the record type",models.validate_record(broken))
        broken=copy.deepcopy(data);broken["source"]["licenses"]=["made-up"]
        self.assertTrue(models.validate_record(broken))
        broken=copy.deepcopy(data);broken["relationships"]=[{"type":"links_to","target":"dc01.corp.local"}]
        self.assertTrue(models.validate_record(broken))
    def test_score_ranges(self):
        data=finding_record().to_dict()
        data["scores"]["epss"]["score"]=1.5;data["content_hash"]=models.content_hash(data)
        self.assertTrue(any("epss" in error for error in models.validate_record(data)))
class SchemaTests(unittest.TestCase):
    def setUp(self):self.schema=models.record_schema()
    def test_schema_uses_only_supported_keywords(self):
        self.assertEqual([],schema_lite.unsupported_keywords(self.schema))
        with open(os.path.join(schema_lite.SCHEMA_DIR,models.RECORD_SCHEMA_FILE),encoding="utf-8") as handle:text=handle.read()
        self.assertNotIn("\n\n",text);self.assertNotIn("\r",text)
    def test_schema_matches_the_model(self):
        properties=self.schema["properties"];definitions=self.schema["$defs"]
        self.assertEqual(set(models.FIELD_ORDER),set(properties))
        self.assertEqual(set(models.REQUIRED_FIELDS),set(self.schema["required"]))
        self.assertEqual(models.RECORD_SCHEMA_VERSION,properties["schema_version"]["const"])
        self.assertEqual(list(models.RECORD_TYPES),properties["record_type"]["enum"])
        self.assertEqual(list(models.CONTENT_FORMATS),properties["content_format"]["enum"])
        self.assertEqual(list(models.SEVERITIES)+[None],properties["severity"]["enum"])
        self.assertEqual(list(models.CONFIDENCE_LEVELS)+[None],properties["confidence"]["enum"])
        self.assertEqual(list(models.EVIDENCE_STATES)+[None],properties["assessment"]["enum"])
        self.assertEqual(list(models.EVIDENCE_STATES),definitions["observation"]["properties"]["state"]["enum"])
        self.assertEqual(list(models.REVIEW_STATUSES),properties["review_status"]["enum"])
        self.assertEqual(list(models.RELATIONSHIP_TYPES),definitions["relationship"]["properties"]["type"]["enum"])
        self.assertEqual(list(models.REFERENCE_KINDS),definitions["reference"]["properties"]["kind"]["enum"])
        self.assertEqual(list(models.CVSS_VERSIONS),definitions["cvss"]["properties"]["version"]["enum"])
        self.assertEqual(list(models.EPSS_BASES),definitions["epss"]["properties"]["basis"]["enum"])
        self.assertEqual(list(models.RECORD_ORIGINS),definitions["source"]["properties"]["origin"]["enum"])
        self.assertEqual(models.RECORD_ID_PATTERN,properties["id"]["pattern"])
        self.assertEqual(models.HASH_PATTERN,properties["content_hash"]["pattern"])
        self.assertEqual(models.TIMESTAMP_PATTERN,definitions["timestamp"]["pattern"])
        self.assertEqual(set(models.EVIDENCE_STATES),set(models.EVIDENCE_STATE_LABELS))
        self.assertEqual(["Observed","Suspected","Confirmed","False Positive","Informational","Inconclusive","Not Tested"],[models.EVIDENCE_STATE_LABELS[s] for s in models.EVIDENCE_STATES])
    def test_schema_validator_basics(self):
        schema={"type":"object","required":["a"],"additionalProperties":False,"properties":{"a":{"type":"integer","minimum":1},"b":{"type":"array","items":{"enum":["x"]}}}}
        self.assertEqual([],schema_lite.validate({"a":2,"b":["x"]},schema))
        self.assertTrue(schema_lite.validate({"a":True},schema));self.assertTrue(schema_lite.validate({"a":0},schema))
        self.assertTrue(schema_lite.validate({"a":1,"b":["y"]},schema));self.assertTrue(schema_lite.validate({"a":1,"c":1},schema))
class ProfileAndLayoutTests(unittest.TestCase):
    def test_profile_ids_follow_the_plan(self):
        self.assertEqual(("rag","sft","cpt","dpo","tool","evidence","methodology","vulnerability","reporting","evaluation","complete"),profiles.PROFILE_IDS)
        self.assertEqual(profiles.PROFILE_IDS,tuple(profile.id for profile in profiles.PROFILES))
    def test_profiles_are_consistent(self):
        covered=set()
        for profile in profiles.PROFILES:
            for file_format in profile.formats+profile.optional_formats:self.assertIn(file_format,layout.FILE_FORMATS,profile.id)
            for record_type in profile.record_types:self.assertIn(record_type,models.RECORD_TYPES,profile.id)
            self.assertRegex(profile.session,r"^S3\d$")
            if profile.id==profiles.COMPLETE:continue
            covered.update(profile.record_types)
            self.assertIn(layout.top_folder(profile.folder),layout.PACKAGE_FOLDERS,profile.id)
            self.assertTrue(profile.converter.startswith(profiles.CONVERTER_PACKAGE+"."),profile.id)
            for path in profile.primary_files:
                self.assertTrue(path.startswith(profile.folder+"/"),path)
                self.assertTrue(layout.is_safe_relative_path(path.replace("*","example")),path)
        self.assertEqual(set(models.RECORD_TYPES),covered)
        self.assertTrue(profiles.get(profiles.SFT).needs_expected_answers and profiles.get(profiles.DPO).needs_expected_answers and profiles.get(profiles.EVALUATION).needs_expected_answers)
        self.assertEqual(tuple(p for p in profiles.PROFILE_IDS if p!="complete"),profiles.expand(["complete","rag"]))
        with self.assertRaises(ValueError):profiles.get("raw_db")
    def test_layout_paths(self):
        self.assertEqual(("schemas","metadata","knowledge","tools","vulnerabilities","methodology","evidence","reporting","training","evaluation","validation","utilities"),layout.PACKAGE_FOLDERS)
        self.assertEqual(("README.md","manifest.json","checksums.sha256"),layout.ROOT_FILES)
        for path in ("manifest.json","knowledge/chunks.jsonl","training/sft/train.jsonl",layout.RECORD_SCHEMA_PATH)+tuple(layout.METADATA_FILES.values())+tuple(layout.VALIDATION_FILES.values()):self.assertTrue(layout.is_safe_relative_path(path),path)
        for path in ("../x.jsonl","/etc/passwd","knowledge/../../x","C:/x","knowledge\\x","Note_LOYA_V1.db","data/x.json","knowledge/.hidden",""):self.assertFalse(layout.is_safe_relative_path(path),path)
        self.assertEqual("acme-web-v1.2.0",layout.package_name("ACME Web!","1.2.0"))
        with self.assertRaises(ValueError):layout.package_name("x","2")
        self.assertEqual((0.8,0.1,0.1),layout.DEFAULT_SPLIT_RATIOS);self.assertEqual(42,layout.DEFAULT_SPLIT_SEED);self.assertEqual((800,100),(layout.DEFAULT_CHUNK_TOKENS,layout.DEFAULT_CHUNK_OVERLAP))
class ContractTests(unittest.TestCase):
    def test_missing_components_load_as_none(self):
        self.assertIsNone(profiles.load_component("Cores.Services.ai_futures.converters.not_written_yet:Nothing"))
        self.assertIsNone(profiles.load_component(""))
        self.assertIs(contracts.ExportContext,profiles.load_component("Cores.Services.ai_futures.contracts:ExportContext"))
        self.assertIsNone(contracts.adapter_class("db:TargetLoot"))
        with self.assertRaises(ValueError):contracts.writer_class("exe")
    def test_component_paths_are_inside_the_package(self):
        paths=[path for _name,path in contracts.PROCESSORS+contracts.QUALITY_CHECKS]+list(contracts.WRITERS.values())+[contracts.APPROVAL_STORE,contracts.SPLITTER,contracts.PACKAGE_WRITER,contracts.DRAFTER]
        for path in paths:self.assertRegex(path,r"^Cores\.Services\.ai_futures\.[a-z_.]+:[A-Z][A-Za-z]+$",path)
        self.assertEqual(set(layout.FILE_FORMATS),set(contracts.WRITERS))
    def test_context_cancel_and_lock(self):
        events=[]
        context=contracts.ExportContext(export_id="e1",progress=lambda *a:events.append(a))
        context.check_cancelled();context.report("read",1,3)
        self.assertEqual([("read",1,3)],events)
        with self.assertRaises(ValueError):context.report("upload",1)
        context.is_locked=lambda:True
        with self.assertRaises(contracts.ExportLocked):context.check_cancelled()
        context.is_locked=None;context.cancel()
        with self.assertRaises(contracts.ExportCancelled):context.check_cancelled()
    def test_context_selection_is_explicit(self):
        context=contracts.ExportContext(export_id="e1")
        self.assertFalse(context.selected("db:Notes"))
        context=contracts.ExportContext(export_id="e1",source_keys=("db:Notes","db:NotesHistory","doc:Profiles/*/target_values.json","db:TargetLoot"))
        self.assertTrue(context.selected("db:Notes"));self.assertTrue(context.selected("db:NoteTargets"));self.assertTrue(context.selected("doc:Profiles/p1/target_values.json"))
        self.assertFalse(context.selected("db:NotesHistory"));self.assertFalse(context.selected("db:TargetLoot"));self.assertFalse(context.selected("db:Commands"))
        context.include_review=True
        self.assertTrue(context.selected("db:NotesHistory"));self.assertFalse(context.selected("db:TargetLoot"))
    def test_results_carry_codes_not_values(self):
        record=note_record()
        self.assertEqual(contracts.ACCEPT,contracts.ProcessResult(record).decision)
        contracts.ProcessResult(record,contracts.QUARANTINE,("possible_secret",))
        with self.assertRaises(ValueError):contracts.ProcessResult(record,contracts.REJECT,("password Winter2024!",))
        with self.assertRaises(ValueError):contracts.ProcessResult(record,"maybe")
        with self.assertRaises(ValueError):contracts.Issue("Bad Code","error","x")
        with self.assertRaises(ValueError):contracts.Issue("near_duplicate","fatal","x")
    def test_output_row_split_placeholder(self):
        row=contracts.OutputRow("sft","training/sft/{split}.jsonl","jsonl",{"messages":[]})
        with self.assertRaises(ValueError):row.resolved_path()
        row.split="validation";self.assertEqual("training/sft/validation.jsonl",row.resolved_path())
        self.assertEqual("knowledge/chunks.jsonl",contracts.OutputRow("rag","knowledge/chunks.jsonl","jsonl",{}).resolved_path())
    def test_base_classes_are_abstract(self):
        context=contracts.ExportContext(export_id="e1")
        for call in (lambda:contracts.SourceAdapter().iter_records(context),lambda:contracts.Processor().process(None,context),lambda:contracts.Sanitizer().sanitize_text("",context),lambda:contracts.Converter().convert(None,context),lambda:contracts.Writer().open("",""),lambda:contracts.PackageWriter().abort(),lambda:contracts.Drafter().draft([],context),lambda:contracts.Splitter().assign([],context),lambda:contracts.QualityCheck().check([],context),lambda:contracts.ApprovalStore().forget("x")):
            with self.assertRaises(NotImplementedError):call()
    def test_converter_accepts_only_approved_records_of_its_profile(self):
        class Rag(contracts.Converter):profile_id=profiles.RAG
        self.assertFalse(Rag().accepts(note_record()))
        self.assertTrue(Rag().accepts(note_record(review_status=models.REVIEW_APPROVED)))
        self.assertFalse(Rag().accepts(finding_record()))
    def test_adapter_access_follows_the_registry(self):
        class Loot(contracts.SourceAdapter):source_keys=("db:TargetLoot",)
        class Notes(contracts.SourceAdapter):source_keys=("db:Notes","doc:Profiles/*/target_values.json")
        context=contracts.ExportContext(export_id="e1")
        with self.assertRaises(registry.SourceDenied):Loot().check_access(context)
        Notes().check_access(context)
        self.assertEqual(("db:Notes",),Notes().concrete_keys(context))
    def test_optional_dependencies_are_not_imported(self):
        code="import sys;from Cores.Services.ai_futures import contracts,registry,models,profiles,layout;print(sorted(m for m in ('pyarrow','yaml','jsonschema') if m in sys.modules))"
        flags=getattr(subprocess,"CREATE_NO_WINDOW",0)
        out=subprocess.run([sys.executable,"-c",code],cwd=ROOT,capture_output=True,text=True,timeout=60,creationflags=flags)
        self.assertEqual(0,out.returncode,out.stderr);self.assertEqual("[]",out.stdout.strip())
if __name__=="__main__":unittest.main()
