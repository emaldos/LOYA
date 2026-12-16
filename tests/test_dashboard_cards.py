import json,os,sqlite3,sys,time,unittest
from datetime import datetime,timezone,timedelta
from unittest import mock
from _isolate import IsolatedData
from Cores import common_db,target_profiles
from Cores.Services import dashboard_service as dash
from Cores.Services import dashboard_cards as cards
from Cores.Services import search_service,notes_service
def _iso(days_ago=0,hours=0,minutes=0):
    return (datetime.now(timezone.utc)-timedelta(days=days_ago,hours=hours,minutes=minutes)).isoformat()
SECRET="Sup3rS3cret!pw"
class DashboardCardsTests(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData()
        self.dir=self.iso.start()
        self.patches=[mock.patch.object(search_service,"_settings_path",lambda:os.path.join(self.dir,"settings.json")),mock.patch.object(notes_service,"_notes_meta_path",lambda:os.path.join(self.dir,"notes_meta.json"))]
        for patch in self.patches:patch.start()
        cards.clear_cache()
        self.con=sqlite3.connect(common_db.db_path())
        common_db.ensure_schema(self.con)
        self.workspace=target_profiles.active_profile_id()
    def tearDown(self):
        self.con.close()
        for patch in self.patches:patch.stop()
        self.iso.stop()
    def _targets(self,targets):
        with open(dash._targets_path(),"w",encoding="utf-8") as handle:json.dump(targets,handle)
    def _project(self,name,workspace=None):
        cur=self.con.execute("INSERT INTO Projects(uid,workspace_id,name,client,status,color,start_date,end_date,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)",("pj_"+format(abs(hash(name))%(16**16),"016x"),workspace or self.workspace,name,"","active","teal","","",_iso(1),_iso()))
        self.con.commit()
        return cur.lastrowid
    def test_stats_only_reads_the_cards_that_are_asked_for(self):
        plain=dash.get_stats()
        for name in cards.READERS:self.assertNotIn(name,plain)
        self.assertEqual({"errors":[]},dash.card_stats())
        some=dash.card_stats(["loot_counts","schedules","nope",7])
        self.assertIn("loot_counts",some)
        self.assertIn("schedules",some)
        self.assertNotIn("cve_watch",some)
        self.assertEqual([],some["errors"])
    def test_every_card_has_an_empty_state_on_a_new_workspace(self):
        stats=dash.card_stats(list(cards.READERS))
        self.assertEqual([],stats["errors"])
        for name,(_reader,empty) in cards.READERS.items():
            self.assertEqual(set(empty),set(stats[name]),name)
        self.assertEqual({widget["id"] for widget in cards.CATALOG},set(cards.READERS))
        json.dumps(stats)
    def test_a_failing_card_costs_only_that_card(self):
        def boom():raise RuntimeError("boom")
        with mock.patch.dict(cards.READERS,{"loot_counts":(boom,cards.LOOT_EMPTY)}):stats=dash.card_stats(["loot_counts","pivot_status"])
        self.assertEqual(["loot_counts"],stats["errors"])
        self.assertEqual(cards.LOOT_EMPTY,stats["loot_counts"])
        self.assertEqual(cards.PIVOT_EMPTY,stats["pivot_status"])
    def test_loot_shows_counts_and_never_a_username_or_secret(self):
        self._targets([{"id":"t1","name":"web01","values":{}}])
        if not common_db.table_cols(self.con.cursor(),"TargetLoot"):self.skipTest("no loot table")
        rows=[("t1","password","alice.admin",SECRET,1,_iso()),("t1","hash","bob","aad3b435b51404eeaad3b435b51404ee",0,_iso(20)),("","token","","tok_"+SECRET,0,_iso(1)),("gone","weird","carol",SECRET,0,_iso(2))]
        for target,kind,user,secret,verified,created in rows:self.con.execute("INSERT INTO TargetLoot(profile_id,target_id,kind,username,secret,verified,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)",(self.workspace,target,kind,user,secret,verified,created,created))
        self.con.execute("INSERT INTO TargetLoot(profile_id,target_id,kind,username,secret,verified,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)",("other-workspace","t9","password","dave",SECRET,1,_iso(),_iso()))
        self.con.commit()
        found=cards.loot_counts()
        self.assertEqual(4,found["total"])
        self.assertEqual(1,found["verified"])
        self.assertEqual(3,found["week"])
        self.assertEqual({"password":1,"hash":1,"token":1,"key":0,"username":0,"other":1},{row["id"]:row["count"] for row in found["kinds"]})
        self.assertEqual({"web01":2,"No profile":1,"Removed profile":1},{row["name"]:row["count"] for row in found["targets"]})
        text=json.dumps(found)
        for leaked in (SECRET,"alice.admin","bob","aad3b435","carol","dave"):self.assertNotIn(leaked,text)
    def test_evidence_titles_hide_secret_values(self):
        self._targets([{"id":"t1","name":"web01","status":"live","values":{"Password":SECRET,"IPv4":"10.0.0.5"}}])
        for index,(kind,title) in enumerate((("command","hydra -p "+SECRET+" 10.0.0.5\nsecond line"),("image","Screenshot 1"),("text",""))):
            self.con.execute("INSERT INTO ReportEvidence(uid,kind,title,source,content,meta,created_at) VALUES(?,?,?,?,?,?,?)",("ev"+str(index),kind,title,"terminal","content "+SECRET,"{}",_iso(0,index)))
        self.con.execute("INSERT INTO ReportEvidence(uid,kind,title,source,content,meta,created_at) VALUES(?,?,?,?,?,?,?)",("old","image","Old shot","capture","","{}",_iso(30)))
        self.con.commit()
        found=cards.recent_evidence()
        self.assertEqual(4,found["total"])
        self.assertEqual(3,found["week"])
        self.assertEqual(["ev0","ev1","ev2","old"],[item["uid"] for item in found["items"]])
        self.assertNotIn(SECRET,json.dumps(found))
        self.assertIn("10.0.0.5",found["items"][0]["title"])
        self.assertNotIn("second line",found["items"][0]["title"])
        self.assertEqual("Untitled evidence",found["items"][2]["title"])
        self.assertEqual({"image":2,"command":1,"text":1},{row["id"]:row["count"] for row in found["kinds"]})
        self.assertNotIn("content",json.dumps(found))
    def test_osint_summary_is_counts_only(self):
        self._targets([{"id":"t1","name":"Acme","values":{},"profile":{"records":{"employees":[{"id":"e1","fields":{"full_name":[{"value":"Jane Private"}],"email":[{"value":"jane.private@acme.example"}]}},{"id":"e2","fields":{}}],"domains":[{"id":"d1","fields":{"domain_name":[{"value":"acme.example"}]}}],"empty":[]}}},{"id":"t2","name":"Bare","values":{}},{"id":"t3","name":"Archived","archived_at":"2026-01-01","values":{},"profile":{"records":{"employees":[{"id":"e9"}]}}}])
        found=cards.osint_summary()
        self.assertEqual(2,found["profiles"])
        self.assertEqual(1,found["with_records"])
        self.assertEqual(3,found["records"])
        self.assertEqual([{"id":"employees","label":"Employees","count":2},{"id":"domains","label":"Domains","count":1}],found["sections"])
        self.assertEqual([{"id":"t1","name":"Acme","count":3}],found["top"])
        text=json.dumps(found)
        for leaked in ("Jane","jane.private","acme.example"):self.assertNotIn(leaked,text)
    def test_schedules_lists_the_next_runs_of_this_workspace(self):
        from Cores.Services import run_schedules as runs
        with runs.connection() as con:
            columns=common_db.table_cols(con.cursor(),"RunSchedules")
            def add(name,workspace,enabled,next_at):
                row={"uid":"s_"+name,"name":name,"kind":"chain","workspace_id":workspace,"spec":json.dumps({"type":"daily","time":"09:30"}),"enabled":enabled,"next_run_at":next_at,"target_ids":"[]","approval":"{}","project_uid":"","state":"","last_run_at":"","created_at":_iso(),"updated_at":_iso()}
                row={key:value for key,value in row.items() if key in columns}
                con.execute("INSERT INTO RunSchedules("+",".join(row)+") VALUES("+",".join("?"*len(row))+")",list(row.values()))
            add("soon",self.workspace,1,(datetime.now(timezone.utc)+timedelta(hours=2)).isoformat())
            add("later",self.workspace,1,(datetime.now(timezone.utc)+timedelta(days=3)).isoformat())
            add("off",self.workspace,0,"")
            add("elsewhere","other-workspace",1,(datetime.now(timezone.utc)+timedelta(minutes=5)).isoformat())
        found=cards.schedules()
        self.assertEqual(["soon","later"],[item["name"] for item in found["items"]])
        self.assertEqual((3,2,1),(found["total"],found["on"],found["due_day"]))
        self.assertFalse(found["enabled"])
        self.assertEqual("Daily at 09:30",found["items"][0]["when"])
        self.assertTrue(found["items"][0]["next_text"].startswith("in 1h"))
        self.assertEqual("in 2d",found["items"][1]["next_text"])
    def test_expiry_alerts_cover_records_and_project_dates_of_this_workspace(self):
        today=datetime.now().date()
        soon=(today+timedelta(days=5)).isoformat();far=(today+timedelta(days=200)).isoformat();month=(today+timedelta(days=25)).isoformat()
        self._targets([{"id":"t1","name":"Acme","values":{},"profile":{"records":{"certificates":[{"id":"c1","fields":{"common_name":[{"value":"www.acme.example"}],"valid_until":[{"value":soon}]}},{"id":"c2","fields":{"common_name":[{"value":"old.acme.example"}],"valid_until":[{"value":far}]}}],"domains":[{"id":"d1","fields":{"domain_name":[{"value":"acme.example"}],"expiry_date":[{"value":month}]}}]}}}])
        mine=self._project("Mine");other=self._project("Other","other-workspace")
        tomorrow=(today+timedelta(days=1)).isoformat()
        self.con.execute("UPDATE Projects SET end_date=? WHERE id IN (?,?)",(tomorrow,mine,other))
        self.con.commit()
        found=cards.expiry_alerts()
        texts=[item["text"] for item in found["items"]]
        self.assertTrue(any("Mine" in text for text in texts))
        self.assertFalse(any("Other" in text for text in texts))
        self.assertTrue(any("www.acme.example" in text for text in texts))
        self.assertFalse(any("old.acme.example" in text for text in texts))
        self.assertEqual(sorted(item["days_left"] for item in found["items"]),[item["days_left"] for item in found["items"]])
        self.assertEqual((3,2),(found["total"],found["week"]))
        self.assertEqual(["bad","warn","info"],[item["level"] for item in found["items"]])
    def test_capture_inbox_lists_inbox_notes(self):
        self.con.execute("INSERT INTO Notes(note_name,group_name,tags,content,created_at,updated_at) VALUES(?,?,?,?,?,?)",("Inbox - Acme","Inbox","","captured text",_iso(),_iso(0,1)))
        self.con.execute("INSERT INTO Notes(note_name,group_name,tags,content,created_at,updated_at) VALUES(?,?,?,?,?,?)",("Plain","Work","","x",_iso(),_iso()))
        self.con.execute("INSERT INTO ReportEvidence(uid,kind,title,source,content,meta,created_at) VALUES(?,?,?,?,?,?,?)",("shot","image","Screenshot","capture","","{}",_iso(1)))
        self.con.commit()
        with open(os.path.join(self.dir,"settings.json"),"w",encoding="utf-8") as handle:json.dump({"quick_capture":{"enabled":True,"hotkey":"ctrl+alt+q"}},handle)
        found=cards.capture_inbox()
        self.assertEqual((True,"ctrl+alt+q",1,1,1),(found["enabled"],found["hotkey"],found["note_count"],found["images_week"],found["fresh"]))
        self.assertEqual(["Inbox - Acme"],[note["name"] for note in found["notes"]])
        self.assertNotIn("captured text",json.dumps(found))
    def test_project_time_sums_today_the_week_and_the_running_timer(self):
        from Cores.Services.projects import time_store
        mine=self._project("Mine");other=self._project("Other","other-workspace")
        now=time.time()
        noon=datetime.combine(datetime.fromtimestamp(now).date(),datetime.min.time()).timestamp()+12*3600
        with time_store._store.connection() as con:
            def add(project,start,seconds,ended=True):
                begin=datetime.fromtimestamp(start,timezone.utc)
                con.execute("INSERT INTO ProjectTime(project_id,started_at,ended_at,seconds,source,operator,note,created_at) VALUES(?,?,?,?,?,?,?,?)",(project,begin.isoformat(),(begin+timedelta(seconds=seconds)).isoformat() if ended else "",seconds if ended else 0,"timer","","",begin.isoformat()))
            add(mine,noon-2*86400,3600)
            add(mine,noon-40*86400,7200)
            add(other,noon-86400,5000)
            add(mine,noon+3600,0,False)
        found=cards.project_time(now=noon+3600+900)
        self.assertEqual(900,found["running"]["seconds"])
        self.assertEqual("Mine",found["running"]["project_name"])
        self.assertEqual(900,found["today_seconds"])
        self.assertEqual(4500,found["week_seconds"])
        self.assertEqual(7,len(found["days"]))
        self.assertEqual(3600,found["days"][-3]["seconds"])
        self.assertEqual([{"id":mine,"name":"Mine","color":"teal","seconds":4500}],found["projects"])
    def test_pivot_status_never_carries_a_password(self):
        mine=self._project("Mine");self._project("Other","other-workspace")
        uids={name:uid for name,uid in self.con.execute("SELECT name,uid FROM Projects").fetchall()}
        from Cores.Services import pivot_profiles
        stored={uids["Mine"]:{"type":"socks5","endpoint":"10.9.8.7:1080","label":"SOCKS5 10.9.8.7:1080","uses":["terminal"],"active":True,"password":SECRET},uids["Other"]:{"type":"http","endpoint":"1.2.3.4:8080","label":"","uses":[],"active":False}}
        with mock.patch.object(pivot_profiles,"statuses",lambda project_uids=None:stored):found=cards.pivot_status()
        self.assertEqual((1,1),(found["total"],found["active"]))
        self.assertEqual({"project_id":mine,"project_name":"Mine","color":"teal","type":"socks5","type_label":"SOCKS5","endpoint":"10.9.8.7:1080","uses":["terminal"],"active":True},found["items"][0])
        self.assertNotIn(SECRET,json.dumps(found))
        with mock.patch.object(pivot_profiles,"statuses",lambda project_uids=None:{}):self.assertEqual(cards.PIVOT_EMPTY,cards.pivot_status())
    def test_team_chat_is_off_until_its_service_runs_and_shows_no_message_text(self):
        with mock.patch.dict(sys.modules):
            sys.modules.pop("Cores.Services.teamchat.service",None)
            self.assertEqual(cards.TEAMCHAT_EMPTY,cards.team_chat())
            class Service:
                def summary(self):return {"enabled":True,"listening":True,"paired_devices":2,"rooms":[{"name":"Ops","kind":"group","project_uid":"","members":3,"unread":0,"last_activity":_iso(0,1)},{"name":"Red","kind":"project","project_uid":"p","members":2,"unread":4,"last_activity":_iso(1),"last_text":"the password is "+SECRET}],"pending_shares":{}}
            class Module:
                @staticmethod
                def default():return Service()
            class Store:
                @staticmethod
                def encryption_ready():return True
            sys.modules["Cores.Services.teamchat.service"]=Module
            sys.modules["Cores.Services.teamchat.store"]=Store
            found=cards.team_chat()
            self.assertEqual(("ok",4,2,2),(found["state"],found["unread"],found["room_count"],found["paired_devices"]))
            self.assertEqual(["Red","Ops"],[room["name"] for room in found["rooms"]])
            self.assertNotIn(SECRET,json.dumps(found))
            Store.encryption_ready=staticmethod(lambda:False)
            self.assertEqual("locked",cards.team_chat()["state"])
    def test_cve_watch_reports_locked_instead_of_failing(self):
        from Cores.Services import cve_service
        def locked(filters=None):raise cve_service.CveError("locked","locked")
        with mock.patch.object(cve_service,"feed",locked):self.assertEqual("locked",cards.cve_watch()["state"])
        calls=[]
        def feed(filters=None):
            calls.append(filters)
            return {"items":[{"id":"CVE-2026-0001","title":"<b>Bad</b>","severity":"CRITICAL","score":9.8,"kev":True,"published":"2026-12-01T00:00:00Z","watch":["nginx"],"is_read":False,"description":"long text"}],"total":3,"unread":7,"last_refresh":_iso(0,2)}
        with mock.patch.object(cve_service,"feed",feed):found=cards.cve_watch()
        self.assertEqual([{"kev_only":True,"unread_only":True,"limit":5},{"watch_only":True,"limit":5}],calls)
        self.assertEqual(("ok",7,3,3),(found["state"],found["unread"],found["kev_new"],found["watch_hits"]))
        self.assertEqual({"id":"CVE-2026-0001","title":"<b>Bad</b>","severity":"critical","score":9.8,"kev":True,"published":"2026-12-01","watch":["nginx"],"is_read":False},found["kev"][0])
    def test_findings_board_counts_come_from_the_board_and_are_cached(self):
        from Cores.Services import report_board
        calls=[]
        def board(filters=None):
            calls.append(1)
            return {"total":3,"reports":[{},{}],"columns":[{"id":"new","label":"New"},{"id":"fixed","label":"Fixed"}],"counts":{"new":2,"fixed":1},"cards":[{"id":1,"title":"SQLi","severity":"high","column":"new","accepted":False,"report_id":5,"report_title":"R"},{"id":2,"title":"XSS","severity":"low","column":"new","accepted":True,"report_id":5,"report_title":"R"},{"id":3,"title":"Old","severity":"critical","column":"fixed","accepted":False,"report_id":5,"report_title":"R"}]}
        with mock.patch.object(report_board,"board",board):
            found=cards.findings_board();cards.findings_board()
        self.assertEqual(1,len(calls))
        self.assertEqual((3,1,2),(found["total"],found["open"],found["reports"]))
        self.assertEqual([{"id":"new","label":"New","count":2},{"id":"fixed","label":"Fixed","count":1}],found["columns"])
        self.assertEqual({"critical":0,"high":1,"medium":0,"low":0,"info":0},found["severity"])
        self.assertEqual(["SQLi"],[item["title"] for item in found["recent"]])
    def test_the_catalog_entries_are_complete(self):
        ids=[widget["id"] for widget in dash.WIDGET_CATALOG]
        self.assertEqual(len(ids),len(set(ids)))
        for widget in cards.CATALOG:
            self.assertIn(widget["default_size"],dash.SIZE_PRESETS)
            for key in ("label","icon","kind","group","description"):self.assertTrue(widget[key],widget["id"])
            self.assertTrue(os.path.exists(os.path.join(os.path.dirname(dash.DEFAULTS_PATH),"..","..","Assets","icons",widget["icon"]+".svg")),widget["icon"])
if __name__=="__main__":unittest.main()
