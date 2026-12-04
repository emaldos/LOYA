import json,os,shutil,tempfile,unittest
from unittest import mock
from _isolate import IsolatedData
from Cores import common_db,crypto_store,db_driver,settings_lock
from Cores.Update import backup_restore
from Cores.Services import security_service as security
from Cores.Services import terminal_service as terminal
SECRET="Wint3r-Harbor-9931"
BACKUP_PASSWORD="test-backup-pw"
ENCRYPTION_PIN="4821937650"
FAST_KDF={"name":"argon2id","m_kib":8192,"t":1,"p":1} if crypto_store.has_argon2() else {"name":"scrypt","n":2**14,"r":8,"p":1}
class SafetyCase(unittest.TestCase):
    def setUp(self):
        self.saved_kdf=security._KDF
        security._KDF=FAST_KDF
        self.backups=tempfile.mkdtemp(prefix="loya_bk_")
        self.isolated=IsolatedData()
        self.folder=self.isolated.start()
        security.clear_session_pin()
        common_db.set_locked(False)
        with common_db.connection() as connection:
            common_db.ensure_schema(connection)
            connection.execute("INSERT INTO Notes(note_name,content) VALUES('n1','body')")
        self.secrets=mock.patch.object(terminal,"known_secret_values",return_value=[SECRET])
        self.secrets.start()
    def tearDown(self):
        self.secrets.stop()
        security.clear_session_pin()
        common_db.set_locked(False)
        security._KDF=self.saved_kdf
        self.isolated.stop()
        shutil.rmtree(self.backups,ignore_errors=True)
    def path(self,*parts):return os.path.join(self.folder,*parts)
    def settings(self):return settings_lock.load_json(self.path("settings.json"),{})
    def set_settings(self,**values):settings_lock.update_json(self.path("settings.json"),lambda data:data.update(values))
    def audit_text(self):
        with open(self.path("security_audit.jsonl"),encoding="utf-8") as audit_file:return audit_file.read()
    def notes(self):
        with common_db.connection() as connection:return connection.execute("SELECT COUNT(*) FROM Notes").fetchone()[0]
    def backup(self):return backup_restore.create_data_backup(out_dir=self.backups,password=BACKUP_PASSWORD)
