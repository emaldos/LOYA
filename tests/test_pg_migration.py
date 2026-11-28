import glob,hashlib,json,os,unittest
from _isolate import IsolatedData
import _postgres
from Cores import common_db,crypto_store,db_dialect,db_driver,note_targets,pg_migration,pg_runtime,pg_schema
from Cores.Services import security_service,targets_service
BACKUP_PASSWORD="correct horse battery staple 47"
ENCRYPTION_PIN="482193"
FAST_KDF={"name":"argon2id","m_kib":8192,"t":1,"p":1} if crypto_store.has_argon2() else {"name":"scrypt","n":2**14,"r":8,"p":1}
WEB_TARGET="aaaa000011112222"
CORP_TARGET="cccc000011112222"
CORP_PROFILE="0123456789abcdef"
NAMED_TARGET=hashlib.sha256("named only".encode("utf-8")).hexdigest()[:16]
STORE_DOCUMENTS={
    "profiles.json":[{"id":"default","name":"Default","created_at":"2026-11-28T10:00:00+00:00","active":True},{"id":CORP_PROFILE,"name":"Client B","created_at":"2026-11-28T11:00:00+00:00","active":False,"color":"blue"},{"name":"No id"}],
    "target_values.json":{"IP":{"priority":1,"manual":True},"User":{"priority":0},"user":{"priority":2},"Legacy":7},
    "Targets.json":[{"id":WEB_TARGET,"name":"web01","status":"live","engagement_status":"in_progress","values":{"IP":"10.0.0.5","User":"admin"},"created":"c","updated":"u","services":[{"port":22,"proto":"tcp","service":"ssh","version":"OpenSSH 9.6"}]},{"name":"Named only","status":"not_used","values":{}},{"status":"not_used"},{"id":WEB_TARGET,"name":"duplicate"}],
    "Targes.json":[{"id":"0000000000000000","name":"legacy"}],
    "Profiles/%s/target_values.json"%CORP_PROFILE:["Domain",{"key":"DC","priority":3,"manual":True}],
    "Profiles/%s/Targets.json"%CORP_PROFILE:[{"id":CORP_TARGET,"name":"corp","status":"not_used","engagement_status":"reported","values":{"Domain":"corp.local"},"created":"c","updated":"u"}],
    "notes_meta.json":{"pinned":[{"note_name":"Recon","note_id":1},{"note_name":"gone","note_id":999}],"recent":[{"note_name":"Recon","note_id":1}],"groups":["AD","Web"],"nav_collapsed_groups":["__ungrouped__"]},
    "notes_templates.json":[{"id":"abcdef012345","name":"Box","content_html":"<h1>Box</h1>"}],
    "note_draft_recovery.json":{"note_id":2,"orig_name":"Second","name":"Second","group":"AD","tags":["a"],"html":"<p>draft</p>","cmd_cards":[{"command":"id"}],"saved_at":"s"},
    "terminal_sessions.json":{"saved":[{"id":"s1","name":"eng","shell_id":"bash","profile_id":"p","cwd":"~","startup":"","scrollback":"old","created":"c","updated":"u"}],"closed":[],"workspace":{"layout":"cols2","ratios":{"v":0.5}},"remember_output":True},
    "QuicSpace.json":{"html":"<b>scratch</b>","text":"scr\u0000atch","wrap":False},
    "ai_sessions/index.json":[{"id":"1111222233334444","title":"Recon","provider_kind":"ollama","created_at":"a","updated_at":"b"},{"title":"no id"}],
    "ai_sessions/1111222233334444.json":{"id":"1111222233334444","title":"Recon","provider_kind":"ollama","created_at":"a","updated_at":"b","messages":[{"role":"user","content":"scan it"},{"role":"assistant","content":None,"tool_calls":[{"id":"call1","function":{"name":"run","arguments":"{}"}}]},{"role":"tool","tool_call_id":"call1","tool_name":"run","content":"done"}]},
    "ai_sessions/9999000099990000.json":{"title":"orphan session","messages":[]},
    "search_index/index.json":{"mode":"keyword","embed_model":None,"docs":{"note:1":{"title":"Recon","snippet":"s","tokens":{"recon":1},"length":1},"command:9":{"title":"id","snippet":"","vector":[0.25,-1.5,3.0]}}},
    "palette_recent.json":["nmap","Nmap",42],
    "tag_colors.json":["not","an","object"],
    "external_agents/usage.json":{"2026-11-28":{"claude":{"requests":2,"tokens":10,"cost_usd":float("nan")},"codex":{"requests":1,"tokens":5,"cost_usd":5}}},
    "external_agents/sessions.json":{"1111222233334444":{"claude":"agent-1"},"deadbeefdeadbeef":{"codex":"x"}},
    "saved_searches.json":[{"name":"s","query":"q","mode":"keyword","filters":{},"captured_at":"c"}],
}
class SimulatedCrash(BaseException):pass
def sha256_path(path):
    with open(path,"rb") as handle:return hashlib.sha256(handle.read()).hexdigest()
def write_store(folder,name,document):
    path=os.path.join(folder,*name.split("/"))
    os.makedirs(os.path.dirname(path),exist_ok=True)
    with open(path,"w",encoding="utf-8") as handle:handle.write(json.dumps(document,ensure_ascii=False))
