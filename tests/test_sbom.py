import ast,copy,datetime,importlib.metadata,io,json,os,sys,tempfile,unittest
from contextlib import redirect_stdout
from _isolate import ROOT
TOOLS=os.path.join(ROOT,"tools")
if TOOLS not in sys.path:sys.path.insert(0,TOOLS)
import sbom,vuln_scan
TODAY=datetime.date(2026,11,28)
def fake_vulnerability(identifier,package,ecosystem="PyPI",severity="HIGH",aliases=(),introduced="0",fixed="2.0.0",vector=None):
    record={"id":identifier,"aliases":list(aliases),"summary":"test advisory "+identifier,"affected":[{"package":{"name":package,"ecosystem":ecosystem},"ranges":[{"type":"ECOSYSTEM","events":[{"introduced":introduced},{"fixed":fixed}]}]}]}
    if severity:record["database_specific"]={"severity":severity}
    if vector:record["severity"]=[{"type":"CVSS_V3","score":vector}]
    return record
class FakeTransport:
    def __init__(self,hits,details):
        self.hits=hits
        self.details=details
        self.posted=[]
        self.fetched=[]
    def post_json(self,url,body):
        self.posted.append((url,body))
        return {"results":[{"vulns":[{"id":identifier} for identifier in self.hits.get((query["package"]["name"],query["version"]),[])]} for query in body["queries"]]}
    def get_json(self,url):
        self.fetched.append(url)
        return self.details[url.rsplit("/",1)[-1]]
def small_document(*packages):
    return {"bomFormat":"CycloneDX","components":[{"type":"library","bom-ref":"pypi:"+name,"name":name,"version":version,"scope":"required","purl":"pkg:pypi/"+name+"@"+version} for name,version in packages]+[{"type":"platform","bom-ref":"runtime:cpython","name":"CPython","version":"3.14.6"}]}
class SbomCoverageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.document=sbom.load_sbom()
        cls.requirements=sbom.load_requirements()
    def test_committed_sbom_covers_requirements_vendor_and_data(self):
        self.assertEqual([],sbom.coverage_problems(self.document,self.requirements))
    def test_a_new_requirement_the_sbom_does_not_cover_is_reported(self):
        requirements=copy.deepcopy(self.requirements)
        requirements["pip"]["packages"].append({"name":"example-fake-package","version":"==1.0.0"})
        self.assertIn("Requirements.json package example-fake-package is not in the SBOM",sbom.coverage_problems(self.document,requirements))
    def test_a_new_optional_package_the_sbom_does_not_cover_is_reported(self):
        requirements=copy.deepcopy(self.requirements)
        requirements["optional"]["keyring"]["packages"].append({"name":"example-fake-backend","version":"==0.1.0"})
        self.assertIn("optional group keyring package example-fake-backend is not in the SBOM",sbom.coverage_problems(self.document,requirements))
    def test_a_changed_postgres_server_pin_is_reported(self):
        requirements=copy.deepcopy(self.requirements)
        requirements["postgres_server"]["windows"]["jar_sha256"]="0"*64
        requirements["postgres_server"]["windows"]["bundled"]["openssl"]="9.9.9"
        problems=sbom.coverage_problems(self.document,requirements)
        self.assertIn("the PostgreSQL server jar SHA-256 in the SBOM does not match Requirements.json",problems)
        self.assertIn("the PostgreSQL bundled openssl 9.9.9 is not in the SBOM",problems)
    def test_a_changed_pin_is_reported(self):
        requirements=copy.deepcopy(self.requirements)
        for package in requirements["pip"]["packages"]:
            if package["name"]=="cryptography":package["version"]="==99.0.0"
        self.assertTrue(any(problem.startswith("cryptography ") and "==99.0.0" in problem for problem in sbom.coverage_problems(self.document,requirements)))
    def test_every_pinned_and_transitive_package_has_an_exact_version(self):
        index=sbom.component_index(self.document)
        for name in ("mcp","pywebview","fpdf2","pillow","pydantic","pydantic-core","starlette","uvicorn","sse-starlette","fonttools","defusedxml","lxml","h11","anyio","cffi","pycparser","pyjwt","jsonschema"):
            component=index.get("pypi:"+name)
            self.assertIsNotNone(component,name)
            self.assertRegex(component.get("version",""),r"^\d",name)
            self.assertEqual("required",component.get("scope"),name)
        for entry in self.document["dependencies"]:
            for reference in entry["dependsOn"]:self.assertIn(reference,index)
    def test_windows_only_packages_are_marked(self):
        index=sbom.component_index(self.document)
        for name in ("pywin32","pythonnet","clr-loader"):
            platforms=[item["value"] for item in index["pypi:"+name]["properties"] if item["name"]=="loya:platforms"]
            self.assertEqual(["windows"],platforms,name)
    def test_vendored_xterm_and_runtimes_and_the_postgres_server_are_listed(self):
        index=sbom.component_index(self.document)
        self.assertEqual("6.0.0",index["npm:@xterm/xterm"]["version"])
        self.assertEqual("pkg:npm/%40xterm/xterm@6.0.0",index["npm:@xterm/xterm"]["purl"])
        for reference in ("runtime:cpython","runtime:webview2","runtime:webkitgtk","runtime:sqlcipher","runtime:pygobject","pypi:psycopg","pypi:psycopg-binary","maven:embedded-postgres-binaries-windows-amd64","native:zonky-windows-postgresql","native:zonky-windows-openssl","runtime:postgresql-distribution","data:attack-enterprise","data:cvss-v4-lookup","data:cve-index"):
            self.assertIn(reference,index)
        for reference in ("pypi:psycopg","maven:embedded-postgres-binaries-windows-amd64","native:zonky-windows-postgresql","runtime:postgresql-distribution"):
            self.assertEqual("optional",index[reference]["scope"])
        for reference in ("maven:embedded-postgres-binaries-linux-amd64","planned:openssl-zonky-linux","pypi:psycopg-pool"):
            self.assertNotIn(reference,index)
        windows=self.requirements["postgres_server"]["windows"]
        self.assertEqual([{"alg":"SHA-256","content":windows["jar_sha256"]}],index["maven:embedded-postgres-binaries-windows-amd64"]["hashes"])
    def test_sqlcipher_version_matches_the_installed_driver(self):
        from Cores import db_driver
        installed=db_driver.sqlcipher_version()
        if not installed:self.skipTest("sqlcipher3 is not installed")
        self.assertEqual(installed.split()[0],sbom.component_index(self.document)["runtime:sqlcipher"]["version"])
    def test_sbom_is_cyclonedx_with_lf_and_no_blank_lines(self):
        with open(sbom.SBOM_PATH,"r",encoding="utf-8",newline="") as handle:text=handle.read()
        self.assertNotIn("\r",text)
        self.assertNotIn("\n\n",text)
        self.assertEqual("CycloneDX",self.document["bomFormat"])
        self.assertEqual("1.6",self.document["specVersion"])
        references=[component.get("bom-ref") for component in sbom.all_components(self.document)]
        self.assertEqual(len(references),len(set(references)))
