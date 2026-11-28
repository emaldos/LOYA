import json,os,shutil,tempfile,unittest,zipfile
from unittest import mock
from _isolate import IsolatedData
import _postgres
from Cores import backup_password,common_db,crypto_store,db_dialect,db_driver,doc_store,loyabak,pg_migration,pg_runtime,pg_schema,secret_store,storage_migration
from Cores.Update import backup_restore
from Cores.Services import ext_agents_service,security_service,work_export
BACKUP_PASSWORD="test-backup-password-48"
ENCRYPTION_PIN="482193"
FAST_KDF={"name":"argon2id","m_kib":8192,"t":1,"p":1} if crypto_store.has_argon2() else {"name":"scrypt","n":2**14,"r":8,"p":1}
NOTE_MARKER="S48-NOTE-MARKER-test-7c1f"
STORE_MARKER="S48-TARGET-MARKER-test-a2b9"
STALE_MARKER="S48-STALE-FILE-test-0d3e"
API_KEY="sk-test-fake-s48-0123456789abcdef"
TARGET_ID="aaaa000011112222"
TARGETS=[{"id":TARGET_ID,"name":"web01","status":"live","values":{"IP":"10.0.0.5","Password":STORE_MARKER}}]
TAG_COLORS={"web":{"tag":"web","color":"#ff0000"}}
NEED_SQLCIPHER=db_driver.has_sqlcipher() and security_service._HAS_CRYPTO
class SimulatedCrash(BaseException):pass
def read_bytes(path):
    with open(path,"rb") as handle:return handle.read()
def files_containing(folder,needles):
    hits=[]
    for current,_folders,files in os.walk(folder):
        for name in files:
            path=os.path.join(current,name)
            try:data=read_bytes(path)
            except OSError:continue
            for needle in needles:
                if needle.encode("utf-8") in data:hits.append((os.path.relpath(path,folder),needle))
    return hits
class EngineCase(unittest.TestCase):
    engine="postgres"
    def setUp(self):
        self.isolated=None
        self.start_engine(self.engine)
        self.out=tempfile.mkdtemp(prefix="loya_s48_")
        real_wrap=crypto_store.wrap_dek
        self._wrap=mock.patch.object(crypto_store,"wrap_dek",lambda dek,pin,kdf=None:real_wrap(dek,pin,kdf or FAST_KDF))
        self._wrap.start()
        self._keyring=mock.patch.object(backup_password,"_keyring",lambda:None)
        self._keyring.start()
        self._kdf=security_service._KDF
        security_service._KDF=FAST_KDF
    def tearDown(self):
        self._wrap.stop()
        self._keyring.stop()
        security_service._KDF=self._kdf
        self.stop_engine()
        shutil.rmtree(self.out,ignore_errors=True)
    def start_engine(self,engine,storage=None):
        self.isolated=IsolatedData(engine=engine)
        try:
            self.folder=self.isolated.start()
        except unittest.SkipTest:
            self.isolated=None
            raise
        security_service.clear_session_pin()
        common_db.set_locked(False)
        self.write_settings({"storage":storage if storage is not None else ({"engine":"postgres","pg":{"driver_consent":True}} if engine=="postgres" else {}),"appearance":{"theme":"dark"}})
    def stop_engine(self):
        security_service.clear_session_pin()
        common_db.set_locked(False)
        common_db.set_engine_override(None)
        pg_schema.forget()
        db_dialect.close_pool()
        pg_migration.release()
        if self.isolated is not None:self.isolated.stop()
        self.isolated=None
    def switch_engine(self,engine,storage=None):
        self.stop_engine()
        self.start_engine(engine,storage)
    def path(self,*parts):
        return os.path.join(self.folder,*parts)
    def write_settings(self,document):
        with open(self.path("settings.json"),"w",encoding="utf-8") as handle:json.dump(document,handle)
    def read_settings(self):
        with open(self.path("settings.json"),"r",encoding="utf-8") as handle:return json.load(handle)
    def seed(self):
        with common_db.connection() as con:
            common_db.ensure_schema(con)
            con.execute("INSERT INTO Notes(note_name,content) VALUES(?,?)",("Recon",NOTE_MARKER))
            con.execute("INSERT INTO Commands(note_name,command) VALUES('Recon','nmap 10.0.0.5')")
        self.assertTrue(doc_store.write_json(self.path("Targets.json"),TARGETS))
        self.assertTrue(doc_store.write_json(self.path("tag_colors.json"),TAG_COLORS))
    def notes(self):
        with common_db.connection() as con:return [row[0] for row in con.execute("SELECT content FROM Notes ORDER BY id").fetchall()]
    def backup(self):
        return backup_restore.create_data_backup(out_dir=self.out,password=BACKUP_PASSWORD)
    def open_backup(self,path):
        header=loyabak.read_header(path)
        key=crypto_store.unwrap(BACKUP_PASSWORD,header["keyfile"])
        target=os.path.join(self.out,"opened.zip")
        try:loyabak.decrypt_to(path,target,key)
        finally:key.wipe()
        return header,zipfile.ZipFile(target)
    def scratch_database(self):
        return db_dialect.connect_postgres(self.isolated.postgres.conninfo,pooled=False)
    def scratch_count(self,table):
        con=self.scratch_database()
        try:return con.execute("SELECT count(*) FROM %s"%table).fetchone()[0]
        finally:con.close()
