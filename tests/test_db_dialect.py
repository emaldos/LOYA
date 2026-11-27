import datetime,json,os,sqlite3,unittest
from unittest import mock
from _isolate import ROOT,IsolatedData
from Cores import common_db,db_dialect,db_driver
NEEDS_PSYCOPG="psycopg 3 is not installed (the optional postgres group in Requirements.json)"
def write_settings(document):
    from Cores.Update import health_check
    with open(health_check.settings_path(),"w",encoding="utf-8") as handle:json.dump(document,handle)
    common_db._SETTINGS_CACHE["signature"]=None
class TranslationTests(unittest.TestCase):
    def test_placeholders_outside_literals_become_percent_s(self):
        self.assertEqual("SELECT a FROM t WHERE b=%s AND c='?' AND d LIKE '%%x%%'",db_dialect.translate_sql("SELECT a FROM t WHERE b=? AND c='?' AND d LIKE '%x%'"))
        self.assertEqual("SELECT 'it''s ?',%s",db_dialect.translate_sql("SELECT 'it''s ?',?"))
        self.assertEqual('SELECT "a?b" FROM t WHERE x=%s',db_dialect.translate_sql('SELECT "a?b" FROM t WHERE x=?'))
        self.assertEqual("SELECT 1 -- why?\nFROM t /* or? */ WHERE a=%s",db_dialect.translate_sql("SELECT 1 -- why?\nFROM t /* or? */ WHERE a=?"))
        self.assertEqual("SELECT id FROM t WHERE id IN (%s,%s,%s)",db_dialect.translate_sql("SELECT id FROM t WHERE id IN (%s)"%db_dialect.placeholders(3)))
    def test_statements_without_parameters_are_sent_as_written(self):
        self.assertEqual("SELECT name FROM t WHERE name LIKE '%x%'",db_dialect.translate_sql("SELECT name FROM t WHERE name LIKE '%x%'",False))
    def test_insert_or_ignore_becomes_on_conflict_do_nothing(self):
        self.assertEqual("INSERT INTO t(a) VALUES(%s) ON CONFLICT DO NOTHING;",db_dialect.translate_sql("INSERT OR IGNORE INTO t(a) VALUES(?);"))
        self.assertEqual("INSERT INTO t(a) values(%s) ON CONFLICT DO NOTHING returning id",db_dialect.translate_sql("insert or ignore into t(a) values(?) returning id"))
        self.assertEqual("INSERT INTO t(a) VALUES('or ignore') ON CONFLICT DO NOTHING",db_dialect.translate_sql("INSERT OR IGNORE INTO t(a) VALUES('or ignore')",False))
        self.assertEqual("INSERT INTO t(a) VALUES('returning') ON CONFLICT DO NOTHING",db_dialect.translate_sql("INSERT OR IGNORE INTO t(a) VALUES('returning')",False))
    def test_statement_verbs(self):
        self.assertEqual("savepoint",db_dialect.statement_verb("  SAVEPOINT x"))
        self.assertEqual("begin",db_dialect.statement_verb("/* note */ BEGIN"))
        self.assertEqual("select",db_dialect.statement_verb("-- head\nselect 1"))
        self.assertEqual(2,db_dialect.placeholder_count("SELECT ? , '?' , ?"))
    def test_parameters_are_cleaned_for_postgres(self):
        moment=datetime.datetime(2026,11,28,10,30,5)
        self.assertEqual((1,0,"ab",b"xy","2026-11-28 10:30:05","2026-11-28",None,2.5),db_dialect.prepare_parameters((True,False,"a\x00b",bytearray(b"xy"),moment,moment.date(),None,2.5)))
        self.assertIsNone(db_dialect.prepare_parameters(None))
        with self.assertRaises(db_driver.ProgrammingError):db_dialect.prepare_parameters({"name":"fake"})
    def test_identifiers_are_checked(self):
        self.assertEqual("note_name COLLATE NOCASE",db_dialect.lower_order(None,"note_name"))
        for bad in ("a;drop","1a","a b",'"x"'):
            with self.assertRaises(ValueError):db_dialect.checked_identifier(bad)
    def test_engine_names(self):
        for value,expected in (("postgres","postgres"),(" PostgreSQL ","postgres"),("pg","postgres"),("sqlite","sqlite"),("sqlcipher","sqlite"),("","sqlite"),(None,"sqlite"),("mysql","sqlite")):
            self.assertEqual(expected,db_dialect.normalize_engine(value),value)
