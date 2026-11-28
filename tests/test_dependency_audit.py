import ast,json,os,re,sys,time,unittest
from _isolate import ROOT
TOOLS=os.path.join(ROOT,"tools")
if TOOLS not in sys.path:sys.path.insert(0,TOOLS)
import sbom,vuln_scan
PUBLISHED_MCP_ADVISORIES=("GHSA-jpw9-pfvf-9f58","GHSA-84m7-p3x7-pcfv","CVE-2025-66414","GHSA-345p-7cg4-v4c7","GHSA-jm63-cq47-j5jp","CVE-2025-6514")
def read_text(*parts):
    with open(os.path.join(ROOT,*parts),"r",encoding="utf-8") as handle:return handle.read()
def application_sources():
    paths=[os.path.join(ROOT,name) for name in ("RunNote.py","LOYA_Note.py","resetPIN.py")]
    for folder,_,file_names in os.walk(os.path.join(ROOT,"Cores")):
        if "__pycache__" in folder:continue
        paths.extend(os.path.join(folder,file_name) for file_name in file_names if file_name.endswith(".py"))
    for path in sorted(paths):
        with open(path,"r",encoding="utf-8") as handle:yield os.path.relpath(path,ROOT),handle.read()
def triage_section():
    text=read_text("Docs","SECURITY-AUDIT.md")
    marker="## 10. Dependency triage"
    if marker not in text:return ""
    return text.split(marker,1)[1]
def windows_file_version(path):
    import ctypes
    from ctypes import wintypes
    version=ctypes.WinDLL("version")
    size=version.GetFileVersionInfoSizeW(path,None)
    buffer=ctypes.create_string_buffer(size)
    version.GetFileVersionInfoW(path,0,size,buffer)
    pointer=ctypes.c_void_p()
    length=wintypes.UINT()
    version.VerQueryValueW(buffer,"\\VarFileInfo\\Translation",ctypes.byref(pointer),ctypes.byref(length))
    language,codepage=ctypes.cast(pointer,ctypes.POINTER(ctypes.c_ushort*2)).contents
    version.VerQueryValueW(buffer,"\\StringFileInfo\\%04x%04x\\FileVersion"%(language,codepage),ctypes.byref(pointer),ctypes.byref(length))
    return ctypes.wstring_at(pointer,length.value).strip("\0").strip()
def finding_row(identifier):
    for line in read_text("Docs","SECURITY-AUDIT.md").splitlines():
        if line.startswith("| "+identifier+" |"):return line
    return ""
class AcceptedRiskGuardTests(unittest.TestCase):
    def test_cryptography_pkcs7_and_x509_verification_are_not_used(self):
        pattern=re.compile(r"cryptography\.x509|cryptography import x509|serialization\.pkcs7|serialization import pkcs7|x509\.verification|PolicyBuilder|pkcs7_decrypt")
        for path,text in application_sources():
            self.assertIsNone(pattern.search(text),path)
            self.assertNotRegex(text,r"webview\.start\([^)]*ssl\s*=\s*True",path)
    def test_html_parser_documents_are_fed_in_one_call(self):
        for path,text in application_sources():
            if ".feed(" not in text or "HTMLParser" not in text:continue
            tree=ast.parse(text)
            for loop in [node for node in ast.walk(tree) if isinstance(node,(ast.For,ast.While,ast.AsyncFor))]:
                for call in [node for node in ast.walk(loop) if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=="feed"]:
                    self.fail(path+":"+str(call.lineno)+" feeds a parser inside a loop (CVE-2026-15308 needs incremental feeding)")
    def test_report_sanitizer_stays_fast_on_repeated_markup_declarations(self):
        from Cores.Services import reports_service
        started=time.monotonic()
        reports_service.sanitize_html("<!--"*250000)
        reports_service.sanitize_html("<!"+"-"*1000000)
        self.assertLess(time.monotonic()-started,20)
    def test_lxml_only_builds_docx_files_from_the_python_docx_template(self):
        for path,text in application_sources():
            self.assertNotRegex(text,r"(?m)^\s*(from lxml|import lxml)",path)
            for match in re.finditer(r"\bDocument\(([^)]*)\)",text):self.assertEqual("",match.group(1).strip(),path)
    def test_configparser_is_not_used(self):
        for path,text in application_sources():self.assertNotRegex(text,r"(?m)^\s*(import configparser|from configparser)",path)
