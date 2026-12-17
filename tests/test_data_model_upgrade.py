import json,os,unittest,zipfile
from unittest import mock
from _isolate import IsolatedData
import _data_model_fixture as fixture
from Cores import backup_password,common_db,crypto_store,data_migration,db_driver,doc_store
from Cores.Update import backup_restore,health_check
from Cores.Services import security_service as security
from Cores.Services.profiles import migrate as profile_migrate
PIN="4821937650"
FAST_KDF={"name":"argon2id","m_kib":8192,"t":1,"p":1} if crypto_store.has_argon2() else {"name":"scrypt","n":2**14,"r":8,"p":1}
ENCRYPTION=db_driver.has_sqlcipher() and security._HAS_CRYPTO
class FakeKeyring:
    def __init__(self):self.store={}
    def get_password(self,service,user):return self.store.get((service,user))
    def set_password(self,service,user,value):self.store[(service,user)]=value
    def delete_password(self,service,user):self.store.pop((service,user),None)
class UpgradeCase(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        security.clear_session_pin();common_db.set_locked(False)
        self.keyring=FakeKeyring()
        self.patches=[mock.patch.object(backup_password,"_keyring",lambda:self.keyring),mock.patch.object(security,"_KDF",FAST_KDF)]
        real_wrap=crypto_store.wrap_dek
        self.patches.append(mock.patch.object(crypto_store,"wrap_dek",lambda dek,pin,kdf=None:real_wrap(dek,pin,kdf or FAST_KDF)))
        for patch in self.patches:patch.start()
    def tearDown(self):
        for patch in reversed(self.patches):patch.stop()
        security.clear_session_pin();common_db.set_locked(False)
        self.iso.stop()
    def build(self,version,legacy=True,encrypted=False):
        built=fixture.build(version,self.dir,legacy)
        if encrypted:
            ok,message=security.set_encryption(True,new_pin=PIN)
            self.assertTrue(ok,message)
            self.assertEqual("encrypted",db_driver.file_kind(common_db.db_path()))
        return built
    def legacy_targets_path(self):return os.path.join(self.dir,"Targes.json")
    def targets_path(self):return os.path.join(self.dir,"Targets.json")
    def assert_upgraded(self,encrypted):
        self.assertFalse(doc_store.exists(self.legacy_targets_path()))
        rows=doc_store.read_json(self.targets_path(),[])
        self.assertEqual(["Box one","Box two"],sorted(row["name"] for row in rows))
        self.assertTrue(all(profile_migrate.is_current(row) for row in rows))
        values=doc_store.read_json(os.path.join(self.dir,"target_values.json"),None)
        self.assertIsInstance(values,dict)
        self.assertTrue(all(isinstance(value,dict) and "priority" in value for value in values.values()))
        with common_db.connection() as con:
            notes=fixture.notes(con)
            self.assertIsNotNone(con.execute("SELECT applied_at FROM DataModelSteps WHERE step=?",(data_migration.STEP,)).fetchone())
        self.assertEqual(fixture.MODERN_NOTE,notes["Modern"])
        self.assertIn("cmdcard:",notes["Legacy commands"]);self.assertNotIn("&lt;C [",notes["Legacy commands"])
        self.assertNotIn("<head",notes["Qt export"].lower());self.assertIn("Qt body text",notes["Qt export"])
        if encrypted:self.assertFalse(os.path.exists(self.legacy_targets_path()))
    def upgrade(self,version,encrypted):
        self.build(version,encrypted=encrypted)
        pending=data_migration.status()
        self.assertEqual("pending",pending["state"])
        self.assertTrue(pending["pending"]["targets_file"]);self.assertEqual(2,pending["pending"]["notes_content"])
        result=data_migration.run_pending("test")
        self.assertEqual("done",result["state"],result);self.assertTrue(result["changed"])
        self.assert_upgraded(encrypted)
        copies=backup_restore.list_rollback_copies()
        self.assertEqual(1,len(copies))
        self.assertEqual("pin" if encrypted else "none",copies[0]["protect"])
        self.assertEqual("backups" if encrypted else "data",copies[0]["location"])
        self.assertEqual({"state":"done"},data_migration.run_pending("test"))
        self.assertEqual(1,len(backup_restore.list_rollback_copies()),"a second run makes no new copy")
        self.assertEqual("done",data_migration.status()["state"])
        return copies[0]
class PlainUpgradeTests(UpgradeCase):
    def test_upgrade_from_3_0_1(self):self.upgrade("3.0.1",False)
    def test_upgrade_from_3_1_0(self):self.upgrade("3.1.0",False)
    def test_plain_rollback_copy_holds_the_old_data_and_no_backup_folders(self):
        copy=self.upgrade("3.1.0",False)
        with zipfile.ZipFile(copy["path"]) as archive:names=archive.namelist()
        self.assertIn("Data/Targes.json",names);self.assertIn("Data/Note_LOYA_V1.db",names)
        self.assertFalse([name for name in names if name.startswith(("Data/_rollback/","Data/.data_migration/","Data/Backups/"))])
    def test_password_copy_when_a_backup_password_is_remembered(self):
        self.build("3.1.0")
        self.keyring.store[(backup_password._SERVICE,backup_password._user())]="Backup-Password-91"
        self.assertEqual("done",data_migration.run_pending("test")["state"])
        copies=backup_restore.list_rollback_copies()
        self.assertEqual(("password","backups"),(copies[0]["protect"],copies[0]["location"]))
    def test_nothing_to_do_records_the_step_without_a_copy(self):
        self.build("3.1.0",legacy=False)
        result=data_migration.run_pending("test")
        self.assertEqual(("done",False),(result["state"],result["changed"]))
        self.assertEqual([],backup_restore.list_rollback_copies())
    def test_interrupted_run_resumes_with_the_same_copy(self):
        self.build("3.0.1")
        real=data_migration._STAGE_FUNCTIONS["notes_content"]
        with mock.patch.dict(data_migration._STAGE_FUNCTIONS,{"notes_content":mock.Mock(side_effect=RuntimeError("power cut"))}):
            result=data_migration.run_pending("test")
        self.assertEqual("failed",result["state"]);self.assertIn("power cut",result["error"])
        journal=data_migration._read_state(data_migration.JOURNAL_NAME)
        self.assertEqual(["targets_file","targets_rows"],journal["done"])
        self.assertEqual("interrupted",data_migration.status()["state"])
        self.assertIs(real,data_migration._STAGE_FUNCTIONS["notes_content"])
        self.assertEqual("done",data_migration.run_pending("test")["state"])
        self.assertEqual(1,len(backup_restore.list_rollback_copies()))
        self.assert_upgraded(False)
        self.assertIsNone(data_migration._read_state(data_migration.JOURNAL_NAME))
    def test_three_failures_put_the_clean_up_on_hold(self):
        self.build("3.0.1")
        with mock.patch.dict(data_migration._STAGE_FUNCTIONS,{"targets_file":mock.Mock(side_effect=RuntimeError("bad disk"))}):
            for _ in range(data_migration.MAX_ATTEMPTS):self.assertEqual("failed",data_migration.run_pending("test")["state"])
            self.assertEqual("held",data_migration.run_pending("test")["state"])
        self.assertEqual("held",data_migration.status()["state"])
        self.assertEqual("done",data_migration.run_pending("settings",force=True)["state"])
        self.assert_upgraded(False)
    def test_rollback_restore_brings_the_old_shape_back_and_holds(self):
        copy=self.upgrade("3.0.1",False)
        ok,message=data_migration.restore_rollback(copy["name"])
        self.assertTrue(ok,message)
        self.assertTrue(os.path.isfile(self.legacy_targets_path()))
        with common_db.connection() as con:
            self.assertEqual(fixture.LEGACY_NOTE,fixture.notes(con)["Legacy commands"])
            self.assertIsNone(con.execute("SELECT 1 FROM DataModelSteps WHERE step=?",(data_migration.STEP,)).fetchone())
        self.assertEqual("held",data_migration.run_pending("startup")["state"])
        self.assertEqual("done",data_migration.run_pending("settings",force=True)["state"])
        self.assert_upgraded(False)
    def test_unknown_rollback_name_is_refused(self):
        self.assertEqual((False,"Rollback copy not found."),backup_restore.restore_rollback_copy("../settings.json"))
    def test_prune_keeps_the_newest(self):
        folder=backup_restore._private_folder(os.path.join(self.dir,backup_restore.ROLLBACK_PLAIN_FOLDER))
        for index in range(5):
            path=os.path.join(folder,f"Rollback_2026-12-0{index+1}_00-00-00.zip")
            with zipfile.ZipFile(path,"w") as archive:archive.writestr("Data/x.txt","x")
            os.utime(path,(1000+index,1000+index))
        removed=backup_restore.prune_rollback_copies(3)
        self.assertEqual(2,len(removed))
        self.assertEqual(["Rollback_2026-12-05_00-00-00.zip","Rollback_2026-12-04_00-00-00.zip","Rollback_2026-12-03_00-00-00.zip"],[row["name"] for row in backup_restore.list_rollback_copies()])
    def test_backups_and_restores_skip_the_rollback_and_journal_folders(self):
        self.assertTrue({"_rollback",".data_migration"}<=backup_restore._SKIP_BACKUP_TOP)
    def test_locked_database_waits(self):
        self.build("3.1.0")
        common_db.set_locked(True)
        self.assertEqual({"state":"locked"},data_migration.run_pending("test"))
        self.assertEqual("locked",data_migration.status()["state"])
class PreThreeZeroGateTests(UpgradeCase):
    def old_database(self,version):
        con=db_driver.connect(os.path.join(self.dir,f"old-{version}.db"))
        con.execute("CREATE TABLE SchemaMigrations(version INTEGER PRIMARY KEY,applied_at TEXT)")
        con.execute("CREATE TABLE AppDocs(name TEXT PRIMARY KEY,data TEXT NOT NULL)")
        con.execute(f"PRAGMA user_version={version}");con.commit()
        return con
    def test_pre_3_0_paths_run_only_for_older_databases(self):
        for version,expected in ((30,True),(common_db.FIRST_3X_SCHEMA_VERSION,False),(common_db.DB_SCHEMA_VERSION,False)):
            con=self.old_database(version)
            try:
                common_db.apply_migrations(con)
                columns={row[1] for row in con.execute("PRAGMA table_info(AppDocs)")}
                recorded={row[0] for row in con.execute("SELECT version FROM SchemaMigrations")}
                self.assertEqual(expected,"mtime" in columns,version)
                self.assertEqual(expected,23 in recorded,version)
            finally:con.close()
    def test_fixture_databases_keep_their_recorded_steps(self):
        for version in fixture.VERSIONS:
            built=fixture.load(version)
            self.assertTrue({23,24,25,26}<=set(built["migrations"]),version)
            self.assertTrue(any("CREATE TABLE AppDocs" in sql and "mtime" in sql for sql in built["schema"]),version)
class HealthCheckHookTests(UpgradeCase):
    def test_runs_only_in_the_app_process(self):
        self.build("3.1.0")
        with mock.patch.object(health_check,"_app_process",return_value=False):health_check.run_health_check(after_security=True)
        self.assertTrue(os.path.isfile(self.legacy_targets_path()),"tests, the launcher and the recovery console never migrate")
        with mock.patch.object(health_check,"_app_process",return_value=True):report=health_check.run_health_check(after_security=True)
        self.assertFalse(report.fatal,report.fatal_text())
        self.assertTrue([line for line in report.repairs if "4.0 shape" in line],report.repairs)
        self.assert_upgraded(False)
    def test_a_failure_is_a_warning_not_a_fatal_error(self):
        self.build("3.1.0")
        with mock.patch.object(health_check,"_app_process",return_value=True),mock.patch.dict(data_migration._STAGE_FUNCTIONS,{"notes_content":mock.Mock(side_effect=RuntimeError("disk full"))}):
            report=health_check.run_health_check(after_security=True)
        self.assertFalse(report.fatal)
        self.assertTrue([line for line in report.warnings if "disk full" in line],report.warnings)
    def test_targes_json_is_no_longer_copied_by_the_health_check(self):
        self.build("3.1.0")
        with mock.patch.object(health_check,"_app_process",return_value=False):health_check.run_health_check(after_security=True)
        self.assertFalse(os.path.isfile(self.targets_path()))
    def test_main_file_check(self):
        with mock.patch.dict("sys.modules",{"__main__":mock.Mock(__file__=os.path.join("x","LOYA_NG.py"))}):self.assertTrue(health_check._app_process())
        with mock.patch.dict("sys.modules",{"__main__":mock.Mock(__file__=os.path.join("x","RunLOYA.py"))}):self.assertFalse(health_check._app_process())
@unittest.skipUnless(ENCRYPTION,"sqlcipher3/cryptography not installed")
class EncryptedUpgradeTests(UpgradeCase):
    def test_upgrade_from_3_0_1_encrypted(self):self.upgrade("3.0.1",True)
    def test_upgrade_from_3_1_0_encrypted(self):self.upgrade("3.1.0",True)
    def test_old_name_lived_in_the_database_before(self):
        self.build("3.1.0",encrypted=True)
        self.assertFalse(os.path.exists(self.legacy_targets_path()))
        self.assertTrue(doc_store.exists(self.legacy_targets_path()))
    def test_encrypted_rollback_needs_the_password(self):
        copy=self.upgrade("3.1.0",True)
        ok,message=data_migration.restore_rollback(copy["name"])
        self.assertFalse(ok);self.assertIn("password",message.lower())
        ok,message=data_migration.restore_rollback(copy["name"],PIN)
        self.assertTrue(ok,message)
        self.assertTrue(doc_store.exists(self.legacy_targets_path()))
        self.assertEqual("held",data_migration.status()["state"])
        self.assertEqual("done",data_migration.run_pending("settings",force=True)["state"])
        self.assert_upgraded(True)
    def test_plain_copies_are_removed_once_encryption_is_on(self):
        fixture.build("3.1.0",self.dir)
        self.assertEqual("done",data_migration.run_pending("test")["state"])
        self.assertEqual("none",backup_restore.list_rollback_copies()[0]["protect"])
        ok,message=security.set_encryption(True,new_pin=PIN);self.assertTrue(ok,message)
        backup_restore.prune_rollback_copies()
        self.assertEqual([],backup_restore.list_rollback_copies())
if __name__=="__main__":unittest.main()
