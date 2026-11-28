import os,unittest
from _isolate import IsolatedData
from Cores import common_db,db_dialect,db_driver,pg_schema
SQLITE_ONLY_TABLES={"sqlite_sequence","schemamigrations"}
def sqlite_schema(folder):
    path=os.path.join(folder,"reference.db")
    con=db_driver.connect(path)
    try:
        common_db.ensure_schema(con)
        con.execute("CREATE TABLE IF NOT EXISTS TargetKeyStats(key TEXT PRIMARY KEY,last_seen TEXT)")
        tables={}
        for (name,) in con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall():
            if name.lower() in SQLITE_ONLY_TABLES:continue
            tables[name]=[(row[1],str(row[2]).upper(),bool(row[5])) for row in con.execute('PRAGMA table_info("%s")'%name).fetchall()]
        indexes={row[0] for row in con.execute("SELECT name FROM sqlite_master WHERE type='index' AND sql IS NOT NULL").fetchall()}
        return tables,indexes
    finally:
        con.close()
class StepTests(unittest.TestCase):
    def test_postgres_steps_reach_the_sqlite_schema_version(self):
        self.assertEqual(common_db.DB_SCHEMA_VERSION,pg_schema.latest_version())
    def test_step_versions_are_unique(self):
        versions=[step.version for step in pg_schema.STEPS]
        self.assertEqual(len(versions),len(set(versions)))
    def test_no_sqlite_only_syntax_in_the_postgres_ddl(self):
        for step in pg_schema.STEPS:
            for statement in step.statements:
                upper=statement.upper()
                for word in ("AUTOINCREMENT"," REAL"," BLOB","COLLATE NOCASE","PRAGMA","INSERT OR"):self.assertNotIn(word,upper,statement)
