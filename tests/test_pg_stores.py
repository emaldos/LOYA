import os,unittest
from _isolate import IsolatedData
from Cores import common_db,db_dialect,doc_store,pg_stores,recycle_bin,target_profiles
from Cores.Services import ai_sessions_service,notes_service,quick_space_service,targets_service,terminal_service
NOTE_HTML="<p>body</p>"
SAMPLE_DOCUMENTS={
    "profiles.json":[{"id":"default","name":"Default","created_at":"2026-11-28T10:00:00+00:00","active":True},{"id":"0123456789abcdef","name":"Client B","created_at":"2026-11-28T11:00:00+00:00","active":False,"archived_at":"2026-11-28T12:00:00+00:00","archived_reason":"manual","color":"blue"}],
    "target_values.json":{"IP":{"priority":1,"manual":True},"User":{"priority":0},"Legacy":7},
    "Targets.json":[{"id":"aaaa000011112222","name":"web01","status":"live","engagement_status":"in_progress","values":{"IP":"10.0.0.5","User":"admin"},"created":"2026-11-28T10:00:00+00:00","updated":"2026-11-28T10:05:00+00:00","services":[{"port":22,"proto":"tcp","service":"ssh","version":"OpenSSH 9.6"},{"port":443,"proto":"tcp","service":"https","version":""}],"last_used_at":"2026-11-28T10:06:00+00:00","note":"keep me"},{"id":"bbbb000011112222","name":"dc01","status":"not_used","engagement_status":"not_started","values":{},"created":"2026-11-28T10:00:00+00:00","updated":"2026-11-28T10:00:00+00:00","archived":True,"archived_at":"2026-11-28T11:00:00+00:00","archived_reason":"suggested","services":[]}],
    "Profiles/0123456789abcdef/target_values.json":{"Domain":{"priority":3}},
    "Profiles/0123456789abcdef/Targets.json":[{"id":"cccc000011112222","name":"corp","status":"not_used","engagement_status":"reported","values":{"Domain":"corp.local"},"created":"c","updated":"u"}],
    "notes_meta.json":{"pinned":[{"note_name":"no id"},"legacy"],"recent":[],"groups":["AD","Web","ad"],"nav_collapsed_groups":["__ungrouped__","AD"],"future_key":{"nested":[1,2]}},
    "notes_templates.json":[{"id":"abcdef012345","name":"Box","content_html":"<h1>Box</h1>"},{"id":"abcdef012345","name":"Dup id","content_html":""},{"name":"no id"}],
    "note_draft_recovery.json":{"note_id":None,"orig_name":"","name":"Draft","group":"AD","tags":["a","b"],"html":"<p>draft</p>","cmd_cards":[{"command":"id","title":"who"}],"saved_at":"2026-11-28T10:00:00+00:00"},
    "terminal_sessions.json":{"saved":[{"id":"s1","name":"eng","shell_id":"bash","profile_id":"p","cwd":"~/eng","startup":"cd ~","scrollback":"old output","created":"c","updated":"u"}],"closed":[{"id":"c1","name":"Terminal","shell_id":"","profile_id":"","cwd":"","scrollback":"","closed_at":"2026-11-28T10:00:00+00:00"}],"workspace":{"layout":"cols2","ratios":{"v":0.5,"h":0.25},"focus":1,"panes":[None,{"name":"a","shell_id":"","profile_id":"","cwd":""}]},"remember_output":False},
    "QuicSpace.json":{"html":"<b>scratch</b>","text":"scratch","wrap":False},
    "ai_sessions/index.json":[{"id":"1111222233334444","title":"Recon","provider_kind":"ollama","created_at":"a","updated_at":"b"},{"id":"5555666677778888","title":"Index only","provider_kind":"","created_at":"a","updated_at":"a"}],
    "ai_sessions/1111222233334444.json":{"id":"1111222233334444","title":"Recon","provider_kind":"ollama","created_at":"a","updated_at":"b","messages":[{"role":"user","content":"scan it","display":"scan it"},{"role":"assistant","content":None,"tool_calls":[{"id":"call1","function":{"name":"run","arguments":"{}"}}]},{"role":"tool","tool_call_id":"call1","tool_name":"run","content":"done"},{"role":"assistant","content":[{"type":"text","text":"parts"}]}]},
    "search_index/index.json":{"mode":"keyword","embed_model":None,"docs":{"note:5":{"title":"Box","snippet":"s","tokens":{"box":2},"length":2},"command:9":{"title":"id","snippet":"","vector":[0.25,-1.5,3.0]}}},
    "palette_recent.json":["nmap","Nmap",42],
    "tag_colors.json":{"ad":{"tag":"AD","color":"#112233"},"web":"legacy"},
    "external_agents/usage.json":{"2026-11-27":{"claude":{"requests":3,"tokens":1200,"cost_usd":0.25}},"2026-11-28":{"codex":{"requests":1,"tokens":5,"cost_usd":0.0,"model":"x"}},"broken":[]},
    "external_agents/sessions.json":{"1111222233334444":{"claude":"agent-1"},"deleted-session":{"codex":"agent-2"}},
    "saved_searches.json":[{"name":"mine","query":"q","mode":"Keyword","filters":{"src":"All"},"captured_at":""}],
}
WRITE_ORDER=("profiles.json","target_values.json","Targets.json","Profiles/0123456789abcdef/target_values.json","Profiles/0123456789abcdef/Targets.json","notes_meta.json","notes_templates.json","note_draft_recovery.json","terminal_sessions.json","QuicSpace.json","ai_sessions/index.json","ai_sessions/1111222233334444.json","search_index/index.json","palette_recent.json","tag_colors.json","external_agents/usage.json","external_agents/sessions.json","saved_searches.json")
class StoreContract:
    engine=None
    def setUp(self):
        self.isolated=IsolatedData(engine=self.engine)
        self.dir=self.isolated.start()
        with common_db.connection() as con:common_db.ensure_schema(con)
    def tearDown(self):
        self.isolated.stop()
    def path(self,name):
        return os.path.join(self.dir,*name.split("/"))
    def write_all(self):
        for name in WRITE_ORDER:
            os.makedirs(os.path.dirname(self.path(name)),exist_ok=True)
            self.assertTrue(doc_store.write_json(self.path(name),SAMPLE_DOCUMENTS[name]),name)
    def test_every_store_reads_back_what_was_written(self):
        self.write_all()
        for name in WRITE_ORDER:self.assertEqual(SAMPLE_DOCUMENTS[name],doc_store.read_json(self.path(name)),name)
    def test_missing_stores_give_the_default(self):
        for name in WRITE_ORDER:
            self.assertFalse(doc_store.exists(self.path(name)),name)
            self.assertEqual("fallback",doc_store.read_json(self.path(name),"fallback"),name)
            self.assertIsNone(doc_store.signature(self.path(name)),name)
            self.assertIsNone(doc_store.mtime(self.path(name)),name)
    def test_signature_changes_on_every_write_and_remove_forgets_the_store(self):
        path=self.path("palette_recent.json")
        self.assertTrue(doc_store.write_json(path,["a"]))
        first=doc_store.signature(path)
        self.assertTrue(doc_store.exists(path))
        self.assertIsNotNone(doc_store.mtime(path))
        if not doc_store.postgres_engine():os.utime(path,ns=(first[0]+1_000_000,first[0]+1_000_000))
        self.assertTrue(doc_store.write_json(path,["a","b"]))
        self.assertNotEqual(first,doc_store.signature(path))
        self.assertTrue(doc_store.remove(path))
        self.assertFalse(doc_store.exists(path))
        self.assertEqual([],doc_store.read_json(path,[]))
    def test_empty_documents_round_trip(self):
        for name,document in (("Targets.json",[]),("target_values.json",{}),("notes_meta.json",{}),("terminal_sessions.json",{"saved":[],"closed":[]}),("ai_sessions/index.json",[]),("tag_colors.json",{})):
            self.assertTrue(doc_store.write_json(self.path(name),document),name)
            self.assertEqual(document,doc_store.read_json(self.path(name)),name)
    def test_target_flows_through_the_service(self):
        ok,_,profile_id=target_profiles.create_profile("Lab")
        self.assertTrue(ok)
        self.assertTrue(target_profiles.switch_profile(profile_id)[0])
        store=targets_service.Store()
        self.assertTrue(store.add_key("IP",1)[0])
        self.assertTrue(store.upsert_target(None,"box1","not_used",{"IP":"10.0.0.1"})[0])
        target_id=targets_service.Store().targets[0]["id"]
        self.assertTrue(targets_service.Store().set_live_target(target_id)[0])
        self.assertTrue(targets_service.Store().set_target_services(target_id,[{"port":80,"proto":"tcp","service":"http","version":"nginx"}])[0])
        self.assertTrue(targets_service.Store().rename_key("IP","Address")[0])
        store=targets_service.Store()
        self.assertEqual({"Address":"10.0.0.1"},store.targets[0]["values"])
        self.assertEqual("live",store.targets[0]["status"])
        self.assertEqual(80,store.targets[0]["services"][0]["port"])
        self.assertEqual(["Address"],list(store.values))
        self.assertTrue(store.remove_key("Address")[0])
        self.assertEqual({},targets_service.Store().targets[0]["values"])
        self.assertTrue(store.delete_target(target_id)[0])
        self.assertEqual([],targets_service.Store().targets)
        with common_db.connection() as con:entry=con.execute("SELECT id FROM RecycleBin ORDER BY id DESC").fetchone()[0]
        self.assertEqual((True,"Restored"),recycle_bin.restore_entry(entry))
        self.assertEqual(["box1"],[target["name"] for target in targets_service.Store().targets])
        self.assertTrue(target_profiles.delete_profile(profile_id)[0])
        self.assertEqual(["default"],[profile["id"] for profile in target_profiles.list_profiles()])
    def test_terminal_sessions_flow_through_the_service(self):
        saved=terminal_service.save_saved_session({"name":"eng","cwd":"~/eng","scrollback":"line\n"})["saved"][0]
        terminal_service.remember_closed_session(None,{"name":"closed","scrollback":"x"})
        terminal_service.set_workspace({"layout":"cols2","panes":[{"name":"a"}]})
        state=terminal_service.sessions_state()
        self.assertEqual([saved["id"]],[entry["id"] for entry in state["saved"]])
        self.assertEqual(["closed"],[entry["name"] for entry in state["closed"]])
        self.assertEqual("cols2",state["workspace"]["layout"])
        self.assertEqual([],terminal_service.delete_saved_session(saved["id"])["saved"])
