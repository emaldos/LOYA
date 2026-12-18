import os,re,shutil,subprocess,sys,unittest
from unittest import mock
from _isolate import ROOT
import RunLOYA
TOOLS=os.path.join(ROOT,"tools")
if TOOLS not in sys.path:sys.path.insert(0,TOOLS)
import ci_checks,ci_install
WORKFLOW=os.path.join(ROOT,".github","workflows","tests.yml")
def read_text(*parts):
    with open(os.path.join(ROOT,*parts),"r",encoding="utf-8",newline="") as handle:return handle.read()
class CiInstallTests(unittest.TestCase):
    def test_installs_exactly_what_the_launcher_installs(self):
        self.assertEqual(RunLOYA._read_requirements(os.path.join(ROOT,"Requirements.json"))[1],ci_install.requirement_specs())
    def test_command_uses_this_python_and_every_spec(self):
        command=ci_install.install_command(["one==1","two>=2"])
        self.assertEqual([sys.executable,"-m","pip","install"],command[:4])
        self.assertEqual(["one==1","two>=2"],command[-2:])
    def test_the_launcher_and_ci_prefer_wheels_over_building_from_source(self):
        commands=[]
        with mock.patch.object(RunLOYA,"_run",lambda command,label:commands.append(command) or (0,"")):
            self.assertTrue(RunLOYA._ensure_deps("python",["one==1","two>=2"])[0])
        self.assertEqual(1,len(commands))
        self.assertIn("--prefer-binary",commands[0])
        self.assertEqual(["one==1","two>=2"],commands[0][-2:])
        self.assertIn("--prefer-binary",ci_install.install_command(["one==1","two>=2"]))
    def test_the_launcher_keeps_preferring_wheels_when_it_retries(self):
        commands=[]
        with mock.patch.object(RunLOYA,"_run",lambda command,label:commands.append(command) or (1,"SSL: CERTIFICATE_VERIFY_FAILED")):
            self.assertFalse(RunLOYA._ensure_deps("python",["one==1"])[0])
        self.assertEqual(2,len(commands))
        self.assertTrue(all("--prefer-binary" in command for command in commands),commands)
    def test_dry_run_installs_nothing(self):
        calls=[]
        original=ci_install.subprocess.call
        ci_install.subprocess.call=lambda *args,**kwargs:calls.append(args) or 0
        try:self.assertEqual(0,ci_install.main(["--dry-run"]))
        finally:ci_install.subprocess.call=original
        self.assertEqual([],calls)
class CiChecksTests(unittest.TestCase):
    def test_version_references_agree(self):
        values=ci_checks.version_values()
        self.assertEqual(4,len(values))
        self.assertEqual(1,len(set(values.values())),values)
        self.assertEqual(0,ci_checks.check_version())
    def test_version_mismatch_fails(self):
        original=ci_checks.version_values
        ci_checks.version_values=lambda:{"a":"1.0.4","b":"2.0.0"}
        try:self.assertEqual(1,ci_checks.check_version())
        finally:ci_checks.version_values=original
    @unittest.skipUnless(shutil.which("git") and os.path.exists(os.path.join(ROOT,".git")),"needs a git checkout")
    def test_no_tracked_file_is_stored_with_crlf(self):
        self.assertEqual([],ci_checks.crlf_files())
    def test_crlf_index_entries_are_reported(self):
        original=ci_checks.subprocess.run
        listing="i/lf    w/lf    attr/                 \tgood.py\0i/crlf  w/crlf  attr/                 \tbad name.md\0i/-text w/-text attr/                 \tpicture.png\0i/mixed w/mixed attr/                 \tmixed.txt\0"
        ci_checks.subprocess.run=lambda *args,**kwargs:subprocess.CompletedProcess(args,0,listing.encode("utf-8"),b"")
        try:self.assertEqual(["bad name.md","mixed.txt"],ci_checks.crlf_files())
        finally:ci_checks.subprocess.run=original
    def test_unknown_check_is_refused(self):
        self.assertEqual(2,ci_checks.main(["nope"]))