class DependencyFindingTests(unittest.TestCase):
    def test_sa_85_cve_index_rowids_are_never_negative(self):
        from Cores.Services import cve_index
        for value in ("CVE-2026-1234","CVE-0000-0000","CVE-2026-9999999","cve-1999-0001"):self.assertGreaterEqual(cve_index.id_to_int(value),0,value)
        for value in ("CVE-2026--1234","CVE--2026-1234","CVE-2026-12","CVE-2026-12345678","CVE-20261-1234","-1",""):self.assertIsNone(cve_index.id_to_int(value),value)
    def test_sa_85_cve_index_never_turns_on_fts5_secure_delete(self):
        for name in ("cve_index.py","cve_index_updater.py","cve_service.py"):
            self.assertNotIn("secure-delete",read_text("Cores","Services",name).lower(),name)
    def test_sa_85_full_cve_index_download_is_hash_checked(self):
        text=read_text("Cores","Services","cve_index_updater.py")
        self.assertIn('hashlib.sha256(body).hexdigest()!=digest[7:]',text)
        self.assertIn("GitHub has no SHA-256 for",text)
    def test_sa_85_untrusted_databases_open_through_db_driver(self):
        for parts in (("Cores","Services","work_import.py"),("Cores","Services","work_export.py"),("Cores","Update","backup_restore.py"),("Cores","storage_migration.py"),("Cores","Services","cve_index.py")):
            text=read_text(*parts)
            self.assertNotRegex(text,r"\bsqlite3\.connect\(","/".join(parts))
        from Cores import db_driver
        if db_driver.DRIVER_NAME!="sqlcipher3":self.skipTest("sqlcipher3 is not installed")
        connection=db_driver.connect(":memory:")
        try:version=connection.execute("SELECT sqlite_version()").fetchone()[0]
        finally:connection.close()
        self.assertGreaterEqual(sbom.parse_version(version),(3,54),version)
    def test_sa_86_linux_uses_the_distribution_server_and_no_zonky_linux_build_ships(self):
        from unittest import mock
        from Cores import pg_runtime
        requirements=read_text("Requirements.json")
        for text in ("embedded-postgres-binaries-linux","postgres-linux-x86_64"):self.assertNotIn(text,requirements)
        staged=os.path.join(ROOT,"Assets","pg")
        self.assertEqual([],[name for name in (os.listdir(staged) if os.path.isdir(staged) else []) if "linux" in name.lower()])
        index=sbom.component_index(sbom.load_sbom())
        for reference in ("maven:embedded-postgres-binaries-linux-amd64","planned:openssl-zonky-linux"):self.assertNotIn(reference,index)
        self.assertIn("runtime:postgresql-distribution",index)
        with mock.patch.object(pg_runtime,"is_windows",return_value=False),mock.patch.object(pg_runtime,"distribution_binaries",return_value="/usr/lib/postgresql/16/bin"),mock.patch.object(pg_runtime,"unpack_binaries",side_effect=AssertionError("an archive was unpacked on Linux")),mock.patch.dict(os.environ,{pg_runtime.BINARIES_VARIABLE:""}):
            self.assertEqual("/usr/lib/postgresql/16/bin",pg_runtime.resolve_binaries())
        self.assertIn("| Fixed",finding_row("SA-86"))
    def test_sa_86_the_windows_bundle_links_a_supported_openssl_and_runs_without_tls(self):
        windows=json.loads(read_text("Requirements.json"))["postgres_server"]["windows"]
        openssl=windows["bundled"]["openssl"]
        self.assertGreaterEqual(sbom.parse_version(openssl),(3,5))
        index=sbom.component_index(sbom.load_sbom())
        self.assertEqual(openssl,index["native:zonky-windows-openssl"]["version"])
        source=read_text("Cores","pg_runtime.py")
        self.assertIn('("ssl","off")',source)
        self.assertIn('"listen_addresses="+("" if socket_folder else "127.0.0.1")',source)
        for path,text in application_sources():self.assertNotRegex(text,r"(?i)create\s+extension[^;\n]*pgcrypto",path)
        import _postgres
        folder=_postgres.binaries_folder()
        library=os.path.join(folder or "","bin","libcrypto-3-x64.dll")
        if os.name!="nt" or not os.path.isfile(library):self.skipTest("no unpacked Windows PostgreSQL build to read the OpenSSL version from (set LOYA_TEST_PG_BIN)")
        self.assertEqual(openssl,windows_file_version(library))
class TriageRecordTests(unittest.TestCase):
    def test_every_accepted_risk_is_valid_triaged_and_guarded(self):
        accepted=vuln_scan.load_accepted()
        self.assertEqual([],vuln_scan.accepted_problems(accepted))
        section=triage_section()
        self.assertTrue(section)
        own_source=read_text("tests","test_dependency_audit.py")
        for entry in accepted["risks"]:
            self.assertIn(entry["advisories"][0],section)
            self.assertTrue(finding_row(entry["finding"]),entry["finding"])
            test_name=entry["test"].rsplit(".",1)[-1]
            self.assertIn("def "+test_name+"(",own_source)
            self.assertLessEqual((vuln_scan.parse_date(entry["expires"])-vuln_scan.parse_date(entry["reviewed"])).days,366)
    def test_published_mcp_advisories_are_triaged(self):
        section=triage_section()
        for identifier in PUBLISHED_MCP_ADVISORIES:self.assertIn(identifier,section)
        pins={package["name"]:package["version"] for package in sbom.pinned_packages(sbom.load_requirements())}
        self.assertTrue(sbom.version_satisfies("2.2.0",pins["mcp"]))
        self.assertGreaterEqual(sbom.parse_version(pins["mcp"].lstrip("=<>~!")),(2,2))
    def test_findings_from_this_triage_are_recorded(self):
        for identifier in ("SA-85","SA-86"):
            row=finding_row(identifier)
            self.assertTrue(row,identifier)
            self.assertIn("test_"+identifier.lower().replace("-","_"),row)
    def test_no_setup_path_or_skill_suggests_mcp_remote(self):
        folders=[os.path.join(ROOT,"Cores"),os.path.join(ROOT,"AI Template"),os.path.join(ROOT,"UI")]
        files=[os.path.join(ROOT,"README.md"),os.path.join(ROOT,"Requirements.json")]
        for folder in folders:
            for current,_,file_names in os.walk(folder):
                files.extend(os.path.join(current,file_name) for file_name in file_names if file_name.endswith((".py",".md",".js",".json",".html")))
        for path in files:
            with open(path,"r",encoding="utf-8",errors="replace") as handle:self.assertNotIn("mcp-remote",handle.read(),os.path.relpath(path,ROOT))
if __name__=="__main__":
    unittest.main()