class StoreFileServiceContract(StoreContract):
    def setUp(self):
        super().setUp()
        self.patched=[(notes_service,"_abs",notes_service._abs),(ai_sessions_service,"_sessions_dir",ai_sessions_service._sessions_dir),(quick_space_service,"_data_dir",quick_space_service._data_dir)]
        folder=self.dir
        notes_service._abs=lambda *parts:os.path.join(folder,*(parts[1:] if parts and parts[0]=="Data" else parts))
        ai_sessions_service._sessions_dir=lambda:(os.makedirs(os.path.join(folder,"ai_sessions"),exist_ok=True),os.path.join(folder,"ai_sessions"))[1]
        quick_space_service._data_dir=lambda:folder
    def tearDown(self):
        for module,name,original in self.patched:setattr(module,name,original)
        super().tearDown()
    def note(self,name):
        note_id,_,_=notes_service.save_note(common_db.db_path(),None,name,"AD",NOTE_HTML,[],"")
        return note_id
    def test_notes_metadata_flows_through_the_service(self):
        first=self.note("First");second=self.note("Second")
        notes_service.set_pinned(first,"First",True)
        notes_service.set_pinned(second,"Second",True)
        self.assertEqual({first,second},notes_service.pinned_note_ids())
        notes_service.ensure_group_meta("Web")
        self.assertIn("Web",notes_service._load_notes_meta()["groups"])
        template_id=notes_service.save_template("Box","<h1>x</h1>")
        self.assertEqual(["Box"],[template["name"] for template in notes_service.list_templates()])
        self.assertTrue(notes_service.delete_template(template_id))
        self.assertTrue(notes_service.save_draft({"note_id":first,"name":"First","html":"<p>draft</p>"}))
        self.assertEqual("First",notes_service.load_draft()["name"])
        self.assertTrue(notes_service.clear_draft())
        self.assertIsNone(notes_service.load_draft())
    def test_ai_sessions_flow_through_the_service(self):
        entry=ai_sessions_service.create_session("ollama")
        ai_sessions_service.save_session_messages(entry["id"],[{"role":"user","content":"hello there"},{"role":"assistant","content":"hi"}])
        self.assertEqual("hello there",ai_sessions_service.list_sessions()[0]["title"])
        self.assertEqual(2,len(ai_sessions_service.load_session(entry["id"])["messages"]))
        self.assertTrue(ai_sessions_service.rename_session(entry["id"],"Renamed"))
        self.assertEqual("Renamed",ai_sessions_service.load_session(entry["id"])["title"])
        self.assertTrue(ai_sessions_service.clear_session(entry["id"]))
        self.assertEqual([],ai_sessions_service.load_session(entry["id"])["messages"])
        self.assertTrue(ai_sessions_service.delete_session(entry["id"]))
        self.assertIsNone(ai_sessions_service.load_session(entry["id"]))
        self.assertEqual([],ai_sessions_service.list_sessions())
    def test_quick_space_flows_through_the_service(self):
        self.assertTrue(quick_space_service._write_json(quick_space_service._quick_space_path(),{"html":"<p>q</p>","text":"q","wrap":True}))
        self.assertEqual({"html":"<p>q</p>","text":"q","wrap":True},quick_space_service._read_json(quick_space_service._quick_space_path(),{}))