class RowTests(unittest.TestCase):
    def test_row_reads_by_name_and_position_on_sqlite(self):
        con=sqlite3.connect(":memory:")
        try:
            con.row_factory=db_dialect.Row
            row=con.execute("SELECT 7 AS id,'fake' AS Name").fetchone()
        finally:
            con.close()
        self.assertEqual((7,"fake"),tuple(row))
        self.assertEqual("fake",row["name"])
        self.assertEqual("fake",row["NAME"])
        self.assertEqual(7,row[0])
        self.assertEqual(["id","Name"],row.keys())
        self.assertEqual({"id":7,"Name":"fake"},dict(row))
        with self.assertRaises(IndexError):row["missing"]
@unittest.skipUnless(db_dialect.psycopg_available(),NEEDS_PSYCOPG)
class ErrorMappingTests(unittest.TestCase):
    def test_postgres_errors_map_onto_the_shared_classes(self):
        import psycopg
        cases=(("23505",db_driver.IntegrityError),("23502",db_driver.IntegrityError),("42P01",db_driver.OperationalError),("42703",db_driver.OperationalError),("42601",db_driver.OperationalError),("25P02",db_driver.OperationalError),("40P01",db_driver.OperationalError),("55P03",db_driver.OperationalError),("22021",db_driver.DataError),("0A000",db_driver.NotSupportedError))
        for sqlstate,expected in cases:
            original=psycopg.errors.lookup(sqlstate)("fake failure")
            mapped=db_dialect.translate_error(original)
            self.assertIsInstance(mapped,expected,sqlstate)
            self.assertIsInstance(mapped,db_driver.Error)
            self.assertEqual(sqlstate,mapped.sqlstate)
            self.assertIs(original,mapped.driver_error)
        self.assertIsInstance(db_dialect.translate_error(psycopg.OperationalError("connection refused")),db_driver.OperationalError)
        self.assertIsInstance(db_dialect.translate_error(psycopg.ProgrammingError("wrong parameter count")),db_driver.ProgrammingError)
        self.assertIs(db_dialect.IntegrityError,db_driver.IntegrityError)
        self.assertIs(db_dialect.DatabaseLocked,common_db.DatabaseLocked)
    def test_missing_driver_is_reported(self):
        with mock.patch.dict(db_dialect._PSYCOPG,{"module":None,"error":ImportError("fake missing driver"),"checked":True}):
            self.assertFalse(db_dialect.psycopg_available())
            with self.assertRaises(db_dialect.EngineUnavailable) as caught:db_dialect.connect_postgres("host=db.example user=fake")
        self.assertIn("psycopg",str(caught.exception))
        self.assertIsInstance(caught.exception,db_driver.OperationalError)
class RequirementsTests(unittest.TestCase):
    def setUp(self):
        with open(os.path.join(ROOT,"Requirements.json"),encoding="utf-8") as handle:self.document=json.load(handle)
    def test_psycopg_is_optional_and_pinned(self):
        required={package["name"] for package in self.document["pip"]["packages"]}
        self.assertFalse({"psycopg","psycopg-binary","psycopg-pool"}&required,"SQLite users must never need psycopg")
        group=self.document["optional"]["postgres"]
        self.assertEqual(["psycopg","psycopg-binary"],[package["name"] for package in group["packages"]])
        for package in group["packages"]:
            self.assertRegex(package["version"],r"^==3\.3\.\d+$")
            self.assertTrue(package["sha256"])
            for digest in package["sha256"].values():self.assertRegex(digest,r"^[0-9a-f]{64}$")
        self.assertEqual(len({package["version"] for package in group["packages"]}),1)
        self.assertEqual([package["name"]+package["version"] for package in group["packages"]],db_dialect.postgres_requirements())
    def test_the_launcher_does_not_install_it(self):
        import RunNote
        specs=RunNote._read_requirements(os.path.join(ROOT,"Requirements.json"))[1]
        self.assertFalse([spec for spec in specs if spec.lower().startswith("psycopg")])
