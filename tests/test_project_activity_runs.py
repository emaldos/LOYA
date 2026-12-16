import json,os,sys,unittest
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData
from Cores import common_db
from Cores.Services.projects import activity,store
class ActivityRunRowTests(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        with common_db.connection() as con:common_db.ensure_schema(con)
        self.project=store.create({"name":"Run rows 2026","client":"Acme Ltd"})
    def tearDown(self):
        common_db.set_locked(False)
        self.iso.stop()
    def job(self,con,key,command,started,source="terminal"):con.execute("INSERT INTO TerminalJobs(job_key,session_id,label,command,source,state,exit_code,started_at,ended_at,project_uid) VALUES(?,?,?,?,?,'done',0,?,?,?)",(key,"s1",command[:80],command,source,started,started,self.project["uid"]))
    def run_row(self,con,command_id,src,text,ran_at,profile=""):con.execute("INSERT INTO CommandRuns(command_id,src,text,target_snapshot,ran_at,profile,project_uid) VALUES(?,?,?,'',?,?,?)",(command_id,src,text,ran_at,profile,self.project["uid"]))
    def rows(self,filters=None):return [item for item in activity.activity(self.project["id"],filters or {})["items"] if item["kind"] in ("job","command")]
    def test_saved_command_run_is_one_row_with_a_readable_source(self):
        with common_db.connection() as con:
            con.execute("INSERT INTO CommandsNotes(note_name,category,sub_category,command,created_at) VALUES('Recon','scan','ports','nmap -sV {IP}','2026-12-01')")
            command_id=con.execute("SELECT MAX(id) FROM CommandsNotes").fetchone()[0]
            self.job(con,"j1","nmap -sV 10.0.0.5","2026-12-01T10:00:00+00:00")
            self.run_row(con,command_id,"CommandsNotes","nmap -sV 10.0.0.5","2026-12-01T10:00:01+00:00","Acme web")
            con.commit()
        data=activity.activity(self.project["id"],{})
        rows=[item for item in data["items"] if item["kind"] in ("job","command")]
        self.assertEqual(1,len(rows))
        self.assertEqual(("job","nmap -sV 10.0.0.5","Saved command","j1"),(rows[0]["kind"],rows[0]["title"],rows[0]["source"],rows[0]["ref"]))
        self.assertTrue(rows[0]["command_run"])
        self.assertEqual(1,data["counts"].get("job"))
        self.assertNotIn("command",data["counts"])
        self.assertNotIn("CommandsNotes",json.dumps(data))
        self.assertNotIn("run_key",json.dumps(data))
        for kind in ("csv","markdown"):
            content=activity.export(self.project["id"],kind)["content"]
            self.assertNotIn("CommandsNotes",content)
            self.assertEqual(1,content.count("nmap -sV 10.0.0.5"))
    def test_masked_secret_text_still_pairs(self):
        with common_db.connection() as con:
            self.job(con,"j1","hydra -l admin -p {Password} ssh://10.0.0.5","2026-12-01T10:00:00+00:00")
            self.run_row(con,None,"Commands","hydra -l admin -p \u2022\u2022\u2022\u2022\u2022\u2022 ssh://10.0.0.5","2026-12-01T10:00:03+00:00")
            con.commit()
        rows=self.rows()
        self.assertEqual(["job"],[item["kind"] for item in rows])
        self.assertEqual("Note command",rows[0]["source"])
    def test_runs_that_are_not_the_same_stay_apart(self):
        with common_db.connection() as con:
            self.job(con,"j1","whoami","2026-12-01T10:00:00+00:00")
            self.run_row(con,None,"CommandsNotes","whoami","2026-12-01T10:05:00+00:00")
            self.job(con,"j2","id","2026-12-01T11:00:00+00:00")
            self.run_row(con,None,"CommandsNotes","uname -a","2026-12-01T11:00:01+00:00","Acme web")
            con.commit()
        rows=self.rows()
        self.assertEqual(4,len(rows))
        commands=[item for item in rows if item["kind"]=="command"]
        self.assertEqual({"Saved command"},{item["source"] for item in commands})
        self.assertEqual({"Saved command","Saved command, Acme web"},{item["detail"] for item in commands})
        self.assertEqual({"terminal"},{item["source"] for item in rows if item["kind"]=="job"})
    def test_each_job_pairs_with_one_run_only(self):
        with common_db.connection() as con:
            self.job(con,"j1","whoami","2026-12-01T10:00:00+00:00")
            self.job(con,"j2","whoami","2026-12-01T10:00:02+00:00")
            self.run_row(con,None,"CommandsNotes","whoami","2026-12-01T10:00:01+00:00")
            self.run_row(con,None,"CommandsNotes","whoami","2026-12-01T10:00:03+00:00")
            self.run_row(con,None,"CommandsNotes","whoami","2026-12-01T10:00:04+00:00")
            con.commit()
        rows=self.rows()
        self.assertEqual(["command","job","job"],[item["kind"] for item in rows])
        self.assertEqual({"Saved command"},{item["source"] for item in rows})
    def test_kind_filter_keeps_the_run_visible(self):
        with common_db.connection() as con:
            self.job(con,"j1","whoami","2026-12-01T10:00:00+00:00")
            self.run_row(con,None,"CommandsNotes","whoami","2026-12-01T10:00:01+00:00")
            con.commit()
        self.assertEqual(["command"],[item["kind"] for item in self.rows({"kinds":["command"]})])
        self.assertEqual(["job"],[item["kind"] for item in self.rows({"kinds":["job"]})])
    def test_title_comes_from_the_table_the_source_names(self):
        with common_db.connection() as con:
            con.execute("INSERT INTO Commands(command,category,created_at) VALUES('block {IP}','web','2026-12-01')")
            block_id=con.execute("SELECT MAX(id) FROM Commands").fetchone()[0]
            con.execute("DELETE FROM CommandsNotes")
            con.execute("INSERT INTO CommandsNotes(id,note_name,category,sub_category,command,created_at) VALUES(?,'Recon','scan','ports','standalone {IP}','2026-12-01')",(block_id,))
            self.run_row(con,block_id,"CommandsNotes","standalone 10.0.0.5","2026-12-01T10:00:00+00:00")
            self.run_row(con,block_id,"Commands","block 10.0.0.5","2026-12-01T11:00:00+00:00")
            con.commit()
        self.assertEqual(["block {IP}","standalone {IP}"],[item["title"] for item in self.rows()])
if __name__=="__main__":unittest.main()
