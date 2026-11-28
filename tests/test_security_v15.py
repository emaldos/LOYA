import ast,json,os,re,subprocess,sys,time,unittest
from unittest import mock
from _isolate import IsolatedData,ROOT
from Cores import db_dialect,db_driver
from Cores.Services import terminal_service as terminal
from Cores.Update import health_check
AUDIT_PATH=os.path.join(ROOT,"Docs","SECURITY-AUDIT.md")
COVERAGE_PATH=os.path.join(ROOT,"Docs","MCP-COVERAGE.md")
INDEX_HEADING="## v2.0.0 findings index"
SEVERITIES=("Critical","High","Medium","Low","Info")
STATUSES=("Fixed","Accepted","Open")
FIRST_V2_ID=85
def read_text(path):
    with open(path,encoding="utf-8") as handle:return handle.read()
def heading_slug(heading):
    text=heading.lstrip("#").strip().lower()
    text=re.sub(r"[^\w\- ]","",text)
    return text.replace(" ","-")
def split_row(line):
    return [cell.strip() for cell in line.strip().strip("|").split("|")]
def index_rows(document):
    section=document.split(INDEX_HEADING,1)[1].split("\n## ",1)[0]
    rows=[split_row(line) for line in section.splitlines() if line.startswith("| SA-")]
    return {row[0]:row for row in rows}
def finding_ids_outside_index(document):
    before,rest=document.split(INDEX_HEADING,1)
    after=rest.split("\n## ",1)[1] if "\n## " in rest else ""
    found=set()
    for line in (before+"\n"+after).splitlines():
        match=re.match(r"^\| (SA-(\d+)) \| (Critical|High|Medium|Low|Info)\b",line)
        if match and int(match.group(2))>=FIRST_V2_ID:found.add(match.group(1))
    return found
def named_tests(cell):
    return re.findall(r"`([^`]+)`",cell)
def python_test_exists(reference):
    parts=reference.split(".")
    path=os.path.join(ROOT,"tests",parts[0]+".py")
    if not os.path.isfile(path) or len(parts) not in (2,3):return False
    tree=ast.parse(read_text(path))
    if len(parts)==2:return any(isinstance(node,ast.FunctionDef) and node.name==parts[1] for node in tree.body)
    for node in tree.body:
        if isinstance(node,ast.ClassDef) and node.name==parts[1]:
            return any(isinstance(item,ast.FunctionDef) and item.name==parts[2] for item in node.body)
    return False
def reference_exists(reference):
    if reference.startswith("tests/js/"):return reference.endswith(".js") and os.path.isfile(os.path.join(ROOT,*reference.split("/")))
    return python_test_exists(reference)
class FindingsIndexTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.document=read_text(AUDIT_PATH)
        cls.rows=index_rows(cls.document)
    def test_the_index_covers_every_v2_finding_and_nothing_else(self):
        self.assertGreaterEqual(len(self.rows),71)
        self.assertEqual(finding_ids_outside_index(self.document),set(self.rows))
    def test_every_row_has_a_known_severity_and_status(self):
        for finding_id,row in self.rows.items():
            self.assertEqual(6,len(row),finding_id)
            self.assertIn(row[1],SEVERITIES,finding_id)
            self.assertTrue(row[3].startswith(STATUSES),finding_id)
    def test_no_high_or_critical_finding_is_open(self):
        open_rows=[finding_id for finding_id,row in self.rows.items() if row[1] in ("Critical","High") and not row[3].startswith("Fixed")]
        self.assertEqual([],open_rows)
    def test_every_fixed_finding_names_a_regression_test(self):
        for finding_id,row in self.rows.items():
            if row[3].startswith("Fixed"):self.assertTrue(named_tests(row[4]),finding_id)
    def test_every_named_regression_test_exists(self):
        missing=[(finding_id,reference) for finding_id,row in self.rows.items() for reference in named_tests(row[4]) if not reference_exists(reference)]
        self.assertEqual([],missing)
    def test_section_links_resolve_to_headings(self):
        slugs={heading_slug(line) for line in self.document.splitlines() if line.startswith("## ")}
        for finding_id,row in self.rows.items():
            targets=re.findall(r"\]\(#([^)]+)\)",row[5])
            self.assertTrue(targets,finding_id)
            for target in targets:self.assertIn(target,slugs,finding_id)
    def test_the_index_ids_match_the_findings_severity(self):
        for line in self.document.split(INDEX_HEADING,1)[0].splitlines()+self.document.split(INDEX_HEADING,1)[1].split("\n## ",1)[1].splitlines():
            match=re.match(r"^\| (SA-\d+) \| (Critical|High|Medium|Low|Info)\b",line)
            if match and match.group(1) in self.rows:self.assertEqual(match.group(2),self.rows[match.group(1)][1],match.group(1))
