import contextlib,io,json,os,shutil,sys,tempfile,unittest
from _isolate import ROOT
sys.path.insert(0,os.path.join(ROOT,"tools"))
import sql_dialect_audit
class AuditRepo(unittest.TestCase):
    def setUp(self):
        self.root=tempfile.mkdtemp(prefix="loya_sql_audit_")
    def tearDown(self):
        shutil.rmtree(self.root,ignore_errors=True)
    def write(self,path,text):
        full=os.path.join(self.root,path)
        os.makedirs(os.path.dirname(full),exist_ok=True)
        with open(full,"w",encoding="utf-8",newline="\n") as handle:handle.write(text)
    def run_tool(self,*arguments):
        output=io.StringIO()
        with contextlib.redirect_stdout(output):code=sql_dialect_audit.main(["--root",self.root]+list(arguments))
        return code,output.getvalue()
    def findings(self):
        return sql_dialect_audit.audit(self.root,("Cores",))["findings"]
    def rules_at(self,path):
        return {(finding["rule"],finding["line"]) for finding in self.findings() if finding["path"]==path}
    def rules(self):
        return {finding["rule"] for finding in self.findings()}
class SqlRuleTests(AuditRepo):
    def test_sqlite_only_statements_are_found(self):
        self.write("Cores/Services/sample.py","\n".join((
            "def run(con):",
            "    con.execute(\"INSERT OR REPLACE INTO Jobs(job_key,state) VALUES(?,?)\",(1,2))",
            "    con.execute(\"CREATE TABLE IF NOT EXISTS Jobs(id INTEGER PRIMARY KEY AUTOINCREMENT,data BLOB,score REAL)\")",
            "    con.execute(\"PRAGMA table_info(Jobs)\")",
            "    con.execute(\"PRAGMA user_version\")",
            "    con.execute(\"SELECT name FROM sqlite_master WHERE type='table'\")",
            "    con.execute(\"SELECT id FROM Notes ORDER BY name COLLATE NOCASE,rowid\")",
            "    con.execute(\"CREATE VIRTUAL TABLE t USING fts5(a)\")",
            "    con.execute(\"SELECT json_extract(data,'$.a'),strftime('%Y','now') FROM Jobs\")",
            "    con.execute(\"SELECT ifnull(a,0),MAX(a,b) FROM Jobs WHERE a GLOB ? AND b IS ? LIMIT 5,10\",(1,2))",
            "    con.execute(\"SELECT id FROM Jobs LIMIT -1 OFFSET ?\",(3,))",
            "    con.execute(\"BEGIN IMMEDIATE\")",
            "    con.execute(\"ATTACH DATABASE ? AS other\",(\"x\",))",
            "    con.execute(\"VACUUM\")",
            "")))
        found=self.rules_at("Cores/Services/sample.py")
        for expected in (("insert_or_replace",2),("autoincrement",3),("blob_type",3),("real_type",3),("pragma",4),("user_version",5),("sqlite_catalog",6),("collate_nocase",7),("rowid",7),("fts5",8),("json_functions",9),("date_functions",9),("sqlite_functions",10),("scalar_min_max",10),("glob_regexp",10),("is_value",10),("limit_comma",10),("limit_minus_one",11),("begin_mode",12),("attach",13),("vacuum",14)):
            self.assertIn(expected,found)
    def test_upserts_are_graded(self):
        self.write("Cores/store.py","def put(con):\n    con.execute(\"INSERT OR IGNORE INTO Tags(name) VALUES(?)\",(1,))\n    con.execute(\"INSERT INTO Docs(name,data) VALUES(?,?) ON CONFLICT(name) DO UPDATE SET data=excluded.data\",(1,2))\n")
        levels={finding["rule"]:finding["level"] for finding in self.findings()}
        self.assertEqual("layer",levels["insert_or_ignore"])
        self.assertEqual("review",levels["on_conflict"])
        self.assertEqual("layer",levels["qmark_placeholder"])
        self.assertNotIn("insert_or_replace",levels)
    def test_portable_sql_has_only_layer_findings(self):
        self.write("Cores/portable.py","def read(con):\n    return con.execute(\"SELECT id,title FROM Reports WHERE status=? ORDER BY updated_at DESC LIMIT 20\",(\"draft\",)).fetchall()\n")
        self.assertEqual({"qmark_placeholder"},self.rules())
    def test_review_rules(self):
        self.write("Cores/review.py","def scan(con,table):\n    con.execute(\"SELECT id FROM Notes WHERE content LIKE '%x%'\")\n    con.execute(f'SELECT * FROM \"{table}\"')\n    con.execute(\"ALTER TABLE Jobs ADD COLUMN note TEXT\")\n    con.execute(\"CREATE TABLE IF NOT EXISTS Flags(id TEXT PRIMARY KEY,done INTEGER NOT NULL DEFAULT 0)\")\n")
        found=self.rules_at("Cores/review.py")
        for expected in (("like",2),("percent_literal",2),("quoted_identifier",3),("alter_add_column",4),("integer_boolean",5)):
            self.assertIn(expected,found)
    def test_lowercase_quoted_identifier_is_not_flagged(self):
        self.write("Cores/quoted.py","def read(con):\n    con.execute('SELECT id FROM \"notes\"')\n")
        self.assertNotIn("quoted_identifier",self.rules())
    def test_plain_text_and_docstrings_are_ignored(self):
        self.write("Cores/text.py","\"\"\"SELECT * FROM sqlite_master is explained here.\"\"\"\ndef label():\n    \"\"\"INSERT OR REPLACE is mentioned in a docstring.\"\"\"\n    return \"Select a file to import. Update the list, then delete old rows.\"\n")
        self.assertEqual([],self.findings())
    def test_fstring_and_concatenation_are_joined(self):
        self.write("Cores/built.py","def run(con,ids,table):\n    con.execute(f\"SELECT id FROM Notes WHERE id IN ({','.join('?'*len(ids))}) ORDER BY rowid\",ids)\n    con.execute(\"INSERT OR REPLACE INTO \"+table+\"(a) VALUES(?)\",(1,))\n    con.execute(\"SELECT name FROM %s.sqlite_master\" % table)\n")
        found=self.rules_at("Cores/built.py")
        for expected in (("qmark_placeholder",2),("rowid",2),("insert_or_replace",3),("sqlite_catalog",4)):
            self.assertIn(expected,found)
        self.assertNotIn("dynamic_sql",self.rules())
    def test_multi_line_literal_reports_the_matching_line(self):
        self.write("Cores/multi.py","SCHEMA=\"\"\"\nCREATE TABLE IF NOT EXISTS A(\n  name TEXT,\n  id INTEGER PRIMARY KEY AUTOINCREMENT\n)\"\"\"\n")
        self.assertIn(("autoincrement",4),self.rules_at("Cores/multi.py"))
    def test_fragments_are_checked(self):
        self.write("Cores/fragment.py","def order(sql):\n    return sql+\" ORDER BY name COLLATE NOCASE\"\n")
        found=[finding for finding in self.findings() if finding["rule"]=="collate_nocase"]
        self.assertEqual(1,len(found))
        self.assertEqual("fragment",found[0]["kind"])