class EngineSelectionTests(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData(engine="sqlite")
        self.isolated.start()
        common_db._SETTINGS_CACHE["signature"]=None
    def tearDown(self):
        common_db.set_engine_override(None)
        common_db.set_postgres_dsn_provider(None)
        common_db._SETTINGS_CACHE["signature"]=None
        self.isolated.stop()
    def test_sqlite_is_the_default(self):
        self.assertEqual("sqlite",common_db.storage_engine())
        write_settings({"security":{"enc_enabled":False}})
        self.assertEqual("sqlite",common_db.storage_engine())
        write_settings({"storage":{"engine":"mysql"}})
        self.assertEqual("sqlite",common_db.storage_engine())
        write_settings({"storage":"postgres"})
        self.assertEqual("sqlite",common_db.storage_engine())
    def test_postgres_is_chosen_from_settings(self):
        write_settings({"storage":{"engine":"postgres"}})
        self.assertEqual("postgres",common_db.configured_engine())
        self.assertEqual("postgres",common_db.storage_engine())
    def test_encryption_at_rest_keeps_sqlite(self):
        write_settings({"storage":{"engine":"postgres"},"security":{"enc_enabled":True,"enc_version":2}})
        self.assertEqual("postgres",common_db.configured_engine())
        self.assertEqual("sqlite",common_db.storage_engine())
        common_db.set_engine_override("postgres")
        self.assertEqual("sqlite",common_db.storage_engine())
    def test_override_wins_over_settings(self):
        write_settings({"storage":{"engine":"postgres"}})
        common_db.set_engine_override("sqlite")
        self.assertEqual("sqlite",common_db.storage_engine())
        common_db.set_engine_override(None)
        self.assertEqual("postgres",common_db.storage_engine())
    def test_only_the_main_database_is_routed_to_postgres(self):
        write_settings({"storage":{"engine":"postgres"}})
        common_db.set_postgres_dsn_provider(lambda:"host=db.example user=fake dbname=fake")
        sentinel=object()
        with mock.patch.object(db_dialect,"connect_postgres",return_value=sentinel) as connect_postgres:
            self.assertIs(sentinel,common_db.connect(timeout=7))
            self.assertIs(sentinel,common_db.connect(common_db.db_path(),isolation_level=None))
            other=common_db.connect(os.path.join(self.isolated.dir,"export.db"))
            try:
                self.assertEqual("sqlite",db_dialect.engine_of(other))
                self.assertNotIsInstance(other,db_dialect.PostgresConnection)
            finally:
                other.close()
        self.assertEqual(2,connect_postgres.call_count)
        self.assertEqual(mock.call("host=db.example user=fake dbname=fake",autocommit=False,connect_timeout=7),connect_postgres.call_args_list[0])
        self.assertTrue(connect_postgres.call_args_list[1].kwargs["autocommit"])
        self.assertFalse(os.path.exists(common_db.db_path()))
    def test_a_postgres_choice_without_a_server_fails_clearly(self):
        write_settings({"storage":{"engine":"postgres"}})
        with self.assertRaises(db_dialect.EngineUnavailable):common_db.connect()
        self.assertFalse(os.path.exists(common_db.db_path()))
    @unittest.skipUnless(db_dialect.psycopg_available(),NEEDS_PSYCOPG)
    def test_server_settings_never_carry_a_password(self):
        write_settings({"storage":{"engine":"postgres","pg":{"host":"db.example","port":5433,"database":"loya","user":"fake","sslmode":"verify-full","password":"fake-password"}}})
        import psycopg
        parsed=psycopg.conninfo.conninfo_to_dict(common_db.postgres_dsn())
        self.assertEqual({"host":"db.example","port":"5433","dbname":"loya","user":"fake","sslmode":"verify-full"},parsed)
    def test_sqlite_connections_are_unchanged(self):
        with common_db.connection() as con:
            common_db.ensure_schema(con)
            self.assertNotIsInstance(con,db_dialect.PostgresConnection)
            self.assertEqual("sqlite",db_dialect.engine_of(con))
            self.assertEqual(common_db.DB_SCHEMA_VERSION,con.execute("PRAGMA user_version").fetchone()[0])
class LayerContract:
    engine="sqlite"
    def setUp(self):
        self.isolated=IsolatedData(engine=self.engine)
        self.isolated.start()
        self.addCleanup(self.isolated.stop)
        identity="INTEGER PRIMARY KEY AUTOINCREMENT" if self.engine=="sqlite" else "BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY"
        with common_db.connection() as con:
            con.execute("CREATE TABLE items(id %s,name TEXT NOT NULL UNIQUE,note TEXT,size BIGINT,flag INTEGER NOT NULL DEFAULT 0)"%identity)
    def names(self,order="id"):
        with common_db.connection() as con:return [row[0] for row in con.execute("SELECT name FROM items ORDER BY "+order).fetchall()]
    def add(self,con,name,note=None,size=0):
        return db_dialect.insert_returning_id(con,"INSERT INTO items(name,note,size) VALUES(?,?,?)",(name,note,size))
    def test_the_engine_is_the_one_asked_for(self):
        with common_db.connection() as con:self.assertEqual(self.engine,db_dialect.engine_of(con))
    def test_placeholders_and_percent_literals(self):
        with common_db.connection() as con:
            for name in ("alpha 50%","beta","gamma"):self.add(con,name,size=len(name))
            rows=con.execute("SELECT name FROM items WHERE name LIKE '%a%' AND size>=? ORDER BY id",(5,)).fetchall()
            self.assertEqual(["alpha 50%","gamma"],[row[0] for row in rows])
            self.assertEqual(("?","beta"),tuple(con.execute("SELECT '?',name FROM items WHERE name=?",("beta",)).fetchone()))
            self.assertEqual(["alpha 50%"],[row[0] for row in con.execute("SELECT name FROM items WHERE name LIKE '%50\\%' ESCAPE '\\'").fetchall()])
    def test_rows_by_name(self):
        with common_db.connection() as con:self.add(con,"delta",note="fake note",size=3)
        for factory in (db_driver.Row,db_dialect.Row):
            with common_db.connection(row_factory=factory) as con:
                row=con.execute("SELECT id,name,note,size FROM items").fetchone()
            self.assertEqual("delta",row["name"])
            self.assertEqual("fake note",row["NOTE"])
            self.assertEqual(3,row[3])
            self.assertEqual(["id","name","note","size"],list(row.keys()))
            self.assertEqual("delta",dict(row)["name"])
        with common_db.connection() as con:
            con.row_factory=lambda cursor,values:{column[0]:value for column,value in zip(cursor.description,values)}
            self.assertEqual({"name":"delta","size":3},con.execute("SELECT name,size FROM items").fetchone())
    def test_insert_returning_id(self):
        with common_db.connection() as con:
            first=self.add(con,"one")
            second=self.add(con,"two")
            self.assertGreater(first,0)
            self.assertEqual(first+1,second)
            self.assertIsNone(db_dialect.insert_returning_id(con,"INSERT OR IGNORE INTO items(name) VALUES(?)",("one",)))
            self.assertEqual("two",con.execute("SELECT name FROM items WHERE id=?",(second,)).fetchone()[0])
    def test_upsert(self):
        with common_db.connection() as con:
            self.assertEqual(1,db_dialect.upsert(con,"items",("name",),{"name":"eps","note":"first","size":1}))
            db_dialect.upsert(con,"items",("name",),{"name":"eps","note":"second","size":2})
            db_dialect.upsert(con,"items",("name",),{"name":"eps","note":"third","size":3},update_columns=())
            db_dialect.upsert(con,"items",("name",),{"name":"eps","note":"fourth","size":4},update_columns=("note",))
            self.assertEqual(("fourth",2),tuple(con.execute("SELECT note,size FROM items WHERE name=?",("eps",)).fetchone()))
            self.assertEqual(1,con.execute("SELECT count(*) FROM items").fetchone()[0])
        with self.assertRaises(ValueError):
            with common_db.connection() as con:db_dialect.upsert(con,"items;x",("name",),{"name":"x"})
    def test_shared_error_classes(self):
        with common_db.connection() as con:
            self.add(con,"zeta")
            with self.assertRaises(db_driver.IntegrityError):self.add(con,"zeta")
            with self.assertRaises(db_driver.IntegrityError):con.execute("INSERT INTO items(name) VALUES(NULL)")
            with self.assertRaises(db_driver.OperationalError):con.execute("SELECT * FROM no_such_table")
            with self.assertRaises(db_driver.OperationalError):con.execute("SELECT no_such_column FROM items")
            with self.assertRaises(db_driver.OperationalError):con.execute("SELEC 1")
            with self.assertRaises(db_driver.ProgrammingError):con.execute("SELECT name FROM items WHERE id=?",(1,2))
            try:
                con.execute("SELECT * FROM no_such_table")
            except (db_driver.Error,ValueError) as error:
                self.assertIsInstance(error,db_driver.DatabaseError)
        self.assertEqual(["zeta"],self.names())
    def test_a_swallowed_error_keeps_the_transaction(self):
        with common_db.connection() as con:
            cur=con.cursor()
            cur.execute("INSERT INTO items(name) VALUES(?)",("before",))
            try:
                cur.execute("ALTER TABLE items ADD COLUMN name TEXT")
            except Exception:
                pass
            try:
                cur.execute("SELECT * FROM no_such_table")
            except Exception:
                pass
            cur.execute("INSERT INTO items(name) VALUES(?)",("after",))
        self.assertEqual(["before","after"],self.names())
    def test_try_execute(self):
        with common_db.connection() as con:
            self.add(con,"kept")
            self.assertIsNone(db_dialect.try_execute(con,"SELECT * FROM no_such_table"))
            self.assertIsNone(db_dialect.try_execute(con,"INSERT INTO items(name) VALUES(?)",("kept",)))
            cursor=db_dialect.try_execute(con,"SELECT count(*) FROM items")
            self.assertEqual(1,cursor.fetchone()[0])
            self.add(con,"later")
        self.assertEqual(["kept","later"],self.names())
    def test_savepoint_rolls_back_only_the_block(self):
        with common_db.connection() as con:
            self.add(con,"keep")
            with self.assertRaises(db_driver.IntegrityError):
                with db_dialect.savepoint(con):
                    self.add(con,"dropped")
                    self.add(con,"keep")
            with db_dialect.savepoint(con):self.add(con,"inner")
            with db_dialect.ignore_errors(con):
                self.add(con,"also dropped")
                con.execute("SELECT * FROM no_such_table")
            self.add(con,"last")
        self.assertEqual(["keep","inner","last"],self.names())
    def test_savepoint_in_autocommit_mode(self):
        con=common_db.connect(isolation_level=None)
        try:
            with self.assertRaises(db_driver.IntegrityError):
                with db_dialect.savepoint(con):
                    self.add(con,"auto")
                    self.add(con,"auto")
            with db_dialect.savepoint(con):self.add(con,"committed")
            self.assertFalse(con.in_transaction)
        finally:
            con.close()
        self.assertEqual(["committed"],self.names())
    def test_connection_rolls_back_on_error_and_commits_on_success(self):
        with self.assertRaises(RuntimeError):
            with common_db.connection() as con:
                self.add(con,"rolled back")
                raise RuntimeError("fake failure")
        with common_db.connection() as con:self.add(con,"committed")
        con=common_db.connect()
        try:
            self.add(con,"never committed")
        finally:
            con.close()
        self.assertEqual(["committed"],self.names())
    def test_insert_or_ignore(self):
        with common_db.connection() as con:
            con.execute("INSERT OR IGNORE INTO items(name) VALUES(?)",("eta",))
            cursor=con.execute("INSERT OR IGNORE INTO items(name) VALUES(?)",("eta",))
            self.assertEqual(0,cursor.rowcount)
        self.assertEqual(["eta"],self.names())
    def test_executemany_iteration_and_fetchmany(self):
        with common_db.connection() as con:
            con.executemany("INSERT INTO items(name,size) VALUES(?,?)",[("n%02d"%number,number) for number in range(10)])
            cursor=con.execute("SELECT name,size FROM items ORDER BY size")
            self.assertEqual("name",cursor.description[0][0])
            self.assertEqual(3,len(cursor.fetchmany(3)))
            self.assertEqual(["n03","n04"],[row[0] for row in cursor.fetchmany(2)])
            self.assertEqual(5,len(list(cursor)))
            self.assertIsNone(cursor.fetchone())
            self.assertEqual([],con.execute("UPDATE items SET note='x' WHERE size>?",(7,)).fetchall())
            self.assertEqual(2,con.execute("UPDATE items SET note='y' WHERE size>?",(7,)).rowcount)
    def test_values_round_trip(self):
        text="naïve ✓ 日本語 'quoted' \"double\" %s ?"
        with common_db.connection() as con:
            con.execute("INSERT INTO items(name,note,size,flag) VALUES(?,?,?,?)",("big",text,2**62,True))
            con.execute("INSERT INTO items(name,note) VALUES(?,?)",("nul","a\x00b"))
            con.execute("INSERT INTO items(name,note) VALUES(?,?)",("empty",None))
            self.assertEqual((text,2**62,1),tuple(con.execute("SELECT note,size,flag FROM items WHERE name=?",("big",)).fetchone()))
            self.assertEqual("ab",con.execute("SELECT note FROM items WHERE name=?",("nul",)).fetchone()[0].replace("\x00",""))
            self.assertIsNone(con.execute("SELECT note FROM items WHERE name=?",("empty",)).fetchone()[0])
    def test_catalog_helpers(self):
        with common_db.connection() as con:
            self.assertTrue(db_dialect.table_exists(con,"items"))
            self.assertTrue(db_dialect.table_exists(con,"Items"))
            self.assertFalse(db_dialect.table_exists(con,"no_such_table"))
            self.assertEqual(["id","name","note","size","flag"],db_dialect.columns(con,"items"))
            self.assertEqual(["id","name","note","size","flag"],common_db.table_cols(con.cursor(),"items"))
            self.assertEqual([],db_dialect.columns(con,"no_such_table"))
    def test_lower_order(self):
        with common_db.connection() as con:
            for name in ("beta","Alpha","gamma","Delta"):self.add(con,name)
            order=db_dialect.lower_order(con,"name")
        self.assertEqual(["Alpha","beta","Delta","gamma"],self.names(order))
    def test_connections_are_counted_and_released(self):
        before=db_driver.open_count(collect=True)
        con=common_db.connect()
        self.assertEqual(before+1,db_driver.open_count())
        con.close()
        con.close()
        self.assertEqual(before,db_driver.open_count())
        with self.assertRaises(db_driver.ProgrammingError):con.execute("SELECT 1")
class SqliteLayerTests(LayerContract,unittest.TestCase):
    engine="sqlite"
class PostgresLayerTests(LayerContract,unittest.TestCase):
    engine="postgres"
    def test_ensure_schema_needs_the_postgres_schema(self):
        with common_db.connection() as con:
            with self.assertRaises(db_dialect.SchemaUnavailable):common_db.ensure_schema(con)
            con.execute("CREATE TABLE schema_migrations(version INTEGER PRIMARY KEY,name TEXT NOT NULL,applied_at TEXT NOT NULL,checksum TEXT NOT NULL)")
            con.execute("INSERT INTO schema_migrations VALUES(?,?,?,?)",(common_db.DB_SCHEMA_VERSION-1,"fake","2026-11-28","fake"))
            with self.assertRaises(db_dialect.SchemaUnavailable):common_db.ensure_schema(con)
            con.execute("INSERT INTO schema_migrations VALUES(?,?,?,?)",(common_db.DB_SCHEMA_VERSION,"fake","2026-11-28","fake"))
            self.assertIsNone(common_db.ensure_schema(con))
            self.assertIsNone(common_db.apply_migrations(con))
    def test_closed_connections_go_back_to_the_pool(self):
        conninfo=self.isolated.postgres.conninfo
        db_dialect.close_pool(conninfo)
        first=common_db.connect()
        raw=first.raw
        first.execute("SELECT 1")
        first.close()
        self.assertEqual(1,db_dialect.pool_idle_count(conninfo))
        second=common_db.connect()
        try:
            self.assertIs(raw,second.raw)
            self.assertFalse(second.in_transaction)
        finally:
            second.close()
        self.assertEqual(1,db_dialect.close_pool(conninfo))
        self.assertEqual(0,db_dialect.pool_idle_count(conninfo))
    def test_without_statement_savepoints_an_error_aborts_the_transaction(self):
        con=db_dialect.connect_postgres(self.isolated.postgres.conninfo,statement_savepoints=False,pooled=False)
        try:
            self.add(con,"first")
            self.assertIsNone(db_dialect.try_execute(con,"SELECT * FROM no_such_table"))
            self.add(con,"second")
            with self.assertRaises(db_driver.OperationalError):con.execute("SELECT * FROM no_such_table")
            with self.assertRaises(db_driver.OperationalError) as caught:self.add(con,"third")
            self.assertEqual("25P02",caught.exception.sqlstate)
            con.rollback()
        finally:
            con.close()
        self.assertEqual([],self.names())
if __name__=="__main__":
    unittest.main()
