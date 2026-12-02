import os,sqlite3,sys,unittest
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData
from Cores import common_db
from Cores.Services import alerts_service,security_service
from Cores.Services.profiles import drafts
class LazyTableStepTests(unittest.TestCase):
    def setUp(self):self.iso=IsolatedData();self.dir=self.iso.start()
    def tearDown(self):self.iso.stop()
    def test_steps_follow_the_project_step(self):
        self.assertEqual([35,36,37],[step for step,_statements in common_db.LAZY_TABLE_STEPS])
        self.assertEqual(37,common_db.DB_SCHEMA_VERSION)
    def test_step_sql_matches_the_lazy_creates(self):
        statements=[statements[0] for _step,statements in common_db.LAZY_TABLE_STEPS]
        self.assertEqual([alerts_service.MARKS_TABLE_SQL,security_service.AUDIT_CHAIN_TABLE,drafts.TABLE_SQL],statements)
    def test_upgrade_from_34_adds_the_tables(self):
        path=os.path.join(self.dir,"old.db")
        con=sqlite3.connect(path)
        con.execute("PRAGMA user_version=34");con.commit()
        try:
            common_db.ensure_schema(con)
            tables={row[0] for row in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            self.assertTrue({"AlertMarks","AuditEventChain","ProfileDrafts"}<=tables)
            self.assertEqual(37,con.execute("PRAGMA user_version").fetchone()[0])
            self.assertTrue({35,36,37}<={row[0] for row in con.execute("SELECT version FROM SchemaMigrations")})
        finally:con.close()
    def test_lazy_creates_still_work_on_existing_tables(self):
        con=sqlite3.connect(os.path.join(self.dir,"fresh.db"))
        try:
            common_db.ensure_schema(con)
            for sql in (alerts_service.MARKS_TABLE_SQL,security_service.AUDIT_CHAIN_TABLE,drafts.TABLE_SQL):con.execute(sql)
        finally:con.close()
if __name__=="__main__":unittest.main()
