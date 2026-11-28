import fnmatch,json,os,re,shutil,subprocess,sys,tempfile,unittest
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import ROOT
import _ai_futures_example as example
from Cores import hidden_process
from Cores.Bridge import ai_futures_api
from Cores.Services.ai_futures import layout,profiles,schema_lite,service
from Cores.Services.ai_futures.converters import training
VALIDATOR=os.path.join(ROOT,"tools","ai_futures","validate_dataset.py")
PACKAGE=os.path.join(example.EXAMPLE_FOLDER,example.PACKAGE_NAME)
GUIDE="AI-FUTURES.md"
SCHEMAS="AI-DATASET-SCHEMAS.md"
SECURITY="AI-DATASET-SECURITY.md"
DEVELOPMENT="AI-FUTURES-DEVELOPMENT.md"
NEW_DOCS=(GUIDE,SCHEMAS,SECURITY,DEVELOPMENT)
LONG_DASHES=re.compile("[–—]")
UI_SCRIPTS={"ai-futures.js":"settings page","ai-futures-profiles.js":"profiles panel","ai-futures-drafting.js":"drafting panel"}
SIZE_LIMIT=160*1024
AI_FUTURES_FINDINGS=("SA-150","SA-160","SA-270","SA-271","SA-272","SA-273","SA-274","SA-275","SA-276")
def read_doc(name):
    with open(os.path.join(ROOT,"Docs",name),encoding="utf-8",newline="") as handle:return handle.read()
def sections(text):
    out=[];heading="";lines=[]
    for line in text.split("\n"):
        if line.startswith("## ") or line.startswith("### "):
            out.append((heading,"\n".join(lines)));heading=line;lines=[]
        else:lines.append(line)
    out.append((heading,"\n".join(lines)))
    return out
def section_for(text,path):
    found=[heading+"\n"+body for heading,body in sections(text) if "`"+path+"`" in heading]
    return found[0] if found else ""
def documented_name(text,path):
    if "`"+path+"`" in text:return path
    for profile in profiles.PROFILES:
        for pattern in profile.primary_files:
            if "*" in pattern and fnmatch.fnmatchcase(path,pattern) and "`"+pattern+"`" in text:return pattern
    return None
def package_files(root):return example.package_files(root)
def jsonl_keys(path):
    keys=set()
    with open(path,encoding="utf-8") as handle:
        for line in handle:
            if line.strip():keys.update(json.loads(line))
    return keys
def json_keys(path):
    with open(path,encoding="utf-8") as handle:value=json.load(handle)
    return set(value) if isinstance(value,dict) else set()
def file_shapes(root):
    shapes={}
    for name in package_files(root):
        path=os.path.join(root,*name.split("/"))
        if name.endswith(".jsonl"):shapes[name]=sorted(jsonl_keys(path))
        elif name.endswith(".json") and not name.startswith(layout.SCHEMAS_DIR+"/"):shapes[name]=sorted(json_keys(path))
    return shapes
def manifest_entries(root):
    with open(os.path.join(root,layout.MANIFEST_FILE),encoding="utf-8") as handle:manifest=json.load(handle)
    stable={entry["path"]:(entry.get("rows"),entry.get("profile"),entry.get("schema")) for entry in manifest["files"]}
    return manifest,stable
def run_validator(path):
    completed=subprocess.run([hidden_process.console_python(sys.executable),"-I",VALIDATOR,path,"--json","--max-issues","0"],capture_output=True,text=True,encoding="utf-8",timeout=300,creationflags=hidden_process.hidden_process_flags(),cwd=os.path.dirname(path))
    return completed.returncode,json.loads(completed.stdout) if completed.stdout.strip().startswith("{") else completed.stdout+completed.stderr
def ui_callers():
    callers={}
    for name,label in UI_SCRIPTS.items():
        with open(os.path.join(ROOT,"UI","js","components",name),encoding="utf-8") as handle:text=handle.read()
        for method in re.findall(r"\baif[pd]?Call\(\"([a-z_]+)\"",text):callers.setdefault(method,[]).append(label)
    return {method:sorted(set(labels),key=list(UI_SCRIPTS.values()).index) for method,labels in callers.items()}
def ui_method_lists():
    found={}
    for name in UI_SCRIPTS:
        with open(os.path.join(ROOT,"UI","js","components",name),encoding="utf-8") as handle:text=handle.read()
        for constant,body in re.findall(r"const (AIF[PD]?_BRIDGE_METHODS)=\[([^\]]*)\]",text):found[constant]=re.findall(r"\"([a-z_]+)\"",body)
    return found
