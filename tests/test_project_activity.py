import json,os,sys,unittest
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData
from Cores import common_db
from Cores.Services.projects import activity,elements,store,time_store
SECRET="ProjectSecret-Activity-91"
class Base(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        with common_db.connection() as con:common_db.ensure_schema(con)
        self.project=store.create({"name":"Acme external 2026","client":"Acme Ltd"})
        with common_db.connection() as con:con.execute("UPDATE ProjectEvents SET ts=? WHERE project_id=?",("2026-11-30T08:00:00+00:00",self.project["id"]));con.commit()
    def tearDown(self):
        common_db.set_locked(False)
        self.iso.stop()
    def seed(self):
        uid=self.project["uid"]
        with common_db.connection() as con:
            con.execute("INSERT INTO TerminalJobs(job_key,session_id,label,command,source,state,exit_code,started_at,ended_at,project_uid) VALUES('j1','s1','nmap','nmap -sV 10.0.0.5 --script-args pass="+SECRET+"','terminal','done',0,'2026-12-01T10:00:00+00:00','2026-12-01T10:05:00+00:00',?)",(uid,))
            con.execute("INSERT INTO TerminalJobs(job_key,session_id,label,command,source,state,exit_code,started_at,ended_at,project_uid) VALUES('j2','s1','other','whoami','terminal','done',0,'2026-12-01T11:00:00+00:00','','pj_ffffffffffffffff')")
            con.execute("INSERT INTO Commands(command,category,created_at) VALUES('curl -A {User_Agent} https://{Domain}','web','2026-12-01')")
            command_id=con.execute("SELECT MAX(id) FROM Commands").fetchone()[0]
            con.execute("INSERT INTO CommandRuns(command_id,src,text,target_snapshot,ran_at,project_uid) VALUES(?,'commands','curl -A Filled https://acme.example','','2026-12-02T09:00:00+00:00',?)",(command_id,uid))
            con.execute("INSERT INTO ReportEvidence(uid,kind,title,command,created_at,project_uid) VALUES('ev1','text','Login page','','2026-12-02T12:00:00+00:00',?)",(uid,))
            con.commit()
        time_store.time_add(self.project["id"],{"started_at":"2026-12-03T08:00:00Z","minutes":60,"note":"Report writing"})
class ActivityTests(Base):
    def test_merge_order_and_counts(self):
        self.seed()
        data=activity.activity(self.project["id"],{"since":"2026-12-01","until":"2026-12-03"})
        kinds=[item["kind"] for item in data["items"]]
        self.assertEqual(["time","evidence","command","job"],kinds)
        self.assertEqual("curl -A {User_Agent} https://{Domain}",data["items"][2]["title"])
        self.assertEqual(4,data["total"])
        self.assertNotIn("whoami",json.dumps(data))
    def test_filters_and_paging(self):
        self.seed()
        only=activity.activity(self.project["id"],{"kinds":["job","evidence"]})
        self.assertEqual({"job","evidence"},{item["kind"] for item in only["items"]})
        page=activity.activity(self.project["id"],{"limit":2,"offset":1})
        full=activity.activity(self.project["id"],{})
        self.assertEqual(full["items"][1:3],page["items"])
        day=activity.activity(self.project["id"],{"since":"2026-12-02","until":"2026-12-02"})
        self.assertEqual({"command","evidence"},{item["kind"] for item in day["items"]})
        shifted=activity.activity(self.project["id"],{"since":"2026-12-02","until":"2026-12-02","tz_offset":-840})
        self.assertEqual({"job","command"},{item["kind"] for item in shifted["items"]})
        events=activity.activity(self.project["id"],{"kinds":["event"]})
        self.assertIn("event",{item["kind"] for item in events["items"]})
        self.assertNotIn("time",{item.get("event_kind") for item in events["items"]})
    def test_no_secrets_in_items_or_exports(self):
        elements.set_value(self.project["id"],"Password",SECRET)
        self.seed()
        data=activity.activity(self.project["id"],{})
        self.assertNotIn(SECRET,json.dumps(data))
        for kind in ("csv","markdown"):
            out=activity.export(self.project["id"],kind)
            self.assertNotIn(SECRET,out["content"])
            self.assertIn("nmap -sV 10.0.0.5",out["content"])
        markdown=activity.export(self.project["id"],"markdown")["content"]
        self.assertTrue(markdown.startswith("# Activity of Acme external 2026\n| Time (UTC) |"))
        self.assertRaises(ValueError,activity.export,self.project["id"],"pdf")
    def test_first_last_and_table(self):
        self.seed()
        self.assertEqual(("2026-12-01T10:00:00+00:00","2026-12-03T08:00:00+00:00"),activity.first_last(self.project["id"]))
        rows=time_store.activity_table(self.project["id"])
        self.assertEqual(["Terminal job","Command run","Evidence"],[row["kind"] for row in rows])
if __name__=="__main__":unittest.main()
