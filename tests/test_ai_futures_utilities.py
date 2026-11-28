import hashlib,importlib.util,io,json,os,re,shutil,subprocess,sys,tempfile,unittest,zipfile
from contextlib import redirect_stderr,redirect_stdout
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import ROOT
from Cores.Services.ai_futures import layout,models,profiles,schema_lite
TOOLS_DIR=os.path.join(ROOT,"tools","ai_futures")
TOOL_NAMES=("validate_dataset","dataset_statistics","convert_dataset")
RECORD_SCHEMA_SOURCE=os.path.join(ROOT,"Cores","Services","ai_futures","schemas","record.schema.json")
def load_tool(name):
    path=os.path.join(TOOLS_DIR,name+".py")
    existing=sys.modules.get(name)
    if existing is not None and os.path.abspath(getattr(existing,"__file__","") or "")==path:return existing
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    sys.modules[name]=module
    return module
validate_dataset=load_tool("validate_dataset")
dataset_statistics=load_tool("dataset_statistics")
convert_dataset=load_tool("convert_dataset")
def note(number,tags=("kerberos","ad")):
    natural=str(number)
    return models.Record(id=models.stable_id("note","db:Notes",natural),record_type="note",title=f"Fake note {number}",content=f"Test content {number} about Kerberos.",content_format="markdown",source=models.source_info("db:Notes",natural,{"note":natural}),tags=list(tags),category_path=["AD","Kerberos"],review_status="approved").finalized().to_dict()
def finding():
    return models.Record(id=models.stable_id("finding","db:ReportFindings","r1/f1"),record_type="finding",title="Fake finding",content="Test finding: signing is not required.",source=models.source_info("db:ReportFindings","r1/f1",{"title":"Fake finding"}),severity="medium",confidence="high",relationships=[models.relationship("references_cve",models.entity_id("cve","CVE-2024-1234")),models.relationship("part_of",models.stable_id("report","db:Reports","r1"))],references=[models.reference("url","https://example.com/a"),models.reference("cwe","CWE-311")],review_status="approved").finalized().to_dict()
RECORDS=[note(1),note(2),note(3),note(4),finding()]
def jsonl(rows):return "".join(json.dumps(row,ensure_ascii=False)+"\n" for row in rows).encode("utf-8")
def chunk(record):return {"id":models.derived_id(record["id"],"chunk:0"),"record_id":record["id"],"record_type":record["record_type"],"title":record["title"],"content":record["content"],"tags":["kerberos"],"token_estimate":10}
def conversation(record,split):return {"id":models.derived_id(record["id"],"sft:0"),"split":split,"record_ids":[record["id"]],"messages":[{"role":"system","content":"You are a test assistant."},{"role":"user","content":"What is "+record["title"]+"?"},{"role":"assistant","content":record["content"]}]}
def benchmark(record):return {"id":models.derived_id(record["id"],"eval:0"),"record_ids":[record["id"]],"question":"Is signing required?","expected_answer":"No."}
def package_files():
    with open(RECORD_SCHEMA_SOURCE,"rb") as handle:record_schema=handle.read()
    return {
        "README.md":b"# Fake test dataset\nSynthetic test package.\n",
        "schemas/record.schema.json":record_schema,
        "metadata/sources.json":json.dumps({"sources":["db:Notes","db:ReportFindings"]}).encode("utf-8"),
        "metadata/deletions.jsonl":b"",
        "knowledge/documents.jsonl":jsonl(RECORDS),
        "knowledge/chunks.jsonl":jsonl([chunk(record) for record in RECORDS[:4]]),
        "knowledge/documents/fake-note-1.md":b"# Fake note 1\nTest content 1 about Kerberos.\n",
        "training/sft/train.jsonl":jsonl([conversation(RECORDS[0],"train"),conversation(RECORDS[1],"train")]),
        "training/sft/validation.jsonl":jsonl([conversation(RECORDS[2],"validation")]),
        "training/sft/test.jsonl":jsonl([conversation(RECORDS[3],"test")]),
        "training/cpt/train.jsonl":jsonl([{"text":RECORDS[0]["content"],"record_ids":[RECORDS[0]["id"]]}]),
        "evaluation/benchmark.jsonl":jsonl([benchmark(RECORDS[4])]),
        "validation/statistics.json":b"{}",
    }
def profile_of(name):
    for profile in profiles.PROFILES:
        if profile.folder and name.startswith(profile.folder+"/"):return profile.id
    return ""
