import html,io,json,os,random,re,sqlite3,subprocess,sys,tempfile,time,unittest,zipfile
from unittest import mock
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData,ROOT
from _child import run_child
TOOLS=os.path.join(ROOT,"tools")
if TOOLS not in sys.path:sys.path.insert(0,TOOLS)
DATASET_TOOLS=os.path.join(TOOLS,"ai_futures")
if DATASET_TOOLS not in sys.path:sys.path.insert(0,DATASET_TOOLS)
import secret_scan
import validate_dataset
from Cores.Services import notes_service as notes
from Cores.Services import scan_import
from Cores.Services import flow_nodes
from Cores.Services import hash_identify
from Cores.Services import attack_index
from Cores.Services import cvss
from Cores.Services import report_autogen
from Cores.Services import terminal_service as terminal
from Cores.Services import work_import
from Cores.Update import backup_restore
GENEROUS_SECONDS=10
def read_source(*parts):
    with open(os.path.join(ROOT,*parts),encoding="utf-8") as handle:return handle.read()
def elapsed(function,*arguments):
    started=time.perf_counter()
    function(*arguments)
    return time.perf_counter()-started
def nmap_xml(hostname,address="10.0.0.5"):
    return '<?xml version="1.0"?><nmaprun scanner="nmap"><host><status state="up"/><address addr="'+address+'" addrtype="ipv4"/><hostnames><hostname name="'+html.escape(hostname,quote=True)+'" type="PTR"/></hostnames><ports><port protocol="tcp" portid="80"><state state="open"/><service name="http"/></port></ports></host></nmaprun>'
def plain_sqlite(path,statements):
    connection=sqlite3.connect(path)
    try:
        for statement in statements:connection.execute(statement)
        connection.commit()
    finally:connection.close()
