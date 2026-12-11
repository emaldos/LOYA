import os,sqlite3,sys,unittest
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData
from Cores import common_db
from Cores.Services import alerts_service,security_service,tags_service,loot_checks,run_schedules
from Cores.Services.profiles import drafts
from Cores.Services.projects import schema as project_schema
from Cores.Services.scope import store as scope_store
from Cores.Services.sync import store as sync_store
from Cores.Services.teamchat import store as teamchat_store
from Cores.Services import evidence_manifest
from Cores.Services.osint import model as osint_model
from Cores.Services.projects import closeout
WAVE_B_TABLES={"ScopeRules","ScopeWindows","ScopeSettings","ScopeOverrides","Tags","TagLinks","LootChecks","ProjectTaskTemplates","ProjectTime","ProjectElementValues","ProfileStoreBackups","RunSchedules","RunScheduleLog","SyncSpaces","SyncPeers","SyncRecords","SyncConflicts"}|set(teamchat_store.TABLE_NAMES)
def _sql_statements(step):return [sql for sql in dict(common_db.LAZY_TABLE_STEPS)[step] if isinstance(sql,str)]
class LazyTableStepTests(unittest.TestCase):
    def setUp(self):self.iso=IsolatedData();self.dir=self.iso.start()
    def tearDown(self):self.iso.stop()
    def test_steps_follow_the_project_step(self):
        self.assertEqual(list(range(35,49)),[step for step,_statements in common_db.LAZY_TABLE_STEPS])
        self.assertEqual(48,common_db.DB_SCHEMA_VERSION)
    def test_step_sql_matches_the_lazy_creates(self):
        statements=[dict(common_db.LAZY_TABLE_STEPS)[step][0] for step in (35,36,37)]
        self.assertEqual([alerts_service.MARKS_TABLE_SQL,security_service.AUDIT_CHAIN_TABLE,drafts.TABLE_SQL],statements)
        self.assertEqual(list(scope_store.TABLE_SQL),_sql_statements(38))
        self.assertEqual(list(tags_service.SCHEMA_STATEMENTS),_sql_statements(39))
        self.assertEqual(list(loot_checks.TABLE_SQL),_sql_statements(40))
        self.assertEqual(list(project_schema.TABLES),_sql_statements(41)+_sql_statements(42)+_sql_statements(43))
        self.assertEqual(project_schema.TASK_COLUMNS,common_db.PROJECT_TASK_COLUMNS)
        self.assertEqual(list(run_schedules.TABLES_SQL),_sql_statements(45))
        self.assertEqual(list(sync_store.TABLES),_sql_statements(46))
        self.assertEqual(list(teamchat_store.TABLES),_sql_statements(47))
        diff_baselines=[sql for sql in common_db._CHAIN_GRAPH_TABLES if "ChainDiffBaselines" in sql]
        self.assertEqual(list(osint_model.TABLE_SQL)+list(closeout.TABLES)+[evidence_manifest.TABLE_SQL]+diff_baselines,_sql_statements(48))
    def test_upgrade_from_34_adds_the_tables(self):
        path=os.path.join(self.dir,"old.db")
        con=sqlite3.connect(path)
        con.execute("PRAGMA user_version=34");con.commit()
        try:
            common_db.ensure_schema(con)
            tables={row[0] for row in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            self.assertTrue({"AlertMarks","AuditEventChain","ProfileDrafts"}|WAVE_B_TABLES<=tables)
            self.assertEqual(48,con.execute("PRAGMA user_version").fetchone()[0])
            self.assertTrue(set(range(35,48))<={row[0] for row in con.execute("SELECT version FROM SchemaMigrations")})
            columns={row[1] for row in con.execute("PRAGMA table_info(ProjectTasks)")}
            self.assertTrue({"phase","template_uid","template_task"}<=columns)
        finally:con.close()
    def test_upgrade_from_37_runs_only_the_wave_b_steps(self):
        path=os.path.join(self.dir,"wave_a.db")
        con=sqlite3.connect(path)
        try:
            common_db.ensure_schema(con)
            for table in WAVE_B_TABLES:con.execute(f"DROP TABLE {table}")
            con.execute("DELETE FROM SchemaMigrations WHERE version>37");con.execute("PRAGMA user_version=37");con.commit()
            common_db.apply_migrations(con)
            tables={row[0] for row in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            self.assertTrue(WAVE_B_TABLES<=tables)
            self.assertEqual(48,con.execute("PRAGMA user_version").fetchone()[0])
        finally:con.close()
    def test_lazy_creates_still_work_on_existing_tables(self):
        con=sqlite3.connect(os.path.join(self.dir,"fresh.db"))
        try:
            common_db.ensure_schema(con)
            for sql in (alerts_service.MARKS_TABLE_SQL,security_service.AUDIT_CHAIN_TABLE,drafts.TABLE_SQL)+tuple(scope_store.TABLE_SQL)+tuple(tags_service.SCHEMA_STATEMENTS)+tuple(loot_checks.TABLE_SQL)+tuple(project_schema.TABLES)+tuple(run_schedules.TABLES_SQL)+tuple(sync_store.TABLES)+tuple(teamchat_store.TABLES):con.execute(sql)
            project_schema.forget();project_schema.ensure(con)
        finally:con.close()
if __name__=="__main__":unittest.main()
