import json,os,unittest
from unittest import mock
from _isolate import IsolatedData
from Cores import common_db,crypto_store,db_driver
from Cores.Services import security_service as security
from Cores.Services import terminal_service as terminal
SECRET="Wint3r-Harbor-9931"
ENCRYPTION_PIN="4821937650"
FAST_KDF={"name":"argon2id","m_kib":8192,"t":1,"p":1} if crypto_store.has_argon2() else {"name":"scrypt","n":2**14,"r":8,"p":1}
class ChainCase(unittest.TestCase):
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
    def lines(self):
        with open(self.audit_path(),encoding="utf-8") as audit_file:return [line.rstrip("\r\n") for line in audit_file if line.strip()]
    def write_lines(self,lines):
        with open(self.audit_path(),"w",encoding="utf-8",newline="") as audit_file:audit_file.write("".join(line+"\n" for line in lines))
    def kinds(self,result):return [problem["kind"] for problem in result["problems"]]
    def legacy(self,detail,ts="2026-10-01T10:00:00+00:00"):return json.dumps({"ts":ts,"event":"unlock","detail":detail,"success":True})
class FileChainTests(ChainCase):
    def test_new_entries_form_a_chain_that_verifies(self):
        for index in range(4):security.log_audit_event("lock",f"entry {index}",True)
        entries=[json.loads(line) for line in self.lines()]
        self.assertEqual("",entries[0]["prev"])
        for before,after in zip(entries,entries[1:]):self.assertEqual(before["hash"],after["prev"])
        result=security.verify_audit_chain()
        self.assertTrue(result["ok"],result)
        self.assertEqual(4,result["file"]["chained"])
        self.assertEqual("audit_chain_verified",json.loads(self.lines()[-1])["event"])
    def test_old_entries_stay_as_they_were_and_a_new_chain_starts_after_them(self):
        self.write_lines([self.legacy("old one"),self.legacy("old two")])
        security.log_audit_event("lock","first chained",True)
        lines=self.lines()
        self.assertEqual(self.legacy("old one"),lines[0])
        self.assertEqual("",json.loads(lines[2])["prev"])
        result=security.verify_audit_chain()
        self.assertTrue(result["ok"],result)
        self.assertEqual((2,1),(result["file"]["legacy"],result["file"]["chained"]))
    def test_an_edited_line_is_found(self):
        for index in range(3):security.log_audit_event("lock",f"entry {index}",True)
        lines=self.lines()
        edited=json.loads(lines[1]);edited["detail"]="something else"
        lines[1]=json.dumps(edited)
        self.write_lines(lines)
        result=security.verify_audit_chain()
        self.assertFalse(result["ok"])
        self.assertEqual(["edited"],self.kinds(result["file"]))
        self.assertEqual(2,result["file"]["problems"][0]["position"])
    def test_a_removed_line_is_found(self):
        for index in range(3):security.log_audit_event("lock",f"entry {index}",True)
        lines=self.lines()
        del lines[1]
        self.write_lines(lines)
        self.assertEqual(["broken"],self.kinds(security.verify_audit_chain()["file"]))
    def test_a_rehashed_edit_still_breaks_the_next_link(self):
        for index in range(3):security.log_audit_event("lock",f"entry {index}",True)
        lines=self.lines()
        edited=json.loads(lines[1]);edited["detail"]="covered up"
        lines[1]=json.dumps(security._chained_entry(edited,edited["prev"]))
        self.write_lines(lines)
        result=security.verify_audit_chain()["file"]
        self.assertEqual(["broken"],self.kinds(result))
        self.assertEqual(3,result["problems"][0]["position"])
    def test_an_inserted_plain_line_is_found(self):
        security.log_audit_event("lock","one",True)
        self.write_lines(self.lines()+[self.legacy("slipped in","2026-12-01T00:00:00+00:00")])
        security.log_audit_event("lock","two",True)
        self.assertEqual(["unchained"],self.kinds(security.verify_audit_chain()["file"]))
    def test_list_hides_the_chain_fields(self):
        security.log_audit_event("lock","visible",True)
        row=security.list_audit_events(5)[0]
        self.assertEqual({"ts","event","detail","success"},set(row))
    def test_scrub_rewrites_the_chain(self):
        self.write_lines([self.legacy("echo "+SECRET)])
        security.log_audit_event("lock","after",True)
        lines=self.lines()
        leaked=json.loads(lines[1]);leaked["detail"]="echo "+SECRET
        lines[1]=json.dumps(security._chained_entry(leaked,leaked["prev"]))
        self.write_lines(lines)
        self.assertEqual({"file":2,"table":0},security.scrub_old_audit_entries())
        self.assertNotIn(SECRET,"\n".join(self.lines()))
        self.assertTrue(security.verify_audit_chain()["ok"])
    def test_prune_keeps_the_chain_valid(self):
        self.write_lines([])
        security.log_audit_event("lock","fresh",True)
        lines=self.lines()
        old=security._chained_entry({"ts":"2000-01-01T00:00:00+00:00","event":"lock","detail":"ancient","success":True},"")
        fresh=json.loads(lines[0])
        self.write_lines([json.dumps(old),json.dumps(security._chained_entry(fresh,old["hash"]))])
        security.set_audit_expiry(True,30,"days")
        self.assertTrue(security.verify_audit_chain()["ok"])
        self.assertNotIn("ancient","\n".join(self.lines()))
    def test_moving_content_events_out_rechains_what_stays(self):
        security.log_audit_event("unlock","stays",True)
        security.log_audit_event("terminal_command","moves",True)
        security.log_audit_event("lock","stays too",True)
        keep,move=security.split_audit_lines([line+"\n" for line in self.lines()])
        self.assertEqual(["moves"],[entry["detail"] for entry in move])
        self.write_lines([line.rstrip("\n") for line in keep])
        self.assertTrue(security.verify_audit_chain()["file"]["ok"])
    def test_rechain_heals_lines_added_by_a_migration(self):
        security.log_audit_event("lock","one",True)
        self.write_lines(self.lines()+[self.legacy("moved back","2026-12-01T00:00:00+00:00")])
        self.assertFalse(security.verify_audit_chain()["ok"])
        self.write_lines([line for line in self.lines() if "audit_chain_verified" not in line])
        self.assertEqual(1,security.rechain_audit_file())
        self.assertTrue(security.verify_audit_chain()["ok"])