def build_manifest(files,changes=None):
    entries=[]
    for name in sorted(files):
        if name in layout.ROOT_FILES:continue
        data=files[name]
        extension=os.path.splitext(name)[1].lstrip(".")
        entry={"path":name,"file_format":extension,"sha256":hashlib.sha256(data).hexdigest(),"size_bytes":len(data),"profile_id":profile_of(name)}
        if extension=="jsonl":entry["rows"]=len([line for line in data.split(b"\n") if line.strip()])
        entries.append(entry)
    manifest={"format":"loya-ai-dataset","format_version":1,"dataset_name":"Fake test dataset","dataset_version":"1.0.0","base_version":None,"created_at":"2026-11-28T10:00:00Z","app_version":"1.0.4","profiles":["rag","sft","cpt","evaluation"],"sources":["db:Notes","db:ReportFindings"],"counts":{key:0 for key in layout.COUNT_KEYS},"splits":{"train":3,"validation":1,"test":1},"split_seed":42,"files":entries,"token_estimates":{"label":"estimated","total":40},"schema_versions":{"record":"1.0"},"licenses":["user-content"],"encrypted":False,"deletions":0}
    manifest.update(changes or {})
    return manifest
def finish(files,manifest_changes=None,manifest_bytes=None):
    complete=dict(files)
    complete["manifest.json"]=manifest_bytes if manifest_bytes is not None else json.dumps(build_manifest(files,manifest_changes),indent=2).encode("utf-8")
    complete["checksums.sha256"]="".join(hashlib.sha256(complete[name]).hexdigest()+"  "+name+"\n" for name in sorted(complete)).encode("utf-8")
    return complete
def write_folder(root,files):
    for name,data in files.items():
        path=os.path.join(root,*name.split("/"))
        os.makedirs(os.path.dirname(path),exist_ok=True)
        with open(path,"wb") as handle:handle.write(data)
    return root
def write_zip(path,files,prefix=""):
    with zipfile.ZipFile(path,"w",zipfile.ZIP_DEFLATED) as archive:
        for name,data in files.items():archive.writestr(prefix+name,data)
    return path
def read_jsonl(path):
    with open(path,"r",encoding="utf-8") as handle:return [json.loads(line) for line in handle if line.strip()]
class UtilityTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.class_temp=tempfile.mkdtemp(prefix="loya_ai_utilities_")
        cls.outside_tools=os.path.join(cls.class_temp,"standalone")
        os.makedirs(cls.outside_tools)
        for name in TOOL_NAMES:shutil.copy(os.path.join(TOOLS_DIR,name+".py"),cls.outside_tools)
    @classmethod
    def tearDownClass(cls):shutil.rmtree(cls.class_temp,ignore_errors=True)
    def setUp(self):
        self.temp=tempfile.mkdtemp(prefix="loya_ai_case_")
        self.addCleanup(shutil.rmtree,self.temp,True)
    def folder(self,files,name="fake-test-v1.0.0"):return write_folder(os.path.join(self.temp,name),files)
    def assertFails(self,path,exit_code,code):
        report=validate_dataset.validate_package(path)
        self.assertEqual(exit_code,report.exit_code,report.issues)
        self.assertIn(code,report.codes())
        return report
    def run_tool(self,name,*arguments,tools_dir=None,isolated=True,cwd=None):
        command=[sys.executable]+(["-I"] if isolated else [])+[os.path.join(tools_dir or self.outside_tools,name+".py")]+[str(argument) for argument in arguments]
        return subprocess.run(command,capture_output=True,text=True,encoding="utf-8",errors="replace",cwd=cwd or self.temp,timeout=120)
    def run_main(self,module,*arguments):
        output=io.StringIO();errors=io.StringIO()
        with redirect_stdout(output),redirect_stderr(errors):code=module.main([str(argument) for argument in arguments])
        return code,output.getvalue(),errors.getvalue()