def bridge_methods():return sorted(name for name in dir(ai_futures_api.AiFuturesAPI) if not name.startswith("_") and callable(getattr(ai_futures_api.AiFuturesAPI,name)) and name!="bind")
class ExamplePackageTests(unittest.TestCase):
    def test_example_package_passes_the_standalone_validator(self):
        self.assertTrue(os.path.isdir(PACKAGE),PACKAGE)
        code,report=run_validator(PACKAGE)
        self.assertEqual(0,code,report if isinstance(report,str) else report["issues"])
        self.assertTrue(report["valid"]);self.assertEqual([],report["issues"]);self.assertEqual([],report["warnings"])
        _manifest,entries=manifest_entries(PACKAGE)
        self.assertEqual(len(entries),report["checked_files"])
    def test_example_is_small_fake_and_safe(self):
        total=0
        for name in package_files(PACKAGE):
            with open(os.path.join(PACKAGE,*name.split("/")),"rb") as handle:data=handle.read()
            total+=len(data)
            self.assertNotIn(b"\r",data,name);self.assertNotIn(b"SQLite format 3",data,name)
            self.assertIsNone(LONG_DASHES.search(data.decode("utf-8")),name)
            for value in example.FORBIDDEN_VALUES:self.assertNotIn(value.lower().encode("utf-8"),data.lower(),f"{value} leaked into {name}")
        self.assertLess(total,SIZE_LIMIT)
        manifest,_entries=manifest_entries(PACKAGE)
        self.assertEqual(sorted(profile for profile in profiles.PROFILE_IDS if profile!=profiles.COMPLETE),sorted(manifest["profiles"]))
        counts=manifest["counts"]
        self.assertEqual(counts["source"],counts["approved"]+counts["skipped"]+counts["quarantined"])
        self.assertGreater(counts["skipped"],0);self.assertGreater(counts["quarantined"],0)
        self.assertEqual("2.0.0",manifest["app_version"])
    def test_example_matches_what_the_code_writes_today(self):
        output=tempfile.mkdtemp(prefix="loya_test_example_")
        try:
            result=example.build(output)
            self.assertTrue(result["validation"]["valid"],result["validation"])
            fresh=result["path"]
            hint="The example package is out of date: run tests/_ai_futures_example.py with the LOYA venv Python and update Docs/AI-DATASET-SCHEMAS.md."
            self.assertEqual(package_files(PACKAGE),package_files(fresh),hint)
            committed_manifest,committed=manifest_entries(PACKAGE)
            fresh_manifest,rebuilt=manifest_entries(fresh)
            self.assertEqual(committed,rebuilt,hint)
            self.assertEqual(committed_manifest["counts"],fresh_manifest["counts"],hint)
            self.assertEqual(committed_manifest["splits"],fresh_manifest["splits"],hint)
            self.assertEqual(file_shapes(PACKAGE),file_shapes(fresh),hint)
        finally:shutil.rmtree(output,ignore_errors=True)
    def test_schema_page_names_every_file_of_the_example(self):
        text=read_doc(SCHEMAS)
        for name in package_files(PACKAGE):
            with self.subTest(name):
                documented=documented_name(text,name)
                self.assertIsNotNone(documented,name)
                self.assertTrue(section_for(text,documented),documented)
    def test_schema_page_names_every_row_field_of_the_example(self):
        text=read_doc(SCHEMAS)
        for name,keys in file_shapes(PACKAGE).items():
            section=section_for(text,documented_name(text,name))
            for key in keys:
                with self.subTest(file=name,field=key):self.assertIn("`"+key+"`",section)