class SbomBuildTests(unittest.TestCase):
    def test_a_fresh_build_matches_this_venv(self):
        try:document=sbom.build_sbom(timestamp="2026-11-28T00:00:00Z")
        except SystemExit as error:self.skipTest("not a LOYA venv: "+str(error))
        self.assertEqual([],sbom.coverage_problems(document))
        for component in document["components"]:
            if component.get("purl","").startswith("pkg:pypi/") and component.get("scope") in ("required","excluded"):
                self.assertEqual(importlib.metadata.version(component["name"]),component["version"],component["name"])
    def test_tools_import_only_the_standard_library_at_module_level(self):
        for name in ("sbom.py","vuln_scan.py"):
            with open(os.path.join(TOOLS,name),"r",encoding="utf-8") as handle:tree=ast.parse(handle.read())
            for node in tree.body:
                if isinstance(node,ast.Import):modules=[alias.name.split(".")[0] for alias in node.names]
                elif isinstance(node,ast.ImportFrom):modules=[(node.module or "").split(".")[0]]
                else:continue
                for module in modules:self.assertIn(module,sys.stdlib_module_names,name+" imports "+module)
    def test_markers_are_evaluated_per_platform(self):
        windows=sbom.marker_environment("windows")
        linux=sbom.marker_environment("linux")
        self.assertTrue(sbom.evaluate_marker("sys_platform == 'win32'",windows))
        self.assertFalse(sbom.evaluate_marker("sys_platform == 'win32'",linux))
        self.assertTrue(sbom.evaluate_marker('sys_platform != "emscripten"',linux))
        self.assertFalse(sbom.evaluate_marker("python_version < '3.10'",windows))
        self.assertTrue(sbom.evaluate_marker("python_version >= '3.10' and implementation_name != 'pypy'",windows))
        marker="(sys_platform != 'win32' and (sys_platform != 'cygwin' and platform_python_implementation != 'PyPy')) and extra == 'standard'"
        self.assertFalse(sbom.evaluate_marker(marker,dict(linux,extra="")))
        self.assertTrue(sbom.evaluate_marker(marker,dict(linux,extra="standard")))
        self.assertFalse(sbom.evaluate_marker(marker,dict(windows,extra="standard")))
        requirement=sbom.parse_requirement('cryptography>=3.4.0; extra == "crypto"')
        self.assertEqual("cryptography",requirement["name"])
        self.assertTrue(sbom.requirement_applies(requirement,linux,{"crypto"}))
        self.assertFalse(sbom.requirement_applies(requirement,linux,set()))
        self.assertEqual(["crypto"],sbom.parse_requirement("pyjwt[crypto]>=2.10.1")["extras"])
    def test_version_specifiers(self):
        self.assertTrue(sbom.version_satisfies("1.10.0",">=1.3.1"))
        self.assertFalse(sbom.version_satisfies("1.3.0",">=1.3.1"))
        self.assertTrue(sbom.version_satisfies("2.2.0","==2.2.0"))
        self.assertTrue(sbom.version_satisfies("2.2","==2.2.0"))
        self.assertFalse(sbom.version_satisfies("9.2.1","!=9.2.*,>=8.3.2"))
        self.assertTrue(sbom.version_satisfies("13.0.0","!=9.2.*,>=8.3.2"))
        self.assertTrue(sbom.version_satisfies("0.3.1","<0.4.0,>=0.3.1"))