class ContractSyncTests(unittest.TestCase):
    def test_layout_constants_match(self):
        for name in ("DATASET_FORMAT","DATASET_FORMAT_VERSION","DATASET_VERSION_PATTERN","README_FILE","MANIFEST_FILE","CHECKSUMS_FILE","SCHEMAS_DIR","METADATA_DIR","EVALUATION_DIR","VALIDATION_DIR","UTILITIES_DIR","PACKAGE_FOLDERS","ROOT_FILES","RECORD_SCHEMA_PATH","FILE_EXTENSIONS","SPLITS","TOKEN_ESTIMATE_LABEL","PACKAGE_ZIP_EXTENSION","PACKAGE_ENCRYPTED_EXTENSION","COUNT_KEYS","MANIFEST_FIELDS"):
            self.assertEqual(getattr(layout,name),getattr(validate_dataset,name),name)
        self.assertEqual(layout._SAFE_SEGMENT.pattern,validate_dataset.SAFE_SEGMENT_PATTERN)
        self.assertTrue(set(validate_dataset.REQUIRED_MANIFEST_FIELDS)<=set(layout.MANIFEST_FIELDS))
        self.assertTrue(set(validate_dataset.NON_DATA_FOLDERS)<=set(layout.PACKAGE_FOLDERS))
    def test_profile_constants_match(self):
        self.assertEqual({profile.id:profile.folder for profile in profiles.PROFILES},validate_dataset.PROFILE_FOLDERS)
        self.assertEqual(profiles.PROFILE_IDS,validate_dataset.PROFILE_IDS)
        self.assertEqual(profiles.COMPLETE,validate_dataset.COMPLETE_PROFILE)
    def test_manifest_profile_field_names_the_profile(self):
        self.assertEqual("rag",validate_dataset.profile_for_path("metadata/extra.jsonl",{"path":"metadata/extra.jsonl","profile":"rag"}))
        self.assertEqual("tool",validate_dataset.profile_for_path("metadata/extra.jsonl",{"path":"metadata/extra.jsonl","profile_id":"tool","profile":"rag"}))
        self.assertEqual("sft",validate_dataset.profile_for_path("training/sft/train.jsonl",{"path":"training/sft/train.jsonl","profile":""}))
        self.assertIsNone(validate_dataset.profile_for_path("metadata/extra.jsonl",{"path":"metadata/extra.jsonl","profile":"complete"}))
    def test_record_constants_match(self):
        for name,other in (("RECORD_SCHEMA_VERSION","RECORD_SCHEMA_VERSION"),("RECORD_TYPES","RECORD_TYPES"),("REQUIRED_FIELDS","RECORD_REQUIRED_FIELDS"),("HASH_FIELDS","HASH_FIELDS"),("UNORDERED_HASH_FIELDS","UNORDERED_HASH_FIELDS"),("RECORD_ID_PATTERN","RECORD_ID_PATTERN"),("TIMESTAMP_PATTERN","TIMESTAMP_PATTERN")):
            self.assertEqual(getattr(models,name),getattr(validate_dataset,other),name)
        self.assertEqual(schema_lite.SUPPORTED_KEYWORDS,validate_dataset.SCHEMA_KEYWORDS)
    def test_safe_path_rule_matches(self):
        for path in ("manifest.json","README.md","checksums.sha256","knowledge/chunks.jsonl","training/sft/train.jsonl","utilities/validate_dataset.py","../evil","/abs","C:/x","a\\b","knowledge/../x","knowledge/./x","stray.txt","knowledge/.hidden","knowledge/" + "a"*130,"knowledge/","","training//x","utilities/__pycache__/x.pyc"):
            self.assertEqual(layout.is_safe_relative_path(path),validate_dataset.is_safe_relative_path(path),path)
    def test_content_hash_matches_models(self):
        for record in RECORDS:
            self.assertEqual(models.content_hash(record),validate_dataset.content_hash(record))
            self.assertEqual(record["content_hash"],validate_dataset.content_hash(record))
        changed=dict(RECORDS[4],relationships=list(reversed(RECORDS[4]["relationships"])),tags=[])
        self.assertEqual(models.content_hash(changed),validate_dataset.content_hash(changed))
    def test_schema_checker_agrees_with_schema_lite(self):
        schema=schema_lite.load_schema("record.schema.json")
        variants=[dict(RECORDS[0]),dict(RECORDS[4]),dict(RECORDS[0],review_status="maybe"),dict(RECORDS[0],id="NOTE"),dict(RECORDS[0],extra=1),{key:value for key,value in RECORDS[0].items() if key!="title"},dict(RECORDS[4],scores={"cvss":[{"version":"9.9","vector":"x"}]}),dict(RECORDS[0],tags=["a","a"])]
        for variant in variants:
            self.assertEqual(bool(schema_lite.validate(variant,schema)),bool(validate_dataset.schema_errors(variant,schema)),variant.get("id"))
            self.assertEqual(sorted(error.split(":")[0] for error in schema_lite.validate(variant,schema)),sorted(error.split(":")[0] for error in validate_dataset.schema_errors(variant,schema)))
        self.assertEqual(schema_lite.unsupported_keywords({"type":"object","format":"x","properties":{"a":{"oneOf":[]}}}),validate_dataset.unsupported_keywords({"type":"object","format":"x","properties":{"a":{"oneOf":[]}}}))
    def test_tools_are_standalone_and_never_execute(self):
        for name in TOOL_NAMES:
            with open(os.path.join(TOOLS_DIR,name+".py"),"r",encoding="utf-8") as handle:text=handle.read()
            self.assertNotIn("Cores",text,name)
            for pattern in (r"\beval\(",r"\bexec\(",r"\bpickle\b",r"\bmarshal\b",r"\bimport\s+yaml",r"\byaml\.",r"\bsubprocess\b",r"os\.system",r"__import__",r"(?<!re\.)\bcompile\("):self.assertIsNone(re.search(pattern,text),name+" "+pattern)
            self.assertNotIn("\r",text);self.assertNotIn("\n\n",text);self.assertNotIn("\u2014",text);self.assertNotIn("\u2013",text)
    def test_readme_style(self):
        with open(os.path.join(TOOLS_DIR,"README.md"),"r",encoding="utf-8",newline="") as handle:text=handle.read()
        self.assertNotIn("\r",text);self.assertNotIn("\n\n",text);self.assertNotIn("\u2014",text);self.assertNotIn("\u2013",text)
        for name in TOOL_NAMES:self.assertIn(name+".py",text)