def seed_rows(con):
    con.execute("INSERT INTO Notes(id,note_name,group_name,tags,content,created_at,updated_at) VALUES(1,'Recon','AD','a,b',?,'t','t')",("body with \x00 nul",))
    con.execute("INSERT INTO Notes(id,note_name,group_name,tags,content,created_at,updated_at) VALUES(2,'Second','AD',?,'héllo ✓ 日本','t','t')",(b"tag-bytes",))
    con.execute("INSERT INTO Notes(id,note_name,content) VALUES(3,'Third',?)",(b"\xff\xfe broken",))
    con.execute("INSERT INTO Notes(id,note_name,content) VALUES(4,'Deleted','x')")
    con.execute("DELETE FROM Notes WHERE id=4")
    con.execute("INSERT INTO Commands(id,note_id,note_name,command) VALUES(1,1,'Recon','nmap {IP}')")
    con.execute("INSERT INTO Commands(id,note_id,note_name,command) VALUES(2,999,'gone','whoami')")
    con.execute("INSERT INTO TerminalJobs(job_key,state,started_at,exit_code,bytes_out,runner_pid,chain_pos) VALUES('j1','done','t','abc','99999999999999999999',?,2.5)",(b"12",))
    con.execute("INSERT INTO TargetLoot(profile_id,target_id,kind,hashcat_mode,created_at,updated_at) VALUES('default',?,'hash',?,'t','t')",(WEB_TARGET,2**40))
    con.execute("INSERT INTO Reports(id,uid,title) VALUES(1,'r1','Report')")
    con.execute("INSERT INTO ReportSections(report_id,uid,position) VALUES(1,'s1',0)")
    con.execute("INSERT INTO ReportSections(report_id,uid,position) VALUES(77,'s2',0)")
    con.execute("INSERT INTO ReportFindings(id,report_id,uid,cvss_score) VALUES(1,1,'f1','high')")
    con.execute("INSERT INTO ReportFindings(id,report_id,uid) VALUES(2,77,'f2')")
    con.execute("INSERT INTO ReportFindingTargets(finding_id,report_target_uid) VALUES(1,'t1')")
    con.execute("INSERT INTO ReportFindingTargets(finding_id,report_target_uid) VALUES(2,'t2')")
    con.execute("INSERT INTO ReportAssets(uid,mime,data,created_at) VALUES('a1','image/png','iVBORw0KGgo','t')")
    con.execute("INSERT INTO ReportEvidence(id,uid,kind,content,created_at) VALUES(1,'e1','terminal',?,'t')",("out\x00put",))
    con.execute("INSERT INTO ReportEvidenceEvents(evidence_id,seq,ts,kind) VALUES(1,1,'t','output')")
    con.execute("INSERT INTO ReportEvidenceEvents(evidence_id,seq,ts,kind) VALUES(99,1,'t','output')")
    con.execute("INSERT INTO Playbooks(id,name) VALUES(1,'Chain')")
    con.execute("INSERT INTO PlaybookSteps(playbook_id,command_id,command_src,position) VALUES(1,1,'notes',0)")
    con.execute("INSERT INTO PlaybookSteps(playbook_id,command_id,command_src,position) VALUES(55,1,'notes',0)")
    con.execute("INSERT INTO ChainGraphs(playbook_id,graph) VALUES(1,'{}')")
    con.execute("INSERT INTO ChainGraphs(playbook_id,graph) VALUES(56,'{}')")
    con.execute("INSERT INTO ChainRuns(run_id,mode,state,started_at) VALUES('r1','run','done','t')")
    con.execute("INSERT INTO ChainRunLogs(run_id,seq,ts,level,kind) VALUES('r1',1,'t','info','log')")
    con.execute("INSERT INTO ChainRunLogs(run_id,seq,ts,level,kind) VALUES('gone',1,'t','info','log')")
    con.execute("INSERT INTO NoteTargets(note_id,profile_id,target_id) VALUES(2,'default',?)",(WEB_TARGET,))
    con.execute("INSERT INTO NoteTargets(note_id,profile_id,target_id) VALUES(1,?,?)",(CORP_PROFILE,CORP_TARGET))
    con.execute("INSERT INTO NoteTargets(note_id,profile_id,target_id) VALUES(1,'default',?)",(WEB_TARGET,))
    con.execute("INSERT INTO NoteTargets(note_id,profile_id,target_id) VALUES(3,'default','missing0000000000')")
    con.execute("INSERT INTO NoteTargets(note_id,profile_id,target_id) VALUES(999,'default',?)",(WEB_TARGET,))
    con.execute("INSERT INTO NoteTargets(note_id,profile_id,target_id) VALUES(3,'default',?)",(NAMED_TARGET,))
    con.execute("CREATE TABLE IF NOT EXISTS TargetKeyStats(key TEXT PRIMARY KEY,last_seen TEXT)")
    con.execute("INSERT INTO AppDocs(name,data,mtime,size) VALUES('recent_searches.json','[{\"name\":\"r\",\"query\":\"x\"}]',1,1)")
    con.execute("INSERT INTO AppDocs(name,data,mtime,size) VALUES('weird.json','{}',1,1)")
def fill_empty_tables(con):
    model=pg_migration.parse_schema()
    for name,in con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall():
        key=name.lower()
        if key.startswith("sqlite_") or key=="schemamigrations" or key not in model:continue
        if con.execute('SELECT count(*) FROM "%s"'%name).fetchone()[0]:continue
        parents={column:fk for fk in model[key].foreign_keys for column in fk.columns}
        columns=[]
        values=[]
        for _cid,column,declared,_notnull,_default,primary in con.execute('PRAGMA table_info("%s")'%name).fetchall():
            declared=(declared or "").upper()
            if primary==1 and "INT" in declared:continue
            if column.lower() in parents:
                fk=parents[column.lower()]
                parent=model[fk.parent]
                parent_column=parent.column(fk.parent_columns[fk.columns.index(column.lower())]).name
                value=con.execute('SELECT "%s" FROM "%s" LIMIT 1'%(parent_column,parent.name)).fetchone()[0]
            elif "INT" in declared:value=1
            elif "REAL" in declared:value=1.5
            elif "BLOB" in declared:value=b"\x01\x02"
            else:value="seed-%s-%s"%(name,column)
            columns.append('"%s"'%column)
            values.append(value)
        con.execute('INSERT INTO "%s"(%s) VALUES(%s)'%(name,",".join(columns),",".join("?"*len(values))),values)