class VerifyBackupTests(SafetyCase):
    def test_a_good_backup_passes_and_the_check_is_audited(self):
        result=backup_restore.verify_data_backup(self.backup(),password=BACKUP_PASSWORD)
        self.assertTrue(result["ok"],result)
        self.assertEqual(("ok","password"),(result["database"],result["protect"]))
        self.assertGreater(result["files"],0)
        self.assertTrue(any(event["event"]=="backup_verified" and event["success"] for event in security.list_audit_events(20)))
    def test_wrong_password_and_missing_file(self):
        out=self.backup()
        result=backup_restore.verify_data_backup(out,password="wrong-password")
        self.assertFalse(result["ok"])
        self.assertIn("Wrong password.",result["problems"])
        self.assertFalse(backup_restore.verify_data_backup(out+".missing")["ok"])
    def test_a_damaged_backup_fails(self):
        out=self.backup()
        with open(out,"r+b") as handle:
            handle.seek(os.path.getsize(out)//2)
            byte=handle.read(1);handle.seek(-1,1);handle.write(bytes([byte[0]^0xFF]))
        result=backup_restore.verify_data_backup(out,password=BACKUP_PASSWORD)
        self.assertFalse(result["ok"])
        self.assertTrue(result["problems"])
    def test_verify_writes_nothing_into_data(self):
        out=self.backup()
        before=sorted(name for name in os.listdir(self.folder) if name!="security_audit.jsonl")
        backup_restore.verify_data_backup(out,password=BACKUP_PASSWORD)
        self.assertEqual(before,sorted(name for name in os.listdir(self.folder) if name!="security_audit.jsonl"))
    @unittest.skipUnless(db_driver.has_sqlcipher(),"sqlcipher3 not installed")
    def test_an_encrypted_backup_opens_its_database_with_the_pin(self):
        succeeded,message=security.set_encryption(True,new_pin=ENCRYPTION_PIN)
        self.assertTrue(succeeded,message)
        out=backup_restore.create_data_backup(out_dir=self.backups)
        self.assertIn("Enter your password",backup_restore.verify_data_backup(out)["problems"][0])
        result=backup_restore.verify_data_backup(out,pin=ENCRYPTION_PIN)
        self.assertTrue(result["ok"],result)
        self.assertEqual(("ok","pin","ok"),(result["database"],result["protect"],result["key_file"]))
class SettingsBlockTests(SafetyCase):
    def test_replace_keeps_the_live_security_block(self):
        self.set_settings(security={"audit_expiry":{"enabled":True,"amount":5,"unit":"days"},"failed_attempts":0},marker="from backup")
        out=self.backup()
        self.set_settings(security={"audit_expiry":{"enabled":True,"amount":30,"unit":"days"},"failed_attempts":2},marker="live")
        ok,message=backup_restore.restore_data_backup(out,mode="replace",password=BACKUP_PASSWORD)
        self.assertTrue(ok,message)
        settings=self.settings()
        self.assertEqual("from backup",settings["marker"])
        self.assertEqual(30,settings["security"]["audit_expiry"]["amount"])
        self.assertEqual(2,settings["security"]["failed_attempts"])
    def test_a_backup_security_block_is_dropped_when_the_live_file_has_none(self):
        self.set_settings(security={"app_lock_enabled":True},marker="from backup")
        out=self.backup()
        with open(self.path("settings.json"),"w",encoding="utf-8") as handle:json.dump({"marker":"live"},handle)
        ok,message=backup_restore.restore_data_backup(out,mode="replace",password=BACKUP_PASSWORD)
        self.assertTrue(ok,message)
        self.assertNotIn("security",self.settings())
class AtomicRestoreTests(SafetyCase):
    def snapshot(self):
        found={}
        for base,_dirs,files in os.walk(self.folder):
            if "Backups" in os.path.relpath(base,self.folder).split(os.sep):continue
            for name in files:
                if name.endswith((".db-wal",".db-shm")):continue
                with open(os.path.join(base,name),"rb") as handle:found[os.path.relpath(os.path.join(base,name),self.folder)]=handle.read()
        return found
    def test_a_failure_halfway_puts_data_back(self):
        os.makedirs(self.path("Profiles","p1"),exist_ok=True)
        with open(self.path("Profiles","p1","Targets.json"),"w",encoding="utf-8") as handle:handle.write("[\"backup\"]")
        security.log_audit_event("lock","before backup",True)
        out=self.backup()
        with common_db.connection() as connection:connection.execute("INSERT INTO Notes(note_name,content) VALUES('n2','after')")
        with open(self.path("Profiles","p1","Targets.json"),"w",encoding="utf-8") as handle:handle.write("[\"live\"]")
        shutil.rmtree(self.path("Profiles","p1"))
        security.log_audit_event("lock","after backup",True)
        before=self.snapshot()
        real=backup_restore._copy_into_place
        calls=[]
        def failing(source,target):
            calls.append(target)
            if len(calls)==2:raise OSError("disk full")
            return real(source,target)
        with mock.patch.object(backup_restore,"_copy_into_place",side_effect=failing):
            ok,message=backup_restore.restore_data_backup(out,mode="replace",password=BACKUP_PASSWORD)
        self.assertFalse(ok)
        self.assertIn("put back as it was",message)
        after=self.snapshot()
        audit_before=before.pop("security_audit.jsonl")
        self.assertTrue(after.pop("security_audit.jsonl").startswith(audit_before))
        self.assertEqual(before,{name:data for name,data in after.items() if name in before})
        self.assertEqual(sorted(before),sorted(after))
        self.assertFalse(os.path.exists(self.path("Profiles","p1")))
        self.assertFalse(os.path.exists(self.path(backup_restore.RESTORE_JOURNAL_DIR)))
        self.assertEqual(2,self.notes())
    def test_an_interrupted_restore_is_rolled_back_at_the_next_start(self):
        with open(self.path("keep.json"),"w",encoding="utf-8") as handle:handle.write("original")
        journal=backup_restore._RestoreJournal(self.folder)
        journal.protect(self.path("keep.json"))
        with open(self.path("keep.json"),"w",encoding="utf-8") as handle:handle.write("half restored")
        journal.make_dirs(self.path("new_folder"))
        journal.protect(self.path("new_folder","new.json"))
        with open(self.path("new_folder","new.json"),"w",encoding="utf-8") as handle:handle.write("from backup")
        counts=backup_restore.recover_interrupted_restore()
        self.assertEqual({"restored":1,"removed":1,"failed":0},counts)
        with open(self.path("keep.json"),encoding="utf-8") as handle:self.assertEqual("original",handle.read())
        self.assertFalse(os.path.exists(self.path("new_folder")))
        self.assertFalse(os.path.exists(self.path(backup_restore.RESTORE_JOURNAL_DIR)))
        self.assertIn("interrupted restore was rolled back",self.audit_text())
    def test_a_finished_journal_is_only_cleaned_up(self):
        with open(self.path("keep.json"),"w",encoding="utf-8") as handle:handle.write("original")
        journal=backup_restore._RestoreJournal(self.folder)
        journal.protect(self.path("keep.json"))
        with open(self.path("keep.json"),"w",encoding="utf-8") as handle:handle.write("restored")
        with open(os.path.join(journal.folder,backup_restore.RESTORE_DONE_NAME),"w") as handle:handle.write("x")
        self.assertEqual({"restored":0,"removed":0,"failed":0},backup_restore.recover_interrupted_restore())
        with open(self.path("keep.json"),encoding="utf-8") as handle:self.assertEqual("restored",handle.read())
    def test_a_backup_cannot_write_into_the_journal(self):
        import zipfile
        out=os.path.join(self.backups,"crafted.zip")
        with zipfile.ZipFile(out,"w") as archive:
            archive.writestr("Data/settings.json","{}")
            archive.writestr("Data/"+backup_restore.RESTORE_JOURNAL_DIR+"/journal.jsonl",json.dumps({"path":"settings.json","copy":None})+"\n")
        ok,message=backup_restore.restore_data_backup(out,mode="replace")
        self.assertTrue(ok,message)
        self.assertFalse(os.path.exists(self.path(backup_restore.RESTORE_JOURNAL_DIR)))
class RestoredAuditScrubTests(SafetyCase):
    def leaked_line(self,ts):return json.dumps({"ts":ts,"event":"terminal_command","detail":"smbclient -U admin%"+SECRET+" //dc01/c$","success":True})+"\n"
    def test_restored_file_lines_are_scrubbed_and_chained(self):
        with open(self.path("security_audit.jsonl"),"a",encoding="utf-8") as audit_file:audit_file.write(self.leaked_line("2026-01-01T00:00:00+00:00"))
        security.log_audit_event("lock","in the backup",True)
        out=self.backup()
        with open(self.path("security_audit.jsonl"),"w",encoding="utf-8") as audit_file:audit_file.write("")
        security.log_audit_event("lock","live only",True)
        ok,message=backup_restore.restore_data_backup(out,mode="replace",password=BACKUP_PASSWORD)
        self.assertTrue(ok,message)
        text=self.audit_text()
        self.assertNotIn(SECRET,text)
        self.assertIn("in the backup",text)
        self.assertIn("live only",text)
        self.assertTrue(security.verify_audit_chain()["file"]["ok"])
    def test_a_missing_live_log_still_gets_a_scrubbed_copy(self):
        with open(self.path("security_audit.jsonl"),"a",encoding="utf-8") as audit_file:audit_file.write(self.leaked_line("2026-01-01T00:00:00+00:00"))
        out=self.backup()
        os.remove(self.path("security_audit.jsonl"))
        ok,message=backup_restore.restore_data_backup(out,mode="replace",password=BACKUP_PASSWORD)
        self.assertTrue(ok,message)
        self.assertNotIn(SECRET,self.audit_text())
    @unittest.skipUnless(db_driver.has_sqlcipher(),"sqlcipher3 not installed")
    def test_restored_table_rows_are_scrubbed(self):
        succeeded,message=security.set_encryption(True,new_pin=ENCRYPTION_PIN)
        self.assertTrue(succeeded,message)
        with common_db.connection() as connection:
            connection.execute("INSERT INTO AuditEvents(ts,event,detail,success) VALUES(?,?,?,?)",("2026-01-01T00:00:00+00:00","terminal_command","echo "+SECRET,1))
        out=backup_restore.create_data_backup(out_dir=self.backups)
        with common_db.connection() as connection:connection.execute("DELETE FROM AuditEvents")
        security.log_audit_event("terminal_command","live row",True)
        ok,message=backup_restore.restore_data_backup(out,mode="replace",pin=ENCRYPTION_PIN)
        self.assertTrue(ok,message)
        with common_db.connection() as connection:details=[row[0] for row in connection.execute("SELECT detail FROM AuditEvents").fetchall()]
        self.assertFalse(any(SECRET in detail for detail in details),details)
        self.assertIn("live row",details)
        self.assertTrue(security.verify_audit_chain()["table"]["ok"])
if __name__=="__main__":unittest.main()
