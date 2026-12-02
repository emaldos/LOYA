import json,sqlite3,unittest
from _isolate import IsolatedData
from Cores import common_db,secret_keys
from Cores.Services import commands_service,loot_service,targets_service
class CommandRunTests(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.iso.start()
        con=sqlite3.connect(common_db.db_path());common_db.ensure_schema(con);con.close()
        store=targets_service.Store()
        self.assertTrue(store.upsert_target(None,"web01","not_used",{"IPv4":"10.0.0.5"})[0])
        self.assertTrue(store.upsert_target(None,"db01","not_used",{"IPv4":"10.0.0.9"})[0])
        store=targets_service.Store()
        self.live_id=next(row["id"] for row in store.targets if row["name"]=="web01")
        self.other_id=next(row["id"] for row in store.targets if row["name"]=="db01")
        store.set_live_target(self.live_id)
        loot_service.add({"target_id":self.live_id,"kind":"password","username":"alice","secret":"Winter2024!"})
    def tearDown(self):self.iso.stop()
    def test_a_run_stores_the_live_profile_and_masks_secrets(self):
        self.assertTrue(commands_service.log_command_run(7,"CommandsNotes","login 10.0.0.5 Winter2024!",{"ipv4":"10.0.0.5","password":"Winter2024!"}))
        run=commands_service.list_command_runs(7,"CommandsNotes")[0]
        self.assertEqual((self.live_id,"web01"),(run["target_id"],run["profile"]))
        self.assertEqual({"ipv4":"10.0.0.5","password":secret_keys.MASK},run["target_snapshot"])
        self.assertEqual("login 10.0.0.5 "+secret_keys.MASK,run["text"])
        con=sqlite3.connect(common_db.db_path())
        try:stored=con.execute("SELECT text,target_snapshot FROM CommandRuns").fetchall()
        finally:con.close()
        self.assertNotIn("Winter2024!",json.dumps(stored))
    def test_a_run_against_another_profile_names_that_profile(self):
        commands_service.log_command_run(8,"CommandsNotes","ping 10.0.0.9",{"target_id":self.other_id,"map":{"ipv4":"10.0.0.9"}})
        commands_service.log_command_run(8,"CommandsNotes","ping 10.0.0.9",{"ipv4":"10.0.0.9"},self.other_id)
        runs=commands_service.list_command_runs(8,"CommandsNotes")
        self.assertEqual([(self.other_id,"db01",{"ipv4":"10.0.0.9"})]*2,[(run["target_id"],run["profile"],run["target_snapshot"]) for run in runs])
    def test_runs_stored_before_the_change_are_masked_when_read(self):
        con=sqlite3.connect(common_db.db_path())
        try:
            con.execute("INSERT INTO CommandRuns(command_id,src,text,target_snapshot,ran_at) VALUES(?,?,?,?,?)",(9,"CommandsNotes","login Summer2025!",json.dumps({"password":"Summer2025!"}),"2026-01-01T00:00:00+00:00"))
            con.commit()
        finally:con.close()
        run=commands_service.list_command_runs(9,"CommandsNotes")[0]
        self.assertEqual(("login "+secret_keys.MASK,{"password":secret_keys.MASK},"",""),(run["text"],run["target_snapshot"],run["target_id"],run["profile"]))
    def test_a_run_names_its_project_and_an_old_run_finds_its_profile(self):
        con=sqlite3.connect(common_db.db_path())
        try:
            con.execute("INSERT INTO Projects(uid,workspace_id,name,created_at,updated_at) VALUES('pj_00000000000000aa','default','ACME pentest','2026-01-01','2026-01-01')")
            con.execute("INSERT INTO CommandRuns(command_id,src,text,target_snapshot,ran_at,target_id,profile,project_uid) VALUES(11,'CommandsNotes','ping 10.0.0.9','','2026-01-02T00:00:00+00:00',?,NULL,'pj_00000000000000aa')",(self.other_id,))
            con.execute("INSERT INTO CommandRuns(command_id,src,text,target_snapshot,ran_at,target_id,profile,project_uid) VALUES(11,'CommandsNotes','ping 10.0.0.5','','2026-01-01T00:00:00+00:00','',NULL,'pj_bad')")
            con.commit()
        finally:con.close()
        runs=commands_service.list_command_runs(11,"CommandsNotes")
        self.assertEqual([("db01","pj_00000000000000aa","ACME pentest"),("","pj_bad","")],[(run["profile"],run["project_uid"],run["project"]) for run in runs])
    def test_the_bridge_passes_the_target_id_through(self):
        from Cores.Bridge import api
        api.CommandsAPI().record_run(10,"CommandsNotes","ping 10.0.0.9",{"ipv4":"10.0.0.9"},self.other_id)
        self.assertEqual((self.other_id,"db01"),tuple(commands_service.list_command_runs(10,"CommandsNotes")[0][key] for key in ("target_id","profile")))
class RunProfileMigrationTests(unittest.TestCase):
    def setUp(self):self.iso=IsolatedData();self.iso.start()
    def tearDown(self):self.iso.stop()
    def columns(self,con,table):return [row[1] for row in con.execute(f"PRAGMA table_info({table})")]
    def test_a_fresh_database_has_the_run_profile_columns(self):
        con=sqlite3.connect(common_db.db_path())
        try:
            common_db.ensure_schema(con)
            self.assertGreaterEqual(common_db.DB_SCHEMA_VERSION,33)
            self.assertEqual(common_db.DB_SCHEMA_VERSION,con.execute("PRAGMA user_version").fetchone()[0])
            for table in ("CommandRuns","TerminalJobs"):self.assertTrue({"target_id","profile"}<=set(self.columns(con,table)),table)
            self.assertIn(33,{row[0] for row in con.execute("SELECT version FROM SchemaMigrations")})
        finally:con.close()
    def test_step_33_adds_the_columns_to_a_version_32_database(self):
        con=sqlite3.connect(common_db.db_path())
        try:
            con.execute("CREATE TABLE CommandRuns(id INTEGER PRIMARY KEY AUTOINCREMENT,command_id INTEGER,src TEXT,text TEXT,target_snapshot TEXT,ran_at TEXT NOT NULL)")
            con.execute("CREATE TABLE TerminalJobs(id INTEGER PRIMARY KEY AUTOINCREMENT,job_key TEXT NOT NULL UNIQUE,session_id TEXT,label TEXT,command TEXT,source TEXT,state TEXT NOT NULL,exit_code INTEGER,started_at TEXT NOT NULL,ended_at TEXT,cwd TEXT,bytes_out INTEGER DEFAULT 0)")
            con.execute("INSERT INTO CommandRuns(command_id,src,text,target_snapshot,ran_at) VALUES(1,'Commands','old','','2026-01-01')")
            con.execute("PRAGMA user_version=32");con.commit()
            common_db.ensure_schema(con)
            for table in ("CommandRuns","TerminalJobs"):self.assertTrue({"target_id","profile"}<=set(self.columns(con,table)),table)
            self.assertEqual(("old",None,None),con.execute("SELECT text,target_id,profile FROM CommandRuns").fetchone())
            self.assertEqual(common_db.DB_SCHEMA_VERSION,con.execute("PRAGMA user_version").fetchone()[0])
            self.assertIn(33,{row[0] for row in con.execute("SELECT version FROM SchemaMigrations")})
        finally:con.close()
if __name__=="__main__":unittest.main()