class ValidateTests(UtilityTestCase):
    def test_valid_folder_passes(self):
        report=validate_dataset.validate_package(self.folder(finish(package_files())))
        self.assertEqual(0,report.exit_code,report.issues)
        self.assertEqual([],report.issues);self.assertEqual([],report.warnings)
        self.assertEqual(13,report.checked_files);self.assertEqual(15,report.checked_rows)
    def test_valid_zip_and_wrapped_zip_pass(self):
        complete=finish(package_files())
        for prefix in ("","fake-test-v1.0.0/"):
            report=validate_dataset.validate_package(write_zip(os.path.join(self.temp,"fake"+str(len(prefix))+".zip"),complete,prefix))
            self.assertEqual(0,report.exit_code,report.issues)
    def test_valid_package_passes_outside_loya(self):
        path=write_zip(os.path.join(self.temp,"fake.zip"),finish(package_files()))
        result=self.run_tool("validate_dataset",path)
        self.assertEqual(0,result.returncode,result.stdout+result.stderr)
        self.assertTrue(result.stdout.startswith("VALID"))
        result=self.run_tool("validate_dataset",path,"--json")
        self.assertEqual(0,result.returncode);self.assertTrue(json.loads(result.stdout)["valid"])
        code,output,_=self.run_main(validate_dataset,path,"--quiet")
        self.assertEqual(0,code);self.assertEqual(1,len(output.strip().splitlines()))
    def test_tampered_checksum_fails(self):
        complete=finish(package_files())
        complete["knowledge/chunks.jsonl"]=complete["knowledge/chunks.jsonl"].replace(b"Kerberos",b"Kerberoz",1)
        path=self.folder(complete)
        report=self.assertFails(path,6,"checksum_mismatch")
        self.assertEqual({"knowledge/chunks.jsonl"},{issue["path"] for issue in report.issues})
        result=self.run_tool("validate_dataset",path)
        self.assertEqual(6,result.returncode);self.assertIn("checksum_mismatch",result.stdout)
        complete=finish(package_files())
        complete["checksums.sha256"]=re.sub(rb"^[0-9a-f]{64}",b"0"*64,complete["checksums.sha256"],count=1)
        self.assertFails(write_zip(os.path.join(self.temp,"tampered.zip"),complete),6,"checksum_mismatch")
    def test_missing_file_fails(self):
        complete=finish(package_files())
        del complete["training/sft/test.jsonl"]
        report=self.assertFails(self.folder(complete),6,"missing_file")
        self.assertIn("training/sft/test.jsonl",{issue["path"] for issue in report.issues})
        complete=finish(package_files())
        del complete["checksums.sha256"]
        self.assertFails(self.folder(complete,"no-checksums"),6,"checksums_missing")
    def test_extra_file_fails(self):
        complete=finish(package_files())
        complete["knowledge/extra.jsonl"]=b'{"id":"x"}\n'
        path=self.folder(complete)
        report=self.assertFails(path,6,"extra_file")
        self.assertIn("knowledge/extra.jsonl",{issue["path"] for issue in report.issues})
        self.assertEqual(6,self.run_tool("validate_dataset",path).returncode)
    def test_unsafe_paths_fail(self):
        complete=finish(package_files())
        for number,name in enumerate(("../evil.txt","/absolute.txt","knowledge/../../evil.txt","C:/evil.txt","stray.txt","knowledge/.hidden")):
            path=write_zip(os.path.join(self.temp,f"unsafe{number}.zip"),dict(complete,**{name:b"x"}))
            self.assertFails(path,4,"unsafe_path")
        self.assertEqual(4,self.run_tool("validate_dataset",os.path.join(self.temp,"unsafe0.zip")).returncode)
        self.assertFails(self.folder(dict(complete,**{"stray.txt":b"x"})),4,"unsafe_path")
        listed=dict(complete)
        listed["checksums.sha256"]+=("0"*64+"  ../outside.txt\n").encode("utf-8")
        self.assertFails(self.folder(listed,"listed"),4,"unsafe_checksum_path")
        path=os.path.join(self.temp,"duplicate.zip")
        write_zip(path,complete)
        with zipfile.ZipFile(path,"a") as archive:
            with self.assertWarns(UserWarning):archive.writestr("knowledge/chunks.jsonl",b"{}\n")
        self.assertFails(path,4,"unsafe_entry")
    def test_bad_json_line_fails(self):
        files=package_files()
        files["knowledge/chunks.jsonl"]+=b'{"id": "broken",\n'
        path=self.folder(finish(files))
        report=self.assertFails(path,7,"bad_json")
        self.assertIn(("knowledge/chunks.jsonl",5),{(issue["path"],issue["line"]) for issue in report.issues})
        result=self.run_tool("validate_dataset",path)
        self.assertEqual(7,result.returncode);self.assertIn("knowledge/chunks.jsonl:5",result.stdout)
        files=package_files()
        files["training/sft/train.jsonl"]+=b"[1,2]\n"+b"\xff\xfe\n"+b'{"value": NaN}\n'
        report=self.assertFails(self.folder(finish(files),"others"),7,"not_an_object")
        self.assertTrue({"not_utf8","bad_json"}<=set(report.codes()))
    def test_split_leak_fails(self):
        files=package_files()
        files["training/sft/test.jsonl"]=jsonl([conversation(RECORDS[3],"test"),conversation(RECORDS[0],"test")])
        path=self.folder(finish(files))
        report=self.assertFails(path,8,"split_leak")
        self.assertEqual(["split_leak"],report.codes())
        self.assertIn(RECORDS[0]["id"],"".join(issue["message"] for issue in report.issues))
        self.assertEqual(8,self.run_tool("validate_dataset",path).returncode)
        files=package_files()
        files["evaluation/benchmark.jsonl"]=jsonl([benchmark(RECORDS[4]),benchmark(RECORDS[1])])
        self.assertFails(self.folder(finish(files),"evaluation-leak"),8,"split_leak")
        files=package_files()
        files["training/sft/train.jsonl"]=jsonl([conversation(RECORDS[0],"train"),conversation(RECORDS[1],"test")])
        self.assertFails(self.folder(finish(files),"field"),8,"split_field_mismatch")
        files=package_files()
        files["training/cpt/test.jsonl"]=jsonl([{"text":"x","record_ids":[RECORDS[3]["id"]]}])
        self.assertEqual(0,validate_dataset.validate_package(self.folder(finish(files),"cross-profile-same-split")).exit_code)
    def test_manifest_problems_fail(self):
        files=package_files()
        self.assertFails(self.folder(finish(files,manifest_bytes=b"{not json"),"malformed"),5,"manifest_malformed")
        self.assertFails(self.folder(finish(files,{"format":"other"}),"format"),5,"manifest_format")
        self.assertFails(self.folder(finish(files,{"format_version":2}),"newer"),5,"manifest_format_newer")
        self.assertFails(self.folder(finish(files,{"dataset_version":"one"}),"version"),5,"manifest_dataset_version")
        self.assertFails(self.folder(finish(files,{"profiles":["rag","bogus"]}),"profiles"),5,"manifest_profile_unknown")
        manifest=build_manifest(files);del manifest["files"]
        self.assertFails(self.folder(finish(files,manifest_bytes=json.dumps(manifest).encode("utf-8")),"no-files"),5,"manifest_field_missing")
        complete=finish(files);del complete["manifest.json"]
        complete["checksums.sha256"]=b"".join(line+b"\n" for line in complete["checksums.sha256"].splitlines() if not line.endswith(b"manifest.json"))
        report=self.assertFails(self.folder(complete,"missing"),5,"manifest_missing")
        result=self.run_tool("validate_dataset",os.path.join(self.temp,"missing"))
        self.assertEqual(5,result.returncode)
    def test_record_and_profile_schemas(self):
        files=package_files()
        files["knowledge/documents.jsonl"]=jsonl(RECORDS[:4]+[dict(RECORDS[4],review_status="maybe")])
        self.assertFails(self.folder(finish(files),"record"),7,"record_schema")
        files=package_files()
        files["training/sft/train.jsonl"]=jsonl([conversation(RECORDS[0],"train"),{"record_ids":[RECORDS[1]["id"]],"prompt":"x"}])
        self.assertFails(self.folder(finish(files),"shape"),7,"profile_shape")
        files=package_files()
        files["schemas/sft.schema.json"]=json.dumps({"type":"object","required":["messages","quality"]}).encode("utf-8")
        report=self.assertFails(self.folder(finish(files),"profile-schema"),7,"profile_schema")
        self.assertEqual(4,len(report.issues))
        files=package_files()
        files["knowledge/documents.jsonl"]=jsonl([dict(RECORDS[0],content="Changed after hashing.")]+RECORDS[1:])
        report=validate_dataset.validate_package(self.folder(finish(files),"hash"))
        self.assertEqual(0,report.exit_code,report.issues)
        self.assertEqual(["content_hash_mismatch"],[warning["code"] for warning in report.warnings])
    def test_row_count_mismatch_fails(self):
        files=package_files()
        manifest=build_manifest(files)
        for entry in manifest["files"]:
            if entry["path"]=="knowledge/chunks.jsonl":entry["rows"]=99
        self.assertFails(self.folder(finish(files,manifest_bytes=json.dumps(manifest).encode("utf-8"))),7,"row_count_mismatch")
    def test_unreadable_sources(self):
        self.assertFails(os.path.join(self.temp,"nothing-here"),3,"package_unreadable")
        junk=os.path.join(self.temp,"junk.zip")
        with open(junk,"wb") as handle:handle.write(b"this is not a zip file")
        self.assertFails(junk,3,"package_unreadable")
        encrypted=os.path.join(self.temp,"fake.loyaai")
        with open(encrypted,"wb") as handle:handle.write(b"LOYA")
        self.assertFails(encrypted,3,"package_unreadable")
        self.assertEqual(3,self.run_tool("validate_dataset",junk).returncode)
    def test_lowest_exit_code_wins(self):
        files=package_files()
        files["training/sft/test.jsonl"]=jsonl([conversation(RECORDS[0],"test")])
        files["knowledge/chunks.jsonl"]+=b"{broken\n"
        complete=finish(files)
        complete["stray.txt"]=b"x"
        complete["knowledge/extra.jsonl"]=b"{}\n"
        report=self.assertFails(self.folder(complete),4,"unsafe_path")
        self.assertTrue({"split_leak","bad_json","extra_file"}<=set(report.codes()))
    def test_help_and_usage(self):
        for name in TOOL_NAMES:
            result=self.run_tool(name,"--help")
            self.assertEqual(0,result.returncode,result.stderr);self.assertIn("exit codes:",result.stdout);self.assertIn("usage:",result.stdout)
        self.assertEqual(2,self.run_tool("validate_dataset").returncode)
        self.assertEqual(2,self.run_tool("convert_dataset","x.jsonl").returncode)