class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.text=read_text(".github","workflows","tests.yml")
    def test_workflow_is_lf_and_has_no_tabs(self):
        self.assertNotIn("\r",self.text)
        self.assertNotIn("\t",self.text)
    def test_matrix_covers_both_platforms(self):
        for needle in ("windows-latest","ubuntu-latest",'"3.12"','"3.13"','node-version: "22"',"core.autocrlf false","xvfb-run","poppler-utils","bubblewrap","--system-site-packages"):
            self.assertIn(needle,self.text)
    def test_workflow_runs_the_local_helpers(self):
        for needle in ("python tools/ci_install.py","python tools/ci_checks.py line-endings","python tools/ci_checks.py version","node tests/js/run_all.js",'-m unittest discover -s tests -p "test_*.py"'):
            self.assertIn(needle,self.text)
    def test_workflow_only_reads_the_repository(self):
        self.assertIn("permissions:\n  contents: read\n",self.text)
        for needle in ("contents: write","upload-artifact","secrets."):
            self.assertNotIn(needle,self.text)
    def test_checkout_comes_after_the_autocrlf_switch(self):
        jobs=re.split(r"(?m)^  [a-z-]+:\n",self.text.split("\njobs:\n",1)[1])[1:]
        self.assertEqual(6,len(jobs))
        for job in jobs:
            self.assertIn("actions/checkout",job)
            self.assertLess(job.index("core.autocrlf false"),job.index("actions/checkout"))
    def test_windows_suite_runs_in_six_parallel_parts(self):
        self.assertIn("  windows-tests:\n",self.text)
        self.assertIn("part: [1, 2, 3, 4, 5, 6]",self.text)
        self.assertIn("run: python tools/ci_shard_tests.py ${{ matrix.part }} 6",self.text)
    def test_shards_cover_every_test_module_once(self):
        import ci_shard_tests
        parts=ci_shard_tests.shards(6)
        flat=[module for part in parts for module in part]
        self.assertEqual(sorted(flat),ci_shard_tests.test_modules())
        self.assertEqual(len(flat),len(set(flat)))
        self.assertTrue(all(parts))
    def test_a_job_scans_every_tracked_file_for_secrets(self):
        self.assertIn("run: python tools/secret_scan.py --all",self.text)
class DependencyScanWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.text=read_text(".github","workflows","dependency-scan.yml")
        self.jobs=re.split(r"(?m)^  ([a-z-]+):\n",self.text.split("\njobs:\n",1)[1])
    def test_workflow_is_lf_and_has_no_tabs(self):
        self.assertNotIn("\r",self.text)
        self.assertNotIn("\t",self.text)
    def test_job_list_is_pinned(self):
        self.assertEqual(["scan-windows","scan-linux"],self.jobs[1::2])
    def test_runs_weekly_by_hand_and_on_dependency_changes(self):
        self.assertRegex(self.text,r'(?m)^  schedule:\n    - cron: "\d+ \d+ \* \* \d"\n')
        self.assertIn("\n  workflow_dispatch:\n",self.text)
        for trigger in ("push","pull_request"):
            block=re.split(r"\n  (?=\S)",self.text.split("\n  "+trigger+":\n",1)[1],maxsplit=1)[0]
            for path in ("Requirements.json",'"UI/vendor/**"',".github/workflows/dependency-scan.yml","tools/sbom.py","tools/vuln_scan.py","Docs/ACCEPTED-RISKS.json","Docs/SBOM.json"):self.assertIn("      - "+path+"\n",block+"\n",trigger+" "+path)
    def test_every_job_checks_rebuilds_and_scans(self):
        for job in self.jobs[2::2]:
            self.assertLess(job.index("core.autocrlf false"),job.index("actions/checkout"))
            self.assertIn("tools/ci_install.py",job)
            self.assertIn("tools/sbom.py --check",job)
            self.assertIn("tools/sbom.py --output",job)
            self.assertIn("tools/vuln_scan.py --sbom",job)
        self.assertIn("--system-site-packages",self.jobs[4])
        self.assertIn("windows-latest",self.jobs[2])
    def test_workflow_only_reads_the_repository(self):
        self.assertIn("permissions:\n  contents: read\n",self.text)
        for needle in ("contents: write","upload-artifact","secrets.","--nvd"):
            self.assertNotIn(needle,self.text)
class RunAllTests(unittest.TestCase):
    def test_gate_uses_run_all_and_no_require_heuristic(self):
        gate=read_text(".claude","skills","ng-quality-gate","scripts","gate.sh")
        self.assertIn("node tests/js/run_all.js",gate)
        self.assertNotIn('grep -q "require("',gate)
    def test_run_all_lists_every_runner(self):
        source=read_text("tests","js","run_all.js")
        self.assertIn('name.endsWith(".js")&&name!==ownName',source)
        self.assertIn("process.exit(failures.length?1:0)",source)
    @unittest.skipUnless(shutil.which("node"),"needs node")
    def test_run_all_runs_only_the_named_runner(self):
        script=os.path.join(ROOT,"tests","js","run_all.js")
        passing=subprocess.run(["node",script,"escape_helpers.js"],cwd=ROOT,capture_output=True,text=True,encoding="utf-8",timeout=120)
        self.assertEqual(0,passing.returncode,passing.stdout+passing.stderr)
        self.assertIn("1 runners, 1 passed, 0 failed",passing.stdout)
if __name__=="__main__":
    unittest.main()
