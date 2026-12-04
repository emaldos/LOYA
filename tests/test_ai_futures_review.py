import dataclasses,os,sqlite3,sys,unittest
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData
from Cores import common_db,crypto_store,db_driver
from Cores.Services.ai_futures import contracts,models,registry,review
from Cores.Services.ai_futures.processors import pipeline,restricted
KEY=b"fake-test-pseudonym-key-0001"
def context(**overrides):
    values=dict(export_id="export-test",dataset_key="dataset-test",source_keys=("db:Notes","db:NotesHistory"),include_review=True,pseudonym_key=KEY)
    values.update(overrides)
    return contracts.ExportContext(**values)
def make(content="Use {IPv4} with nmap.",natural_key="1",key="db:Notes",record_type="note",revision=1):
    source=models.source_info(key,natural_key,{"content":content,"revision":revision},adapter="tests.fake_adapter:FakeAdapter")
    return models.Record(id=models.stable_id(record_type,key,natural_key),record_type=record_type,title="Note "+natural_key,content=content,source=source).finalized()
class Case(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start();common_db.set_locked(False)
        self.store=review.ApprovalStore()
    def tearDown(self):
        common_db.set_locked(False);self.iso.stop()
class ApprovalStoreTests(Case):
    def test_decisions_are_tied_to_the_source_hash(self):
        record=make()
        self.assertEqual(models.REVIEW_PENDING,self.store.status("dataset-test",record.id,record.source["source_hash"]))
        row=self.store.decide("dataset-test",record.id,record.source["source_hash"],record.content_hash,models.REVIEW_APPROVED,source_key="db:Notes")
        self.assertEqual(models.REVIEW_APPROVED,row["decision"]);self.assertFalse(row["stale"])
        self.assertEqual(models.REVIEW_APPROVED,self.store.status("dataset-test",record.id,record.source["source_hash"]))
        changed=make(revision=2)
        self.assertEqual(record.id,changed.id);self.assertNotEqual(record.source["source_hash"],changed.source["source_hash"])
        self.assertEqual(models.REVIEW_PENDING,self.store.status("dataset-test",changed.id,changed.source["source_hash"]))
        self.assertTrue(self.store.lookup("dataset-test",changed.id,changed.source["source_hash"])["stale"])
        self.assertEqual(models.REVIEW_PENDING,self.store.status("other-dataset",record.id,record.source["source_hash"]))
    def test_decide_record_and_pending_clears(self):
        record=make()
        self.store.decide_record("dataset-test",record,models.REVIEW_REJECTED)
        self.assertEqual(models.REVIEW_REJECTED,self.store.status("dataset-test",record.id,record.source["source_hash"]))
        self.assertIsNone(self.store.decide_record("dataset-test",record,models.REVIEW_PENDING))
        self.assertIsNone(self.store.lookup("dataset-test",record.id))
        with self.assertRaises(ValueError):self.store.decide_record("dataset-test",dataclasses.replace(record,review_status=models.REVIEW_QUARANTINED),models.REVIEW_APPROVED)
    def test_bulk_approval_only_for_eligible_sources(self):
        records=[make(natural_key=str(number)) for number in range(1,4)]
        quarantined=dataclasses.replace(make(natural_key="9"),review_status=models.REVIEW_QUARANTINED)
        self.assertEqual(3,self.store.approve_source("dataset-test","db:Notes",records+[quarantined]))
        self.assertEqual({models.REVIEW_APPROVED:3,models.REVIEW_REJECTED:0,models.REVIEW_QUARANTINED:0},self.store.counts("dataset-test"))
        revision=make(key="db:NotesHistory",record_type="note_revision")
        with self.assertRaises(ValueError):self.store.approve_source("dataset-test","db:NotesHistory",[revision])
        with self.assertRaises(ValueError):self.store.approve_source("dataset-test","db:Notes",[revision])
        with self.assertRaises(ValueError):self.store.approve_source("dataset-test","db:TargetLoot",[])
    def test_forget(self):
        records=[make(natural_key=str(number)) for number in range(1,4)]
        self.store.approve_source("dataset-test","db:Notes",records);self.store.approve_source("dataset-keep","db:Notes",records[:1])
        self.assertEqual(1,self.store.forget_record("dataset-test",records[0].id))
        self.assertEqual(2,self.store.forget("dataset-test"))
        self.assertEqual({},self.store.decisions("dataset-test"));self.assertEqual(1,len(self.store.decisions("dataset-keep")))
    def test_inputs_are_validated(self):
        record=make()
        for arguments in (("bad key!",record.id,record.source["source_hash"],record.content_hash,models.REVIEW_APPROVED),("dataset-test","note:1",record.source["source_hash"],record.content_hash,models.REVIEW_APPROVED),("dataset-test",record.id,"md5:1",record.content_hash,models.REVIEW_APPROVED),("dataset-test",record.id,record.source["source_hash"],record.content_hash,"maybe")):
            with self.assertRaises(ValueError):self.store.decide(*arguments)
    def test_only_ids_and_hashes_are_stored(self):
        record=make("Body text ApprovalBodyFake_test1")
        self.store.decide_record("dataset-test",record,models.REVIEW_APPROVED)
        with common_db.connection() as connection:rows=connection.execute("SELECT * FROM AiReviewApprovals").fetchall()
        self.assertEqual(1,len(rows));self.assertNotIn("ApprovalBodyFake_test1",repr(rows));self.assertNotIn("Note 1",repr(rows))
    def test_locked_app_refuses(self):
        record=make()
        common_db.set_locked(True)
        with self.assertRaises(common_db.DatabaseLocked):self.store.status("dataset-test",record.id,record.source["source_hash"])
class ReviewGateTests(Case):
    def test_contract_paths_load(self):
        from Cores.Services.ai_futures import profiles
        self.assertIs(review.ApprovalStore,profiles.load_component(contracts.APPROVAL_STORE))
        self.assertTrue(issubclass(review.ApprovalStore,contracts.ApprovalStore));self.assertTrue(issubclass(review.ReviewGate,contracts.Processor))
    def test_gate_follows_the_store(self):
        gate=review.ReviewGate(self.store);record=make()
        result=gate.process(record,context())
        self.assertEqual(contracts.ACCEPT,result.decision);self.assertEqual(models.REVIEW_PENDING,result.record.review_status);self.assertEqual(("approval_pending",),result.reasons)
        self.store.decide_record("dataset-test",record,models.REVIEW_APPROVED)
        result=review.ReviewGate(self.store).process(record,context(export_id="export-2"))
        self.assertEqual(models.REVIEW_APPROVED,result.record.review_status);self.assertEqual(("review_approved",),result.reasons)
    def test_changed_source_invalidates_the_approval(self):
        record=make();self.store.decide_record("dataset-test",record,models.REVIEW_APPROVED)
        result=review.ReviewGate(self.store).process(make(revision=2),context())
        self.assertEqual(models.REVIEW_PENDING,result.record.review_status);self.assertEqual(("approval_stale",),result.reasons)
        self.assertEqual(models.REVIEW_APPROVED,review.ReviewGate(self.store).process(record,context()).record.review_status)
    def test_approvals_belong_to_one_dataset(self):
        record=make();self.store.decide_record("dataset-test",record,models.REVIEW_APPROVED)
        self.assertEqual(models.REVIEW_PENDING,review.ReviewGate(self.store).process(record,context(dataset_key="dataset-other")).record.review_status)
    def test_rejected_quarantined_and_earlier_refusals(self):
        record=make()
        self.store.decide_record("dataset-test",record,models.REVIEW_REJECTED)
        result=review.ReviewGate(self.store).process(record,context())
        self.assertEqual(contracts.REJECT,result.decision);self.assertEqual(models.REVIEW_REJECTED,result.record.review_status)
        self.store.decide_record("dataset-test",record,models.REVIEW_QUARANTINED)
        self.assertEqual(contracts.QUARANTINE,review.ReviewGate(self.store).process(record,context()).decision)
        self.store.decide_record("dataset-test",record,models.REVIEW_PENDING)
        self.assertEqual(("not_reviewable",),review.ReviewGate(self.store).process(dataclasses.replace(record,review_status=models.REVIEW_QUARANTINED),context()).reasons)
        self.assertEqual(("source_hash_missing",),review.ReviewGate(self.store).process(dataclasses.replace(record,source=dict(record.source,source_hash="")),context()).reasons)
    def test_full_chain_with_the_real_store(self):
        chain=pipeline.ProcessorChain(restricted=restricted.RestrictedValues(),store=self.store)
        record=make("Login password: GateFake_test1 on {IPv4}")
        first=chain.process(record,context())
        self.assertEqual(models.REVIEW_PENDING,first.record.review_status);self.assertNotIn("GateFake_test1",first.record.content)
        self.store.decide_record("dataset-test",first.record,models.REVIEW_APPROVED)
        approved=pipeline.ProcessorChain(restricted=restricted.RestrictedValues(),store=self.store).process(record,context(export_id="export-2"))
        self.assertEqual(models.REVIEW_APPROVED,approved.record.review_status)
        changed=pipeline.ProcessorChain(restricted=restricted.RestrictedValues(),store=self.store).process(make("Login password: GateFake_test2 on {IPv4}",revision=2),context(export_id="export-3"))
        self.assertEqual(models.REVIEW_PENDING,changed.record.review_status);self.assertIn("review.approval_stale",changed.reasons)
class MigrationTests(Case):
    def test_step_22_on_an_old_database(self):
        path=common_db.db_path()
        connection=sqlite3.connect(path)
        connection.execute("CREATE TABLE SchemaMigrations(version INTEGER PRIMARY KEY,applied_at TEXT NOT NULL)")
        connection.execute("CREATE TABLE Notes(id INTEGER PRIMARY KEY AUTOINCREMENT,note_name TEXT,group_name TEXT,tags TEXT,content TEXT,created_at TEXT,updated_at TEXT)")
        connection.execute("PRAGMA user_version=21");connection.commit()
        common_db.apply_migrations(connection)
        columns=[row[1] for row in connection.execute("PRAGMA table_info(AiReviewApprovals)")]
        version=connection.execute("PRAGMA user_version").fetchone()[0]
        recorded=[row[0] for row in connection.execute("SELECT version FROM SchemaMigrations")]
        indexes=[row[1] for row in connection.execute("PRAGMA index_list(AiReviewApprovals)")]
        connection.close()
        self.assertGreaterEqual(common_db.DB_SCHEMA_VERSION,22);self.assertEqual(common_db.DB_SCHEMA_VERSION,version);self.assertIn(22,recorded)
        self.assertEqual(["id","dataset_key","record_id","source_key","source_hash","content_hash","decision","decided_at"],columns)
        self.assertIn("idx_ai_review_approvals_source",indexes)
        self.assertEqual(("AiReviewApprovals","S29"),registry.RESERVED_SCHEMA_STEPS[22])
        self.assertEqual(registry.EXCLUDED,registry.decision("db:AiReviewApprovals").classification)
    def test_fresh_database_has_the_table_and_unique_rows(self):
        record=make();self.store.decide_record("dataset-test",record,models.REVIEW_APPROVED);self.store.decide_record("dataset-test",record,models.REVIEW_REJECTED)
        with common_db.connection() as connection:
            self.assertEqual(1,connection.execute("SELECT COUNT(*) FROM AiReviewApprovals").fetchone()[0])
            self.assertEqual(common_db.DB_SCHEMA_VERSION,connection.execute("PRAGMA user_version").fetchone()[0])
@unittest.skipUnless(db_driver.has_sqlcipher(),"sqlcipher3 not installed")
class EncryptedStoreTests(Case):
    def setUp(self):
        super().setUp()
        from Cores.Services import security_service
        self.security=security_service
        self._kdf=security_service._KDF
        security_service._KDF={"name":"argon2id","m_kib":8192,"t":1,"p":1} if crypto_store.has_argon2() else {"name":"scrypt","n":2**14,"r":8,"p":1}
        security_service.clear_session_pin()
        with common_db.connection() as connection:common_db.ensure_schema(connection)
        ok,message=security_service.set_encryption(True,new_pin="4821937650")
        self.assertTrue(ok,message)
    def tearDown(self):
        self.security.clear_session_pin();self.security._KDF=self._kdf
        super().tearDown()
    def test_approval_metadata_is_encrypted_at_rest(self):
        record=make()
        self.store.decide_record("dataset-encrypted-marker",record,models.REVIEW_APPROVED)
        self.assertEqual(models.REVIEW_APPROVED,self.store.status("dataset-encrypted-marker",record.id,record.source["source_hash"]))
        common_db.wait_idle(5)
        self.assertEqual("encrypted",db_driver.file_kind(common_db.db_path()))
        for name in (common_db.db_path(),common_db.db_path()+"-wal"):
            if os.path.isfile(name):
                with open(name,"rb") as handle:raw=handle.read()
                self.assertNotIn(b"dataset-encrypted-marker",raw);self.assertNotIn(record.id.encode(),raw)
        self.security.lock_now("test")
        with self.assertRaises(common_db.DatabaseLocked):self.store.status("dataset-encrypted-marker",record.id,record.source["source_hash"])
if __name__=="__main__":unittest.main()