class StatisticsTests(UtilityTestCase):
    def test_counts(self):
        statistics=dataset_statistics.compute_statistics(self.folder(finish(package_files())))
        self.assertEqual({"files":3,"rows":9,"documents":1,"splits":{}},statistics["profiles"]["rag"])
        self.assertEqual({"files":3,"rows":4,"documents":0,"splits":{"train":2,"validation":1,"test":1}},statistics["profiles"]["sft"])
        self.assertEqual({"files":1,"rows":1,"documents":0,"splits":{"train":1}},statistics["profiles"]["cpt"])
        self.assertEqual({"files":1,"rows":1,"documents":0,"splits":{"evaluation":1}},statistics["profiles"]["evaluation"])
        self.assertEqual({"train":3,"validation":1,"test":1,"evaluation":1},statistics["splits"])
        self.assertEqual({"note":13,"finding":2},statistics["record_types"])
        self.assertEqual({"kerberos":8,"ad":4},statistics["tags"])
        self.assertEqual(40,statistics["tokens"]["declared_rows"]);self.assertEqual(4,statistics["tokens"]["rows_with_estimate"]);self.assertEqual("estimated",statistics["tokens"]["label"])
        self.assertGreater(statistics["tokens"]["computed"],0)
        self.assertEqual({"exact_rows":0,"ids":0,"content_hashes":0},statistics["duplicates"])
        self.assertEqual(15,statistics["totals"]["files"]);self.assertEqual(15,statistics["totals"]["rows"]);self.assertEqual(0,statistics["totals"]["invalid_lines"])
        self.assertEqual("Fake test dataset",statistics["package"]["dataset_name"])
    def test_token_estimate_and_duplicates(self):
        self.assertEqual(2,dataset_statistics.estimate_tokens({"text":"abcdefgh"}))
        self.assertEqual(1,dataset_statistics.estimate_tokens({"a_long_key_name":"abc","number":12345}))
        files=package_files()
        rows=[chunk(record) for record in RECORDS[:4]]
        files["knowledge/chunks.jsonl"]=jsonl(rows+[rows[0],dict(rows[1],content="Other text.")])+b"{broken\n"
        files["knowledge/documents.jsonl"]=jsonl(RECORDS+[dict(RECORDS[0],id=models.stable_id("note","db:Notes","99"))])
        statistics=dataset_statistics.compute_statistics(write_zip(os.path.join(self.temp,"duplicates.zip"),finish(files)))
        self.assertEqual({"exact_rows":1,"ids":2,"content_hashes":1},statistics["duplicates"])
        self.assertEqual(1,statistics["totals"]["invalid_lines"])
    def test_cli_outside_loya(self):
        path=write_zip(os.path.join(self.temp,"fake.zip"),finish(package_files()))
        result=self.run_tool("dataset_statistics",path,"--json")
        self.assertEqual(0,result.returncode,result.stderr)
        self.assertEqual(dataset_statistics.compute_statistics(path)["profiles"],json.loads(result.stdout)["profiles"])
        result=self.run_tool("dataset_statistics",path)
        self.assertEqual(0,result.returncode);self.assertIn("sft: 3 files, 4 rows",result.stdout);self.assertIn("Tokens (estimated)",result.stdout)
        code,output,_=self.run_main(dataset_statistics,path,"--top","1")
        self.assertEqual(0,code);self.assertIn("kerberos 8",output);self.assertNotIn("ad 4",output)
        self.assertEqual(3,self.run_tool("dataset_statistics",os.path.join(self.temp,"missing.zip")).returncode)