class CoverageDocumentTests(unittest.TestCase):
    def test_mcp_coverage_lists_every_tool_with_its_permission_and_default(self):
        isolated=IsolatedData()
        isolated.start()
        try:
            from Cores.Services import ai_service
            from Cores.Services import ai_chat_service
            names={tool.name for tool in ai_chat_service._list_tools()}
            levels=ai_service.get_permission_levels()
            table=read_text(COVERAGE_PATH).split("## Every tool",1)[1]
            rows=re.findall(r"^\| `([a-z0-9_]+)` \| `([a-z0-9_]+)` \| [^|]+ \| ([A-Za-z]+) \|",table,re.M)
            self.assertEqual(sorted(names),sorted(name for name,_,_ in rows))
            for name,key,default in rows:
                self.assertEqual(ai_service.permission_key(name),key,name)
                self.assertEqual(levels[key],default.lower(),name)
            totals=re.findall(r"Total: \*\*(\d+)\*\*",read_text(COVERAGE_PATH))
            self.assertEqual(len(names),int(totals[-1]))
        finally:
            isolated.stop()
class RunnerStampTests(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData("sqlite")
        self.isolated.start()
        self.sleeper=subprocess.Popen([sys.executable,"-c","import time;time.sleep(60)"],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    def tearDown(self):
        self.sleeper.kill()
        self.sleeper.wait()
        self.isolated.stop()
    def record(self,key):
        terminal.start_job(key,"batch:cmd","echo fake","batch")
        result_path=terminal.runner_paths(key)[1]
        terminal._record_runner(key,self.sleeper.pid,result_path)
        return terminal.runner_stamp_path(result_path)
    def rewrite_stamp(self,stamp_path,started):
        with open(stamp_path,"w",encoding="utf-8") as handle:json.dump({"pid":self.sleeper.pid,"started":started},handle)
    def test_sa_300_a_reused_pid_with_another_start_time_is_not_the_runner(self):
        stamp_path=self.record("reused-test")
        started=terminal.process_started_at(self.sleeper.pid)
        self.assertIsNotNone(started)
        if terminal._IS_WINDOWS:self.assertTrue(terminal.runner_alive(self.sleeper.pid,"reused-test"))
        self.rewrite_stamp(stamp_path,started+1)
        self.assertFalse(terminal.runner_alive(self.sleeper.pid,"reused-test"))
        self.assertFalse(terminal.cancel_batch_job("reused-test"))
        time.sleep(0.3)
        self.assertIsNone(self.sleeper.poll())
        with mock.patch.object(terminal,"_running_job_rows",return_value=[("reused-test","batch:reused-test","Fake","echo fake","running","",None,"",self.sleeper.pid)]):
            task=next(item for item in terminal.running_tasks() if item["id"]=="job:reused-test")
        self.assertFalse(task["can_keep"])
    def test_sa_300_a_windows_runner_without_a_stamp_is_not_trusted(self):
        stamp_path=self.record("unstamped-test")
        os.remove(stamp_path)
        if terminal._IS_WINDOWS:self.assertFalse(terminal.runner_alive(self.sleeper.pid,"unstamped-test"))
        else:self.assertFalse(terminal.runner_alive(self.sleeper.pid,"unstamped-test"),"a plain python process is not a job runner on POSIX either")
        self.assertIsNone(self.sleeper.poll())
    def test_sa_300_the_stamp_is_private_and_dropped_with_the_runner_files(self):
        stamp_path=self.record("private-test")
        with open(stamp_path,encoding="utf-8") as handle:stamp=json.load(handle)
        self.assertEqual({"pid":self.sleeper.pid,"started":terminal.process_started_at(self.sleeper.pid)},stamp)
        if not terminal._IS_WINDOWS:self.assertEqual(0o600,os.stat(stamp_path).st_mode&0o777)
        log_path,result_path=terminal.runner_paths("private-test")
        terminal._drop_runner_files(log_path,result_path)
        self.assertFalse(os.path.exists(stamp_path))
    def test_sa_300_the_start_time_is_stable_and_differs_between_processes(self):
        own=terminal.process_started_at(os.getpid())
        self.assertIsNotNone(own)
        self.assertEqual(own,terminal.process_started_at(os.getpid()))
        self.assertNotEqual(own,terminal.process_started_at(self.sleeper.pid))
        self.assertIsNone(terminal.process_started_at(0))
class IdentifierTests(unittest.TestCase):
    def test_sa_301_checked_identifier_refuses_a_trailing_newline(self):
        self.assertEqual("Notes",db_dialect.checked_identifier("Notes"))
        self.assertEqual("main.Notes",db_dialect.checked_identifier("main.Notes",db_dialect.QUALIFIED_IDENTIFIER))
        for value in ("Notes\n","Notes\n;DROP TABLE Notes","main.Notes\n","\nNotes"," Notes"):
            with self.assertRaises(ValueError,msg=repr(value)):db_dialect.checked_identifier(value)
            with self.assertRaises(ValueError,msg=repr(value)):db_dialect.checked_identifier(value,db_dialect.QUALIFIED_IDENTIFIER)
class PrivilegeWarningTests(unittest.TestCase):
    def quiet_health_check(self,after_security=False):
        stubs={"_ensure_dir":mock.DEFAULT,"_load_json_checked":mock.DEFAULT,"_ensure_targets_file":mock.DEFAULT,"_ensure_version_info":mock.DEFAULT,"_normalize_update_state":mock.DEFAULT,"_check_update_runtime_state":mock.DEFAULT,"_check_database":mock.DEFAULT,"_write_json":mock.DEFAULT}
        with mock.patch.multiple(health_check,**stubs) as patched:
            patched["_load_json_checked"].return_value={}
            patched["_ensure_version_info"].return_value="1.0.4"
            patched["_normalize_update_state"].return_value=({},False)
            return health_check.run_health_check(after_security=after_security)
    def test_sa_302_an_elevated_start_warns(self):
        with mock.patch.object(health_check,"running_elevated",return_value=True):
            report=self.quiet_health_check()
            self.assertIn(health_check.ELEVATED_WARNING,report.warnings)
            self.assertFalse(report.fatal)
            self.assertIn("administrator rights",report.notice_text())
            self.assertNotIn(health_check.ELEVATED_WARNING,self.quiet_health_check(after_security=True).warnings)
    def test_sa_302_a_normal_start_has_no_privilege_warning(self):
        with mock.patch.object(health_check,"running_elevated",return_value=False):
            self.assertNotIn(health_check.ELEVATED_WARNING,self.quiet_health_check().warnings)
        self.assertIsInstance(health_check.running_elevated(),bool)
        if not terminal._IS_WINDOWS:
            with mock.patch.object(os,"geteuid",return_value=0):self.assertTrue(health_check.running_elevated())
            with mock.patch.object(os,"geteuid",return_value=1000):self.assertFalse(health_check.running_elevated())
class SbomTextTests(unittest.TestCase):
    def test_sa_303_the_sbom_no_longer_says_the_cve_index_uses_the_stdlib_sqlite(self):
        document=json.loads(read_text(os.path.join(ROOT,"Docs","SBOM.json")))
        component=next(item for item in document["components"] if item.get("bom-ref")=="runtime:sqlite-stdlib")
        used_by=next(prop["value"] for prop in component["properties"] if prop["name"]=="loya:used-by")
        self.assertTrue(used_by.startswith("only a database opened while sqlcipher3 is not importable"),used_by)
        self.assertIn("SA-85",used_by)
        self.assertIn(used_by,read_text(os.path.join(ROOT,"tools","sbom.py")))
        self.assertNotIn("the CVE index and any database",read_text(os.path.join(ROOT,"tools","sbom.py")))
class AcceptedRiskGuardTests(unittest.TestCase):
    def test_sa_311_sqlcipher3_is_a_required_pin_so_the_cve_index_gets_the_bundled_sqlite(self):
        requirements=json.loads(read_text(os.path.join(ROOT,"Requirements.json")))
        self.assertIn("sqlcipher3",[package["name"] for package in requirements["pip"]["packages"]])
        self.assertEqual("sqlcipher3",db_driver.DRIVER_NAME)
        self.assertIn("_db_driver.DRIVER.connect",read_text(os.path.join(ROOT,"Cores","Services","cve_index.py")))
    def test_sa_305_the_call_cap_is_counted_per_client(self):
        from Cores.Services import mcp_local_service
        self.assertEqual(8,mcp_local_service.MAX_CALLS_PER_CLIENT)
        self.assertTrue(mcp_local_service._claim_call_slot("v15-client-a"))
        try:
            for _ in range(mcp_local_service.MAX_CALLS_PER_CLIENT-1):self.assertTrue(mcp_local_service._claim_call_slot("v15-client-a"))
            self.assertFalse(mcp_local_service._claim_call_slot("v15-client-a"))
            self.assertTrue(mcp_local_service._claim_call_slot("v15-client-b"))
            mcp_local_service._release_call_slot("v15-client-b")
        finally:
            for _ in range(mcp_local_service.MAX_CALLS_PER_CLIENT):mcp_local_service._release_call_slot("v15-client-a")
        self.assertNotIn("v15-client-a",mcp_local_service._calls_in_flight)
if __name__=="__main__":
    unittest.main()