def seed_install(folder,stores=True):
    with common_db.connection() as con:
        common_db.ensure_schema(con)
        seed_rows(con)
        fill_empty_tables(con)
    if stores:
        for name,document in STORE_DOCUMENTS.items():write_store(folder,name,document)
def fake_backup(folder):
    def backup(password):
        path=os.path.join(folder,"Backups","pre-postgres-test.loyabak")
        os.makedirs(os.path.dirname(path),exist_ok=True)
        with open(path,"wb") as handle:handle.write(b"backup")
        return path
    return backup
def crash_at(name):
    state={"done":False}
    def hook(current):
        if current==name and not state["done"]:
            state["done"]=True
            raise SimulatedCrash(current)
    return hook
def file_fingerprints(folder):
    out={}
    for path in [os.path.join(folder,"Note_LOYA_V1.db")]+[os.path.join(folder,*name.split("/")) for name in STORE_DOCUMENTS]:
        if os.path.isfile(path):out[os.path.relpath(path,folder)]=sha256_path(path)
    return out
class ParserAndValueTests(unittest.TestCase):
    def test_schema_model_has_every_table_with_types_and_foreign_keys(self):
        model=pg_migration.parse_schema()
        self.assertEqual(pg_schema.latest_version(),common_db.DB_SCHEMA_VERSION)
        for name in ("notes","commands","notetargets","reportassets","terminaljobs","target_profiles","targets","note_pins","aiexporthistory"):self.assertIn(name,model)
        self.assertEqual("bigint",model["notes"].column("id").kind)
        self.assertTrue(model["notes"].column("id").identity)
        self.assertEqual("bytea",model["reportassets"].column("data").kind)
        self.assertFalse(model["reportassets"].column("data").nullable)
        self.assertEqual("double",model["reportfindings"].column("cvss_score").kind)
        self.assertEqual("integer",model["targetloot"].column("hashcat_mode").kind)
        self.assertIn(pg_migration.ForeignKey(("note_id",),"notes",("id",)),model["commands"].foreign_keys)
        self.assertIn(pg_migration.ForeignKey(("profile_id","target_id"),"targets",("profile_id","id")),model["notetargets"].foreign_keys)
        self.assertTrue(model["notetargets"].column("position").identity)
        self.assertFalse(model["notetargets"].column("profile_id").nullable)
        self.assertTrue(model["targets"].store)
    def test_values_are_coerced_or_replaced_by_column_type(self):
        cases=[
            (("bigint",True,"integer",5),(5,None)),
            (("bigint",True,"text",b"12"),(12,"coerced")),
            (("bigint",True,"blob",b"12"),(12,"coerced")),
            (("bigint",True,"text",b"abc"),(None,"replaced")),
            (("bigint",False,"text",b"abc"),(0,"replaced")),
            (("bigint",True,"text",b"99999999999999999999"),(None,"replaced")),
            (("bigint",True,"real",1e20),(None,"replaced")),
            (("integer",True,"integer",2**40),(None,"replaced")),
            (("integer",True,"real",3.0),(3,"coerced")),
            (("integer",True,"real",2.5),(None,"replaced")),
            (("double",True,"integer",2),(2.0,"coerced")),
            (("double",True,"text",b"high"),(None,"replaced")),
            (("double",True,"text",b" 7.5 "),(7.5,"coerced")),
            (("text",True,"text","a\x00b".encode("utf-8")),("ab","nul_removed")),
            (("text",True,"blob",b"tag"),("tag","coerced")),
            (("text",True,"blob",b"\xff"),("�","replaced")),
            (("text",True,"integer",7),("7","coerced")),
            (("bytea",False,"text",b"iVBOR"),(b"iVBOR","coerced")),
            (("bytea",False,"blob",b"\x00\x01"),(b"\x00\x01",None)),
            (("text",True,"null",None),(None,None)),
        ]
        for arguments,expected in cases:
            with self.subTest(arguments=arguments):self.assertEqual(expected,pg_migration.normalize_value(*arguments))
    def test_canonical_store_hash_ignores_key_order_and_integral_floats(self):
        self.assertEqual(pg_migration.canonical_hash({"a":1,"b":[{"x":5,"y":"z"}]}),pg_migration.canonical_hash({"b":[{"y":"z","x":5.0}],"a":1}))
        self.assertNotEqual(pg_migration.canonical_hash([1,2]),pg_migration.canonical_hash([2,1]))
        self.assertNotEqual(pg_migration.canonical_hash({"a":True}),pg_migration.canonical_hash({"a":1}))
    def test_store_documents_are_normalised_or_parked(self):
        sources={name:pg_migration.StoreSource(name,"file",json.dumps(document).encode("utf-8")) for name,document in STORE_DOCUMENTS.items()}
        plans={plan["source"]:plan for plan in pg_migration.plan_stores(sources)}
        targets=plans["Targets.json"]
        self.assertEqual([WEB_TARGET,NAMED_TARGET],[item["id"] for item in targets["document"]])
        self.assertEqual(["missing_id","duplicate_id"],[reason for reason,_item in targets["parked"]])
        self.assertEqual("legacy_shadowed",plans["Targes.json"]["skipped"])
        self.assertEqual(["IP","User","Legacy"],list(plans["target_values.json"]["document"]))
        self.assertEqual("name_clash_ignoring_case",plans["target_values.json"]["parked"][0][0])
        self.assertEqual({"Domain":{"priority":0},"DC":{"priority":3,"manual":True}},plans["Profiles/%s/target_values.json"%CORP_PROFILE]["document"])
        self.assertEqual(["default",CORP_PROFILE],[item["id"] for item in plans["profiles.json"]["document"]])
        self.assertEqual("wrong_type",plans["tag_colors.json"]["skipped"])
        self.assertIsNone(plans["tag_colors.json"]["document"])
        usage=plans["external_agents/usage.json"]
        self.assertIsNone(usage["document"]["2026-11-28"]["claude"]["cost_usd"])
        self.assertIn("non_finite_replaced:1",usage["notes"])
        self.assertEqual("scratch",plans["QuicSpace.json"]["document"]["text"])
        self.assertEqual("9999000099990000",plans["ai_sessions/9999000099990000.json"]["document"]["id"])
        self.assertEqual(["1111222233334444"],[item["id"] for item in plans["ai_sessions/index.json"]["document"]])
        only_legacy=pg_migration.plan_stores({"Targes.json":sources["Targes.json"]})
        self.assertEqual("Targets.json",only_legacy[0]["store"])
        self.assertIn("legacy_mapped",only_legacy[0]["notes"])
        broken=pg_migration.plan_stores({"notes_meta.json":pg_migration.StoreSource("notes_meta.json","file",b"{broken")})
        self.assertEqual("invalid_json",broken[0]["skipped"])
    def test_store_import_order_puts_parents_first(self):
        names=["external_agents/sessions.json","ai_sessions/abc.json","ai_sessions/index.json","Targets.json","notes_meta.json","target_values.json","profiles.json"]
        self.assertEqual(["profiles.json","target_values.json","Targets.json","notes_meta.json","ai_sessions/index.json","ai_sessions/abc.json","external_agents/sessions.json"],sorted(names,key=pg_migration.store_order))