class ConvertTests(UtilityTestCase):
    def source_file(self,name="chunks.jsonl"):
        path=os.path.join(self.temp,name)
        with open(path,"wb") as handle:handle.write(package_files()["knowledge/chunks.jsonl"])
        return path
    def test_jsonl_json_round_trip(self):
        source=self.source_file()
        as_json=os.path.join(self.temp,"chunks.json");back=os.path.join(self.temp,"back.jsonl")
        self.assertEqual(0,self.run_main(convert_dataset,source,"--to","json","--output",as_json)[0])
        with open(as_json,"r",encoding="utf-8") as handle:self.assertEqual(read_jsonl(source),json.load(handle))
        self.assertEqual(0,self.run_main(convert_dataset,as_json,"--to","jsonl","--output",back)[0])
        self.assertEqual(read_jsonl(source),read_jsonl(back))
        result=self.run_tool("convert_dataset",back,"--to","json","--output",os.path.join(self.temp,"outside.json"))
        self.assertEqual(0,result.returncode,result.stderr)
        with open(os.path.join(self.temp,"outside.json"),"r",encoding="utf-8") as handle:self.assertEqual(read_jsonl(source),json.load(handle))
    def test_package_to_markdown_for_rag(self):
        package=self.folder(finish(package_files()))
        output=os.path.join(self.temp,"markdown")
        code,printed,errors=self.run_main(convert_dataset,package,"--to","md","--output",output,"--file","knowledge/chunks.jsonl","--file","training/sft/train.jsonl")
        self.assertEqual(0,code,errors);self.assertIn("(4 rows)",printed)
        with open(os.path.join(output,"knowledge","chunks.md"),"r",encoding="utf-8") as handle:text=handle.read()
        self.assertTrue(text.startswith("# knowledge/chunks.jsonl\n"))
        self.assertEqual(4,text.count("\n## Fake note "));self.assertIn("Test content 1 about Kerberos.",text);self.assertIn("| Id | "+models.derived_id(RECORDS[0]["id"],"chunk:0")+" |",text);self.assertIn("| Tokens (estimated) | 10 |",text)
        with open(os.path.join(output,"training","sft","train.md"),"r",encoding="utf-8") as handle:text=handle.read()
        self.assertIn("**assistant:** Test content 1 about Kerberos.",text)
    def test_package_default_converts_every_profile_file(self):
        complete=finish(package_files())
        for source in (self.folder(complete),write_zip(os.path.join(self.temp,"fake.zip"),complete,"fake-test-v1.0.0/")):
            output=os.path.join(self.temp,"json-"+os.path.basename(source))
            code,_,errors=self.run_main(convert_dataset,source,"--to","json","--output",output)
            self.assertEqual(0,code,errors)
            written=sorted(os.path.relpath(os.path.join(folder,name),output).replace(os.sep,"/") for folder,_,names in os.walk(output) for name in names)
            self.assertEqual(["evaluation/benchmark.json","knowledge/chunks.json","knowledge/documents.json","training/cpt/train.json","training/sft/test.json","training/sft/train.json","training/sft/validation.json"],written)
            with open(os.path.join(output,"knowledge","documents.json"),"r",encoding="utf-8") as handle:self.assertEqual(RECORDS,json.load(handle))
    def test_parquet_needs_pyarrow(self):
        source=self.source_file()
        output=os.path.join(self.temp,"chunks.parquet")
        if convert_dataset.parquet_available():
            back=os.path.join(self.temp,"back.jsonl")
            self.assertEqual(0,self.run_main(convert_dataset,source,"--to","parquet","--output",output)[0])
            self.assertEqual(0,self.run_main(convert_dataset,output,"--to","jsonl","--output",back)[0])
            self.assertEqual(read_jsonl(source),read_jsonl(back))
            return
        code,_,errors=self.run_main(convert_dataset,source,"--to","parquet","--output",output)
        self.assertEqual(9,code);self.assertIn("pyarrow",errors);self.assertFalse(os.path.exists(output))
        result=self.run_tool("convert_dataset",source,"--to","parquet","--output",output)
        self.assertEqual(9,result.returncode);self.assertIn("pip install pyarrow",result.stderr)
        self.assertEqual([],[name for name in os.listdir(self.temp) if name.endswith(".part")])
    def test_refuses_invalid_package_unless_told(self):
        complete=finish(package_files())
        complete["knowledge/chunks.jsonl"]=complete["knowledge/chunks.jsonl"].replace(b"Kerberos",b"Kerberoz",1)
        package=self.folder(complete)
        output=os.path.join(self.temp,"out")
        code,_,errors=self.run_main(convert_dataset,package,"--to","md","--output",output)
        self.assertEqual(6,code);self.assertIn("checksum_mismatch",errors);self.assertFalse(os.path.exists(output))
        self.assertEqual(0,self.run_main(convert_dataset,package,"--to","md","--output",output,"--no-verify")[0])
    def test_output_rules(self):
        source=self.source_file()
        output=os.path.join(self.temp,"chunks.json")
        self.assertEqual(0,self.run_main(convert_dataset,source,"--to","json","--output",output)[0])
        self.assertEqual(10,self.run_main(convert_dataset,source,"--to","json","--output",output)[0])
        self.assertEqual(0,self.run_main(convert_dataset,source,"--to","json","--output",output,"--force")[0])
        package=self.folder(finish(package_files()))
        self.assertEqual(10,self.run_main(convert_dataset,package,"--to","md","--output",os.path.join(package,"knowledge","out"))[0])
        self.assertEqual(0,validate_dataset.validate_package(package).exit_code)
        self.assertEqual(2,self.run_main(convert_dataset,source,"--to","jsonl","--output",os.path.join(self.temp,"same.jsonl"))[0])
        markdown=os.path.join(self.temp,"notes.md")
        with open(markdown,"w",encoding="utf-8") as handle:handle.write("# x\n")
        self.assertEqual(2,self.run_main(convert_dataset,markdown,"--to","jsonl","--output",os.path.join(self.temp,"x.jsonl"))[0])
        self.assertEqual(3,self.run_main(convert_dataset,os.path.join(self.temp,"none.jsonl"),"--to","json","--output",os.path.join(self.temp,"none.json"))[0])
        broken=os.path.join(self.temp,"broken.jsonl")
        with open(broken,"wb") as handle:handle.write(b'{"a":1}\n{broken\n')
        code,_,errors=self.run_main(convert_dataset,broken,"--to","json","--output",os.path.join(self.temp,"broken.json"))
        self.assertEqual(7,code);self.assertIn("line 2",errors);self.assertFalse(os.path.exists(os.path.join(self.temp,"broken.json")))
