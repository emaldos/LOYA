import json,os,sqlite3,sys,unittest
from datetime import datetime,timezone
from unittest import mock
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData
from Cores import common_db,settings_lock,target_profiles
from Cores.Services import alerts_service as alerts
def entry(value):return [{"id":"v_1","value":value,"source":"manual","added_at":"2026-12-01T00:00:00+00:00"}]
def at(day):return datetime(2026,12,day,10,0,0,tzinfo=timezone.utc)
def cert(record_id,name,until):return {"id":record_id,"fields":{"common_name":entry(name),"valid_until":entry(until)}}
def domain(record_id,name,until):return {"id":record_id,"fields":{"domain_name":entry(name),"expiry_date":entry(until)}}
class ExpiryAlerts(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData();self.isolated.start()
        self.con=sqlite3.connect(common_db.db_path());common_db.ensure_schema(self.con)
        self.os_patch=mock.patch.object(alerts,"_os_enabled",lambda:False);self.os_patch.start()
    def tearDown(self):
        self.os_patch.stop();self.con.close();self.isolated.stop()
    def rows(self,rows,workspace=None):
        with open(target_profiles.profile_targets_json_path(workspace),"w",encoding="utf-8") as handle:json.dump(rows,handle)
    def expiry(self,now):return [notice for notice in alerts.due("app",now,jobs=False) if notice["kind"]=="expiry"]
    def test_each_threshold_fires_once_and_opens_the_profile(self):
        self.rows([{"id":"0123456789abcdef","name":"Acme","schema":2,"profile":{"records":{"certificates":[cert("r_1","www.acme.example","2026-12-31")],"domains":[domain("r_2","acme.example","2027-03-01")]}}}])
        first=self.expiry(at(1))
        self.assertEqual(1,len(first))
        self.assertEqual("Certificate www.acme.example of 'Acme' expires in 30 days (2026-12-31)",first[0]["message"])
        self.assertEqual({"kind":"target","id":"0123456789abcdef","name":"Acme"},first[0]["place"])
        self.assertEqual([],self.expiry(at(2)))
        self.assertEqual(1,len(self.expiry(at(24))))
        self.assertEqual([],self.expiry(at(25)))
        last=self.expiry(at(30))
        self.assertEqual("Certificate www.acme.example of 'Acme' expires tomorrow (2026-12-31)",last[0]["message"])
        self.assertEqual([],self.expiry(at(31)))
    def test_domains_and_late_first_sight_fire_one_notice(self):
        self.rows([{"id":"0123456789abcdef","name":"Acme","schema":2,"profile":{"records":{"domains":[domain("r_2","acme.example","2026-12-08")]}}}])
        found=self.expiry(at(3))
        self.assertEqual(["Domain registration acme.example of 'Acme' expires in 5 days (2026-12-08)"],[notice["message"] for notice in found])
        self.assertEqual([],self.expiry(at(4)))
        self.assertEqual(1,len(self.expiry(at(7))))
    def test_archived_other_workspace_and_past_items_are_quiet(self):
        self.rows([{"id":"a1","name":"Old","archived_at":"2026-11-01","profile":{"records":{"certificates":[cert("r_1","old.example","2026-12-10")]}}},{"id":"a2","name":"Past","profile":{"records":{"certificates":[cert("r_2","past.example","2026-11-01")]}}},{"id":"a3","name":"Bad","profile":{"records":{"certificates":[cert("r_3","bad.example","soon")]}}}])
        self.assertEqual([],self.expiry(at(1)))
        self.assertEqual([],alerts._expiry_notices(at(1).date(),[]))
    def test_more_notices_than_one_batch_are_never_lost(self):
        self.rows([{"id":"a1","name":"Acme","profile":{"records":{"certificates":[cert("r_%d"%index,"host%d.acme.example"%index,"2026-12-08") for index in range(25)]}}}])
        first=self.expiry(at(1))
        self.assertEqual(alerts.MAX_NOTICES,len(first))
        second=self.expiry(at(1))
        self.assertEqual(25-alerts.MAX_NOTICES,len(second))
        self.assertEqual(set(),{notice["message"] for notice in first}&{notice["message"] for notice in second})
        self.assertEqual([],self.expiry(at(1)))
    def test_text_holds_only_names(self):
        self.rows([{"id":"a1","name":"Acme","profile":{"records":{"certificates":[{"id":"r_1","fields":{"common_name":entry("mail.acme.example"),"issuer":entry("Jane Example CA"),"serial_number":entry("00ff"),"valid_until":entry("2026-12-05")}}]}}}])
        message=self.expiry(at(1))[0]["message"]
        self.assertNotIn("Jane",message);self.assertNotIn("00ff",message)
class RetentionAlerts(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData();self.isolated.start()
        self.con=sqlite3.connect(common_db.db_path());common_db.ensure_schema(self.con)
        self.workspace=target_profiles.active_profile_id()
        self.os_patch=mock.patch.object(alerts,"_os_enabled",lambda:False);self.os_patch.start()
    def tearDown(self):
        self.os_patch.stop();self.con.close();self.isolated.stop()
    def project(self,name,end,targets,status="done"):
        cur=self.con.execute("INSERT INTO Projects(uid,workspace_id,name,status,start_date,end_date,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)",("pj_"+name.lower().ljust(16,"0")[:16],self.workspace,name,status,"2026-01-01",end,"2026-01-01","2026-01-01"))
        for position,target in enumerate(targets):self.con.execute("INSERT INTO ProjectLinks(project_id,kind,ref,position,linked_at) VALUES(?,?,?,?,?)",(cur.lastrowid,"target",target,position,"2026-01-01"))
        self.con.commit()
    def rows(self):
        with open(target_profiles.profile_targets_json_path(self.workspace),"w",encoding="utf-8") as handle:json.dump([{"id":"t1","name":"Acme","profile":{"records":{"employees":[{"id":"r_1","fields":{"full_name":entry("Jane Example")}}]}}},{"id":"t2","name":"Plain","profile":{"records":{"hosts":[{"id":"r_2","fields":{}}]}}}],handle)
    def retention(self,now):return [notice for notice in alerts.due("app",now,jobs=False) if notice["kind"]=="osint_retention"]
    def test_alert_on_project_end_plus_retention(self):
        self.rows()
        self.project("Acme","2026-09-02",["t1"])
        self.project("Plain","2026-09-02",["t2"])
        today=self.retention(at(1))
        self.assertEqual(["OSINT personal data of project 'Acme' reaches its retention date today (2026-12-01). Erase it when it is no longer needed"],[notice["message"] for notice in today])
        self.assertEqual("project",today[0]["place"]["kind"])
        late=self.retention(at(2))
        self.assertEqual(1,len(late));self.assertIn("passed its retention date yesterday",late[0]["message"]);self.assertNotIn("Jane",late[0]["message"])
        self.assertEqual([],self.retention(at(3)))
    def test_retention_days_setting(self):
        self.rows()
        path=os.path.join(common_db.data_dir(),"settings.json")
        data=settings_lock.read_settings(path);data["osint"]={"retention_days_after_project":10};settings_lock.save_settings(path,data)
        self.project("Acme","2026-11-25",["t1"])
        found=self.retention(at(1))
        self.assertEqual(["OSINT personal data of project 'Acme' reaches its retention date in 4 days (2026-12-05). Erase it when it is no longer needed"],[notice["message"] for notice in found])
if __name__=="__main__":unittest.main()