class PythonRuleTests(AuditRepo):
    def test_python_level_patterns(self):
        self.write("Cores/driver_use.py","\n".join((
            "import sqlite3",
            "from Cores import db_driver",
            "def run(con,dst,sql):",
            "    con.row_factory=db_driver.Row",
            "    cur=con.execute(\"INSERT INTO A(b) VALUES(?)\",(1,))",
            "    new_id=cur.lastrowid",
            "    con.executescript(\"CREATE TABLE B(c TEXT);\")",
            "    con.backup(dst)",
            "    try:",
            "        con.execute(\"ALTER TABLE A ADD COLUMN d TEXT\")",
            "    except Exception:",
            "        pass",
            "    try:",
            "        con.execute(\"DELETE FROM A\")",
            "    except Exception:",
            "        raise",
            "    con.execute(sql)",
            "    return new_id",
            "")))
        found=self.rules_at("Cores/driver_use.py")
        for expected in (("sqlite3_module",1),("row_factory",4),("lastrowid",6),("executescript",7),("sqlite_connection_api",8),("swallowed_sql_error",10),("dynamic_sql",17)):
            self.assertIn(expected,found)
        self.assertNotIn(("swallowed_sql_error",14),found)
        self.assertEqual(1,len([rule for rule,line in found if rule=="row_factory"]))
    def test_unrelated_backup_call_is_not_flagged(self):
        self.write("Cores/other.py","def make(service):\n    return service.backup(\"label\",keep=2)\n")
        self.assertNotIn("sqlite_connection_api",self.rules())