class MergeScrubTests(ChainCase):
    def test_merged_backup_lines_are_scrubbed_and_chained(self):
        security.log_audit_event("lock","live entry",True)
        backup_path=os.path.join(self.folder,"backup.jsonl")
        with open(backup_path,"w",encoding="utf-8") as backup_file:
            backup_file.write(self.legacy("smbclient -U admin%"+SECRET+" //dc01/c$","2026-01-01T00:00:00+00:00")+"\n")
            backup_file.write("raw line with "+SECRET+"\n")
            backup_file.write(self.legacy("curl -u admin:"+SECRET+" http://intranet","2030-01-01T00:00:00+00:00")+"\n")
        security.merge_audit_file(self.audit_path(),backup_path)
        text="\n".join(self.lines())
        self.assertNotIn(SECRET,text)
        self.assertIn("live entry",text)
        result=security.verify_audit_chain()["file"]
        self.assertTrue(result["ok"],result)
        self.assertEqual((2,2),(result["legacy"],result["chained"]))
    def test_explicit_secrets_win_over_the_lookup(self):
        backup_path=os.path.join(self.folder,"backup.jsonl")
        with open(backup_path,"w",encoding="utf-8") as backup_file:backup_file.write(self.legacy("echo other-secret-value")+"\n")
        security.merge_audit_file(self.audit_path(),backup_path,["other-secret-value"])
        self.assertNotIn("other-secret-value","\n".join(self.lines()))
@unittest.skipUnless(db_driver.has_sqlcipher(),"sqlcipher3 not installed")
class TableChainTests(ChainCase):
    def setUp(self):
        super().setUp()
        with common_db.connection() as connection:common_db.ensure_schema(connection)
        succeeded,message=security.set_encryption(True,new_pin=ENCRYPTION_PIN)
        self.assertTrue(succeeded,message)
    def rows(self):
        with common_db.connection() as connection:return connection.execute("SELECT id,detail FROM AuditEvents ORDER BY id").fetchall()
    def test_content_events_are_chained_in_the_table(self):
        for index in range(3):security.log_audit_event("terminal_command",f"nmap host{index}",True)
        result=security.verify_audit_chain()
        self.assertTrue(result["ok"],result)
        self.assertEqual(3,result["table"]["chained"])
    def test_table_edits_and_removals_are_found(self):
        for index in range(4):security.log_audit_event("terminal_command",f"nmap host{index}",True)
        ids=[row[0] for row in self.rows()]
        with common_db.connection() as connection:
            connection.execute("UPDATE AuditEvents SET detail='changed' WHERE id=?",(ids[1],))
            connection.execute("DELETE FROM AuditEvents WHERE id=?",(ids[2],))
        self.assertEqual(["edited","broken"],self.kinds(security.verify_audit_chain()["table"]))
    def test_merged_rows_are_scrubbed_and_chained(self):
        security.log_audit_event("terminal_command","live row",True)
        with common_db.connection() as connection:
            added=security.merge_audit_rows(connection,[{"ts":"2026-01-01T00:00:00+00:00","event":"terminal_command","detail":"echo "+SECRET,"success":True}])
        self.assertEqual(1,added)
        self.assertFalse(any(SECRET in (row[1] or "") for row in self.rows()))
        self.assertTrue(security.verify_audit_chain()["table"]["ok"])
    def test_scrub_rows_rechains_the_table(self):
        security.log_audit_event("terminal_command","first",True)
        with common_db.connection() as connection:
            connection.execute("UPDATE AuditEvents SET detail=? WHERE id=(SELECT MIN(id) FROM AuditEvents)",("echo "+SECRET,))
            security._rechain_table(connection)
        security.log_audit_event("terminal_command","second",True)
        with common_db.connection() as connection:self.assertEqual(1,security.scrub_audit_rows(connection))
        self.assertTrue(security.verify_audit_chain()["table"]["ok"])
        self.assertFalse(any(SECRET in (row[1] or "") for row in self.rows()))
    def test_locked_table_is_reported_as_not_checked(self):
        security.log_audit_event("terminal_command","row",True)
        session_key=common_db.session_key()
        common_db.set_session_key(None)
        try:result=security.verify_audit_chain()
        finally:common_db.set_session_key(session_key)
        self.assertFalse(result["table"]["available"])
        self.assertIn("Unlock",result["table"]["reason"])
if __name__=="__main__":unittest.main()