class OfflineMoveTests(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData(engine="sqlite")
        self.folder=self.isolated.start()
        self._kdf=security_service._KDF
        security_service._KDF=FAST_KDF
        security_service.clear_session_pin()
        common_db.set_locked(False)
    def tearDown(self):
        security_service.clear_session_pin()
        common_db.set_locked(False)
        security_service._KDF=self._kdf
        pg_migration.release()
        self.isolated.stop()
    def write_journal(self,**values):
        journal={"v":1,"id":"abc","state":"running","step":"tables_copied","steps":{},"tables":{},"stores":{},"history":[]}
        journal.update(values)
        pg_migration.write_journal(journal)
        return journal
    def set_engine(self,engine):
        pg_migration.update_storage(lambda storage:storage.update(engine=engine) if engine else storage.pop("engine",None))
    def test_dry_run_counts_rows_orphans_and_odd_values_without_a_server(self):
        seed_install(self.folder)
        report=pg_migration.dry_run()
        self.assertEqual("",report["refused"])
        tables={entry["table"]:entry for entry in report["tables"]}
        self.assertEqual(1,tables["Commands"]["orphans"])
        self.assertEqual(1,tables["ReportSections"]["orphans"])
        self.assertEqual(1,tables["ReportFindings"]["orphans"])
        self.assertEqual(1,tables["ReportFindingTargets"]["orphans"])
        self.assertEqual(1,tables["PlaybookSteps"]["orphans"])
        self.assertEqual(1,tables["ChainGraphs"]["orphans"])
        self.assertEqual(1,tables["ChainRunLogs"]["orphans"])
        self.assertEqual(1,tables["ReportEvidenceEvents"]["orphans"])
        self.assertEqual(2,tables["NoteTargets"]["orphans"])
        self.assertEqual(6,tables["NoteTargets"]["source_rows"])
        self.assertEqual(3,tables["TerminalJobs"]["replaced"])
        self.assertEqual(1,tables["TerminalJobs"]["coerced"])
        self.assertEqual(1,tables["TargetLoot"]["replaced"])
        self.assertEqual(1,tables["Notes"]["nul_removed"])
        self.assertEqual(1,tables["ReportAssets"]["coerced"])
        self.assertNotIn("AppDocs",tables)
        self.assertNotIn("SchemaMigrations",tables)
        stores={entry["source"]:entry for entry in report["stores"]}
        self.assertEqual("appdocs",stores["recent_searches.json"]["origin"])
        self.assertEqual("appdocs_unknown",stores["AppDocs:weird.json"]["skipped"])
        self.assertEqual("legacy_shadowed",stores["Targes.json"]["skipped"])
        self.assertGreater(report["totals"]["parked"],10)
        for table in pg_migration.parse_schema().values():
            if not table.store and table.key not in ("appdocs",):self.assertIn(table.name,tables,table.name)
    def test_encrypted_install_is_refused_with_the_choice_and_nothing_is_copied(self):
        seed_install(self.folder,stores=False)
        ok,message=security_service.set_encryption(True,new_pin=ENCRYPTION_PIN)
        self.assertTrue(ok,message)
        before=sorted(glob.glob(os.path.join(self.folder,"**","*"),recursive=True))
        report=pg_migration.requirements(BACKUP_PASSWORD)
        self.assertTrue(report["encrypted"])
        self.assertFalse(report["ready"])
        self.assertEqual("encrypted",report["problems"][0]["code"])
        self.assertIn("turn encryption at rest off first",report["problems"][0]["message"])
        self.assertIn("Settings > Security",report["problems"][0]["message"])
        dry=pg_migration.dry_run()
        self.assertIn("Nothing was copied",dry["refused"])
        self.assertEqual([],dry["tables"])
        touched=[]
        with self.assertRaises(pg_migration.MigrationRefused) as raised:
            pg_migration.Mover(conninfo=lambda:touched.append(1) or "host=127.0.0.1 port=1",backup=fake_backup(self.folder)).start({"password":BACKUP_PASSWORD})
        self.assertEqual("encrypted",raised.exception.code)
        self.assertIn("Nothing was copied",raised.exception.message)
        self.assertEqual([],touched)
        self.assertIsNone(pg_migration.read_journal())
        self.assertFalse(os.path.isdir(pg_migration.work_folder()))
        self.assertEqual(before,sorted(glob.glob(os.path.join(self.folder,"**","*"),recursive=True)))
        self.assertEqual([],glob.glob(os.path.join(self.folder,"Backups","pre-postgres*")))
        self.assertEqual("sqlite",common_db.storage_engine())
    def test_encryption_cannot_be_turned_on_while_a_move_is_open(self):
        self.write_journal(state="interrupted")
        ok,message=security_service.set_encryption(True,new_pin=ENCRYPTION_PIN)
        self.assertFalse(ok)
        self.assertIn("Settings > Storage",message)
        self.write_journal(state="awaiting_confirmation",step="switched")
        self.assertIn("Roll the move back",pg_migration.encryption_block_message())
        self.write_journal(state="rolled_back")
        self.assertEqual("",pg_migration.encryption_block_message())
    def test_recover_marks_a_dead_run_interrupted_and_finishes_a_half_done_switch(self):
        self.write_journal(state="running",step="stores_imported")
        self.assertEqual("interrupted",pg_migration.recover())
        self.assertEqual("interrupted",pg_migration.read_journal()["state"])
        self.assertIsNone(pg_migration.recover())
        self.write_journal(state="running",step="verified",switching=True)
        self.assertEqual("interrupted",pg_migration.recover())
        self.write_journal(state="running",step="verified",switching=True)
        self.set_engine("postgres")
        self.assertEqual("switched",pg_migration.recover())
        journal=pg_migration.read_journal()
        self.assertEqual(("awaiting_confirmation","switched"),(journal["state"],journal["step"]))
        self.set_engine(None)
        self.assertEqual("rolled_back",pg_migration.recover())
    def test_fallback_message_warns_about_the_old_sqlite_file(self):
        self.write_journal(state="awaiting_confirmation",step="switched",switched_at="2026-11-28T12:00:00+00:00")
        self.assertIn("SQLite file from before the move",pg_migration.fallback_note())
        result=pg_runtime.fall_back("start_failed","The server did not start",lambda tag,message:None)
        try:
            self.assertIn("changes made now are not in PostgreSQL",result["fallback"])
        finally:
            common_db.set_engine_override(None)
            pg_runtime.reset_state()
        self.write_journal(state="confirmed",step="confirmed",switched_at="2026-11-28T12:00:00+00:00")
        self.assertIn("empty SQLite database",pg_migration.fallback_note())
    def test_bridge_methods_are_refused_while_locked_and_report_refusals_as_errors(self):
        from Cores.Bridge import api,storage_api
        self.assertNotIn("storage",api._LOCK_OPEN)
        class Holder:
            def __init__(self):
                self.storage=storage_api.StorageAPI()
                api._guard_while_locked(self)
        holder=Holder()
        seed_install(self.folder,stores=False)
        self.assertEqual("sqlite",holder.storage.status()["engine"])
        ok,message=security_service.set_encryption(True,new_pin=ENCRYPTION_PIN)
        self.assertTrue(ok,message)
        with self.assertRaises(ValueError) as raised:holder.storage.start({"password":BACKUP_PASSWORD})
        self.assertIn("turn encryption at rest off first",str(raised.exception))
        self.assertIsNone(pg_migration.read_journal())
        common_db.set_locked(True)
        for method,arguments in (("status",()),("requirements",()),("dry_run",()),("start",({},)),("resume",()),("rollback",()),("confirm",()),("delete_archive",()),("allow_driver_install",()),("rollback_preview",())):
            with self.assertRaises(ValueError,msg=method):getattr(holder.storage,method)(*arguments)
        common_db.set_locked(False)
        with self.assertRaises(ValueError):holder.storage.rollback()
    def test_requirements_list_driver_consent_and_backup_password(self):
        seed_install(self.folder,stores=False)
        report=pg_migration.requirements(password="short")
        codes=[problem["code"] for problem in report["problems"]]
        self.assertIn("backup_password",codes)
        self.assertFalse(report["encrypted"])
        self.write_journal(state="confirmed",step="confirmed")
        self.assertIn("already_moved",[problem["code"] for problem in pg_migration.requirements(BACKUP_PASSWORD)["problems"]])
        pg_migration.allow_driver_install()
        self.assertTrue(pg_runtime.storage_settings()["pg"]["driver_consent"])
        self.assertTrue(pg_runtime.driver_plan()["wanted"])
        self.assertEqual("sqlite",common_db.storage_engine())
class PostgresMoveCase(unittest.TestCase):
    def setUp(self):
        self.database=_postgres.TestDatabase.create(schema=False)
        self.isolated=IsolatedData(engine="sqlite")
        self.folder=self.isolated.start()
        self.conninfo=lambda:self.database.conninfo
        self._kdf=security_service._KDF
        security_service._KDF=FAST_KDF
        security_service.clear_session_pin()
        common_db.set_locked(False)
    def tearDown(self):
        common_db.set_postgres_dsn_provider(None)
        common_db.set_engine_override(None)
        pg_schema.forget()
        db_dialect.close_pool()
        security_service.clear_session_pin()
        common_db.set_locked(False)
        security_service._KDF=self._kdf
        pg_migration.release()
        self.database.drop()
        self.isolated.stop()
    def mover(self,**keywords):
        keywords.setdefault("backup",fake_backup(self.folder))
        return pg_migration.Mover(conninfo=self.conninfo,**keywords)
    def options(self):
        return {"password":BACKUP_PASSWORD,"parked_limit":pg_migration.dry_run()["totals"]["parked"]}
    def target(self):
        return db_dialect.connect_postgres(self.database.conninfo,pooled=False)
    def target_count(self,table):
        con=self.target()
        try:return con.execute("SELECT count(*) FROM %s"%table).fetchone()[0]
        finally:con.close()
    def source_count(self,table):
        con=db_driver.connect(os.path.join(self.folder,"Note_LOYA_V1.db"))
        try:return con.execute('SELECT count(*) FROM "%s"'%table).fetchone()[0]
        finally:con.close()
    def assert_moved(self,journal):
        self.assertEqual("awaiting_confirmation",journal["state"])
        self.assertTrue(journal["verify"]["ok"],journal["verify"]["failures"])
        self.assertEqual("postgres",common_db.storage_engine())
        for entry in journal["tables"].values():
            self.assertEqual(entry["source_rows"],entry["copied"]+entry["parked"],entry["table"])
            self.assertEqual(entry["copied"],self.target_count(entry["table"]),entry["table"])
        for entry in journal["stores"].values():self.assertTrue(entry["ok"],entry)
    def assert_rolled_back(self,fingerprints):
        journal=pg_migration.read_journal()
        self.assertEqual("rolled_back",journal["state"])
        self.assertEqual("sqlite",common_db.storage_engine())
        self.assertNotIn("engine",pg_runtime.storage_settings())
        self.assertFalse(os.path.isdir(pg_migration.work_folder()))
        self.assertEqual(fingerprints,file_fingerprints(self.folder))
class PostgresMoveTests(PostgresMoveCase):
    def test_seeded_install_moves_every_table_and_store_with_matching_counts_and_hashes(self):
        seed_install(self.folder)
        fingerprints=file_fingerprints(self.folder)
        journal=self.mover(backup=None).start(self.options())
        journal=pg_migration.read_journal()
        self.assert_moved(journal)
        backup=journal["steps"]["backed_up"]["backup"]
        self.assertTrue(os.path.basename(backup).startswith("pre-postgres"))
        self.assertEqual(journal["steps"]["backed_up"]["backup_sha256"],sha256_path(backup))
        self.assertEqual(fingerprints,file_fingerprints(self.folder))
        model=pg_migration.parse_schema()
        source_tables=_source_table_keys(os.path.join(self.folder,"Note_LOYA_V1.db"))
        for key,table in model.items():
            if table.store or key in ("appdocs",) or key not in source_tables:continue
            self.assertIn(table.name,journal["tables"],table.name)
            self.assertGreater(journal["tables"][table.name]["copied"],0,table.name)
        con=self.target()
        try:
            self.assertEqual("body with  nul",con.execute("SELECT content FROM Notes WHERE id=1").fetchone()[0])
            self.assertEqual(("tag-bytes","héllo ✓ 日本"),tuple(con.execute("SELECT tags,content FROM Notes WHERE id=2").fetchone()))
            self.assertEqual(b"iVBORw0KGgo",bytes(con.execute("SELECT data FROM ReportAssets WHERE uid='a1'").fetchone()[0]))
            self.assertEqual((None,None,12,None),tuple(con.execute("SELECT exit_code,bytes_out,runner_pid,chain_pos FROM TerminalJobs WHERE job_key='j1'").fetchone()))
            reasons={row[0]:row[1] for row in con.execute("SELECT source||'|'||source_key,reason FROM migration_orphans WHERE source LIKE 'table:%'").fetchall()}
            self.assertIn("orphan:note_id->notes",reasons.values())
            self.assertIn("orphan:finding_id->reportfindings",reasons.values())
            self.assertIn("orphan:profile_id,target_id->targets",reasons.values())
            self.assertTrue(any(reason.startswith("value_replaced:") for reason in reasons.values()))
            stores=[row[0] for row in con.execute("SELECT DISTINCT source FROM migration_orphans WHERE source LIKE 'store:%'").fetchall()]
            for name in ("store:Targets.json","store:Targes.json","store:tag_colors.json","store:profiles.json","store:target_values.json","store:AppDocs:weird.json"):self.assertIn(name,stores)
            self.assertEqual([(2,"default",WEB_TARGET),(1,CORP_PROFILE,CORP_TARGET),(1,"default",WEB_TARGET),(3,"default",NAMED_TARGET)],[tuple(row) for row in con.execute("SELECT note_id,profile_id,target_id FROM NoteTargets ORDER BY position").fetchall()])
        finally:
            con.close()
        with common_db.connection() as con:
            self.assertEqual(5,db_dialect.insert_returning_id(con,"INSERT INTO Notes(note_name,content) VALUES(?,?)",("After the move","x")))
            self.assertEqual([{"profile_id":CORP_PROFILE,"target_id":CORP_TARGET},{"profile_id":"default","target_id":WEB_TARGET}],note_targets.links_of_note(con.cursor(),1))
        store=targets_service.Store("default")
        self.assertEqual(["web01","Named only"],[target["name"] for target in store.targets])
        self.assertEqual("10.0.0.5",store.targets[0]["values"]["IP"])
        corp=targets_service.Store(CORP_PROFILE)
        self.assertEqual(["corp"],[target["name"] for target in corp.targets])
        from Cores import doc_store
        self.assertEqual(STORE_DOCUMENTS["notes_meta.json"],doc_store.read_json(os.path.join(self.folder,"notes_meta.json")))
        self.assertEqual([{"name":"r","query":"x"}],doc_store.read_json(os.path.join(self.folder,"recent_searches.json")))
        self.assertEqual(fingerprints,file_fingerprints(self.folder))
        archived=pg_migration.confirm(conninfo=self.conninfo)
        self.assertEqual("confirmed",archived["state"])
        self.assertFalse(os.path.isfile(os.path.join(self.folder,"Note_LOYA_V1.db")))
        self.assertEqual(fingerprints["Note_LOYA_V1.db"],sha256_path(os.path.join(self.folder,"Note_LOYA_V1.db.pre-postgres")))
        self.assertTrue(os.path.isfile(os.path.join(self.folder,"pre-postgres-stores","Targets.json")))
        self.assertFalse(os.path.isfile(os.path.join(self.folder,"Targets.json")))
        self.assertEqual("postgres",common_db.storage_engine())
        self.assertNotIn("confirm_pending",pg_runtime.storage_settings())
        self.assertEqual(["web01","Named only"],[target["name"] for target in targets_service.Store("default").targets])
        self.assertTrue(pg_migration.archive_info()["present"])
        pg_migration.delete_archive()
        self.assertFalse(pg_migration.archive_info()["present"])
    @unittest.skipUnless(db_driver.has_sqlcipher(),"sqlcipher3 not installed")
    def test_install_that_had_encryption_turned_off_moves_fully(self):
        seed_install(self.folder)
        ok,message=security_service.set_encryption(True,new_pin=ENCRYPTION_PIN)
        self.assertTrue(ok,message)
        with self.assertRaises(pg_migration.MigrationRefused):self.mover().start({"password":BACKUP_PASSWORD})
        self.assertEqual([],_postgres_tables(self.database.conninfo))
        ok,message=security_service.set_encryption(False,pin=ENCRYPTION_PIN)
        self.assertTrue(ok,message)
        self.assertEqual("plain",db_driver.file_kind(os.path.join(self.folder,"Note_LOYA_V1.db")))
        journal=self.mover().start(self.options())
        self.assert_moved(pg_migration.read_journal())
        self.assertEqual(3,self.target_count("Notes"))
        self.assertEqual(["web01","Named only"],[target["name"] for target in targets_service.Store("default").targets])
class PostgresInterruptionTests(PostgresMoveCase):
    CHECKPOINTS=("step:prepared","step:backed_up","step:schema_created","table:Notes","table:ReportFindings","step:tables_copied","store:Targets.json","step:stores_imported","table:NoteTargets","step:links_copied","step:verified","settings_written","step:switched")
    def crash(self,name):
        seed_install(self.folder)
        fingerprints=file_fingerprints(self.folder)
        options=self.options()
        with self.assertRaises(SimulatedCrash):self.mover(checkpoint=crash_at(name)).start(options)
        self.assertFalse(pg_migration.busy())
        return fingerprints,options
    def fresh(self):
        self.tearDown()
        self.setUp()
    def test_interruption_at_every_step_resumes_to_a_verified_move(self):
        for name in self.CHECKPOINTS:
            with self.subTest(checkpoint=name):
                fingerprints,options=self.crash(name)
                recovered=pg_migration.recover()
                if name in ("settings_written","step:switched"):
                    self.assertEqual("switched" if name=="settings_written" else None,recovered)
                else:
                    self.assertEqual("interrupted",recovered)
                    self.assertEqual("sqlite",common_db.storage_engine())
                    self.assertEqual(fingerprints,file_fingerprints(self.folder))
                    self.mover().resume(options)
                self.assert_moved(pg_migration.read_journal())
                self.assertEqual(fingerprints,file_fingerprints(self.folder))
                self.fresh()
    def test_interruption_at_every_step_rolls_back_to_sqlite(self):
        for name in self.CHECKPOINTS:
            with self.subTest(checkpoint=name):
                fingerprints,_options=self.crash(name)
                pg_migration.recover()
                journal=pg_migration.rollback(conninfo=self.conninfo)
                self.assertEqual("rolled_back",journal["state"])
                self.assert_rolled_back(fingerprints)
                with common_db.connection() as con:self.assertEqual(3,con.execute("SELECT count(*) FROM Notes").fetchone()[0])
                self.fresh()
    def test_crash_while_confirming_or_rolling_back_is_finished_at_the_next_start(self):
        seed_install(self.folder)
        fingerprints=file_fingerprints(self.folder)
        self.mover().start(self.options())
        with self.assertRaises(SimulatedCrash):self.mover(checkpoint=crash_at("rollback:settings")).rollback()
        self.assertEqual("rolled_back",pg_migration.recover())
        self.assert_rolled_back(fingerprints)
        self.fresh()
        seed_install(self.folder)
        self.mover().start(self.options())
        with self.assertRaises(SimulatedCrash):self.mover(checkpoint=crash_at("confirm:archived")).confirm()
        self.assertEqual("confirmed",pg_migration.recover())
        self.assertEqual("confirmed",pg_migration.read_journal()["state"])
        self.assertFalse(os.path.isfile(os.path.join(self.folder,"Note_LOYA_V1.db")))
        self.assertTrue(os.path.isfile(os.path.join(self.folder,"Note_LOYA_V1.db.pre-postgres")))
    def test_changes_made_while_the_copy_ran_are_copied_at_the_switch(self):
        seed_install(self.folder)
        def change(name):
            if name!="step:verified":return
            with common_db.connection() as con:con.execute("INSERT INTO Notes(note_name,content) VALUES('Written meanwhile','x')")
            write_store(self.folder,"palette_recent.json",["changed"])
        journal=self.mover(checkpoint=change).start(self.options())
        journal=pg_migration.read_journal()
        self.assert_moved(journal)
        self.assertIn("Notes",journal["resync"]["tables"])
        self.assertIn("NoteTargets",journal["resync"]["tables"])
        self.assertTrue(journal["resync"]["stores"])
        self.assertEqual(4,self.target_count("Notes"))
        from Cores import doc_store
        self.assertEqual(["changed"],doc_store.read_json(os.path.join(self.folder,"palette_recent.json")))
        preview=pg_migration.rollback_preview(conninfo=self.conninfo)
        self.assertEqual([],preview["tables"])
        with common_db.connection() as con:con.execute("INSERT INTO Notes(note_name,content) VALUES('On PostgreSQL','x')")
        preview=pg_migration.rollback_preview(conninfo=self.conninfo)
        self.assertEqual("Notes",preview["tables"][0]["table"])
    def test_a_database_holding_other_data_is_refused(self):
        seed_install(self.folder,stores=False)
        con=self.target()
        try:
            pg_schema.migrate(con)
            con.execute("INSERT INTO Notes(note_name) VALUES('already here')")
            con.commit()
        finally:
            con.close()
        with self.assertRaises(pg_migration.MigrationRefused) as raised:self.mover().start(self.options())
        self.assertEqual("target_data",raised.exception.code)
        self.assertIsNone(pg_migration.read_journal())
        self.assertEqual(1,self.target_count("Notes"))
    def test_parked_rows_above_the_accepted_limit_stop_the_move(self):
        seed_install(self.folder)
        with self.assertRaises(pg_migration.MigrationError) as raised:self.mover().start({"password":BACKUP_PASSWORD,"parked_limit":0})
        self.assertEqual("parked_over_limit",raised.exception.code)
        self.assertEqual("failed",pg_migration.read_journal()["state"])
        self.assertEqual("sqlite",common_db.storage_engine())
        self.mover().resume({"parked_limit":self.options()["parked_limit"]})
        self.assert_moved(pg_migration.read_journal())
def _source_table_keys(path):
    con=pg_migration.open_source(path)
    try:return set(pg_migration.read_source_tables(con))
    finally:con.close()
def _postgres_tables(conninfo):
    con=db_dialect.connect_postgres(conninfo,pooled=False)
    try:return pg_migration.target_tables(con)
    finally:con.close()
class EmbeddedServerMoveTests(unittest.TestCase):
    def setUp(self):
        self.binaries=_postgres.binaries_folder()
        if not self.binaries or not db_dialect.psycopg_available():raise unittest.SkipTest("the embedded move needs PostgreSQL binaries (%s) and psycopg"%_postgres.BINARIES_VARIABLE)
        self.isolated=IsolatedData(engine="sqlite")
        self.folder=self.isolated.start()
        self._binaries_variable=os.environ.get(pg_runtime.BINARIES_VARIABLE)
        os.environ[pg_runtime.BINARIES_VARIABLE]=self.binaries
        pg_runtime.reset_state()
    def tearDown(self):
        pg_runtime.stop_for_app()
        pg_runtime.reset_state()
        if self._binaries_variable is None:os.environ.pop(pg_runtime.BINARIES_VARIABLE,None)
        else:os.environ[pg_runtime.BINARIES_VARIABLE]=self._binaries_variable
        common_db.set_postgres_dsn_provider(None)
        common_db.set_engine_override(None)
        pg_schema.forget()
        db_dialect.close_pool()
        pg_migration.release()
        self.isolated.stop()
    def test_move_into_the_embedded_server_switches_the_app_to_it(self):
        seed_install(self.folder)
        runtime=pg_runtime.PgRuntime(data_folder=self.folder,logs_folder=os.path.join(self.folder,"Logs"))
        options={"password":BACKUP_PASSWORD,"parked_limit":pg_migration.dry_run()["totals"]["parked"]}
        journal=pg_migration.Mover(backup=fake_backup(self.folder),runtime=runtime).start(options)
        self.assertEqual("awaiting_confirmation",journal["state"])
        self.assertTrue(pg_runtime.active())
        settings=pg_runtime.storage_settings()
        self.assertEqual("postgres",settings["engine"])
        self.assertTrue(settings["pg"]["driver_consent"])
        self.assertTrue(pg_runtime.postgres_configured())
        self.assertEqual("postgres",common_db.storage_engine())
        with common_db.connection() as con:self.assertEqual(3,con.execute("SELECT count(*) FROM Notes").fetchone()[0])
        status=pg_migration.status()
        self.assertTrue(status["server_running"])
        self.assertEqual("embedded",status["journal"]["mode"])
        journal=pg_migration.rollback()
        self.assertEqual("rolled_back",journal["state"])
        self.assertFalse(pg_runtime.active())
        self.assertEqual("sqlite",common_db.storage_engine())
if __name__=="__main__":unittest.main()