class CommandLineTests(AuditRepo):
    def setUp(self):
        super().setUp()
        self.write("Cores/Services/jobs.py","def save(con):\n    con.execute(\"INSERT OR REPLACE INTO Jobs(a) VALUES(?)\",(1,))\n")
        self.write("Cores/db_driver.py","def check(con):\n    return con.execute(\"PRAGMA integrity_check\").fetchall()\n")
        self.write("Cores/notes.py","def find(con):\n    return con.execute(\"SELECT id FROM Notes WHERE name LIKE ?\",(\"a%\",)).fetchall()\n")
    def test_check_fails_outside_the_allowed_files(self):
        code,output=self.run_tool("--check")
        self.assertEqual(1,code)
        self.assertIn("Cores/Services/jobs.py:2: [rewrite] insert_or_replace",output)
        self.assertNotIn("db_driver.py",output)
        self.assertIn("1 SQLite specific finding(s) outside the allowed files.",output)
    def test_check_passes_with_an_allow_pattern(self):
        code,output=self.run_tool("--check","--allow","Cores/Services/*.py")
        self.assertEqual(0,code)
        self.assertIn("No SQLite specific SQL outside the allowed files.",output)
    def test_allow_file_and_no_default_allow(self):
        allow_path=os.path.join(self.root,"allow.json")
        with open(allow_path,"w",encoding="utf-8") as handle:json.dump(["Cores/Services/jobs.py"],handle)
        self.assertEqual(0,self.run_tool("--check","--allow-file",allow_path)[0])
        code,output=self.run_tool("--check","--allow-file",allow_path,"--no-default-allow")
        self.assertEqual(1,code)
        self.assertIn("Cores/db_driver.py:2: [rewrite] pragma",output)
    def test_fail_on_review_level(self):
        self.assertEqual(0,self.run_tool("--check","--allow","Cores/Services/*")[0])
        code,output=self.run_tool("--check","--allow","Cores/Services/*","--fail-on","rewrite,review")
        self.assertEqual(1,code)
        self.assertIn("Cores/notes.py:2: [review] like",output)
    def test_bad_allow_file_and_level_are_refused(self):
        allow_path=os.path.join(self.root,"allow.json")
        with open(allow_path,"w",encoding="utf-8") as handle:json.dump({"path":"x"},handle)
        with self.assertRaises(SystemExit):self.run_tool("--check","--allow-file",allow_path)
        with self.assertRaises(SystemExit):self.run_tool("--levels","rewrite,bogus")
    def test_text_report_groups_by_rule(self):
        code,output=self.run_tool()
        self.assertEqual(0,code)
        self.assertIn("SQL dialect audit of Cores: 3 statements, 0 fragments, 3 execute calls in 3 of 3 files",output)
        self.assertIn("[rewrite] insert_or_replace: INSERT OR REPLACE or REPLACE INTO (1)",output)
        self.assertIn("  Cores/Services/jobs.py:2  INSERT OR REPLACE INTO Jobs(a) VALUES(?)",output)
    def test_level_filter(self):
        output=self.run_tool("--levels","review")[1]
        self.assertIn("[review] like",output)
        self.assertNotIn("insert_or_replace",output)
    def test_summary_report(self):
        output=self.run_tool("--format","summary")[1]
        self.assertIn("Statements by verb: INSERT 1, PRAGMA 1, SELECT 1",output)
        self.assertIn("| rewrite | insert_or_replace | 1 | 1 | 1 |",output)
        self.assertIn("| File | rewrite | layer | review | info |",output)
    def test_json_report(self):
        data=json.loads(self.run_tool("--format","json")[1])
        self.assertEqual(3,data["statements"])
        self.assertEqual("rewrite",data["rules"]["insert_or_replace"]["level"])
        self.assertIn({"path":"Cores/Services/jobs.py","line":2,"rule":"insert_or_replace"},[{key:finding[key] for key in ("path","line","rule")} for finding in data["findings"]])
    def test_syntax_error_is_reported_and_fails_check(self):
        self.write("Cores/broken.py","def broken(:\n")
        report=sql_dialect_audit.audit(self.root,("Cores",))
        self.assertEqual(["Cores/broken.py"],[error["path"] for error in report["errors"]])
        self.assertEqual(1,self.run_tool("--check","--allow","Cores/*")[0])
class RepositoryTests(unittest.TestCase):
    def test_repository_scan_parses_every_file(self):
        report=sql_dialect_audit.audit(ROOT,("Cores",))
        self.assertEqual([],report["errors"])
        self.assertGreater(report["statements"],300)
        self.assertGreater(report["execute_calls"],300)
    def test_known_sqlite_sql_is_listed(self):
        report=sql_dialect_audit.audit(ROOT,("Cores",))
        pairs={(finding["path"],finding["rule"]) for finding in report["findings"]}
        for expected in (("Cores/Services/flow_store.py","insert_or_replace"),("Cores/common_db.py","user_version"),("Cores/common_db.py","autoincrement"),("Cores/Services/cve_index.py","fts5"),("Cores/Services/work_import.py","rowid")):
            self.assertIn(expected,pairs)
    def test_default_allowed_files_never_fail_the_check(self):
        report=sql_dialect_audit.audit(ROOT,("Cores",))
        failing={finding["path"] for finding in sql_dialect_audit.violations(report,sql_dialect_audit.DEFAULT_ALLOWED,sql_dialect_audit.DEFAULT_FAIL_LEVELS)}
        for allowed in sql_dialect_audit.DEFAULT_ALLOWED:self.assertNotIn(allowed,failing)
if __name__=="__main__":
    unittest.main()