class PostgresBackupTests(EngineCase):
    def test_backup_is_an_encrypted_sqlite_snapshot_with_the_stores_as_files(self):
        self.seed()
        with open(self.path("Targets.json"),"w",encoding="utf-8") as handle:handle.write(json.dumps([{"id":"stale","name":STALE_MARKER}]))
        with open(self.path("pg_migration.json"),"w",encoding="utf-8") as handle:handle.write('{"state":"confirmed"}')
        os.makedirs(self.path("pg"),exist_ok=True)
        with open(self.path("pg","auth"),"w",encoding="utf-8") as handle:handle.write("test-server-password")
        out=self.backup()
        raw=read_bytes(out)
        for needle in (NOTE_MARKER,STORE_MARKER,STALE_MARKER,BACKUP_PASSWORD):self.assertNotIn(needle.encode("utf-8"),raw)
        header,archive=self.open_backup(out)
        with archive:
            self.assertEqual(("postgres","password","data"),(header["engine"],header["protect"],header["kind"]))
            names=set(archive.namelist())
            for name in ("Data/Note_LOYA_V1.db","Data/Targets.json","Data/tag_colors.json","Data/settings.json"):self.assertIn(name,names)
            self.assertFalse(any(name.startswith("Data/pg/") for name in names),names)
            self.assertNotIn("Data/pg_migration.json",names)
            self.assertEqual(TARGETS,json.loads(archive.read("Data/Targets.json").decode("utf-8")))
            settings=json.loads(archive.read("Data/settings.json").decode("utf-8"))
            self.assertNotIn("engine",settings["storage"])
            self.assertEqual("dark",settings["appearance"]["theme"])
            database=os.path.join(self.out,"snapshot.db")
            with open(database,"wb") as handle:handle.write(archive.read("Data/Note_LOYA_V1.db"))
        con=db_driver.connect(database)
        try:
            self.assertEqual("plain",db_driver.file_kind(database))
            self.assertEqual(common_db.DB_SCHEMA_VERSION,con.execute("PRAGMA user_version").fetchone()[0])
            self.assertEqual([("Recon",NOTE_MARKER)],[tuple(row) for row in con.execute("SELECT note_name,content FROM Notes").fetchall()])
            self.assertEqual(1,con.execute("SELECT count(*) FROM Commands").fetchone()[0])
            self.assertEqual(0,con.execute("SELECT count(*) FROM AppDocs").fetchone()[0])
            self.assertFalse(con.execute("SELECT 1 FROM sqlite_master WHERE name='migration_orphans'").fetchone())
        finally:
            con.close()
    def test_snapshot_keeps_ids_order_and_sequences(self):
        self.seed()
        with common_db.connection() as con:
            for index in range(3):con.execute("INSERT INTO Notes(note_name,content) VALUES(?,?)",("n%d"%index,"x"))
            con.execute("DELETE FROM Notes WHERE note_name='n2'")
        database=os.path.join(self.out,"copy.db")
        report=pg_migration.export_to_sqlite(database,os.path.join(self.out,"stores"))
        self.assertEqual(3,report["tables"]["Notes"]["rows"])
        self.assertEqual(4,report["sequences"]["Notes"])
        con=db_driver.connect(database)
        try:
            self.assertEqual([1,2,3],[row[0] for row in con.execute("SELECT id FROM Notes ORDER BY rowid").fetchall()])
            con.execute("INSERT INTO Notes(note_name) VALUES('next')")
            self.assertEqual(5,con.execute("SELECT max(id) FROM Notes").fetchone()[0])
        finally:
            con.close()
    def test_postgres_backup_restores_into_a_sqlite_install(self):
        self.seed()
        out=self.backup()
        self.switch_engine("sqlite")
        ok,message=backup_restore.restore_data_backup(out,mode="replace",password=BACKUP_PASSWORD)
        self.assertTrue(ok,message)
        self.assertEqual("sqlite",common_db.storage_engine())
        self.assertNotIn("engine",self.read_settings().get("storage") or {})
        self.assertEqual([NOTE_MARKER],self.notes())
        with open(self.path("Targets.json"),"r",encoding="utf-8") as handle:self.assertEqual(TARGETS,json.load(handle))
    def test_replace_restore_into_postgres_keeps_live_storage_journal_audit_and_data_pg(self):
        self.seed()
        out=self.backup()
        with common_db.connection() as con:
            con.execute("UPDATE Notes SET content='changed'")
            con.execute("INSERT INTO Notes(note_name,content) VALUES('later','later')")
        doc_store.write_json(self.path("Targets.json"),[])
        doc_store.write_json(self.path("palette_recent.json"),["kept live"])
        live_journal='{"state":"confirmed","id":"live-journal"}'
        with open(self.path("pg_migration.json"),"w",encoding="utf-8") as handle:handle.write(live_journal)
        os.makedirs(self.path("pg"),exist_ok=True)
        with open(self.path("pg","auth"),"w",encoding="utf-8") as handle:handle.write("test-live-password")
        settings=self.read_settings()
        settings["storage"]["moved_at"]="live-move"
        self.write_settings(settings)
        security_service.log_audit_event("lock","test live entry",True)
        ok,message=backup_restore.restore_data_backup(out,mode="replace",password=BACKUP_PASSWORD)
        self.assertTrue(ok,message)
        self.assertEqual("postgres",common_db.storage_engine())
        self.assertEqual([NOTE_MARKER],self.notes())
        self.assertEqual(TARGETS,doc_store.read_json(self.path("Targets.json")))
        self.assertEqual(TAG_COLORS,doc_store.read_json(self.path("tag_colors.json")))
        self.assertEqual(["kept live"],doc_store.read_json(self.path("palette_recent.json")))
        self.assertEqual(live_journal,read_bytes(self.path("pg_migration.json")).decode("utf-8"))
        self.assertEqual("test-live-password",read_bytes(self.path("pg","auth")).decode("utf-8"))
        self.assertEqual("live-move",self.read_settings()["storage"]["moved_at"])
        self.assertEqual("postgres",self.read_settings()["storage"]["engine"])
        events=[(entry["event"],entry.get("detail","")) for entry in security_service.list_audit_events(50)]
        self.assertIn(("lock","test live entry"),events)
        self.assertTrue(any(event=="backup_restored" for event,_detail in events))
        self.assertFalse(os.path.exists(self.path("Note_LOYA_V1.db")))
        self.assertFalse(os.path.exists(self.path("tag_colors.json")))
        with common_db.connection() as con:
            self.assertGreater(db_dialect.insert_returning_id(con,"INSERT INTO Notes(note_name,content) VALUES(?,?)",("after","x")),1)
    def test_failed_replace_restore_leaves_postgres_as_it_was(self):
        self.seed()
        out=self.backup()
        with common_db.connection() as con:con.execute("UPDATE Notes SET content='changed'")
        doc_store.write_json(self.path("Targets.json"),[])
        original=pg_migration.copy_table
        def failing(con,source,plan,key,*arguments,**keywords):
            if key=="notetargets":raise RuntimeError("simulated failure halfway")
            return original(con,source,plan,key,*arguments,**keywords)
        with mock.patch.object(pg_migration,"copy_table",failing):
            ok,message=backup_restore.restore_data_backup(out,mode="replace",password=BACKUP_PASSWORD)
        self.assertFalse(ok)
        self.assertIn("simulated failure halfway",message)
        self.assertEqual(["changed"],self.notes())
        self.assertEqual([],doc_store.read_json(self.path("Targets.json")))
        self.assertEqual(1,self.scratch_count("commands"))
    def test_merge_restore_into_postgres_adds_only_what_is_missing(self):
        self.seed()
        out=self.backup()
        with common_db.connection() as con:con.execute("UPDATE Notes SET content='live'")
        self.assertTrue(doc_store.remove(self.path("tag_colors.json")))
        doc_store.write_json(self.path("Targets.json"),[{"id":"bbbb000011112222","name":"live target","status":"not_used","values":{}}])
        ok,message=backup_restore.restore_data_backup(out,mode="merge",password=BACKUP_PASSWORD)
        self.assertTrue(ok,message)
        self.assertEqual(["live"],self.notes())
        self.assertEqual(TAG_COLORS,doc_store.read_json(self.path("tag_colors.json")))
        self.assertEqual(["live target"],[item["name"] for item in doc_store.read_json(self.path("Targets.json"))])
    def test_backup_entries_for_data_pg_and_the_journal_are_never_restored(self):
        self.seed()
        archive=os.path.join(self.out,"Backup_old.zip")
        with zipfile.ZipFile(archive,"w") as handle:
            handle.writestr("Data/pg/auth","test-evil-password")
            handle.writestr("Data/pg_migration.json",'{"state":"awaiting_confirmation"}')
            handle.writestr("Data/Note_LOYA_V1.db.pre-postgres","old archive")
            handle.writestr("Data/settings.json",json.dumps({"storage":{"engine":"sqlite"},"appearance":{"theme":"light"}}))
        ok,message=backup_restore.restore_data_backup(archive,mode="replace")
        self.assertTrue(ok,message)
        self.assertFalse(os.path.exists(self.path("pg","auth")))
        self.assertFalse(os.path.exists(self.path("pg_migration.json")))
        self.assertFalse(os.path.exists(self.path("Note_LOYA_V1.db.pre-postgres")))
        settings=self.read_settings()
        self.assertEqual("postgres",settings["storage"]["engine"])
        self.assertEqual("light",settings["appearance"]["theme"])
        self.assertEqual([NOTE_MARKER],self.notes())
    def test_work_export_reads_postgres(self):
        self.seed()
        target=os.path.join(self.out,"work.zip")
        counts,entries=work_export.build_zip(target)
        self.assertEqual(1,counts["notes"])
        self.assertEqual(1,counts["targets"])
        with zipfile.ZipFile(target) as archive:
            database=os.path.join(self.out,"content.db")
            with open(database,"wb") as handle:handle.write(archive.read("content.db"))
            self.assertEqual(TARGETS,json.loads(archive.read("docs/Targets.json").decode("utf-8")))
        con=db_driver.connect(database)
        try:self.assertEqual([NOTE_MARKER],[row[0] for row in con.execute("SELECT content FROM Notes").fetchall()])
        finally:con.close()
    def test_lock_closes_the_connection_pool(self):
        self.seed()
        ok,message=security_service.set_app_lock(True,new_pin="4821")
        self.assertTrue(ok,message)
        with common_db.connection() as con:con.execute("SELECT 1").fetchone()
        self.assertGreater(db_dialect.pool_idle_count(),0)
        self.assertTrue(security_service.lock_now("test"))
        self.assertEqual(0,db_dialect.pool_idle_count())
        self.assertTrue(common_db.is_locked())
        ok,message=security_service.unlock("4821")
        self.assertTrue(ok,message)
        self.assertEqual([NOTE_MARKER],self.notes())
    def test_api_keys_never_reach_the_data_folder_or_the_cluster(self):
        self.seed()
        self.assertFalse(secret_store.available())
        self.assertFalse(secret_store.put("ext_agent:claude",API_KEY))
        with mock.patch.object(ext_agents_service,"_keyring",lambda:None):ext_agents_service.set_api_key("claude",API_KEY)
        self.assertEqual("session",ext_agents_service._cfg("claude").get("key_store"))
        try:
            con=self.scratch_database()
            try:
                con.execute("CHECKPOINT")
                con.commit()
            finally:
                con.close()
            folders=[self.folder]
            server=_postgres._STATE.get("server")
            if server is not None:folders.append(server.data)
            for folder in folders:self.assertEqual([],files_containing(folder,[API_KEY]),folder)
            if server is not None:self.assertTrue(files_containing(server.data,[NOTE_MARKER]),"option B keeps content in plain PostgreSQL files: only the encrypted mode protects it")
        finally:
            ext_agents_service.clear_api_key("claude")
