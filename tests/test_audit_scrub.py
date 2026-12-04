import json,os,unittest
from unittest import mock
from _isolate import IsolatedData,ROOT
from Cores import common_db,crypto_store
from Cores.Services import security_service as security
from Cores.Services import terminal_service as terminal
SECRET="Wint3r-Harbor-9931"
ENCRYPTION_PIN="4821937650"
FAST_KDF={"name":"argon2id","m_kib":8192,"t":1,"p":1} if crypto_store.has_argon2() else {"name":"scrypt","n":2**14,"r":8,"p":1}
class AuditScrubCase(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData()
        self.folder=self.isolated.start()
        self.saved_kdf=security._KDF
        security._KDF=FAST_KDF
        security.clear_session_pin()
        common_db.set_locked(False)
        self.secrets=mock.patch.object(terminal,"known_secret_values",return_value=[SECRET])
        self.secrets.start()
    def tearDown(self):
        self.secrets.stop()
        security.clear_session_pin()
        common_db.set_locked(False)
        security._KDF=self.saved_kdf
        self.isolated.stop()
    def audit_path(self):return os.path.join(self.folder,"security_audit.jsonl")
    def write_audit(self,lines):
        with open(self.audit_path(),"w",encoding="utf-8",newline="") as audit_file:audit_file.write("".join(lines))
    def read_audit(self):
        with open(self.audit_path(),encoding="utf-8",newline="") as audit_file:return audit_file.read()
    def entry(self,event,detail):return json.dumps({"ts":"2026-11-01T10:00:00+00:00","event":event,"detail":detail,"success":True})+"\n"
class PlainAuditScrubTests(AuditScrubCase):
    def test_old_lines_lose_their_secrets_once_and_the_rest_stays_as_it_was(self):
        clean=self.entry("unlock","PIN accepted")
        leaked=self.entry("terminal_command","smbclient -U admin%"+SECRET+" //dc01/c$")
        self.write_audit([clean,leaked,"not json at all\n",self.entry("lock","")])
        counts=security.scrub_old_audit_entries()
        self.assertEqual({"file":1,"table":0},counts)
        text=self.read_audit()
        self.assertNotIn(SECRET,text)
        self.assertTrue(text.startswith(clean))
        self.assertIn("not json at all\n",text)
        self.assertFalse(os.path.exists(self.audit_path()+".scrub.tmp"))
        scrubbed=[json.loads(line) for line in text.splitlines() if line.startswith("{") and "audit_scrubbed" in line]
        self.assertEqual(1,len(scrubbed))
        self.assertEqual("1 file entries, 0 table entries",scrubbed[0]["detail"])
        self.assertTrue(security.audit_scrub_done())
        self.assertIsNone(security.scrub_old_audit_entries())
        self.assertEqual(text,self.read_audit())
    def test_a_locked_app_waits_for_the_unlock(self):
        leaked=self.entry("terminal_command","echo "+SECRET)
        self.write_audit([leaked])
        common_db.set_locked(True)
        self.assertIsNone(security.scrub_old_audit_entries())
        self.assertEqual(leaked,self.read_audit())
        self.assertFalse(security.audit_scrub_done())
        common_db.set_locked(False)
        self.assertEqual({"file":1,"table":0},security.scrub_old_audit_entries())
    def test_no_audit_file_still_sets_the_marker(self):
        self.assertEqual({"file":0,"table":0},security.scrub_old_audit_entries())
        self.assertTrue(security.audit_scrub_done())
    def test_the_scheduler_runs_it(self):
        with open(os.path.join(ROOT,"LOYA_NG.py"),encoding="utf-8") as source_file:source=source_file.read()
        tick=source[source.index("def _scheduler_tick"):source.index("def _scheduler_loop")]
        self.assertIn("_scheduled_audit_scrub()",tick)
class EncryptedAuditScrubTests(AuditScrubCase):
    def setUp(self):
        super().setUp()
        with common_db.connection() as connection:common_db.ensure_schema(connection)
        succeeded,message=security.set_encryption(True,new_pin=ENCRYPTION_PIN)
        self.assertTrue(succeeded,message)
        with common_db.connection() as connection:
            common_db._create_storage_tables(connection.cursor())
            connection.execute("INSERT INTO AuditEvents(ts,event,detail,success) VALUES(?,?,?,?)",("2026-11-01T10:00:00+00:00","terminal_command","curl -u admin:"+SECRET+" http://intranet",1))
            connection.execute("INSERT INTO AuditEvents(ts,event,detail,success) VALUES(?,?,?,?)",("2026-11-01T10:01:00+00:00","terminal_command","nmap -sV 10.0.0.5",1))
    def table_details(self):
        with common_db.connection() as connection:return [row[0] for row in connection.execute("SELECT detail FROM AuditEvents ORDER BY id").fetchall()]
    def test_the_encrypted_table_is_scrubbed_too(self):
        counts=security.scrub_old_audit_entries()
        self.assertEqual(1,counts["table"])
        details=self.table_details()
        self.assertFalse(any(SECRET in detail for detail in details))
        self.assertIn("nmap -sV 10.0.0.5",details)
        self.assertNotIn(SECRET,self.read_audit())
        self.assertIn("audit_scrubbed",self.read_audit())
    def test_without_the_key_nothing_runs(self):
        session_key=common_db.session_key()
        common_db.set_session_key(None)
        try:self.assertIsNone(security.scrub_old_audit_entries())
        finally:common_db.set_session_key(session_key)
        self.assertFalse(security.audit_scrub_done())
        self.assertTrue(any(SECRET in detail for detail in self.table_details()))
if __name__=="__main__":unittest.main()