class VulnScanTests(unittest.TestCase):
    def run_scan(self,document,transport,accepted):
        return vuln_scan.evaluate(document,accepted,transport,TODAY)
    def test_cvss3_base_scores(self):
        self.assertEqual(9.8,vuln_scan.cvss3_base_score("CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H"))
        self.assertEqual(10.0,vuln_scan.cvss3_base_score("CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:C/C:H/I:H/A:H"))
        self.assertEqual(5.5,vuln_scan.cvss3_base_score("CVSS:3.1/AV:L/AC:L/PR:L/UI:N/S:U/C:H/I:N/A:N"))
        self.assertEqual(6.1,vuln_scan.cvss3_base_score("CVSS:3.1/AV:N/AC:L/PR:N/UI:R/S:C/C:L/I:L/A:N"))
        self.assertIsNone(vuln_scan.cvss3_base_score("not a vector"))
    def test_untriaged_high_advisory_blocks(self):
        transport=FakeTransport({("examplepkg","1.0.0"):["GHSA-test-high-0001"]},{"GHSA-test-high-0001":fake_vulnerability("GHSA-test-high-0001","examplepkg")})
        result=self.run_scan(small_document(("examplepkg","1.0.0")),transport,{"risks":[]})
        self.assertEqual(1,len(result["hits"]))
        hit=result["hits"][0]
        self.assertTrue(hit["blocking"])
        self.assertEqual("high",hit["severity"])
        self.assertEqual("<2.0.0",hit["affected"])
        self.assertEqual(["2.0.0"],hit["fixed"])
    def test_only_public_package_names_and_versions_are_sent(self):
        transport=FakeTransport({("examplepkg","1.0.0"):["GHSA-test-high-0001"]},{"GHSA-test-high-0001":fake_vulnerability("GHSA-test-high-0001","examplepkg")})
        self.run_scan(small_document(("examplepkg","1.0.0"),("other-fake","2.0.0")),transport,{"risks":[]})
        self.assertEqual(1,len(transport.posted))
        url,body=transport.posted[0]
        self.assertEqual(vuln_scan.OSV_BATCH_URL,url)
        self.assertEqual([{"package":{"name":"examplepkg","ecosystem":"PyPI"},"version":"1.0.0"},{"package":{"name":"other-fake","ecosystem":"PyPI"},"version":"2.0.0"}],body["queries"])
        self.assertEqual([vuln_scan.OSV_VULN_URL+"GHSA-test-high-0001"],transport.fetched)
    def test_an_accepted_entry_with_a_reason_and_a_future_expiry_unblocks(self):
        transport=FakeTransport({("examplepkg","1.0.0"):["GHSA-test-high-0001"]},{"GHSA-test-high-0001":fake_vulnerability("GHSA-test-high-0001","examplepkg")})
        accepted={"risks":[{"package":"examplepkg","advisories":["GHSA-test-high-0001"],"decision":"not reachable","reason":"test reason","expires":"2027-01-01"}]}
        hit=self.run_scan(small_document(("examplepkg","1.0.0")),transport,accepted)["hits"][0]
        self.assertFalse(hit["blocking"])
        self.assertEqual("not reachable",hit["status"])
    def test_an_expired_entry_blocks_again(self):
        transport=FakeTransport({("examplepkg","1.0.0"):["GHSA-test-high-0001"]},{"GHSA-test-high-0001":fake_vulnerability("GHSA-test-high-0001","examplepkg")})
        accepted={"risks":[{"package":"examplepkg","advisories":["GHSA-test-high-0001"],"decision":"accepted","reason":"test reason","expires":"2026-11-27"}]}
        hit=self.run_scan(small_document(("examplepkg","1.0.0")),transport,accepted)["hits"][0]
        self.assertTrue(hit["blocking"])
        self.assertEqual("expired",hit["status"])
    def test_an_entry_for_another_package_does_not_cover_the_hit(self):
        transport=FakeTransport({("examplepkg","1.0.0"):["GHSA-test-high-0001"]},{"GHSA-test-high-0001":fake_vulnerability("GHSA-test-high-0001","examplepkg")})
        accepted={"risks":[{"package":"other-fake","advisories":["GHSA-test-high-0001"],"decision":"accepted","reason":"test reason","expires":"2027-01-01"}]}
        result=self.run_scan(small_document(("examplepkg","1.0.0")),transport,accepted)
        self.assertTrue(result["hits"][0]["blocking"])
        self.assertEqual(1,len(result["stale"]))
    def test_medium_untriaged_is_reported_but_does_not_block(self):
        transport=FakeTransport({("examplepkg","1.0.0"):["GHSA-test-medium-01"]},{"GHSA-test-medium-01":fake_vulnerability("GHSA-test-medium-01","examplepkg",severity="MODERATE")})
        hit=self.run_scan(small_document(("examplepkg","1.0.0")),transport,{"risks":[]})["hits"][0]
        self.assertEqual("medium",hit["severity"])
        self.assertFalse(hit["blocking"])
    def test_unscored_advisory_blocks_and_cvss_vector_is_scored(self):
        details={"PYSEC-test-0001":fake_vulnerability("PYSEC-test-0001","examplepkg",severity=None),"PYSEC-test-0002":fake_vulnerability("PYSEC-test-0002","otherpkg",severity=None,vector="CVSS:3.1/AV:L/AC:H/PR:H/UI:R/S:U/C:L/I:N/A:N")}
        transport=FakeTransport({("examplepkg","1.0.0"):["PYSEC-test-0001"],("otherpkg","1.0.0"):["PYSEC-test-0002"]},details)
        hits={hit["package"]:hit for hit in self.run_scan(small_document(("examplepkg","1.0.0"),("otherpkg","1.0.0")),transport,{"risks":[]})["hits"]}
        self.assertEqual("unknown",hits["examplepkg"]["severity"])
        self.assertTrue(hits["examplepkg"]["blocking"])
        self.assertEqual("low",hits["otherpkg"]["severity"])
        self.assertFalse(hits["otherpkg"]["blocking"])
    def test_aliases_are_grouped_and_an_alias_in_the_accepted_file_covers_the_group(self):
        details={"GHSA-test-high-0001":fake_vulnerability("GHSA-test-high-0001","examplepkg",aliases=["CVE-2099-0001","PYSEC-test-0003"]),"PYSEC-test-0003":fake_vulnerability("PYSEC-test-0003","examplepkg",severity=None,aliases=["CVE-2099-0001","GHSA-test-high-0001"])}
        transport=FakeTransport({("examplepkg","1.0.0"):["GHSA-test-high-0001","PYSEC-test-0003"]},details)
        accepted={"risks":[{"package":"examplepkg","advisories":["CVE-2099-0001"],"decision":"mitigated","reason":"test reason","expires":"2027-01-01"}]}
        result=self.run_scan(small_document(("examplepkg","1.0.0")),transport,accepted)
        self.assertEqual(1,len(result["hits"]))
        self.assertEqual("GHSA-test-high-0001",result["hits"][0]["advisory"])
        self.assertEqual("high",result["hits"][0]["severity"])
        self.assertFalse(result["hits"][0]["blocking"])
    def test_npm_and_maven_purls_are_queried_with_their_ecosystem(self):
        self.assertEqual({"ecosystem":"npm","name":"@xterm/xterm","version":"6.0.0"},vuln_scan.purl_package("pkg:npm/%40xterm/xterm@6.0.0"))
        self.assertEqual({"ecosystem":"Maven","name":"io.zonky.test.postgres:embedded-postgres-binaries-linux-amd64","version":"18.7.0"},vuln_scan.purl_package("pkg:maven/io.zonky.test.postgres/embedded-postgres-binaries-linux-amd64@18.7.0"))
        self.assertIsNone(vuln_scan.purl_package("pkg:generic/postgresql@18.7"))
    def test_main_exit_codes(self):
        transport=FakeTransport({("examplepkg","1.0.0"):["GHSA-test-high-0001"]},{"GHSA-test-high-0001":fake_vulnerability("GHSA-test-high-0001","examplepkg")})
        with tempfile.TemporaryDirectory() as folder:
            document_path=os.path.join(folder,"sbom.json")
            accepted_path=os.path.join(folder,"accepted.json")
            report_path=os.path.join(folder,"report.json")
            with open(document_path,"w",encoding="utf-8") as handle:json.dump(small_document(("examplepkg","1.0.0")),handle)
            with open(accepted_path,"w",encoding="utf-8") as handle:json.dump({"risks":[]},handle)
            with redirect_stdout(io.StringIO()):self.assertEqual(1,vuln_scan.main(["--sbom",document_path,"--accepted",accepted_path,"--today","2026-11-28","--report",report_path],transport=transport))
            with open(report_path,"r",encoding="utf-8") as handle:self.assertEqual("GHSA-test-high-0001",json.load(handle)["hits"][0]["advisory"])
            with open(accepted_path,"w",encoding="utf-8") as handle:json.dump({"risks":[{"package":"examplepkg","advisories":["GHSA-test-high-0001"],"decision":"accepted","reason":"test reason","expires":"2027-01-01"}]},handle)
            with redirect_stdout(io.StringIO()):self.assertEqual(0,vuln_scan.main(["--sbom",document_path,"--accepted",accepted_path,"--today","2026-11-28"],transport=transport))
            with open(accepted_path,"w",encoding="utf-8") as handle:json.dump({"risks":[{"package":"examplepkg","advisories":["GHSA-test-high-0001"],"decision":"accepted","reason":"","expires":"soon"}]},handle)
            with redirect_stdout(io.StringIO()):self.assertEqual(2,vuln_scan.main(["--sbom",document_path,"--accepted",accepted_path,"--today","2026-11-28"],transport=transport))
    def test_a_failed_lookup_fails_the_scan(self):
        class BrokenTransport:
            def post_json(self,url,body):raise vuln_scan.urllib.error.URLError("offline test")
            def get_json(self,url):raise vuln_scan.urllib.error.URLError("offline test")
        with tempfile.TemporaryDirectory() as folder:
            document_path=os.path.join(folder,"sbom.json")
            with open(document_path,"w",encoding="utf-8") as handle:json.dump(small_document(("examplepkg","1.0.0")),handle)
            with redirect_stdout(io.StringIO()):self.assertEqual(3,vuln_scan.main(["--sbom",document_path,"--accepted",os.path.join(folder,"missing.json")],transport=BrokenTransport()))
    def test_the_committed_sbom_has_scannable_ids_for_every_python_and_npm_package(self):
        targets=vuln_scan.scan_targets(sbom.load_sbom())
        names={(target["ecosystem"],target["name"]) for target in targets}
        for package in sbom.pinned_packages(sbom.load_requirements()):self.assertIn(("PyPI",sbom.normalize_name(package["name"])),{(ecosystem,sbom.normalize_name(name)) for ecosystem,name in names})
        self.assertIn(("npm","@xterm/xterm"),names)
        self.assertIn(("Maven","io.zonky.test.postgres:embedded-postgres-binaries-windows-amd64"),names)
if __name__=="__main__":
    unittest.main()
