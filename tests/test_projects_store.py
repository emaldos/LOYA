import os,sys,unittest
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData
from Cores import common_db,recycle_bin,target_profiles
from Cores.Services import archive_service,notes_service,reports_service,targets_service
from Cores.Services.projects import model,store
class Base(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        with common_db.connection() as con:common_db.ensure_schema(con)
    def tearDown(self):
        common_db.set_locked(False)
        self.iso.stop()
    def target(self,name="web01",workspace_id=None):
        ok,message,row=targets_service.Store(workspace_id).create_profile_target(name,"host")
        self.assertTrue(ok,message)
        return row["id"]
    def report(self,title="Acme external"):return reports_service.create_report({"title":title})
    def note(self,name="Recon notes"):
        nid,_count,_action=notes_service.save_note(common_db.db_path(),None,name,"Recon","<p>nmap done</p>",None,"")
        return str(nid)
    def project(self,name="Acme external 2026",**fields):return store.create(dict({"name":name,"client":"Acme Ltd"},**fields))
class SchemaTests(Base):
    def test_step_34_creates_the_tables_and_columns(self):
        self.assertGreaterEqual(common_db.DB_SCHEMA_VERSION,34)
        with common_db.connection() as con:
            tables={row[0] for row in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            self.assertTrue({"Projects","ProjectLinks","ProjectTasks","ProjectEvents"}<=tables)
            for table,column in common_db.PROJECT_UID_COLUMNS:self.assertIn(column,{row[1] for row in con.execute(f"PRAGMA table_info({table})")},table)
            self.assertIn(34,[row[0] for row in con.execute("SELECT version FROM SchemaMigrations")])
    def test_upgrade_from_33_adds_the_columns(self):
        import sqlite3
        path=os.path.join(self.dir,"old.db")
        con=sqlite3.connect(path)
        con.execute("CREATE TABLE TerminalJobs(id INTEGER PRIMARY KEY AUTOINCREMENT,job_key TEXT NOT NULL UNIQUE,session_id TEXT,label TEXT,command TEXT,source TEXT,state TEXT NOT NULL,exit_code INTEGER,started_at TEXT NOT NULL,ended_at TEXT,cwd TEXT,bytes_out INTEGER DEFAULT 0)")
        con.execute("INSERT INTO TerminalJobs(job_key,state,started_at) VALUES('k1','done','2026-01-01')");con.execute("PRAGMA user_version=33");con.commit();con.close()
        con=sqlite3.connect(path)
        common_db.ensure_schema(con)
        self.assertEqual(("k1",None),con.execute("SELECT job_key,project_uid FROM TerminalJobs").fetchone())
        self.assertEqual(common_db.DB_SCHEMA_VERSION,con.execute("PRAGMA user_version").fetchone()[0]);con.close()
class ProjectTests(Base):
    def test_create_view_and_uid(self):
        view=self.project(code="ACME-26",start_date="2026-12-01",end_date="2026-12-12",color="green",status="planned")
        self.assertTrue(model.is_uid(view["uid"]));self.assertEqual("default",view["workspace_id"]);self.assertEqual("Default",view["workspace_name"])
        self.assertEqual(("green","planned",1,False),(view["color"],view["status"],view["revision"],view["archived"]))
        self.assertEqual(view,store.get(view["id"]));self.assertEqual(view["uid"],store.uid_of(view["id"]));self.assertEqual(view["id"],store.by_uid(view["uid"])["id"])
        self.assertIsNone(store.by_uid("pj_0000000000000000"));self.assertIsNone(store.by_uid("nonsense"))
        self.assertEqual(["created"],[event["kind"] for event in self.events(view["id"])])
    def events(self,project_id):
        with common_db.connection() as con:return [dict(zip(("kind","title","source"),row)) for row in con.execute("SELECT kind,title,source FROM ProjectEvents WHERE project_id=? ORDER BY id",(project_id,))]
    def test_name_is_unique_per_workspace_case_insensitive(self):
        self.project("Acme")
        with self.assertRaisesRegex(ValueError,"already exists"):self.project("ACME")
        ok,_message,other=target_profiles.create_profile("Second")
        target_profiles.switch_profile(other)
        self.assertEqual(other,self.project("acme")["workspace_id"])
        self.assertEqual(1,len(store.list_projects()));self.assertEqual(2,len(store.list_projects(all_workspaces=True)))
    def test_limits_and_validation(self):
        for fields,field in (({"name":""},"name"),({"name":"x"*121},"name"),({"client":"c"*201},"client"),({"code":"c"*61},"code"),({"scope_note":"s"*2001},"scope"),({"start_date":"2026-13-01"},"date"),({"start_date":"2026-12-10","end_date":"2026-12-01"},"before"),({"status":"closed"},"planned"),({"color":"pink"},"colour"),({"contacts":[{"name":str(i)} for i in range(51)]},"50")):
            with self.subTest(field):
                with self.assertRaisesRegex(ValueError,"(?i)"+field):store.create(dict({"name":"P"},**fields))
        clean,errors=model.normalize_project({"name":"  A   b  ","description":"line\r\nline"})
        self.assertEqual(([],"A b","line\nline"),(errors,clean["name"],clean["description"]))
    def test_contacts_keep_one_primary(self):
        view=self.project(contacts=[{"name":"Ann","email":"ann@acme.test","primary":True},{"name":"Bob","primary":True},{"name":""},"bad"])
        self.assertEqual([("Ann",True),("Bob",False)],[(c["name"],c["primary"]) for c in view["contacts"]])
        self.assertEqual(500,len(model.normalize_contacts([{"name":"n","note":"x"*900}])[0]["note"]))
    def test_revision_conflict_and_status_event(self):
        view=self.project()
        updated=store.update(view["id"],{"client":"Acme Group","status":"on_hold"},view["revision"])
        self.assertEqual((2,"Acme Group","on_hold"),(updated["revision"],updated["client"],updated["status"]))
        with self.assertRaisesRegex(ValueError,"^conflict:"):store.update(view["id"],{"client":"Old"},view["revision"])
        self.assertEqual("done",store.set_status(view["id"],"done")["status"])
        self.assertEqual(["created","status","status"],[event["kind"] for event in self.events(view["id"])])
        self.assertEqual(updated["revision"]+2,store.update(view["id"],{"name":"Renamed"})["revision"])
        with self.assertRaisesRegex(ValueError,"not found"):store.get(999)
class LinkTests(Base):
    def test_link_kinds_and_labels(self):
        target=self.target();report=self.report();note=self.note()
        view=self.project(target_ids=[target])
        self.assertEqual(target,store.get(view["id"])["default_target_id"])
        links=store.link(view["id"],[{"kind":"report","ref":report["uid"]},{"kind":"note","ref":note},{"kind":"note","ref":note}])
        self.assertEqual({("target","web01","ok"),("report","Acme external","ok"),("note","Recon notes","ok")},{(link["kind"],link["label"],link["state"]) for link in links})
        self.assertEqual(report["uid"],store.get(view["id"])["default_report_uid"])
        for bad in ({"kind":"job","ref":"x"},{"kind":"note","ref":"abc"},{"kind":"target","ref":"nothere"},{"kind":"report","ref":"nothere"},{"kind":"session","ref":"s1"},{"kind":"evidence","ref":"e1"},{"kind":"chain","ref":"77"}):
            with self.subTest(bad):
                with self.assertRaises(ValueError):store.link(view["id"],[bad])
        self.assertEqual([view["id"]],[item["id"] for item in store.projects_of("note",note)])
        self.assertEqual({report["uid"]},set(store.report_projects_map()))
        self.assertEqual(1,store.list_projects()[0]["counts"]["reports"])
    def test_report_in_one_project_with_move(self):
        report=self.report()
        first=self.project("First");second=self.project("Second")
        store.link(first["id"],[{"kind":"report","ref":report["uid"]}])
        with self.assertRaisesRegex(ValueError,"^moved:"):store.link(second["id"],[{"kind":"report","ref":report["uid"]}])
        store.link(second["id"],[{"kind":"report","ref":report["uid"],"move":True}])
        self.assertEqual([],store.links(first["id"],"report"));self.assertEqual("",store.get(first["id"])["default_report_uid"])
        self.assertEqual(report["uid"],store.get(second["id"])["default_report_uid"])
    def test_unlink_clears_defaults_and_defaults_must_be_linked(self):
        target=self.target();report=self.report()
        view=self.project(target_ids=[target])
        store.link(view["id"],[{"kind":"report","ref":report["uid"]}])
        with self.assertRaisesRegex(ValueError,"default target"):store.set_default_target(view["id"],"other")
        with self.assertRaisesRegex(ValueError,"default report"):store.update(view["id"],{"default_report_uid":"nope"})
        store.unlink(view["id"],"target",target);store.unlink(view["id"],"report",report["uid"])
        fresh=store.get(view["id"])
        self.assertEqual(("",""),(fresh["default_target_id"],fresh["default_report_uid"]))
        self.assertEqual(["created","link","link","unlink","unlink"],[row[0] for row in self.kinds(view["id"])])
    def kinds(self,project_id):
        with common_db.connection() as con:return con.execute("SELECT kind FROM ProjectEvents WHERE project_id=? ORDER BY id",(project_id,)).fetchall()
    def test_missing_after_target_delete_and_healed_after_restore(self):
        target=self.target()
        view=self.project(target_ids=[target])
        ok,message=targets_service.Store().delete_target(target)
        self.assertTrue(ok,message)
        self.assertEqual([("missing","web01")],[(link["state"],link["label"]) for link in store.links(view["id"])])
        entry=next(item for item in recycle_bin.list_entries() if item["entity_type"]=="target")
        self.assertEqual((True,"Restored"),recycle_bin.restore_entry(entry["id"]))
        self.assertEqual(["ok"],[link["state"] for link in store.links(view["id"])])
    def test_archived_items_show_archived(self):
        note=self.note();view=self.project()
        store.link(view["id"],[{"kind":"note","ref":note}])
        archive_service.archive("notes",[int(note)])
        self.assertEqual(["archived"],[link["state"] for link in store.links(view["id"])])
class TaskEventTests(Base):
    def test_tasks(self):
        view=self.project()
        first=store.task_add(view["id"],"Retest SQLi","2026-12-05");second=store.task_add(view["id"],"Send draft")
        self.assertEqual((False,"2026-12-05",1,2),(first["done"],first["due"],first["position"],second["position"]))
        done=store.task_update(first["id"],{"done":True,"title":"Retest SQLi on api01"})
        self.assertTrue(done["done"]);self.assertTrue(done["done_at"]);self.assertEqual("Retest SQLi on api01",done["title"])
        self.assertEqual([second["id"],first["id"]],[task["id"] for task in store.tasks_reorder(view["id"],[second["id"],first["id"]])])
        with self.assertRaises(ValueError):store.task_add(view["id"],"  ")
        with self.assertRaises(ValueError):store.task_add(view["id"],"x"*301)
        with self.assertRaises(ValueError):store.task_update(first["id"],{"due":"tomorrow"})
        self.assertTrue(store.task_delete(first["id"]))
        self.assertEqual([second["id"]],[task["id"] for task in store.tasks(view["id"])])
    def test_events(self):
        view=self.project()
        milestone=store.add_event(view["id"],"milestone","Kick-off","Call with Ann",source="user",ts="2026-12-01")
        self.assertEqual(("2026-12-01T00:00:00+00:00","user"),(milestone["ts"],milestone["source"]))
        self.assertEqual("system",store.add_event(view["id"],"scope_override","Scope override: 2 hosts")["source"])
        self.assertTrue(store.delete_event(milestone["id"]))
        system=store.add_event(view["id"],"report_status","Report final","","report","r1","system")
        with self.assertRaisesRegex(ValueError,"Only milestones"):store.delete_event(system["id"])
        with self.assertRaises(ValueError):store.add_event(view["id"],"party","x")
        with self.assertRaises(ValueError):store.add_event(view["id"],"entry","t","d"*4001)
class RecycleTests(Base):
    def test_delete_to_recycle_bin_and_restore_with_same_uid(self):
        target=self.target();report=self.report()
        view=self.project(target_ids=[target]);store.link(view["id"],[{"kind":"report","ref":report["uid"]}])
        store.task_add(view["id"],"Task")
        self.assertEqual({"recycled":True},store.delete(view["id"]))
        self.assertEqual([],store.list_projects())
        self.assertTrue(reports_service.get_report(report["uid"]));self.assertTrue(targets_service.Store().get_target(target))
        entry=next(item for item in recycle_bin.list_entries() if item["entity_type"]=="project")
        self.assertEqual(("Project",view["uid"]),(recycle_bin.TYPE_LABELS["project"],entry["entity_key"]))
        self.assertEqual((True,"Restored"),recycle_bin.restore_entry(entry["id"]))
        restored=store.by_uid(view["uid"])
        self.assertEqual((view["id"],view["name"],report["uid"]),(restored["id"],restored["name"],restored["default_report_uid"]))
        self.assertEqual(2,len(store.links(restored["id"])));self.assertEqual(1,len(store.tasks(restored["id"])))
    def test_workspace_delete_recycles_its_projects_and_restore_goes_to_the_active_workspace(self):
        ok,_message,other=target_profiles.create_profile("Client B")
        target_profiles.switch_profile(other)
        target=self.target("db01",other)
        view=self.project("Beta",target_ids=[target])
        target_profiles.switch_profile("default")
        keep=self.project("Stays")
        targets_service.delete_profile(other)
        self.assertEqual([keep["id"]],[item["id"] for item in store.list_projects(all_workspaces=True)])
        entry=next(item for item in recycle_bin.list_entries() if item["entity_type"]=="project")
        self.assertEqual((True,"Restored"),recycle_bin.restore_entry(entry["id"]))
        restored=store.by_uid(view["uid"])
        self.assertEqual("default",restored["workspace_id"])
        self.assertEqual(["missing"],[link["state"] for link in store.links(restored["id"])])
        self.assertEqual(0,store.on_workspace_deleted("none"))
class ArchiveTests(Base):
    def test_archive_area_without_cascade(self):
        target=self.target();view=self.project(target_ids=[target])
        self.assertEqual(1,archive_service.archive("projects",[view["id"]])["count"])
        self.assertTrue(store.get(view["id"])["archived"])
        self.assertEqual([],store.list_projects());self.assertEqual(1,len(store.list_projects(include_archived=True)))
        rows=archive_service.list_archived("projects")
        self.assertEqual([("Project",view["name"],"Acme Ltd")],[(row["label"],row["title"],row["detail"]) for row in rows])
        self.assertFalse(archive_service.is_archived("targets",target))
        self.assertEqual(1,archive_service.counts()["projects"])
        self.assertEqual(1,archive_service.unarchive("projects",[view["id"]])["count"])
        from Cores.Bridge.archive_api import ArchiveAPI
        archive_service.archive("projects",[view["id"]])
        self.assertEqual(1,ArchiveAPI().delete([{"area":"projects","id":view["id"]}])["deleted"])
        self.assertEqual([],store.list_projects(include_archived=True))
    def test_archived_project_refuses_link_and_unlink_until_restored(self):
        target=self.target();other=self.target("web02");view=self.project(target_ids=[target])
        archive_service.archive("projects",[view["id"]])
        with self.assertRaises(ValueError) as caught:store.link(view["id"],[{"kind":"target","ref":other}])
        self.assertEqual(store.ARCHIVED,str(caught.exception))
        with self.assertRaises(ValueError) as caught:store.unlink(view["id"],"target",target)
        self.assertEqual(store.ARCHIVED,str(caught.exception))
        self.assertEqual([target],[link["ref"] for link in store.links(view["id"])])
        archive_service.unarchive("projects",[view["id"]])
        self.assertEqual({target,other},{link["ref"] for link in store.link(view["id"],[{"kind":"target","ref":other}])})
        self.assertEqual([other],[link["ref"] for link in store.unlink(view["id"],"target",target)])
if __name__=="__main__":unittest.main()
