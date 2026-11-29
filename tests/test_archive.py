import json,os,shutil,sys,tempfile,unittest
from datetime import datetime,timezone,timedelta
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData
from Cores import common_db,target_profiles
from Cores.Bridge import api
from Cores.Bridge.archive_api import ArchiveAPI
from Cores.Services import archive_service as archive
from Cores.Services import ai_index_service,ai_service,dashboard_service,playbooks_service,reports_service,search_service,targets_service
from Cores.Services import ai_chat_service as chat
from Cores.Services.ai_futures import registry
def call(tool,**args):
    ok,result=chat._call_tool(tool,args)
    if not ok:raise AssertionError(f"{tool} failed: {result}")
    return result
class Base(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        ai_service.revoke_session_grant()
        self.notes=api.NotesAPI();self.commands=api.CommandsAPI();self.targets=api.TargetsAPI();self.chains=api.PlaybooksAPI();self.archive=ArchiveAPI()
        ai_index_service.invalidate()
    def tearDown(self):
        common_db.set_locked(False)
        ai_service.revoke_session_grant()
        self.iso.stop()
    def note(self,name,body="<p>nmap scan of web01 done</p>",group="Recon"):return self.notes.save(None,name,group,body,[],"recon")["id"]
    def command(self,title="Ping sweep"):return self.commands.create(title,"Recon","Discovery","nmap -sn {IP}","recon","sweep")["id"]
    def target(self,name="web01"):
        if "IP" not in [k["key"] for k in self.targets.keys()]:self.targets.add_key("IP",0)
        rows=self.targets.upsert_target(None,name,"not_used",{"IP":"10.0.0.5"})
        return next(t for t in rows if t["name"]==name)["id"]
    def report(self,title="ACME external"):return reports_service.create_report({"title":title})["id"]
class MigrationTests(Base):
    def test_step_30_adds_the_archive_columns(self):
        self.assertGreaterEqual(common_db.DB_SCHEMA_VERSION,30)
        with common_db.connection() as con:
            common_db.ensure_schema(con)
            for table in common_db.ARCHIVE_TABLES:
                columns={row[1] for row in con.execute(f"PRAGMA table_info({table})")}
                self.assertTrue({"archived_at","archived_reason","last_used_at"}<=columns,table)
            self.assertIn(30,[row[0] for row in con.execute("SELECT version FROM SchemaMigrations")])
            self.assertEqual(common_db.DB_SCHEMA_VERSION,con.execute("PRAGMA user_version").fetchone()[0])
    def test_upgrade_from_21_keeps_rows(self):
        path=os.path.join(self.dir,"old.db")
        import sqlite3
        con=sqlite3.connect(path)
        con.execute("CREATE TABLE Notes(id INTEGER PRIMARY KEY AUTOINCREMENT,note_name TEXT,group_name TEXT,tags TEXT,content TEXT,created_at TEXT,updated_at TEXT)")
        con.execute("INSERT INTO Notes(note_name,content) VALUES('old','x')");con.execute("PRAGMA user_version=21");con.commit();con.close()
        con=sqlite3.connect(path)
        common_db.ensure_schema(con)
        row=con.execute("SELECT note_name,archived_at FROM Notes").fetchone()
        version=con.execute("PRAGMA user_version").fetchone()[0];con.close()
        self.assertEqual(("old",None),row);self.assertEqual(common_db.DB_SCHEMA_VERSION,version)
class RoundTripTests(Base):
    def test_notes_round_trip_and_direct_open(self):
        keep=self.note("Keep me");old=self.note("Old engagement")
        result=self.archive.archive("notes",[old])
        self.assertEqual(1,result["count"])
        self.assertEqual([keep],[n["id"] for n in self.notes.list()])
        self.assertEqual({keep,old},{n["id"] for n in self.notes.list(True)})
        self.assertNotIn(old,[n["id"] for n in self.notes.sidebar()["notes"]])
        self.assertIn(old,[n["id"] for n in self.notes.sidebar(True)["notes"]])
        opened=self.notes.get(old)
        self.assertTrue(opened["archived"]);self.assertEqual("manual",opened["archived_reason"])
        self.assertEqual([old],[row["id"] for row in self.archive.list("notes")])
        self.assertEqual(0,self.archive.archive("notes",[old])["count"],"archiving twice changes nothing")
        self.assertEqual(1,self.archive.unarchive("notes",[old])["count"])
        self.assertEqual({keep,old},{n["id"] for n in self.notes.list()})
        self.assertFalse(self.notes.get(old)["archived"])
        self.assertEqual([],self.archive.list("notes"))
    def test_editing_an_archived_note_keeps_it_archived(self):
        nid=self.note("Old")
        self.archive.archive("notes",[nid],"suggested")
        self.notes.save(nid,"Old","Recon","<p>new text</p>",[],"")
        self.assertTrue(self.notes.get(nid)["archived"])
        self.assertEqual("suggested",self.archive.list("notes")[0]["archived_reason"])
    def test_commands_round_trip_and_note_commands_follow_their_note(self):
        cid=self.command()
        card=self.notes.command_block_html("Scan","Recon","Ports","nmap -p- {IP}")
        nid=self.note("With command","<p>x</p>"+card)
        linked=[c for c in self.commands.list() if c["src"]=="Commands"]
        self.assertEqual(1,len(linked))
        self.archive.archive("commands",[{"src":"CommandsNotes","id":cid}])
        self.assertNotIn(("CommandsNotes",cid),{(c["src"],c["id"]) for c in self.commands.list()})
        self.assertIn(("CommandsNotes",cid),{(c["src"],c["id"]) for c in self.commands.list(True)})
        self.archive.archive("notes",[nid])
        self.assertEqual([],[c for c in self.commands.list() if c["src"]=="Commands"],"commands of an archived note leave the list")
        self.assertTrue(all(c["archived"] for c in self.commands.list(True)))
        self.archive.unarchive("commands",["CommandsNotes:%d"%cid])
        self.archive.unarchive("notes",[nid])
        self.assertEqual(2,len(self.commands.list()))
    def test_reports_round_trip(self):
        keep=self.report("Current");old=self.report("Last year")
        self.archive.archive("reports",[old])
        self.assertEqual([keep],[r["id"] for r in reports_service.list_reports()])
        self.assertEqual({keep,old},{r["id"] for r in reports_service.list_reports(True)})
        self.assertTrue(reports_service.get_report(old)["archived"])
        self.archive.unarchive("reports",[old])
        self.assertEqual(2,len(reports_service.list_reports()))
    def test_chains_round_trip_covers_the_diagram(self):
        from Cores.Services import flow_service,flow_store
        pid=playbooks_service.create_playbook("Recon chain","reconchain")
        flow_store.save_graph(pid,{"schema":2,"nodes":[],"edges":[]})
        self.archive.archive("chains",[pid])
        self.assertEqual([],self.chains.list())
        self.assertEqual([],flow_service.list_flows())
        self.assertEqual([],[c for c in playbooks_service.list_callers() if c["id"]==pid])
        self.assertTrue(self.chains.get(pid)["archived"])
        flow_store.save_graph(pid,{"schema":2,"nodes":[],"edges":[]})
        with common_db.connection() as con:self.assertTrue(con.execute("SELECT archived_at FROM ChainGraphs WHERE playbook_id=?",(pid,)).fetchone()[0],"saving the diagram keeps the flag")
        self.archive.unarchive("chains",[pid])
        self.assertEqual([pid],[c["id"] for c in self.chains.list()])
        with common_db.connection() as con:self.assertIsNone(con.execute("SELECT archived_at FROM ChainGraphs WHERE playbook_id=?",(pid,)).fetchone()[0])
    def test_targets_round_trip_and_cannot_be_live(self):
        tid=self.target()
        self.targets.set_live_target(tid)
        self.archive.archive("targets",[tid])
        self.assertEqual([],self.targets.targets())
        hidden=self.targets.targets(True)
        self.assertEqual("not_used",hidden[0]["status"]);self.assertTrue(hidden[0]["archived"])
        with self.assertRaises(ValueError):self.targets.set_live_target(tid)
        self.targets.upsert_target(tid,"web01","not_used",{"IP":"10.0.0.6"})
        self.assertTrue(self.targets.targets(True)[0]["archived"],"an edit keeps the flag")
        self.assertEqual("targets",self.archive.list("targets")[0]["area"])
        self.archive.unarchive("targets",[tid])
        self.assertEqual([tid],[t["id"] for t in self.targets.targets()])
    def test_profiles_round_trip(self):
        ok,_message,pid=target_profiles.create_profile("Old client")
        self.assertTrue(ok)
        with self.assertRaises(ValueError):self.archive.archive("profiles",[target_profiles.DEFAULT_PROFILE_ID])
        self.archive.archive("profiles",[pid])
        self.assertNotIn(pid,[p["id"] for p in self.targets.list_profiles()])
        self.assertIn(pid,[p["id"] for p in self.targets.list_profiles(True)])
        self.assertFalse(target_profiles.switch_profile(pid)[0])
        self.archive.unarchive("profiles",[pid])
        self.assertTrue(target_profiles.switch_profile(pid)[0])
        with self.assertRaises(ValueError):self.archive.archive("profiles",[pid])
    def test_bad_input(self):
        with self.assertRaises(ValueError):self.archive.archive("widgets",[1])
        with self.assertRaises(ValueError):self.archive.archive("notes",["x"])
        with self.assertRaises(ValueError):self.archive.archive("commands",[{"src":"Nope","id":1}])
class CascadeTests(Base):
    def test_target_cascade_archives_tied_notes_and_reports(self):
        tid=self.target()
        nid=self.note("web01 notes");other=self.note("Unrelated")
        self.notes.set_targets(nid,[tid])
        rid=self.report()
        with common_db.connection() as con:con.execute("INSERT INTO ReportTargets(report_id,uid,target_id,profile_id,name) VALUES(?,?,?,?,?)",(rid,"rt-1",tid,target_profiles.active_profile_id(),"web01"))
        ties=self.archive.ties(tid)
        self.assertEqual([nid],[n["id"] for n in ties["notes"]]);self.assertEqual([rid],[r["id"] for r in ties["reports"]])
        result=self.archive.archive("targets",[tid],"manual",True)
        self.assertEqual({"notes":1,"reports":1},result["cascade"])
        self.assertEqual([other],[n["id"] for n in self.notes.list()])
        self.assertEqual([],reports_service.list_reports())
        result=self.archive.unarchive("targets",[tid],True)
        self.assertEqual({"notes":1,"reports":1},result["cascade"])
        self.assertEqual(2,len(self.notes.list()));self.assertEqual(1,len(reports_service.list_reports()))
    def test_without_cascade_only_the_target_moves(self):
        tid=self.target();nid=self.note("web01 notes");self.notes.set_targets(nid,[tid])
        self.archive.archive("targets",[tid])
        self.assertEqual([nid],[n["id"] for n in self.notes.list()])
class ExclusionTests(Base):
    def seed(self):
        self.kept=self.note("Kerberoasting live");self.gone=self.note("Kerberoasting old")
        self.cmd=self.command("Kerberoast spray")
        self.tid=self.target("kerberos-dc")
        self.rid=self.report("Kerberos report")
        self.pid=playbooks_service.create_playbook("Kerberos chain","kerbchain")
        self.archive.archive("notes",[self.gone]);self.archive.archive("commands",["CommandsNotes:%d"%self.cmd]);self.archive.archive("targets",[self.tid]);self.archive.archive("reports",[self.rid]);self.archive.archive("chains",[self.pid])
    def test_global_search(self):
        self.seed()
        found={(r["kind"],r["id"]) for r in search_service.global_search("kerb")}
        self.assertEqual({("note",self.kept)},found)
        everything={(r["kind"],r["id"]) for r in search_service.global_search("kerb",include_archived=True)}
        self.assertTrue({("note",self.gone),("command",self.cmd),("target",self.tid)}<=everything)
        self.assertEqual([self.kept],[r["id"] for r in self.notes.search_content("nmap web01")])
        self.assertEqual({self.kept,self.gone},{r["id"] for r in self.notes.search_content("nmap web01",300,True)})
    def test_ai_completions_and_context(self):
        self.seed()
        ai_index_service.invalidate()
        labels={(i["kind"],i["id"]) for i in ai_index_service.suggest("kerb",None,20)}
        self.assertIn(("note",self.kept),labels)
        self.assertFalse({("note",self.gone),("command",self.cmd),("target",self.tid)}&labels)
        self.assertEqual("",ai_index_service.context_for([{"kind":"note","id":self.gone},{"kind":"target","id":self.tid}]))
    def test_semantic_index_drops_archived(self):
        from Cores.Services import semantic_search_service as semantic
        semantic._pick_ollama_embed_model=lambda:None
        self.seed()
        semantic.rebuild_index()
        self.assertNotIn(f"note:{self.gone}",semantic._load_index()["docs"])
        self.archive.unarchive("notes",[self.gone]);self.archive.archive("notes",[self.gone])
        docs=semantic._load_index()["docs"]
        self.assertNotIn(f"note:{self.gone}",docs)
        self.archive.unarchive("notes",[self.gone])
        self.assertIn(f"note:{self.gone}",semantic._load_index()["docs"])
    def test_dashboard(self):
        self.seed()
        stats=dashboard_service.get_stats()
        text=json.dumps(stats)
        self.assertNotIn("Kerberoasting old",text);self.assertIn("Kerberoasting live",text)
        self.assertNotIn("Kerberos report",text);self.assertNotIn("kerberos-dc",text)
        self.assertEqual(1,dashboard_service._db_counts()["notes"])
        self.assertEqual(0,dashboard_service._targets_count())
        self.assertEqual(0,reports_service.stats()["reports"])
    def test_pickers(self):
        self.seed()
        sources=reports_service.sources()
        self.assertNotIn(self.gone,[n["id"] for n in sources["notes"]])
        self.assertEqual([],sources["targets"])
        self.assertEqual([],[t for t in reports_service.targets_available() if t["target_id"]==self.tid])
        self.assertEqual([],self.notes._sidebar_targets())
        self.assertNotIn(self.gone,[n["id"] for n in self.notes.sidebar()["notes"]])
    def test_mcp_lists_hide_archived_unless_asked(self):
        self.seed()
        self.assertEqual([self.kept],[n["id"] for n in call("notes_list") if "Kerb" in n["note_name"]])
        self.assertIn(self.gone,[n["id"] for n in call("notes_list",include_archived=True)])
        self.assertNotIn(self.cmd,[c["id"] for c in call("commands_list") if c["src"]=="CommandsNotes"])
        self.assertEqual([],call("targets_list"))
        self.assertEqual([self.tid],[t["id"] for t in call("targets_list",include_archived=True)])
        self.assertEqual([],call("reports_list"))
        self.assertEqual([],call("chains_list"))
        self.assertEqual([self.pid],[c["id"] for c in call("chains_list",include_archived=True)])
class McpToolTests(Base):
    def test_archive_tools_are_gated_and_work(self):
        from Cores.Bridge import mcp_archive_tools
        names={t.name for t in chat._list_tools()}
        for name in mcp_archive_tools.all_tool_names():
            self.assertIn(name,names)
            key=ai_service.permission_key(name)
            self.assertTrue(key.endswith("_read") if name.endswith("_archived_list") else key.endswith("_edit"),name)
        nid=self.note("Old")
        self.assertEqual(1,call("notes_archive",note_ids=[nid])["count"])
        self.assertEqual([nid],[r["id"] for r in call("notes_archived_list")])
        call("notes_unarchive",note_ids=[nid])
        cid=self.command()
        call("commands_archive",commands=[{"id":cid,"src":"CommandsNotes"}])
        self.assertEqual([cid],[r["id"] for r in call("commands_archived_list")])
        call("commands_unarchive",commands=[{"id":cid,"src":"CommandsNotes"}])
        rid=self.report()
        call("reports_archive",report_ids=[rid]);self.assertEqual([rid],[r["id"] for r in call("reports_archived_list")]);call("reports_unarchive",report_ids=[rid])
        tid=self.target()
        call("targets_archive",target_ids=[tid]);self.assertEqual([tid],[r["id"] for r in call("targets_archived_list")]);call("targets_unarchive",target_ids=[tid])
        pid=playbooks_service.create_playbook("C","cc")
        call("chains_archive",chain_ids=[pid]);self.assertEqual([pid],[r["id"] for r in call("chains_archived_list")]);call("chains_unarchive",chain_ids=[pid])
        self.assertEqual(0,archive.counts()["total"])
    def test_edit_permission_denied_blocks_archive(self):
        nid=self.note("Old")
        ai_service.set_permission_levels({"notes_edit":"deny"})
        ok,_result=chat._call_tool("notes_archive",{"note_ids":[nid]})
        self.assertFalse(ok)
        self.assertEqual([],archive.list_archived("notes"))
class LastUsedTests(Base):
    def test_open_edit_and_run_record_last_used(self):
        nid=self.note("A")
        with common_db.connection() as con:con.execute("UPDATE Notes SET last_used_at=NULL")
        self.notes.get(nid)
        with common_db.connection() as con:first=con.execute("SELECT last_used_at FROM Notes WHERE id=?",(nid,)).fetchone()[0]
        self.assertTrue(first)
        cid=self.command()
        self.commands.record_run(cid,"CommandsNotes","nmap -sn 10.0.0.5","{}")
        with common_db.connection() as con:self.assertTrue(con.execute("SELECT last_used_at FROM CommandsNotes WHERE id=?",(cid,)).fetchone()[0])
        rid=self.report()
        api.ReportsAPI().get(rid)
        with common_db.connection() as con:self.assertTrue(con.execute("SELECT last_used_at FROM Reports WHERE id=?",(rid,)).fetchone()[0])
        tid=self.target()
        self.targets.set_live_target(tid)
        self.assertTrue(self.targets.targets()[0]["last_used_at"])
    def test_touch_is_throttled(self):
        nid=self.note("A")
        archive.touch("notes",nid)
        self.assertFalse(archive.touch("notes",nid),"a second open within a minute does not write")
class CandidateTests(Base):
    def age(self,table,item_id,days):
        old=(datetime.now(timezone.utc)-timedelta(days=days)).isoformat()
        with common_db.connection() as con:con.execute(f"UPDATE {table} SET last_used_at=?,updated_at=? WHERE id=?",(old,old,item_id))
    def test_candidates_and_suggestions(self):
        old=self.note("Old");fresh=self.note("Fresh");rid=self.report()
        self.age("Notes",old,200);self.age("Reports",rid,120)
        found={(r["area"],r["id"]) for r in archive.candidates(90)}
        self.assertEqual({("notes",old),("reports",rid)},found)
        self.assertEqual({("notes",old)},{(r["area"],r["id"]) for r in archive.candidates(150)})
        self.assertFalse(archive.get_settings()["suggest_enabled"],"suggestions are off by default")
        self.assertEqual({"enabled":False,"days":90,"items":[],"total":0},archive.suggestions())
        archive.set_settings(True,90)
        rows=archive.suggestions()["items"]
        self.assertEqual(2,len(rows))
        self.assertEqual([],archive.list_archived(),"suggesting never archives anything")
        archive.dismiss([archive.suggestion_key(rows[0])])
        self.assertEqual(1,archive.suggestions()["total"])
        with self.assertRaises(ValueError):archive.set_settings(True,3)
        self.assertNotIn(fresh,[r["id"] for r in archive.candidates(90)])
class DeleteTests(Base):
    def test_bulk_delete_moves_to_recycle_bin(self):
        from Cores import recycle_bin
        nid=self.note("Old");cid=self.command();rid=self.report();tid=self.target()
        pid=playbooks_service.create_playbook("C","cc")
        for area,item in (("notes",nid),("commands","CommandsNotes:%d"%cid),("reports",rid),("targets",tid),("chains",pid)):self.archive.archive(area,[item])
        rows=self.archive.list()
        result=self.archive.delete(rows)
        self.assertEqual(4,result["deleted"])
        self.assertEqual([str(pid)],[r["key"] for r in result["skipped"]])
        kinds={e["entity_type"] for e in recycle_bin.list_entries()}
        self.assertTrue({"note","command","report","target"}<=kinds,kinds)
        self.assertEqual([pid],[r["id"] for r in self.archive.list()])
class BackupTests(Base):
    def test_backup_round_trip_keeps_the_flag(self):
        from Cores.Update import backup_restore
        nid=self.note("Old");tid=self.target()
        self.archive.archive("notes",[nid]);self.archive.archive("targets",[tid])
        out=tempfile.mkdtemp(prefix="loya_archive_bk_")
        try:
            path=backup_restore.create_data_backup(out_dir=out,password="test-backup-pw")
            self.archive.unarchive("notes",[nid]);self.archive.unarchive("targets",[tid])
            self.assertEqual([],self.archive.list())
            ok,message=backup_restore.restore_data_backup(path,mode="replace",password="test-backup-pw")
            self.assertTrue(ok,message)
            self.assertEqual({("notes",nid),("targets",tid)},{(r["area"],r["id"]) for r in archive.list_archived()})
        finally:shutil.rmtree(out,ignore_errors=True)
    def test_work_export_keeps_the_flag(self):
        from Cores.Services import work_export
        nid=self.note("Old");self.archive.archive("notes",[nid])
        out=tempfile.mkdtemp(prefix="loya_archive_ex_")
        try:
            path=os.path.join(out,"work.zip")
            work_export.build_zip(path)
            import zipfile,sqlite3
            with zipfile.ZipFile(path) as z:
                name=next(n for n in z.namelist() if n.endswith(".db"))
                z.extract(name,out)
            con=sqlite3.connect(os.path.join(out,name))
            try:self.assertTrue(con.execute("SELECT archived_at FROM Notes WHERE id=?",(nid,)).fetchone()[0])
            finally:con.close()
        finally:shutil.rmtree(out,ignore_errors=True)
class RegistryTests(unittest.TestCase):
    def test_ai_futures_skips_archived_rows_and_never_exports_the_columns(self):
        for key in ("db:Notes","db:Commands","db:CommandsNotes","db:Playbooks","db:Reports"):
            self.assertTrue(registry.row_allowed(key,{"archived_at":None}),key)
            self.assertFalse(registry.row_allowed(key,{"archived_at":"2026-11-28T10:00:00+00:00"}),key)
            self.assertEqual({},{k:v for k,v in registry.project(key,{"archived_at":"x","archived_reason":"manual","last_used_at":"y"}).items()},key)
if __name__=="__main__":unittest.main()