class DocumentationTests(unittest.TestCase):
    def test_docs_follow_the_house_style(self):
        for name in NEW_DOCS:
            text=read_doc(name)
            self.assertNotIn("\n\n",text,name);self.assertNotIn("\r",text,name);self.assertIsNone(LONG_DASHES.search(text),name)
            self.assertTrue(text.endswith("\n"),name)
    def test_docs_are_in_the_index(self):
        index=read_doc("README.md")
        for name in NEW_DOCS:self.assertIn("]("+name+")",index,name)
        self.assertIn("](AI-FUTURES.md)",read_doc("ARCHITECTURE.md")+read_doc("SUBSYSTEMS.md"))
    def test_documented_bridge_methods_exist(self):
        methods=set(bridge_methods())
        for name in NEW_DOCS+("AI-FUTURES-CONTRACTS.md",):
            for method in re.findall(r"aiFutures\.([a-z_]+)",read_doc(name)):
                with self.subTest(doc=name,method=method):self.assertIn(method,methods)
        table=dict(re.findall(r"^\| `aiFutures\.([a-z_]+)` \| ([^|]+) \|",read_doc(DEVELOPMENT),re.M))
        self.assertEqual(sorted(methods),sorted(table))
        callers=ui_callers()
        for method,used_by in table.items():
            with self.subTest(method=method):self.assertEqual(callers.get(method,[]),[item.strip() for item in used_by.split(",")])
    def test_ui_bridge_lists_name_real_methods(self):
        methods=set(bridge_methods())
        lists=ui_method_lists()
        self.assertEqual({"AIF_BRIDGE_METHODS","AIFP_BRIDGE_METHODS","AIFD_BRIDGE_METHODS"},set(lists))
        for constant,names in lists.items():
            for method in names:
                with self.subTest(constant=constant,method=method):self.assertIn(method,methods)
        self.assertEqual(methods,set().union(*lists.values()))
        self.assertEqual(set(ui_callers()),methods)
    def test_documented_profiles_match_the_code(self):
        rows=re.findall(r"^\| `([a-z]+)` \| ([^|]+) \| (`[^`]*`|every folder) \|",read_doc(GUIDE),re.M)
        self.assertEqual(list(profiles.PROFILE_IDS),[profile_id for profile_id,_label,_folder in rows])
        for profile_id,label,folder in rows:
            profile=profiles.get(profile_id)
            with self.subTest(profile_id):
                self.assertEqual(profile.label,label.strip())
                self.assertEqual("every folder" if not profile.folder else "`"+profile.folder+"/`",folder)
        needs={profile_id for profile_id,flag in re.findall(r"^\| `([a-z]+)` \|[^\n]*\| (yes|no) \|$",read_doc(GUIDE),re.M) if flag=="yes"}
        self.assertEqual({profile.id for profile in profiles.PROFILES if profile.needs_expected_answers},needs)
    def test_documented_defaults_match_the_code(self):
        text=read_doc(GUIDE)
        for name,value in service.DEFAULT_LIMITS.items():
            low,high=service.LIMIT_BOUNDS[name]
            with self.subTest(name):self.assertRegex(text,rf"`{name}`\) \| {value} \| {low} to {high} \|")
        ratios=" / ".join(str(round(ratio*100)) for ratio in layout.DEFAULT_SPLIT_RATIOS)
        self.assertIn(f"{ratios}, seed {layout.DEFAULT_SPLIT_SEED}",text)
        self.assertIn(f"{layout.DEFAULT_CHUNK_TOKENS} tokens, {layout.DEFAULT_CHUNK_OVERLAP} overlap",text)
        self.assertIn(f"`{service.DEFAULT_DATASET_KEY}`",text)
        self.assertIn(f"{service.PREVIEW_SAMPLE} records by default, up to {service.PREVIEW_SAMPLE_LIMIT}",text)
        self.assertIn(f"{service.ISSUE_LIMIT} entries",text);self.assertIn(f"{service.NEAR_DUPLICATE_ROW_LIMIT} rows",text)
        from Cores.Services.ai_futures import generation
        self.assertIn(f"{generation.RECORD_LIMIT} records per run, {generation.PER_RECORD_LIMIT} drafts per record, {generation.STORE_LIMIT} drafts per scope",text)
        from Cores.Services.ai_futures.converters import evidence
        self.assertIn(f"| Evidence text per record | {evidence.DEFAULT_CONTENT_CHARS} characters |",text)
    def test_schema_page_lists_every_schema_property(self):
        text=read_doc(SCHEMAS)
        record=schema_lite.load_schema("record.schema.json")
        section=section_for(text,layout.RECORD_SCHEMA_PATH)
        for name in list(record["properties"])+list(record["$defs"]["source"]["properties"]):
            with self.subTest(schema="record",field=name):self.assertIn("`"+name+"`",section)
        for _profile_id,path,relative_path,applies_to in service.SCHEMA_FILES:
            self.assertIn("`"+relative_path+"`",text)
            schema=profiles.load_component(path)
            section=section_for(text,applies_to[0])
            for name in schema["properties"]:
                with self.subTest(schema=relative_path,field=name):self.assertIn("`"+name+"`",section)
        metadata=[body for heading,body in sections(text) if heading=="### Training metadata object"][0]
        for name in training.METADATA_SCHEMA["properties"]:
            with self.subTest(field=name):self.assertIn("`"+name+"`",metadata)
        for name in layout.MANIFEST_FIELDS:self.assertIn("`"+name+"`",section_for(text,layout.MANIFEST_FILE))
        for name in list(layout.METADATA_FILES.values())+list(layout.VALIDATION_FILES.values()):self.assertTrue(section_for(text,name),name)
        for profile in profiles.PROFILES:
            for pattern in profile.primary_files:
                base=re.sub(r"/(train|validation|test)\.(jsonl|parquet)$","/train.jsonl",pattern)
                with self.subTest(profile=profile.id,file=pattern):self.assertTrue("`"+pattern+"`" in text or "`"+base+"`" in text,pattern)
    def test_security_page_names_every_ai_futures_finding(self):
        text=read_doc(SECURITY);audit=read_doc("SECURITY-AUDIT.md")
        for identifier in AI_FUTURES_FINDINGS:
            with self.subTest(identifier):
                self.assertIn("| "+identifier+" |",text)
                self.assertRegex(audit,r"(?m)^\| "+identifier+r" \|")
        summary=audit.split("## 21. AI Futures summary",1)
        self.assertEqual(2,len(summary))
        for identifier in AI_FUTURES_FINDINGS:self.assertIn(identifier,summary[1])
    def test_package_readme_notes_match_the_docs(self):
        with open(os.path.join(PACKAGE,layout.README_FILE),encoding="utf-8") as handle:readme=handle.read()
        self.assertIn("not encrypted",readme);self.assertIn("estimated",readme)
        self.assertIn(layout.TOKEN_ESTIMATE_LABEL,read_doc(SCHEMAS))
if __name__=="__main__":unittest.main()