def work_zip(folder,statements):
    database=os.path.join(folder,"content.db")
    plain_sqlite(database,statements)
    package=os.path.join(folder,"work.zip")
    with zipfile.ZipFile(package,"w",zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("manifest.json",json.dumps({"format":"loya-work-export","format_version":1,"included":{}}))
        archive.write(database,"content.db")
    return package
class NoteSanitizerLinearTimeTests(unittest.TestCase):
    def test_sa_150_pathological_markup_is_sanitized_in_linear_time(self):
        payloads={"unclosed tags":"<a "*400000,"quote pairs without a closing bracket":"<a "+'"x"'*400000,"quote pairs then a late bracket":"<a "+'"x"'*400000+"<b "+"'"*3+">","block openers":"<script>"*200000,"block openers without brackets":"<script"*200000,"mixed quotes":"<a '>'"*200000,"handlers":"<a "+'on=" '*200000+">","late closer":"<script"*100000+"</script>>"}
        for name,payload in payloads.items():self.assertLess(elapsed(notes.sanitize_note_html,payload),GENEROUS_SECONDS,name)
    def test_sa_150_twenty_quote_pairs_no_longer_hang(self):
        self.assertEqual("<a "+'"x"'*40,run_child("from Cores.Services import notes_service as notes\nprint(notes.sanitize_note_html('<a '+'\"x\"'*40))"))
    def test_sa_150_results_are_unchanged(self):
        cases={"<img src=x' onerror=alert(1)//>":"<img src=x' >","<p>a</p><script>alert(1)</script><p>b</p>":"<p>a</p><p>b</p>","<SCRIPT>x</script >y":"y",'<img alt="a>b" onerror=alert(1) x=\'>':'<img alt="a>b"  x=\'>',"<a href=\"javascript:alert(1)\">x</a>":'<a href="#">x</a>',"<style><script>x</script>":"","<script <style>x</style>":"<script ","plain <b>text</b>":"plain <b>text</b>"}
        for payload,expected in cases.items():self.assertEqual(expected,notes.sanitize_note_html(payload),payload)
    def test_sa_150_random_markup_never_keeps_a_handler(self):
        pieces=["<","<img",">",'"',"'"," ","=","onerror=alert(1)","x","</","script","<script>","</script>","src=","javascript:","\n","<svg","title=<"]
        generator=random.Random(150)
        for _ in range(4000):
            text="".join(generator.choice(pieces) for _ in range(generator.randint(1,16)))
            cleaned=notes.sanitize_note_html(text)
            for tag in re.findall(r"<[a-zA-Z][^>]*>",cleaned):self.assertNotRegex(tag.lower(),r"(?<![\w-])onerror\s*=",text)
class NoteSaveSanitizerTests(unittest.TestCase):
    def test_sa_156_prepared_note_html_is_sanitized_after_index_rendering(self):
        with mock.patch.object(notes,"_load_notes",return_value=[]):
            stored=notes.prepare_note_html('<div class="note-index" data-rule="group:"><p title="x">t</p></div><img src=x onerror=alert(1)>',"Example")
        self.assertNotRegex(stored.lower(),r"onerror\s*=")
class ScanImportHostnameTests(unittest.TestCase):
    def test_sa_152_hostnames_with_shell_characters_are_dropped(self):
        for hostname in ("fake.example&echo,INJECTED-test&rem","fake.example;id","fake.example|calc","$(id).example","fake example","`id`.example","fake.example%PATH%"):
            parsed=scan_import.parse(nmap_xml(hostname),"nmap_xml")
            self.assertEqual("",parsed["hosts"][0]["hostname"],hostname)
            self.assertEqual("10.0.0.5",parsed["hosts"][0]["ip"])
    def test_sa_152_normal_hostnames_are_kept(self):
        for hostname,expected in (("Web-01.Corp.Example.","web-01.corp.example"),("_ldap.example.test","_ldap.example.test"),("a","a")):
            self.assertEqual(expected,scan_import.parse(nmap_xml(hostname),"nmap_xml")["hosts"][0]["hostname"])
    def test_sa_152_urls_with_shell_characters_are_dropped(self):
        line=json.dumps({"template-id":"test-template","info":{"name":"Fake finding","severity":"low"},"matched-at":"http://fake.example;id/x","host":"fake.example;id"})
        self.assertEqual([],scan_import.parse(line,"nuclei")["hosts"])
        good=json.dumps({"template-id":"test-template","info":{"name":"Fake finding","severity":"low"},"matched-at":"https://user:fake@web.example.test:8443/x"})
        host=scan_import.parse(good,"nuclei")["hosts"][0]
        self.assertEqual(["https://web.example.test:8443"],host["urls"])
        ipv6=json.dumps({"template-id":"test-template","info":{"name":"Fake finding"},"matched-at":"http://[fe80::1]:8080/x"})
        self.assertEqual(["http://[fe80::1]:8080"],scan_import.parse(ipv6,"nuclei")["hosts"][0]["urls"])
class ScanImportSpeedTests(unittest.TestCase):
    def test_sa_153_format_detection_is_linear(self):
        for payload in ("Host: a (b)"+" "*400000+"X","Host: a (\n"*100000,"Host: "+"a "*200000):
            self.assertLess(elapsed(lambda text:self.assertRaises(ValueError,scan_import.detect,text),payload),GENEROUS_SECONDS)
            self.assertLess(elapsed(flow_nodes.detect_scan_format,payload),GENEROUS_SECONDS)
        grepable="# Nmap 7.94 scan\nHost: 10.0.0.5 (web.example.test)\tStatus: Up\nHost: 10.0.0.5 (web.example.test)\tPorts: 80/open/tcp//http///\n"
        self.assertEqual("nmap_grep",scan_import.detect(grepable))
        self.assertEqual("nmap_grep",flow_nodes.detect_scan_format(grepable))
    def test_sa_154_many_ports_and_duplicates_are_linear(self):
        rows=["open tcp %d 10.0.0.5 1700000000"%port for port in range(1,30001)]
        text="\n".join(rows+rows)
        started=time.perf_counter()
        parsed=scan_import.parse(text,"masscan_list")
        self.assertLess(time.perf_counter()-started,GENEROUS_SECONDS)
        self.assertEqual(30000,parsed["port_count"])
        self.assertEqual(30000,len(parsed["hosts"][0]["ports"]))
    def test_sa_161_deep_json_is_a_value_error(self):
        for fmt in ("auto","masscan_json","nuclei","ffuf"):
            try:result=scan_import.parse("["*100000,fmt)
            except ValueError:continue
            self.assertEqual([],result["hosts"],fmt)
class NotesImportLimitTests(unittest.TestCase):
    def setUp(self):self.folder=tempfile.mkdtemp(prefix="loya_test_v04_")
    def tearDown(self):
        import shutil
        shutil.rmtree(self.folder,ignore_errors=True)
    def test_sa_161_deep_cherrytree_nesting_is_read_without_recursion(self):
        path=os.path.join(self.folder,"deep.ctd")
        depth=5000
        with open(path,"w",encoding="utf-8") as handle:handle.write("<cherrytree>"+"".join('<node name="n%d"><rich_text>fake text</rich_text>'%index for index in range(depth))+"</node>"*depth+"</cherrytree>")
        rows=notes.NotesExport().parse_cherrytree(path)
        self.assertEqual(depth,len(rows))
        self.assertEqual(("n0",""),(rows[0]["note_name"],rows[0]["group_name"]))
        self.assertEqual(("n1","n0"),(rows[1]["note_name"],rows[1]["group_name"]))
    def test_sa_162_csv_zip_members_are_size_limited(self):
        path=os.path.join(self.folder,"notes.zip")
        with zipfile.ZipFile(path,"w",zipfile.ZIP_DEFLATED) as archive:
            with archive.open("Notes.csv","w") as member:
                member.write(b"id,note_name\n")
                block=b" "*(1024*1024)
                for _ in range(70):member.write(block)
        with self.assertRaises(ValueError):notes.NotesExport().parse_csv_zip(path)
        many=os.path.join(self.folder,"many.zip")
        with zipfile.ZipFile(many,"w") as archive:
            for index in range(notes._CSV_ZIP_ENTRIES_MAX+1):archive.writestr("t%d.csv"%index,"id\n")
        with self.assertRaises(ValueError):notes.NotesExport().parse_csv_zip(many)
    def test_sa_155_notes_database_import_refuses_computed_columns(self):
        path=os.path.join(self.folder,"notes.db")
        plain_sqlite(path,["CREATE TABLE Notes(id INTEGER PRIMARY KEY,seed TEXT,note_name TEXT AS (printf('%.*c',100000000,'x')) VIRTUAL)","INSERT INTO Notes(seed) VALUES('fake')"])
        with self.assertRaises(ValueError):notes.NotesExport().parse_db(path)
class WorkImportSchemaTests(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData()
        self.isolated.start()
        self.folder=tempfile.mkdtemp(prefix="loya_test_v04_")
    def tearDown(self):
        import shutil
        shutil.rmtree(self.folder,ignore_errors=True)
        self.isolated.stop()
    def test_sa_155_work_import_refuses_computed_columns_views_triggers_and_virtual_tables(self):
        schemas={"generated":["CREATE TABLE Notes(id INTEGER PRIMARY KEY,seed TEXT,note_name TEXT AS (printf('%.*c',100000000,'x')) VIRTUAL)"]+["INSERT INTO Notes(seed) VALUES('fake')"]*24,
            "stored":["CREATE TABLE Notes(id INTEGER PRIMARY KEY,seed TEXT,note_name TEXT AS (seed||'x') STORED)"],
            "view":["CREATE TABLE Seeds(id INTEGER PRIMARY KEY)","CREATE VIEW Notes AS SELECT printf('%.*c',100000000,'x') AS note_name FROM Seeds"],
            "trigger":["CREATE TABLE Notes(id INTEGER PRIMARY KEY,note_name TEXT)","CREATE TRIGGER fake_trigger AFTER INSERT ON Notes BEGIN SELECT 1; END"],
            "virtual":["CREATE VIRTUAL TABLE Notes USING fts5(note_name)"]}
        for name,statements in schemas.items():
            folder=os.path.join(self.folder,name)
            os.makedirs(folder)
            package=work_zip(folder,statements)
            started=time.perf_counter()
            with self.assertRaises(ValueError,msg=name):work_import.preview(package)
            self.assertLess(time.perf_counter()-started,GENEROUS_SECONDS,name)
    def test_sa_155_a_plain_content_database_still_previews(self):
        package=work_zip(self.folder,["CREATE TABLE Notes(id INTEGER PRIMARY KEY,note_name TEXT,group_name TEXT,content TEXT)","CREATE INDEX notes_name ON Notes(note_name)","INSERT INTO Notes(note_name,group_name,content) VALUES('Fake note','Test','<p>example</p>')"])
        self.assertIsInstance(work_import.preview(package),dict)
class RestoredRunnerPidTests(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData()
        self.isolated.start()
    def tearDown(self):self.isolated.stop()
    def test_sa_157_a_restored_backup_does_not_bring_runner_pids(self):
        terminal.start_job("restored-test","batch:cmd","echo fake","batch")
        terminal._record_runner("restored-test",424242,terminal.runner_paths("restored-test")[1])
        self.assertEqual(424242,terminal._runner_info("restored-test")["pid"])
        backup_restore._orphan_restored_jobs()
        self.assertIsNone(terminal._runner_info("restored-test"))
        self.assertIn("if not db_kept:_orphan_restored_jobs()",read_source("Cores","Update","backup_restore.py"))
    def test_sa_157_stop_never_kills_a_process_that_is_not_a_job_runner(self):
        command=["ping","-n","60","127.0.0.1"] if os.name=="nt" else ["sleep","60"]
        victim=subprocess.Popen(command,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            terminal.start_job("victim-test","batch:cmd","echo fake","batch")
            terminal._record_runner("victim-test",victim.pid,terminal.runner_paths("victim-test")[1])
            self.assertFalse(terminal.cancel_batch_job("victim-test"))
            time.sleep(0.5)
            self.assertIsNone(victim.poll())
            with mock.patch.object(terminal,"_running_job_rows",return_value=[("victim-test","batch:victim-test","Fake","echo fake","running","",None,"",victim.pid)]):
                task=next(item for item in terminal.running_tasks() if item["id"]=="job:victim-test")
            self.assertFalse(task["can_keep"])
        finally:
            victim.kill()
            victim.wait()
class SecretScanBypassTests(unittest.TestCase):
    KEY_LINE="-----BEGIN RSA PRIVATE KEY----- demo block"
    def diff(self,header,lines):
        return "diff --git a/x b/x\nindex 1111111..2222222 100644\n--- a/x\n+++ "+header+"\n@@ -0,0 +1,%d @@\n"%len(lines)+"\n".join("+"+line for line in lines)+"\n"
    def test_sa_158_quoted_paths_are_scanned(self):
        found=list(secret_scan.added_lines(self.diff('"b/caf\\303\\251.txt"',[self.KEY_LINE])))
        self.assertEqual([("café.txt",1,self.KEY_LINE)],found)
    def test_sa_158_a_content_line_that_looks_like_a_header_does_not_hide_the_rest(self):
        found=list(secret_scan.added_lines(self.diff("b/notes.txt",["++ b/other",self.KEY_LINE])))
        self.assertIn(("notes.txt",2,self.KEY_LINE),found)
        self.assertTrue(secret_scan.scan_line("notes.txt",found[-1][2]))
    def test_sa_158_unknown_targets_are_still_scanned_and_binaries_are_named_by_extension(self):
        self.assertTrue(list(secret_scan.added_lines(self.diff("weird",[self.KEY_LINE]))))
        self.assertFalse(list(secret_scan.added_lines(self.diff("b/logo.png",[self.KEY_LINE]))))
        self.assertTrue(secret_scan.is_binary_path("Assets/Icon/a.PNG"))
        self.assertFalse(secret_scan.is_binary_path("notes.txt"))
        source=read_source("tools","secret_scan.py")
        self.assertIn('"core.quotePath=false"',source)
        self.assertIn('"--text"',source)
class ParserSpeedTests(unittest.TestCase):
    def test_sa_159_kerberos_hash_pattern_is_linear(self):
        self.assertLess(elapsed(hash_identify.identify,"$krb5asrep$"+"@"*65000),GENEROUS_SECONDS)
        self.assertEqual(18200,hash_identify.best("$krb5asrep$23$fakeuser@EXAMPLE.TEST:"+"e"*32+"$"+"f"*64)["hashcat_mode"])
    def test_sa_163_report_autogen_line_patterns_are_linear(self):
        for pattern,prefix in ((report_autogen._NETSTAT_WIN_RE,"TCP a:1 b"),(report_autogen._NETSTAT_NIX_RE,"tcp 0 0 a:1 b")):
            self.assertLess(elapsed(pattern.match,prefix+" "*1000000+"x"),GENEROUS_SECONDS)
        self.assertLess(elapsed(report_autogen.parse_nmap,"Nmap scan report for 10.0.0.1\nAggressive OS guesses: a"+" "*1000000+"x"),GENEROUS_SECONDS)
        self.assertEqual(("TCP","0.0.0.0","135","0.0.0.0:0","LISTENING","1234"),report_autogen._NETSTAT_WIN_RE.match("TCP    0.0.0.0:135    0.0.0.0:0    LISTENING    1234").groups())
        self.assertEqual(("tcp","0.0.0.0","22","0.0.0.0:*","LISTEN","812","sshd"),report_autogen._NETSTAT_NIX_RE.match("tcp        0      0 0.0.0.0:22     0.0.0.0:*    LISTEN    812/sshd").groups())
        self.assertEqual("Linux 5.4 (guess)",report_autogen._without_guess_percent("Linux 5.4 (96%)")+" (guess)")
class ValidationTests(unittest.TestCase):
    BASE="CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H"
    def test_sa_164_cvss3_refuses_repeated_extra_metrics_and_a_missing_slash(self):
        self.assertEqual("",cvss.parse(self.BASE+"/E:U/RL:O")[1])
        for vector in (self.BASE+"/E:U/E:H",self.BASE+"/MAV:N/MAV:P","CVSS:3.1AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H"):self.assertIsNone(cvss.parse(vector)[0],vector)
    def test_sa_165_ids_and_hashes_accept_ascii_digits_only(self):
        self.assertTrue(attack_index.TECHNIQUE_ID_RX.match("T1059.001"))
        self.assertIsNone(attack_index.TECHNIQUE_ID_RX.match("T١٢٣٤.١٢٣"))
        self.assertEqual([],hash_identify.identify("$2b$١٢$"+"a"*53))
        self.assertEqual(3200,hash_identify.best("$2b$12$"+"a"*53)["hashcat_mode"])
class DatasetPackageLimitTests(unittest.TestCase):
    def setUp(self):self.folder=tempfile.mkdtemp(prefix="loya_test_v04_")
    def tearDown(self):
        import shutil
        shutil.rmtree(self.folder,ignore_errors=True)
    def package(self,members):
        path=os.path.join(self.folder,"dataset.zip")
        with zipfile.ZipFile(path,"w",zipfile.ZIP_DEFLATED) as archive:
            for name,data in members.items():archive.writestr(name,data)
        return path
    def test_sa_160_high_ratio_entries_are_refused_before_reading(self):
        path=self.package({"manifest.json":json.dumps({"format":"loya-ai-dataset"}),"knowledge/chunks.jsonl":b" "*(64*1024*1024)})
        with validate_dataset.Package(path) as package:
            self.assertIn(("knowledge/chunks.jsonl","ratio"),package.problems)
            self.assertNotIn("knowledge/chunks.jsonl",package.entries)
    def test_sa_160_member_reads_and_lines_are_bounded(self):
        path=self.package({"manifest.json":"{}","knowledge/chunks.jsonl":b'{"a":1}\n'+b"x"*5000+b'\n{"b":2}\n'})
        with mock.patch.object(validate_dataset,"MEMBER_READ_MAX_BYTES",100),mock.patch.object(validate_dataset,"LINE_MAX_BYTES",1000):
            with validate_dataset.Package(path) as package:
                self.assertRaises(ValueError,package.read_bytes,"knowledge/chunks.jsonl")
                self.assertEqual([(1,"ok"),(2,"line_too_long"),(3,"ok")],[(number,problem or "ok") for number,_,problem in validate_dataset.iter_jsonl(package,"knowledge/chunks.jsonl")])
class CveIndexDriverTests(unittest.TestCase):
    def test_sa_85_cve_index_uses_the_bundled_sqlite(self):
        from Cores.Services import cve_index
        from Cores import db_driver
        source=read_source("Cores","Services","cve_index.py")
        self.assertNotRegex(source,r"(?m)^import .*\bsqlite3\b|\bsqlite3\.")
        if db_driver.DRIVER_NAME!="sqlcipher3":self.skipTest("sqlcipher3 is not installed")
        folder=tempfile.mkdtemp(prefix="loya_test_v04_")
        try:
            connection=cve_index.create(os.path.join(folder,"index.sqlite"))
            try:version=connection.execute("SELECT sqlite_version()").fetchone()[0]
            finally:connection.close()
        finally:
            import shutil
            shutil.rmtree(folder,ignore_errors=True)
        self.assertGreaterEqual(tuple(int(part) for part in version.split(".")[:2]),(3,54),version)
if __name__=="__main__":unittest.main()