class NoExecutionTests(UtilityTestCase):
    def test_dataset_content_is_never_executed(self):
        marker=os.path.join(self.temp,"executed.marker")
        planted=("import pathlib\npathlib.Path("+repr(marker)+").write_text('executed')\n").encode("utf-8")
        files=package_files()
        for name in ("json.py","argparse.py","hashlib.py","zipfile.py","re.py","sitecustomize.py","usercustomize.py","importlib.py"):files["utilities/"+name]=planted
        for name in TOOL_NAMES:
            with open(os.path.join(TOOLS_DIR,name+".py"),"rb") as handle:files["utilities/"+name+".py"]=handle.read()
        code_row={"id":models.derived_id(RECORDS[0]["id"],"chunk:9"),"record_id":RECORDS[0]["id"],"title":"__import__('os').system('echo planted')","content":"```python\n"+planted.decode("utf-8")+"```\n{{ self.__init__.__globals__ }} ${7*7}","code":planted.decode("utf-8")}
        files["knowledge/chunks.jsonl"]+=jsonl([code_row])
        files["methodology/workflows/run.yaml"]=("steps: !!python/object/apply:os.system ['python -c \"open("+repr(marker)+",\\'w\\')\"']\n").encode("utf-8")
        files["methodology/index.json"]=json.dumps({"__class__":"os.system","run":planted.decode("utf-8")}).encode("utf-8")
        package=self.folder(finish(files))
        utilities=os.path.join(package,"utilities")
        self.assertEqual(0,validate_dataset.validate_package(package).exit_code,validate_dataset.validate_package(package).issues)
        output=os.path.join(self.temp,"converted")
        for isolated in (True,False):
            self.assertEqual(0,self.run_tool("validate_dataset",package,tools_dir=utilities,isolated=isolated,cwd=utilities).returncode)
            self.assertEqual(0,self.run_tool("dataset_statistics",package,tools_dir=utilities,isolated=isolated,cwd=utilities).returncode)
            result=self.run_tool("convert_dataset",package,"--to","md","--output",output,"--force",tools_dir=utilities,isolated=isolated,cwd=utilities)
            self.assertEqual(0,result.returncode,result.stdout+result.stderr)
            self.assertFalse(os.path.exists(marker),"dataset content was executed")
        self.assertEqual(0,self.run_main(dataset_statistics,package)[0])
        self.assertEqual(0,self.run_main(convert_dataset,package,"--to","json","--output",os.path.join(self.temp,"json"))[0])
        self.assertFalse(os.path.exists(marker))
        with open(os.path.join(output,"knowledge","chunks.md"),"r",encoding="utf-8") as handle:self.assertIn(repr(marker),handle.read())
        self.assertFalse(os.path.exists(os.path.join(utilities,"__pycache__")))
        self.assertEqual(0,validate_dataset.validate_package(package).exit_code)
if __name__=="__main__":unittest.main()