class PostgresSchemaTests(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData(engine="postgres",schema=False)
        self.dir=self.isolated.start()
        pg_schema.forget()
    def tearDown(self):
        self.isolated.stop()
        pg_schema.forget()
    def table_columns(self,con):
        rows=con.execute("SELECT table_name,column_name,data_type,is_identity FROM information_schema.columns WHERE table_schema=current_schema() ORDER BY table_name,ordinal_position").fetchall()
        out={}
        for table,column,data_type,identity in rows:out.setdefault(table,[]).append((column,data_type,identity))
        return out
    def test_schema_is_created_on_an_empty_server(self):
        with common_db.connection() as con:
            self.assertFalse(db_dialect.table_exists(con,"schema_migrations"))
            common_db.ensure_schema(con)
            rows=con.execute("SELECT version,name,checksum FROM schema_migrations ORDER BY version").fetchall()
            self.assertEqual([(step.version,step.name,pg_schema.step_checksum(step)) for step in pg_schema.STEPS],[tuple(row) for row in rows])
            self.assertEqual(common_db.DB_SCHEMA_VERSION,pg_schema.schema_version(con))
            for table in ("Notes","Commands","TerminalJobs","Reports","ChainRunLogs","AiReviewApprovals","TargetKeyStats","store_revisions","targets","target_element_values","ai_messages","note_pins","quick_space"):self.assertTrue(db_dialect.table_exists(con,table),table)
    def test_columns_and_indexes_match_a_fresh_sqlite_schema(self):
        tables,indexes=sqlite_schema(self.dir)
        with common_db.connection() as con:
            common_db.ensure_schema(con)
            columns=self.table_columns(con)
            index_names={row[0] for row in con.execute("SELECT indexname FROM pg_indexes WHERE schemaname=current_schema()").fetchall()}
        for table,sqlite_columns in tables.items():
            expected=[name.lower() for name,_,_ in sqlite_columns]+list(pg_schema.POSTGRES_ONLY_COLUMNS.get(table,()))
            self.assertEqual(expected,[name for name,_,_ in columns.get(table.lower(),[])],table)
        for name in indexes:self.assertIn(name.lower(),index_names)
    def test_types_follow_the_mapping(self):
        tables,_=sqlite_schema(self.dir)
        with common_db.connection() as con:
            common_db.ensure_schema(con)
            columns={table:{name:(data_type,identity) for name,data_type,identity in rows} for table,rows in self.table_columns(con).items()}
            self.assertTrue(con.execute("SELECT count(*) FROM pg_constraint WHERE contype='f'").fetchone()[0]>=20)
        for table,sqlite_columns in tables.items():
            for name,declared,primary in sqlite_columns:
                data_type,identity=columns[table.lower()][name.lower()]
                if declared=="REAL":self.assertEqual("double precision",data_type,(table,name))
                if declared=="BLOB":self.assertEqual("bytea",data_type,(table,name))
                if declared=="TEXT":self.assertEqual("text",data_type,(table,name))
                if declared=="INTEGER":self.assertIn(data_type,("integer","bigint"),(table,name))
                if declared=="INTEGER" and primary and name=="id":
                    self.assertEqual(("bigint","YES"),(data_type,identity),(table,name))
    def test_migrations_run_once_and_identity_ids_work(self):
        with common_db.connection() as con:
            self.assertEqual(sorted(step.version for step in pg_schema.STEPS),pg_schema.migrate(con))
            self.assertEqual([],pg_schema.migrate(con))
            self.assertEqual(len(pg_schema.STEPS),con.execute("SELECT count(*) FROM schema_migrations").fetchone()[0])
            first=db_dialect.insert_returning_id(con,"INSERT INTO Notes(note_name) VALUES(?)",("one",))
            con.execute("INSERT INTO Notes(id,note_name) VALUES(?,?)",(first+10,"explicit"))
            self.assertEqual(first+10,con.execute("SELECT id FROM Notes WHERE note_name='explicit'").fetchone()[0])
    def test_a_new_step_upgrades_an_existing_schema(self):
        extra=pg_schema.Step(31,"test_upgrade",("CREATE TABLE IF NOT EXISTS upgrade_probe(id BIGINT PRIMARY KEY)",))
        with common_db.connection() as con:
            pg_schema.migrate(con)
            self.assertEqual([31],pg_schema.migrate(con,pg_schema.STEPS+(extra,)))
            self.assertTrue(db_dialect.table_exists(con,"upgrade_probe"))
            self.assertEqual(31,pg_schema.schema_version(con))
            self.assertEqual("test_upgrade",con.execute("SELECT name FROM schema_migrations WHERE version=31").fetchone()[0])
    def test_an_edited_step_is_refused(self):
        with common_db.connection() as con:
            pg_schema.migrate(con)
            con.execute("UPDATE schema_migrations SET checksum='edited' WHERE version=30")
            con.commit()
            with self.assertRaises(db_dialect.SchemaUnavailable):common_db.ensure_schema(con)
    def test_a_failed_step_leaves_nothing_behind(self):
        broken=pg_schema.Step(31,"broken",("CREATE TABLE half_done(id BIGINT)","CREATE TABLE half_done(id BIGINT)"))
        with common_db.connection() as con:
            pg_schema.migrate(con)
            with self.assertRaises(db_driver.OperationalError):pg_schema.migrate(con,pg_schema.STEPS+(broken,))
            self.assertFalse(db_dialect.table_exists(con,"half_done"))
            self.assertEqual(30,pg_schema.schema_version(con))
    def test_apply_migrations_creates_the_schema_too(self):
        with common_db.connection() as con:
            self.assertIsNone(common_db.apply_migrations(con))
            self.assertEqual(30,pg_schema.schema_version(con))
class PostgresConstraintTests(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData(engine="postgres")
        self.dir=self.isolated.start()
        self.con=common_db.connect()
        common_db.ensure_schema(self.con)
    def tearDown(self):
        self.con.close()
        self.isolated.stop()
    def rejects(self,sql,parameters=()):
        with self.assertRaises(db_driver.IntegrityError):self.con.execute(sql,parameters)
    def note(self,name="n"):
        return db_dialect.insert_returning_id(self.con,"INSERT INTO Notes(note_name) VALUES(?)",(name,))
    def target(self,profile_id="default",target_id="t1"):
        self.con.execute("INSERT INTO target_profiles(id,name,name_key,position) VALUES(?,?,?,0) ON CONFLICT(id) DO NOTHING",(profile_id,profile_id,profile_id))
        self.con.execute("INSERT INTO targets(profile_id,id,name,name_key,status,position) VALUES(?,?,?,?,?,0)",(profile_id,target_id,target_id,target_id,"not_used"))
    def test_orphan_rows_are_rejected(self):
        self.rejects("INSERT INTO targets(profile_id,id,name) VALUES('missing','t1','x')")
        self.rejects("INSERT INTO target_elements(profile_id,name_key,name) VALUES('missing','ip','IP')")
        self.rejects("INSERT INTO target_element_values(profile_id,target_id,element_key,element_name,value) VALUES('default','nope','ip','IP','1')")
        self.rejects("INSERT INTO target_services(profile_id,target_id,position,port) VALUES('default','nope',0,22)")
        self.rejects("INSERT INTO NoteTargets(note_id,profile_id,target_id) VALUES(999,'default','t1')")
        self.rejects("INSERT INTO Commands(note_id,command) VALUES(999,'id')")
        self.rejects("INSERT INTO note_pins(position,note_id,note_name) VALUES(0,999,'x')")
        self.rejects("INSERT INTO note_drafts(slot,note_id) VALUES('main',999)")
        self.rejects("INSERT INTO ReportSections(report_id,uid) VALUES(999,'s')")
        self.rejects("INSERT INTO ReportFindingTargets(finding_id,report_target_uid) VALUES(999,'u')")
        self.rejects("INSERT INTO ReportEvidenceEvents(evidence_id,seq,ts,kind) VALUES(999,0,'t','k')")
        self.rejects("INSERT INTO PlaybookSteps(playbook_id,command_id,command_src,position) VALUES(999,1,'notes',0)")
        self.rejects("INSERT INTO ChainGraphs(playbook_id,graph) VALUES(999,'{}')")
        self.rejects("INSERT INTO ChainRunLogs(run_id,seq,ts,level,kind) VALUES('nope',0,'t','info','k')")
        self.rejects("INSERT INTO ai_messages(session_id,seq,role) VALUES('nope',0,'user')")
        self.rejects("INSERT INTO ai_agent_sessions(ai_session_id,provider,agent_session_id) VALUES('nope','claude','a')")
    def test_checks_and_unique_rules(self):
        self.target("default","t1")
        self.target("default","t2")
        self.con.execute("UPDATE targets SET status='live' WHERE id='t1'")
        self.rejects("UPDATE targets SET status='live' WHERE id='t2'")
        self.rejects("UPDATE targets SET status='gone' WHERE id='t2'")
        self.rejects("UPDATE targets SET name_key='t1' WHERE id='t2'")
        self.rejects("INSERT INTO target_elements(profile_id,name_key,name,priority) VALUES('default','ip','IP',70000)")
        self.rejects("INSERT INTO target_services(profile_id,target_id,position,port) VALUES('default','t1',0,70000)")
        self.con.execute("INSERT INTO target_profiles(id,is_active,position) VALUES('a',1,1)")
        self.rejects("INSERT INTO target_profiles(id,is_active,position) VALUES('b',1,2)")
        self.con.execute("INSERT INTO ai_sessions(id) VALUES('s1')")
        self.rejects("INSERT INTO ai_messages(session_id,seq,role) VALUES('s1',0,'robot')")
    def test_deletes_cascade_the_way_the_services_delete(self):
        note=self.note("cascade")
        self.target("default","t1")
        self.con.execute("INSERT INTO Commands(note_id,command) VALUES(?,'id')",(note,))
        self.con.execute("INSERT INTO NoteTargets(note_id,profile_id,target_id) VALUES(?,'default','t1')",(note,))
        self.con.execute("INSERT INTO note_pins(position,note_id,note_name) VALUES(0,?,'cascade')",(note,))
        self.con.execute("INSERT INTO note_drafts(slot,note_id,name) VALUES('main',?,'cascade')",(note,))
        self.con.execute("INSERT INTO target_elements(profile_id,name_key,name) VALUES('default','ip','IP')")
        self.con.execute("INSERT INTO target_element_values(profile_id,target_id,element_key,element_name,value) VALUES('default','t1','ip','IP','10.0.0.1')")
        self.con.execute("DELETE FROM Notes WHERE id=?",(note,))
        for table in ("Commands","NoteTargets","note_pins"):self.assertEqual(0,self.con.execute("SELECT count(*) FROM "+table).fetchone()[0],table)
        self.assertEqual((None,"cascade"),tuple(self.con.execute("SELECT note_id,name FROM note_drafts").fetchone()))
        self.con.execute("UPDATE target_elements SET name_key='address' WHERE name_key='ip'")
        self.assertEqual("address",self.con.execute("SELECT element_key FROM target_element_values").fetchone()[0])
        self.con.execute("DELETE FROM target_profiles WHERE id='default'")
        for table in ("targets","target_elements","target_element_values"):self.assertEqual(0,self.con.execute("SELECT count(*) FROM "+table).fetchone()[0],table)
    def test_full_text_search_on_notes_and_commands(self):
        note=self.note("Kerberoasting notes")
        self.con.execute("UPDATE Notes SET content=? WHERE id=?",("<p>request service tickets with GetUserSPNs</p>",note))
        self.con.execute("INSERT INTO Commands(note_id,command,description) VALUES(?,?,?)",(note,"GetUserSPNs.py -request","roast service accounts"))
        self.assertEqual([note],[row[0] for row in self.con.execute("SELECT id FROM Notes WHERE "+pg_schema.search_condition("Notes"),("service tickets",)).fetchall()])
        self.assertEqual(1,len(self.con.execute("SELECT id FROM Commands WHERE "+pg_schema.search_condition("Commands"),("roast",)).fetchall()))
        self.assertEqual([],self.con.execute("SELECT id FROM Notes WHERE "+pg_schema.search_condition("Notes"),("nothing here",)).fetchall())
if __name__=="__main__":
    unittest.main()