@unittest.skipUnless(NEED_SQLCIPHER,"sqlcipher3 or cryptography not installed")
class PostgresEncryptionTests(EngineCase):
    def test_turning_encryption_on_copies_the_data_back_and_empties_postgres(self):
        self.seed()
        with open(self.path("Targets.json"),"w",encoding="utf-8") as handle:handle.write(json.dumps([{"id":"stale","name":STALE_MARKER}]))
        ok,message=security_service.set_encryption(True,new_pin=ENCRYPTION_PIN)
        self.assertTrue(ok,message)
        self.assertIn("copied back from PostgreSQL",message)
        self.assertEqual("sqlite",common_db.storage_engine())
        self.assertEqual("encrypted",db_driver.file_kind(common_db.db_path()))
        self.assertEqual([NOTE_MARKER],self.notes())
        self.assertEqual(TARGETS,doc_store.read_json(self.path("Targets.json")))
        self.assertEqual(0,self.scratch_count("notes"))
        self.assertEqual(0,self.scratch_count("targets"))
        self.assertNotIn("engine",self.read_settings()["storage"])
        self.assertIsNone(pg_migration.read_journal())
        self.assertFalse(os.path.isdir(pg_migration.return_folder()))
        self.assertEqual([],files_containing(self.folder,[NOTE_MARKER,STORE_MARKER,STALE_MARKER]))
        self.assertTrue(security_service.lock_now("test"))
        self.assertEqual(0,db_dialect.pool_idle_count())
        self.assertIsNone(common_db.session_key())
        self.assertEqual([],files_containing(self.folder,[NOTE_MARKER,STORE_MARKER]))
        ok,message=security_service.unlock(ENCRYPTION_PIN)
        self.assertTrue(ok,message)
        self.assertEqual([NOTE_MARKER],self.notes())
        self.assertEqual("",pg_migration.encryption_block_message())
    def test_a_failed_encryption_puts_postgres_back_as_it_was(self):
        self.seed()
        stale=json.dumps([{"id":"stale","name":STALE_MARKER}])
        with open(self.path("Targets.json"),"w",encoding="utf-8") as handle:handle.write(stale)
        settings=self.read_settings()
        with mock.patch.object(storage_migration,"enable",side_effect=storage_migration.MigrationError("simulated enable failure")):
            ok,message=security_service.set_encryption(True,new_pin=ENCRYPTION_PIN)
        self.assertFalse(ok)
        self.assertIn("simulated enable failure",message)
        self.assertEqual("postgres",common_db.storage_engine())
        self.assertEqual(settings["storage"],self.read_settings()["storage"])
        self.assertFalse(os.path.exists(common_db.db_path()))
        self.assertEqual(stale,read_bytes(self.path("Targets.json")).decode("utf-8"))
        self.assertIsNone(pg_migration.read_journal())
        self.assertFalse(os.path.isdir(pg_migration.return_folder()))
        self.assertEqual([NOTE_MARKER],self.notes())
        self.assertEqual(TARGETS,doc_store.read_json(self.path("Targets.json")))
    def test_a_crash_while_copying_back_is_undone_at_the_next_start(self):
        self.seed()
        settings=self.read_settings()
        for point in ("settings","after_settings"):
            if point=="settings":patcher=mock.patch.object(pg_migration,"update_storage",side_effect=SimulatedCrash(point))
            else:patcher=mock.patch.object(pg_migration.db_dialect,"close_pool",side_effect=SimulatedCrash(point))
            with patcher:
                with self.assertRaises(SimulatedCrash):security_service.set_encryption(True,new_pin=ENCRYPTION_PIN)
            self.assertTrue(pg_migration.read_journal()["returning"])
            self.assertIn("did not finish",pg_migration.encryption_block_message())
            common_db.set_engine_override(db_dialect.POSTGRES)
            self.assertEqual("return_undone",pg_migration.recover())
            self.assertIsNone(pg_migration.read_journal())
            self.assertEqual(settings["storage"],self.read_settings()["storage"])
            self.assertFalse(os.path.exists(common_db.db_path()))
            self.assertEqual("postgres",common_db.storage_engine())
            self.assertEqual([NOTE_MARKER],self.notes())
            self.assertFalse(common_db.encryption_configured())
            security_service.reset_pin()
    def test_encryption_is_refused_while_postgres_is_selected_but_not_running(self):
        self.seed()
        common_db.set_engine_override(db_dialect.SQLITE)
        ok,message=security_service.set_encryption(True,new_pin=ENCRYPTION_PIN)
        self.assertFalse(ok)
        self.assertIn("not running in this session",message)
        self.assertFalse(common_db.encryption_configured())
    def test_an_unconfirmed_move_must_be_confirmed_or_rolled_back_first(self):
        self.seed()
        with open(self.path("pg_migration.json"),"w",encoding="utf-8") as handle:json.dump({"v":1,"id":"0123456789abcdef","state":"awaiting_confirmation","step":"switched"},handle)
        ok,message=security_service.set_encryption(True,new_pin=ENCRYPTION_PIN)
        self.assertFalse(ok)
        self.assertIn("Roll the move back",message)