class SqliteStoreTests(StoreFileServiceContract,unittest.TestCase):
    engine="sqlite"
    def test_sqlite_keeps_plain_files(self):
        self.write_all()
        for name in WRITE_ORDER:self.assertTrue(os.path.isfile(self.path(name)),name)
        self.assertFalse(doc_store.active(self.path("Targets.json")))
class PostgresStoreTests(StoreFileServiceContract,unittest.TestCase):
    engine="postgres"
    def count(self,table,where="",parameters=()):
        with common_db.connection() as con:return con.execute("SELECT count(*) FROM "+table+(" WHERE "+where if where else ""),parameters).fetchone()[0]
    def test_postgres_writes_tables_not_files(self):
        self.write_all()
        for name in WRITE_ORDER:self.assertFalse(os.path.isfile(self.path(name)),name)
        self.assertTrue(doc_store.active(self.path("Targets.json")))
        self.assertTrue(doc_store.available())
        self.assertEqual(sorted(WRITE_ORDER),doc_store.list_names())
        expected={"target_profiles":2,"targets":3,"target_elements":4,"target_element_values":3,"target_services":2,"note_pins":2,"note_groups":3,"note_templates":3,"note_drafts":1,"terminal_saved_sessions":1,"terminal_closed_sessions":1,"quick_space":1,"ai_sessions":2,"ai_messages":4,"ai_agent_sessions":1,"agent_usage":2,"search_index_docs":2,"palette_recent":3,"tag_colors":2,"AppDocs":1,"store_revisions":len(WRITE_ORDER)}
        for table,rows in expected.items():self.assertEqual(rows,self.count(table),table)
        self.assertEqual(1,self.count("targets","status='live'"))
        self.assertEqual(1,self.count("note_groups","name_key IS NULL"))
        self.assertEqual(1,self.count("note_templates","id IS NULL AND extra IS NOT NULL"))
        self.assertEqual(1,self.count("ai_sessions","listed=1 AND saved=0"))
        with common_db.connection() as con:
            self.assertEqual([0.25,-1.5,3.0],con.execute("SELECT vector FROM search_index_docs WHERE doc_key='command:9'").fetchone()[0])
            self.assertEqual({"box":2},con.execute("SELECT tokens FROM search_index_docs WHERE doc_key='note:5'").fetchone()[0])
            self.assertEqual(("note",5),tuple(con.execute("SELECT kind,item_id FROM search_index_docs WHERE doc_key='note:5'").fetchone()))
    def test_pins_to_missing_notes_are_kept_without_a_foreign_key(self):
        note=notes_service.save_note(common_db.db_path(),None,"Real","AD",NOTE_HTML,[],"")[0]
        path=self.path("notes_meta.json")
        document={"pinned":[{"note_name":"Real","note_id":note},{"note_name":"Gone","note_id":note+100}]}
        self.assertTrue(doc_store.write_json(path,document))
        self.assertEqual(document,doc_store.read_json(path))
        self.assertEqual(1,self.count("note_pins","note_id IS NOT NULL"))
        with common_db.connection() as con:con.execute("DELETE FROM Notes WHERE id=?",(note,))
        self.assertEqual({"pinned":[{"note_name":"Gone","note_id":note+100}]},doc_store.read_json(path))
    def test_removing_an_element_drops_its_values_and_bumps_the_targets_store(self):
        values=self.path("target_values.json");targets=self.path("Targets.json")
        self.assertTrue(doc_store.write_json(values,{"IP":{"priority":0},"User":{"priority":1}}))
        self.assertTrue(doc_store.write_json(targets,[{"id":"t1","name":"a","status":"not_used","values":{"IP":"1","User":"u"}}]))
        before=doc_store.signature(targets)
        self.assertTrue(doc_store.write_json(values,{"IP":{"priority":0}}))
        self.assertEqual({"IP":"1"},doc_store.read_json(targets)[0]["values"])
        self.assertNotEqual(before,doc_store.signature(targets))
    def test_values_for_unknown_elements_wait_for_the_element_list(self):
        values=self.path("target_values.json");targets=self.path("Targets.json")
        self.assertTrue(doc_store.write_json(values,{"IP":{"priority":0}}))
        self.assertTrue(doc_store.write_json(targets,[{"id":"t1","name":"a","values":{"Host":"h"}}]))
        self.assertEqual({"IP":{"priority":0}},doc_store.read_json(values))
        self.assertEqual({"Host":"h"},doc_store.read_json(targets)[0]["values"])
        self.assertTrue(doc_store.write_json(values,{"IP":{"priority":0},"Host":{"priority":2}}))
        self.assertEqual({"Host":"h"},doc_store.read_json(targets)[0]["values"])
        self.assertEqual(0,self.count("target_elements","listed=0"))
    def test_a_profile_dropped_from_the_index_keeps_its_data_until_its_folder_is_removed(self):
        index=self.path("profiles.json");targets=self.path("Profiles/p1/Targets.json")
        self.assertTrue(doc_store.write_json(index,[{"id":"default","name":"Default","active":True},{"id":"p1","name":"One","active":False}]))
        self.assertTrue(doc_store.write_json(targets,[{"id":"t1","name":"a","values":{}}]))
        self.assertTrue(doc_store.write_json(index,[{"id":"default","name":"Default","active":True}]))
        self.assertEqual(1,len(doc_store.read_json(targets)))
        doc_store.remove_dir(os.path.dirname(targets))
        self.assertFalse(doc_store.exists(targets))
        self.assertEqual(0,self.count("targets"))
        self.assertEqual(0,self.count("target_profiles","id='p1'"))
    def test_two_live_targets_or_active_profiles_survive_without_breaking_the_rule(self):
        targets=self.path("Targets.json");index=self.path("profiles.json")
        document=[{"id":"t1","name":"a","status":"live"},{"id":"t2","name":"A","status":"live"}]
        self.assertTrue(doc_store.write_json(targets,document))
        self.assertEqual(document,doc_store.read_json(targets))
        profiles=[{"id":"x","name":"X","active":True},{"id":"y","name":"x","active":True}]
        self.assertTrue(doc_store.write_json(index,profiles))
        self.assertEqual(profiles,doc_store.read_json(index))
        self.assertEqual(1,self.count("targets","status='live'"))
    def test_documents_that_cannot_be_tables_are_refused(self):
        self.assertFalse(doc_store.write_json(self.path("Targets.json"),{"not":"a list"}))
        self.assertFalse(doc_store.write_json(self.path("Targets.json"),[{"name":"no id"}]))
        self.assertFalse(doc_store.write_json(self.path("profiles.json"),[{"id":"a"},{"id":"a"}]))
        self.assertFalse(doc_store.exists(self.path("Targets.json")))
    def test_deleting_an_ai_session_drops_its_agent_sessions(self):
        self.write_all()
        sessions=self.path("external_agents/sessions.json")
        before=doc_store.signature(sessions)
        self.assertTrue(doc_store.write_json(self.path("ai_sessions/index.json"),[]))
        self.assertTrue(doc_store.remove(self.path("ai_sessions/1111222233334444.json")))
        self.assertEqual({"deleted-session":{"codex":"agent-2"}},doc_store.read_json(sessions))
        self.assertNotEqual(before,doc_store.signature(sessions))
        self.assertEqual(0,self.count("ai_sessions"))
        self.assertEqual(0,self.count("ai_messages"))
    def test_nul_characters_are_dropped_not_refused(self):
        path=self.path("QuicSpace.json")
        self.assertTrue(doc_store.write_json(path,{"html":"a\x00b","text":"t","wrap":True,"meta":{"k":"c\x00d"}}))
        self.assertEqual({"html":"ab","text":"t","wrap":True,"meta":{"k":"cd"}},doc_store.read_json(path))
    def test_the_targets_cache_signature_follows_the_database(self):
        before=targets_service.store_signature()
        with common_db.connection() as con:con.execute("INSERT INTO Commands(note_name,command) VALUES(?,?)",("n","nmap {RHOST}"))
        self.assertNotEqual(before,targets_service.store_signature())
        self.assertEqual(1,targets_service.auto_add_target_values())
        self.assertIn("RHOST",targets_service.Store().values)
    def test_store_layer_resolves_every_doc_pattern(self):
        for pattern in doc_store.DOC_PATTERNS:
            name=pattern.replace("*","abc")
            store,scope=pg_stores.resolve(name)
            if name in ("saved_searches.json","recent_searches.json"):self.assertIs(pg_stores.APP_DOCS,store)
            else:self.assertIsNot(pg_stores.APP_DOCS,store,name)
if __name__=="__main__":
    unittest.main()
