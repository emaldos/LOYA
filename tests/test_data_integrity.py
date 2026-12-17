import json,os,unittest
from unittest import mock
from _isolate import IsolatedData
import _data_model_fixture as fixture
from Cores import common_db,data_integrity,db_driver
from Cores.Bridge.diagnostics_api import DiagnosticsAPI
from Cores.Services import security_service as security
def by_id(report):return {check["id"]:check for check in report["checks"]}
class IntegrityCase(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        security.clear_session_pin();common_db.set_locked(False)
        fixture.build("3.1.0",self.dir,legacy=False)
        with common_db.connection() as con:common_db.ensure_schema(con)
    def tearDown(self):
        common_db.set_locked(False)
        self.iso.stop()
    def execute(self,sql,arguments=()):
        with common_db.connection() as con:con.execute(sql,arguments)
class IntegrityTests(IntegrityCase):
    def test_clean_data_is_ok(self):
        report=data_integrity.run()
        self.assertEqual("ok",report["state"],data_integrity.report_text(report))
        self.assertEqual("checked",report["database"])
        self.assertEqual({"sqlite","orphans","references","json","attachments","documents","targets"},set(by_id(report)))
        self.assertIs(report,data_integrity.last())
    def test_orphan_rows_are_listed_not_fixed(self):
        self.execute("INSERT INTO ReportSections(report_id,uid,kind,title,content,position) VALUES(99,'s9','custom','Lost','',0)")
        self.execute("INSERT INTO TagLinks(tag_id,kind,ref,linked_at) VALUES(42,'note','1','2026-01-01')")
        report=data_integrity.run()
        check=by_id(report)["orphans"]
        self.assertEqual("warn",check["state"]);self.assertEqual(2,check["count"])
        self.assertTrue(any(item.startswith("ReportSections: 1 row point") for item in check["items"]),check["items"])
        with common_db.connection() as con:self.assertEqual(1,con.execute("SELECT COUNT(*) FROM ReportSections WHERE report_id=99").fetchone()[0])
    def test_chain_step_with_a_deleted_command(self):
        self.execute("DELETE FROM CommandsNotes")
        check=by_id(data_integrity.run())["references"]
        self.assertEqual("warn",check["state"]);self.assertIn("Chain 1, step 1",check["items"][0])
    def test_json_that_does_not_parse(self):
        self.execute("UPDATE Reports SET meta='{broken'")
        self.execute("INSERT INTO AppDocs(name,data,mtime,size) VALUES('notes_meta.json','[1,',0,3)")
        report=data_integrity.run()
        check=by_id(report)["json"]
        self.assertEqual("bad",report["state"]);self.assertEqual(2,check["count"])
        self.assertIn("AppDocs.data: document notes_meta.json does not parse",check["items"])
    def test_missing_attachment_file(self):
        os.makedirs(os.path.join(self.dir,"Attachments","1"))
        with open(os.path.join(self.dir,"Attachments","1","aaaaaaaa11.png"),"wb") as handle:handle.write(b"x")
        self.execute("UPDATE Notes SET content=? WHERE note_name='Modern'",('<span data-attachment-id="aaaaaaaa11"></span><span data-attachment-id="bbbbbbbb22"></span>',))
        check=by_id(data_integrity.run())["attachments"]
        self.assertEqual("warn",check["state"]);self.assertEqual(1,check["count"])
        self.assertIn("bbbbbbbb22",check["items"][0]);self.assertNotIn("Modern",check["items"][0])
    def test_data_file_that_does_not_parse(self):
        with open(os.path.join(self.dir,"notes_meta.json"),"w",encoding="utf-8") as handle:handle.write("{")
        check=by_id(data_integrity.run())["documents"]
        self.assertEqual("bad",check["state"]);self.assertEqual(["Data/notes_meta.json does not parse"],check["items"])
    def test_tables_from_other_modules_are_never_flagged(self):
        self.execute("CREATE TABLE PluginRows(id INTEGER PRIMARY KEY,report_id INTEGER,data TEXT)")
        self.execute("INSERT INTO PluginRows(report_id,data) VALUES(777,'not json')")
        report=data_integrity.run()
        self.assertEqual("ok",report["state"],data_integrity.report_text(report))
    def test_locked_skips_the_database(self):
        common_db.set_locked(True)
        report=data_integrity.run()
        self.assertEqual("locked",report["database"])
        self.assertEqual("info",by_id(report)["sqlite"]["state"])
        self.assertNotIn("orphans",by_id(report))
    def test_damaged_file_is_bad(self):
        with mock.patch.object(data_integrity,"_sqlite_check",return_value=data_integrity._check("sqlite","SQLite integrity check","bad","damaged",["*** in database main ***"])):report=data_integrity.run()
        self.assertEqual("bad",report["state"])
    def test_a_check_that_crashes_is_reported(self):
        with mock.patch.object(data_integrity,"_json_check",side_effect=RuntimeError("boom")):report=data_integrity.run()
        self.assertEqual("warn",by_id(report)["json"]["state"]);self.assertIn("boom",by_id(report)["json"]["detail"])
    def test_report_text(self):
        self.execute("INSERT INTO ReportSections(report_id,uid,kind,title,content,position) VALUES(99,'s9','custom','Lost','',0)")
        text=data_integrity.report_text(data_integrity.run())
        self.assertIn("LOYA NG data check",text);self.assertIn("[warn] Rows without their parent",text);self.assertIn("Data check: 1 problem in Rows without their parent.",text)
        self.assertFalse([character for character in text if character in (chr(8211),chr(8212))])
    def test_item_limit(self):
        with common_db.connection() as con:con.executemany("INSERT INTO ReportVersions(report_id,label,snapshot,created_at) VALUES(1,'v',?,'2026')",[("{",) for _ in range(30)])
        check=by_id(data_integrity.run())["json"]
        self.assertEqual(30,check["count"]);self.assertEqual(data_integrity.ITEM_LIMIT,len(check["items"]))
        self.assertIn("... and 10 more",data_integrity.report_text(data_integrity.last()))
class BridgeTests(IntegrityCase):
    def test_data_check_and_status_hold_no_paths(self):
        api=DiagnosticsAPI()
        self.assertEqual("ok",api.data_check()["state"])
        self.assertIn("LOYA NG data check",api.data_check_text())
        status=api.cleanup_status()
        self.assertEqual([],status["rollback_copies"])
        self.assertNotIn(self.dir,json.dumps(status))
    def test_restore_of_an_unknown_copy_raises(self):
        with self.assertRaises(ValueError):DiagnosticsAPI().rollback_restore("../../settings.json")
    def test_launcher_diagnostics_prints_the_data_check(self):
        import RunLOYA
        text=RunLOYA._data_check_text()
        self.assertIn("LOYA NG data check",text)
@unittest.skipUnless(db_driver.has_sqlcipher() and security._HAS_CRYPTO,"sqlcipher3/cryptography not installed")
class EncryptedIntegrityTests(IntegrityCase):
    def test_encrypted_database_checks_after_unlock_and_files_only_when_locked(self):
        fast={"name":"argon2id","m_kib":8192,"t":1,"p":1}
        with mock.patch.object(security,"_KDF",fast):
            ok,message=security.set_encryption(True,new_pin="4821937650");self.assertTrue(ok,message)
            report=data_integrity.run()
            self.assertEqual(("checked",True,"ok"),(report["database"],report["encrypted"],report["state"]),data_integrity.report_text(report))
            key=common_db.session_key();common_db.set_session_key(None)
            try:
                locked=data_integrity.run(file_checks_only=True)
                self.assertEqual("locked",locked["database"]);self.assertNotIn("targets",by_id(locked))
            finally:common_db.set_session_key(key)
if __name__=="__main__":unittest.main()