class SqliteToPostgresRestoreTests(EngineCase):
    engine="sqlite"
    def test_a_sqlite_backup_restores_into_postgres(self):
        self.seed()
        out=self.backup()
        self.switch_engine("postgres")
        ok,message=backup_restore.restore_data_backup(out,mode="replace",password=BACKUP_PASSWORD)
        self.assertTrue(ok,message)
        self.assertEqual("postgres",common_db.storage_engine())
        self.assertEqual([NOTE_MARKER],self.notes())
        self.assertEqual(TARGETS,doc_store.read_json(self.path("Targets.json")))
        self.assertEqual(TAG_COLORS,doc_store.read_json(self.path("tag_colors.json")))
        self.assertFalse(os.path.exists(self.path("Note_LOYA_V1.db")))
    def test_an_old_plain_zip_with_an_older_schema_restores_into_postgres(self):
        self.seed()
        con=db_driver.connect(common_db.db_path())
        try:
            con.execute("DROP TABLE IF EXISTS NoteTargets")
            con.execute("PRAGMA user_version=29")
            con.commit()
        finally:
            con.close()
        archive=os.path.join(self.out,"Backup_1.0.4.zip")
        with zipfile.ZipFile(archive,"w") as handle:
            handle.write(common_db.db_path(),"Data/Note_LOYA_V1.db")
            handle.write(self.path("Targets.json"),"Data/Targets.json")
        self.switch_engine("postgres")
        ok,message=backup_restore.restore_data_backup(archive,mode="replace")
        self.assertTrue(ok,message)
        self.assertIn(backup_restore.LEGACY_PLAIN_WARNING,message)
        self.assertEqual([NOTE_MARKER],self.notes())
        self.assertEqual(TARGETS,doc_store.read_json(self.path("Targets.json")))
        self.assertEqual(0,self.scratch_count("notetargets"))
@unittest.skipUnless(NEED_SQLCIPHER,"sqlcipher3 or cryptography not installed")
class EmbeddedEncryptionTests(unittest.TestCase):
    def setUp(self):
        self.binaries=_postgres.binaries_folder()
        if not self.binaries or not db_dialect.psycopg_available():raise unittest.SkipTest("the embedded server test needs PostgreSQL binaries (%s) and psycopg"%_postgres.BINARIES_VARIABLE)
        self.isolated=IsolatedData(engine="sqlite")
        self.folder=self.isolated.start()
        self.logs=tempfile.mkdtemp(prefix="loya_s48_logs_")
        self._binaries_variable=os.environ.get(pg_runtime.BINARIES_VARIABLE)
        os.environ[pg_runtime.BINARIES_VARIABLE]=self.binaries
        pg_runtime.reset_state()
        self._kdf=security_service._KDF
        security_service._KDF=FAST_KDF
        security_service.clear_session_pin()
        common_db.set_locked(False)
    def tearDown(self):
        pg_runtime.stop_for_app()
        pg_runtime.reset_state()
        if self._binaries_variable is None:os.environ.pop(pg_runtime.BINARIES_VARIABLE,None)
        else:os.environ[pg_runtime.BINARIES_VARIABLE]=self._binaries_variable
        security_service.clear_session_pin()
        common_db.set_locked(False)
        security_service._KDF=self._kdf
        common_db.set_postgres_dsn_provider(None)
        common_db.set_engine_override(None)
        pg_schema.forget()
        db_dialect.close_pool()
        pg_migration.release()
        self.isolated.stop()
        shutil.rmtree(self.logs,ignore_errors=True)
    def test_turning_encryption_on_removes_the_embedded_cluster_and_every_plaintext_copy(self):
        with common_db.connection() as con:
            common_db.ensure_schema(con)
            con.execute("INSERT INTO Notes(note_name,content) VALUES(?,?)",("Recon",NOTE_MARKER))
        with open(os.path.join(self.folder,"Targets.json"),"w",encoding="utf-8") as handle:json.dump(TARGETS,handle)
        def fake_backup(password):
            path=os.path.join(self.folder,"Backups","pre-postgres-test.loyabak")
            os.makedirs(os.path.dirname(path),exist_ok=True)
            with open(path,"wb") as handle:handle.write(b"backup")
            return path
        runtime=pg_runtime.PgRuntime(data_folder=self.folder,logs_folder=self.logs)
        options={"password":BACKUP_PASSWORD,"parked_limit":pg_migration.dry_run()["totals"]["parked"]}
        journal=pg_migration.Mover(backup=fake_backup,runtime=runtime).start(options)
        self.assertEqual("awaiting_confirmation",journal["state"])
        self.assertEqual("confirmed",pg_migration.confirm()["state"])
        self.assertTrue(os.path.isfile(os.path.join(self.folder,"Note_LOYA_V1.db.pre-postgres")))
        with common_db.connection() as con:self.assertEqual(1,con.execute("SELECT count(*) FROM Notes").fetchone()[0])
        ok,message=security_service.set_encryption(True,new_pin=ENCRYPTION_PIN)
        self.assertTrue(ok,message)
        self.assertFalse(pg_runtime.active())
        self.assertFalse(os.path.isdir(os.path.join(self.folder,"pg")))
        self.assertFalse(os.path.exists(os.path.join(self.folder,"Note_LOYA_V1.db.pre-postgres")))
        self.assertFalse(os.path.isdir(os.path.join(self.folder,"pre-postgres-stores")))
        self.assertEqual("encrypted",db_driver.file_kind(common_db.db_path()))
        self.assertEqual([],files_containing(self.folder,[NOTE_MARKER,STORE_MARKER]))
        with common_db.connection() as con:self.assertEqual([NOTE_MARKER],[row[0] for row in con.execute("SELECT content FROM Notes").fetchall()])
        self.assertEqual(TARGETS,doc_store.read_json(os.path.join(self.folder,"Targets.json")))
        self.assertIsNone(pg_migration.read_journal())
        self.assertEqual("",pg_migration.encryption_block_message())
if __name__=="__main__":unittest.main()
