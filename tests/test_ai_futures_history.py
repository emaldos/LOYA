import json,os,shutil,sqlite3,sys,tempfile,unittest
from unittest import mock
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData
from test_ai_futures_export import ExportCase,full_config,read_json,read_jsonl
from Cores import common_db,db_driver,secret_store
from Cores.Services import security_service as security
from Cores.Services.ai_futures import history,incremental,jobs,layout,models,registry,saved_profiles,service
from Cores.Services.ai_futures.converters import evaluation
S37_TABLES={23:("AiExportHistory",["id","export_id","profile_uid","dataset_key","dataset_name","dataset_version","base_version","profiles","settings","state","counts","changes","manifest_sha256","output_name","output_path","output_mode","encrypted","message","started_at","finished_at"]),24:("AiExportProfiles",["id","uid","name","dataset_key","config","key_store","key_created_at","created_at","updated_at"]),25:("AiSplitAssignments",["dataset_key","group_key","split","assigned_at"]),26:("AiExportRecords",["export_id","record_id","content_hash","split"])}
PROFILE_MARKER="Fake profile marker test"
HASH="sha256:"+"a"*64
OTHER_HASH="sha256:"+"b"*64
class FakeKeyring:
    def __init__(self):self.values={}
    def set_password(self,service_name,user,value):self.values[(service_name,user)]=value
    def get_password(self,service_name,user):return self.values.get((service_name,user))
    def delete_password(self,service_name,user):self.values.pop((service_name,user),None)
def note_record(natural_key,content="Body"):
    source=models.source_info("db:Notes",natural_key,{"content":content},adapter="tests.fake_adapter:FakeAdapter")
    return models.Record(id=models.stable_id("note","db:Notes",natural_key),record_type="note",title="Note "+natural_key,content=content,source=source).finalized()
def export_id(number):return "aif-"+format(number,"016x")
def entry(number,dataset_key="dataset-test",version="1.0.0",state="done",**changes):
    value={"export_id":export_id(number),"profile_uid":"","dataset_key":dataset_key,"dataset_name":"Fake dataset","dataset_version":version,"base_version":None,"profiles":["rag"],"settings":{"dataset_key":dataset_key},"state":state,"counts":{"records":{"source":2},"splits":{"train":1},"files":3,"token_estimate":9,"deletions":0},"changes":{},"manifest_sha256":HASH,"output_name":"fake-dataset-v"+version,"output_path":"","output_mode":"folder","encrypted":False,"message":"","started_at":"2026-11-28T10:00:00+00:00","finished_at":"2026-11-28T10:01:00+00:00"}
    value.update(changes)
    return value
class IsolatedCase(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData();self.dir=self.isolated.start()
        common_db.set_locked(False)
        with common_db.connection() as connection:common_db.ensure_schema(connection)
        self.keyring=None
        self.keyring_patch=mock.patch.object(saved_profiles,"keyring_module",lambda:self.keyring);self.keyring_patch.start()
        self.output=tempfile.mkdtemp(prefix="loya_test_output_")
    def tearDown(self):
        self.keyring_patch.stop()
        common_db.set_locked(False)
        service.forget_session_keys();history.forget_unsaved();incremental._trackers.clear()
        shutil.rmtree(self.output,ignore_errors=True)
        self.isolated.stop()
    def settings(self,**changes):
        value={"sources":["db:Notes"],"profiles":["rag"],"dataset_name":PROFILE_MARKER}
        value.update(changes)
        return value
class MigrationTests(IsolatedCase):
    def old_database(self,version,recorded):
        path=os.path.join(self.dir,"old-"+str(version)+".db")
        connection=sqlite3.connect(path)
        connection.execute("CREATE TABLE SchemaMigrations(version INTEGER PRIMARY KEY,applied_at TEXT NOT NULL)")
        connection.executemany("INSERT INTO SchemaMigrations(version,applied_at) VALUES(?,'2026-01-01')",[(step,) for step in recorded])
        connection.execute("CREATE TABLE Notes(id INTEGER PRIMARY KEY AUTOINCREMENT,note_name TEXT,group_name TEXT,tags TEXT,content TEXT,created_at TEXT,updated_at TEXT)")
        connection.execute(f"PRAGMA user_version={version}");connection.commit()
        return connection
    def check_tables(self,connection):
        for step,(table,columns) in S37_TABLES.items():
            self.assertEqual(columns,[row[1] for row in connection.execute(f"PRAGMA table_info({table})")],table)
            self.assertEqual((table,"S37"),registry.RESERVED_SCHEMA_STEPS[step])
            self.assertEqual(registry.EXCLUDED,registry.decision("db:"+table).classification)
        recorded=[row[0] for row in connection.execute("SELECT version FROM SchemaMigrations")]
        for step in S37_TABLES:self.assertEqual(1,recorded.count(step),step)
        self.assertEqual(common_db.DB_SCHEMA_VERSION,connection.execute("PRAGMA user_version").fetchone()[0])
    def test_schema_version_is_past_the_archive_step(self):self.assertGreaterEqual(common_db.DB_SCHEMA_VERSION,31)
    def test_fresh_database(self):
        with common_db.connection() as connection:
            self.check_tables(connection)
            indexes=[row[1] for row in connection.execute("PRAGMA index_list(AiExportHistory)")]
        self.assertIn("idx_ai_export_history_dataset",indexes)
    def test_database_at_22(self):
        connection=self.old_database(22,range(1,23))
        try:
            common_db.apply_migrations(connection)
            self.check_tables(connection)
            self.assertIn(30,[row[0] for row in connection.execute("SELECT version FROM SchemaMigrations")])
        finally:connection.close()
    def test_database_already_at_30_without_the_tables(self):
        connection=self.old_database(30,list(range(1,23))+[30])
        try:
            self.assertIsNone(connection.execute("SELECT name FROM sqlite_master WHERE name='AiExportHistory'").fetchone())
            common_db.apply_migrations(connection)
            self.check_tables(connection)
            connection.execute("INSERT INTO AiSplitAssignments(dataset_key,group_key,split,assigned_at) VALUES('d','scenario:x','train','t')");connection.commit()
            common_db.apply_migrations(connection)
            self.check_tables(connection)
            self.assertEqual(1,connection.execute("SELECT COUNT(*) FROM AiSplitAssignments").fetchone()[0])
        finally:connection.close()
    def test_recorded_steps_are_not_run_again(self):
        connection=self.old_database(30,list(range(1,31)))
        try:
            common_db.apply_migrations(connection)
            self.assertIsNone(connection.execute("SELECT name FROM sqlite_master WHERE name='AiExportRecords'").fetchone())
        finally:connection.close()
class TrackerTests(unittest.TestCase):
    def test_full_export_has_no_changes(self):
        tracker=incremental.IncrementalTracker()
        self.assertIsNone(tracker.observe(note_record("1")))
        self.assertFalse(tracker.is_incremental);self.assertIsNone(tracker.summary());self.assertEqual([],list(tracker.deletions()))
    def test_added_changed_unchanged_and_deleted(self):
        same=note_record("1");changed=note_record("2","New body");gone=note_record("3");new=note_record("4")
        tracker=incremental.IncrementalTracker("1.0.0",{same.id:same.content_hash,changed.id:OTHER_HASH,gone.id:gone.content_hash},export_id(1))
        self.assertEqual(incremental.UNCHANGED,tracker.observe(same))
        self.assertEqual(incremental.CHANGED,tracker.observe(changed))
        self.assertEqual(incremental.ADDED,tracker.observe(new))
        self.assertEqual(incremental.ADDED,tracker.observe(new))
        self.assertEqual({"base_version":"1.0.0","added":1,"changed":1,"unchanged":1,"deleted":1},tracker.summary())
        self.assertEqual([{"record_id":gone.id,"record_type":"note","change":"deleted","base_version":"1.0.0","last_content_hash":gone.content_hash}],list(tracker.deletions()))
        rows=dict((record_id,(content_hash,split)) for record_id,content_hash,split in tracker.record_rows({evaluation.scenario_key(same):"test","scenario:other":"train"}))
        self.assertEqual((same.content_hash,"test"),rows[same.id]);self.assertEqual("",rows[new.id][1]);self.assertNotIn(gone.id,rows)
        tracker.forget()
        self.assertEqual({},tracker.observed)
class HistoryStoreTests(IsolatedCase):
    def test_save_list_get_and_forget(self):
        record=note_record("1")
        stored=history.save_export(entry(1),[(record.id,record.content_hash,"train"),("bad id",HASH,"train"),(note_record("2").id,"md5:1","test")],{"scenario:"+record.id:"train","bad":"nowhere"})
        self.assertEqual(1,stored)
        history.save_export(entry(2,version="1.0.1",state="failed",message="The export failed (OSError). Its partial files were removed."),[(record.id,record.content_hash,"train")])
        history.save_export(entry(3,dataset_key="dataset-other"))
        listed=history.list_history("dataset-test")
        self.assertEqual(2,listed["total"]);self.assertEqual([export_id(2),export_id(1)],[item["export_id"] for item in listed["items"]])
        self.assertEqual(1,history.list_history(state="failed")["total"]);self.assertEqual(3,history.list_history()["total"])
        self.assertEqual([export_id(1)],[item["export_id"] for item in history.list_history(limit=1,offset=2)["items"]])
        detail=history.history_entry(export_id(1))
        self.assertEqual({"total":1,"by_split":{"train":1}},detail["records"]);self.assertEqual({"dataset_key":"dataset-test"},detail["settings"])
        self.assertEqual({"source":2},detail["counts"]);self.assertEqual(3,detail["files"]);self.assertEqual(HASH,detail["manifest_sha256"])
        self.assertEqual({"total":0,"by_split":{}},history.history_entry(export_id(2))["records"])
        self.assertEqual({"scenario:"+record.id:"train"},history.split_assignments("dataset-test"))
        self.assertEqual({record.id:record.content_hash},history.base_records(export_id(1)))
        self.assertEqual(export_id(1),history.latest_done("dataset-test")["export_id"])
        self.assertEqual("1.0.1",history.next_version("dataset-test","1.0.0"));self.assertEqual("2.0.0",history.next_version("dataset-test","2.0.0"));self.assertEqual("1.0.0",history.next_version("dataset-new","1.0.0"))
        self.assertEqual(1,history.forget(export_id(1)));self.assertEqual({},history.base_records(export_id(1)))
        self.assertEqual({"forgotten":1,"split_assignments":1},history.forget_dataset("dataset-test"))
        with self.assertRaises(ValueError):history.history_entry(export_id(1))
        for bad in ("aif-1","../x",None):
            with self.assertRaises(ValueError):history.get_entry(bad)
        with self.assertRaises(ValueError):history.list_history(limit=0)
        with self.assertRaises(ValueError):history.list_history(state="running")
        with self.assertRaises(ValueError):history.save_export(entry(9,state="running"))
    def test_old_entries_are_pruned_with_their_records(self):
        record=note_record("1")
        with mock.patch.object(history,"HISTORY_LIMIT",2):
            for number in range(1,5):history.save_export(entry(number,version=f"1.0.{number}"),[(record.id,record.content_hash,"")])
        self.assertEqual([export_id(4),export_id(3)],[item["export_id"] for item in history.list_history("dataset-test")["items"]])
        with common_db.connection() as connection:self.assertEqual({export_id(3),export_id(4)},{row[0] for row in connection.execute("SELECT export_id FROM AiExportRecords")})
    def test_entries_written_while_locked_are_kept_until_unlock(self):
        history.keep_unsaved(entry(5),[(note_record("1").id,HASH,"train")],{"scenario:x":"test"})
        common_db.set_locked(True)
        self.assertEqual(0,history.flush_unsaved())
        common_db.set_locked(False)
        self.assertEqual(1,history.list_history()["total"]);self.assertEqual({"scenario:x":"test"},history.split_assignments("dataset-test"))
    def test_only_settings_ids_and_hashes_are_stored(self):
        record=note_record("1","Secret body ApprovalBodyFake_test9")
        history.save_export(entry(1),[(record.id,record.content_hash,"train")],{"scenario:"+record.id:"train"})
        with common_db.connection() as connection:
            for table in ("AiExportHistory","AiExportRecords","AiSplitAssignments"):
                for row in connection.execute(f"SELECT * FROM {table}"):self.assertNotIn("ApprovalBodyFake_test9",json.dumps(list(row)))
class ProfileTests(IsolatedCase):
    def test_crud(self):
        saved=saved_profiles.save_profile("  Fake   web profile ",self.settings(dataset_key="adhoc",base_version="1.0.0",dataset_version="2.0.0"))
        uid=saved["id"]
        self.assertRegex(uid,r"^[0-9a-f]{16}$");self.assertEqual("Fake web profile",saved["name"])
        self.assertEqual("profile-"+uid,saved["dataset_key"]);self.assertEqual("profile-"+uid,saved["settings"]["dataset_key"])
        self.assertIsNone(saved["settings"]["base_version"]);self.assertEqual("2.0.0",saved["next_version"]);self.assertIsNone(saved["last_export"])
        self.assertTrue(saved["valid"]);self.assertEqual(service.normalize_config(saved["settings"],require_output=False),service.normalize_config(history.config_from_settings(service.normalize_config(saved["settings"],require_output=False)),require_output=False))
        self.assertEqual([uid],[item["id"] for item in saved_profiles.list_profiles()])
        updated=saved_profiles.save_profile("Fake renamed",self.settings(profiles=["sft","cpt"],split={"seed":7}),uid)
        self.assertEqual(("Fake renamed",["sft","cpt"],7),(updated["name"],updated["profiles"],updated["settings"]["split"]["seed"]))
        other=saved_profiles.save_profile("Fake second",self.settings())
        self.assertNotEqual(other["dataset_key"],updated["dataset_key"])
        with self.assertRaises(ValueError):saved_profiles.save_profile("fake RENAMED",self.settings())
        for bad in ({"sources":["db:TargetLoot"],"profiles":["rag"]},{"sources":["db:Notes"],"profiles":["nope"]},{"sources":["db:Notes"],"profiles":["rag"],"unknown":1},{"sources":["db:Notes"],"profiles":["rag"],"output":{"mode":"folder","folder":os.path.join(self.output,"missing")}},{"sources":["db:Notes"],"profiles":["rag"],"output":{"mode":"folder","folder":self.dir}}):
            with self.subTest(bad):
                with self.assertRaises(ValueError):saved_profiles.save_profile("Fake bad",bad)
        with self.assertRaises(ValueError):saved_profiles.save_profile("",self.settings())
        with self.assertRaises(ValueError):saved_profiles.save_profile("Fake",self.settings(),"0000000000000000")
        with self.assertRaises(ValueError):saved_profiles.get_profile("../etc")
        with_folder=saved_profiles.save_profile("Fake folder",self.settings(output={"mode":"zip","folder":self.output}))
        self.assertEqual((os.path.realpath(self.output),"zip"),(with_folder["output_folder"],with_folder["output_mode"]))
        self.assertEqual(os.path.realpath(self.output),saved_profiles.profile_folder(with_folder["id"]))
        self.assertEqual({"deleted":True,"id":uid,"history_forgotten":0,"split_assignments":0,"reviews_forgotten":0},saved_profiles.delete_profile(uid))
        with self.assertRaises(ValueError):saved_profiles.get_profile(uid)
        self.assertEqual(2,len(saved_profiles.list_profiles()))
    def test_without_encryption_or_keyring_the_key_lives_for_the_session_only(self):
        saved=saved_profiles.save_profile("Fake session",self.settings())
        self.assertEqual(("session",False),(saved["key_store"],saved["pseudonyms_stable"]))
        self.assertIsNone(saved_profiles.saved_pseudonym_key(saved["dataset_key"]))
        first=service.session_pseudonym_key(saved["dataset_key"])
        service.forget_session_keys()
        self.assertNotEqual(first,service.session_pseudonym_key(saved["dataset_key"]))
        self.keyring=FakeKeyring()
        upgraded=saved_profiles.save_profile("Fake session",self.settings(),saved["id"])
        self.assertEqual("keyring",upgraded["key_store"])
        current=service.session_pseudonym_key(saved["dataset_key"])
        self.assertEqual([bytes(current).hex()],list(self.keyring.values.values()))
    def test_keyring_key_survives_a_restart_and_is_never_returned(self):
        self.keyring=FakeKeyring()
        saved=saved_profiles.save_profile("Fake keyring",self.settings())
        self.assertEqual(("keyring",True),(saved["key_store"],saved["pseudonyms_stable"]))
        stored=list(self.keyring.values.values())[0]
        self.assertEqual(64,len(stored))
        self.assertEqual(stored,bytes(service.session_pseudonym_key(saved["dataset_key"])).hex())
        service.forget_session_keys()
        self.assertEqual(stored,bytes(service.session_pseudonym_key(saved["dataset_key"])).hex())
        payload=json.dumps([saved_profiles.list_profiles(),saved_profiles.get_profile(saved["id"])])
        self.assertNotIn(stored,payload);self.assertNotIn("pseudonym_key",payload)
        with common_db.connection() as connection:
            for row in connection.execute("SELECT * FROM AiExportProfiles"):self.assertNotIn(stored,json.dumps(list(row)))
        self.keyring.values.clear();service.forget_session_keys()
        renewed=bytes(service.session_pseudonym_key(saved["dataset_key"])).hex()
        self.assertNotEqual(stored,renewed);self.assertEqual([renewed],list(self.keyring.values.values()))
        saved_profiles.delete_profile(saved["id"])
        self.assertEqual({},self.keyring.values)
    def test_other_dataset_keys_never_touch_the_profile_table(self):
        with mock.patch.object(saved_profiles,"_rows",side_effect=AssertionError("database read")):
            for dataset_key in ("adhoc","other","profile-xyz","profile-"+"0"*15):self.assertIsNone(saved_profiles.saved_pseudonym_key(dataset_key))
            self.assertEqual("",saved_profiles.profile_for_dataset("adhoc"))
class StartTests(IsolatedCase):
    def test_base_version_must_be_a_finished_lower_export(self):
        config=self.settings(output={"mode":"folder","folder":self.output},dataset_key="dataset-test",base_version="1.0.0",dataset_version="1.0.1")
        with self.assertRaises(ValueError) as caught:incremental.start(config)
        self.assertIn("no finished export of version 1.0.0",str(caught.exception))
        history.save_export(entry(1))
        with self.assertRaises(ValueError) as caught:incremental.start(dict(config,dataset_version="1.0.0"))
        self.assertIn("higher",str(caught.exception))
        with mock.patch.object(jobs.MANAGER,"start",return_value={"job_id":export_id(7)}) as start:incremental.start(config)
        sent=start.call_args.kwargs
        self.assertIsInstance(sent["incremental"],incremental.IncrementalTracker);self.assertTrue(sent["incremental"].is_incremental)
        self.assertEqual({},sent["previous_assignments"])
        common_db.set_locked(True)
        with self.assertRaises(ValueError):incremental.start(config)
    def test_overrides_pick_the_version_and_base(self):
        history.save_export(entry(1,version="1.0.4"))
        config={"dataset_version":"1.0.0","base_version":None,"output":{"mode":"folder","folder":"x"}}
        self.assertEqual(("1.0.5","1.0.4"),(incremental.resolve(config,{},"dataset-test")["dataset_version"],incremental.resolve(config,{},"dataset-test")["base_version"]))
        self.assertIsNone(incremental.resolve(config,{"incremental":False},"dataset-test")["base_version"])
        chosen=incremental.resolve(config,{"dataset_version":"3.0.0","base_version":"1.0.4","output":{"mode":"zip"}},"dataset-test")
        self.assertEqual(("3.0.0","1.0.4",{"mode":"zip","folder":"x"}),(chosen["dataset_version"],chosen["base_version"],chosen["output"]))
        with self.assertRaises(ValueError):incremental.resolve(config,{"dataset_key":"other"},"dataset-test")
class BridgeTests(IsolatedCase):
    def test_new_methods_are_refused_while_locked(self):
        from Cores.Bridge import api
        bridge=api.Api()
        common_db.set_locked(True)
        for name in ("profiles_list","profile_get","profile_save","profile_delete","start_from_profile","history_list","history_get","history_forget","history_repeat"):
            with self.subTest(name):
                method=getattr(bridge.aiFutures,name)
                with self.assertRaises(ValueError) as caught:method() if name in ("profiles_list","history_list") else method({})
                self.assertIn("locked",str(caught.exception))
    def test_folders_must_be_picked_or_already_stored(self):
        from Cores.Bridge.ai_futures_api import AiFuturesAPI
        from test_ai_futures_service import FakeWindow
        bridge=AiFuturesAPI()
        with self.assertRaises(ValueError):bridge.profile_save({"name":"Fake","settings":self.settings(output={"folder":self.output})})
        bridge.bind(FakeWindow([self.output]));bridge.pick_output_folder()
        saved=bridge.profile_save({"name":"Fake","settings":self.settings(output={"folder":self.output})})
        fresh=AiFuturesAPI()
        again=fresh.profile_save({"id":saved["id"],"name":"Fake again","settings":saved["settings"]})
        self.assertEqual(os.path.realpath(self.output),again["output_folder"])
        other=tempfile.mkdtemp(prefix="loya_test_output_")
        try:
            with self.assertRaises(ValueError):fresh.profile_save({"id":saved["id"],"name":"Fake again","settings":self.settings(output={"folder":other})})
            with self.assertRaises(ValueError):fresh.start_from_profile(saved["id"],{"output":{"folder":other}})
        finally:shutil.rmtree(other,ignore_errors=True)
        with mock.patch.object(jobs.MANAGER,"start",return_value={"job_id":export_id(8)}) as start:fresh.start_from_profile(saved["id"],{"dataset_version":"1.2.0"},pin="")
        self.assertEqual((os.path.realpath(self.output),"1.2.0",None),(start.call_args.args[0]["output"]["folder"],start.call_args.args[0]["dataset_version"],start.call_args.kwargs["pin"]))
        self.assertEqual({"items":[],"total":0,"offset":0,"limit":50},fresh.history_list())
        with self.assertRaises(ValueError):fresh.history_forget()
        self.assertTrue(fresh.profile_delete(saved["id"],True)["deleted"])
class RepeatedExportTests(ExportCase):
    def setUp(self):
        super().setUp()
        self.keyring=FakeKeyring()
        self.keyring_patch=mock.patch.object(saved_profiles,"keyring_module",lambda:self.keyring);self.keyring_patch.start()
    def tearDown(self):
        self.keyring_patch.stop();history.forget_unsaved();incremental._trackers.clear()
        super().tearDown()
    def run_profile(self,uid,**overrides):
        snapshot=incremental.start_from_profile(uid,overrides,pin=self.pin,wait=True)
        self.assertEqual(jobs.DONE,snapshot["state"],snapshot["message"])
        return snapshot
    def split_of_records(self,export):
        with common_db.connection() as connection:return {row[0]:row[1] for row in connection.execute("SELECT record_id,split FROM AiExportRecords WHERE export_id=?",(export,))}
    def target_links(self,path):return {(item["source"],item["target"]) for item in read_jsonl(path,"metadata","relationships.jsonl") if str(item.get("target","")).startswith("target:t-")}
    def test_repeat_export_keeps_ids_splits_and_pseudonyms_and_lists_deletions(self):
        config=full_config(self.output,profiles=["rag","sft","cpt"])
        saved=saved_profiles.save_profile("Fake repeated",config)
        self.assertEqual("keyring",saved["key_store"])
        settings=saved["settings"]
        self.approve_everything(settings)
        first=self.run_profile(saved["id"])
        path_one=first["result"]["path"]
        self.assert_valid(path_one);self.assert_no_leaks(path_one)
        manifest_one=read_json(path_one,layout.MANIFEST_FILE)
        self.assertEqual(("1.0.0",None,0),(manifest_one["dataset_version"],manifest_one["base_version"],manifest_one["deletions"]))
        self.assertFalse(os.path.exists(os.path.join(path_one,"metadata","deletions.jsonl")))
        self.assertIsNone(first["result"]["changes"])
        provenance_one={item["record_id"]:item for item in read_jsonl(path_one,"metadata","provenance.jsonl")}
        self.assertTrue(all("change" not in item for item in provenance_one.values()))
        self.assertEqual(set(provenance_one),set(history.base_records(first["job_id"])))
        splits_one=self.split_of_records(first["job_id"])
        self.assertTrue({"train","validation","test"}&set(splits_one.values()))
        links_one=self.target_links(path_one)
        self.assertTrue(links_one)
        listed=history.list_history(profile_uid=saved["id"])["items"]
        self.assertEqual([(first["job_id"],"done","1.0.0")],[(item["export_id"],item["state"],item["dataset_version"]) for item in listed])
        self.assertEqual(first["result"]["manifest_sha256"],listed[0]["manifest_sha256"]);self.assertEqual(path_one,listed[0]["output_path"])
        self.assertEqual(("1.0.1","1.0.0"),(saved_profiles.get_profile(saved["id"])["next_version"],saved_profiles.get_profile(saved["id"])["next_base_version"]))
        service.forget_session_keys()
        deleted_id=models.stable_id("note","db:Notes","2");changed_id=models.stable_id("note","db:Notes","3");added_id=models.stable_id("note","db:Notes","50")
        self.assertIn(deleted_id,provenance_one);self.assertIn(changed_id,provenance_one)
        with common_db.connection() as connection:
            connection.execute("DELETE FROM Notes WHERE id=2")
            connection.execute("UPDATE Notes SET content='<p>Spray slowly, one password per window.</p>' WHERE id=3")
            connection.execute("INSERT INTO Notes(id,note_name,group_name,tags,content) VALUES(50,'Fake new note','Web','web','<p>Check the login form.</p>')")
        self.approve_everything(settings)
        second=self.run_profile(saved["id"])
        path_two=second["result"]["path"]
        self.assertTrue(path_two.endswith("-v1.0.1"))
        self.assert_valid(path_two);self.assert_no_leaks(path_two)
        manifest_two=read_json(path_two,layout.MANIFEST_FILE)
        deletions=read_jsonl(path_two,"metadata","deletions.jsonl")
        self.assertEqual(("1.0.1","1.0.0"),(manifest_two["dataset_version"],manifest_two["base_version"]))
        self.assertEqual(len(deletions),manifest_two["deletions"]);self.assertIn(deleted_id,{item["record_id"] for item in deletions})
        self.assertTrue(all(item["change"]=="deleted" and item["base_version"]=="1.0.0" and item["record_id"] in provenance_one and item["last_content_hash"]==provenance_one[item["record_id"]]["content_hash"] for item in deletions))
        self.assertIn("metadata/deletions.jsonl",{item["path"] for item in manifest_two["files"]})
        provenance_two={item["record_id"]:item for item in read_jsonl(path_two,"metadata","provenance.jsonl")}
        self.assertEqual("changed",provenance_two[changed_id]["change"]);self.assertEqual("added",provenance_two[added_id]["change"])
        self.assertTrue(set(provenance_one)-{item["record_id"] for item in deletions}<=set(provenance_two))
        self.assertFalse({item["record_id"] for item in deletions}&set(provenance_two))
        self.assertFalse([item for item in deletions if item["record_type"]=="target_observation"])
        changes=second["result"]["changes"]
        self.assertEqual(changes["deleted"],len(deletions));self.assertGreaterEqual(changes["changed"],1);self.assertGreaterEqual(changes["added"],1);self.assertGreater(changes["unchanged"],0)
        self.assertEqual(len(provenance_two),changes["added"]+changes["changed"]+changes["unchanged"])
        for kind in ("added","changed","unchanged"):self.assertEqual(changes[kind],sum(1 for item in provenance_two.values() if item["change"]==kind),kind)
        self.assertEqual(links_one-{link for link in links_one if link[0]==deleted_id},{link for link in self.target_links(path_two) if link[0] in provenance_one})
        splits_two=self.split_of_records(second["job_id"])
        common=[record_id for record_id in splits_one if record_id in splits_two and splits_one[record_id]]
        self.assertTrue(common)
        self.assertEqual({record_id:splits_one[record_id] for record_id in common},{record_id:splits_two[record_id] for record_id in common})
        entry_two=history.history_entry(second["job_id"])
        self.assertEqual(("1.0.0",changes,len(deletions)),(entry_two["base_version"],entry_two["changes"],entry_two["deletions"]))
        repeated=incremental.repeat(second["job_id"],{},pin=self.pin,wait=True)
        self.assertEqual(jobs.DONE,repeated["state"],repeated["message"])
        self.assertEqual({"base_version":"1.0.1","added":0,"changed":0,"unchanged":len(provenance_two),"deleted":0},repeated["result"]["changes"])
        self.assert_valid(repeated["result"]["path"])
        self.assertEqual(0,read_json(repeated["result"]["path"],layout.MANIFEST_FILE)["deletions"])
        self.assertEqual(["1.0.2","1.0.1","1.0.0"],[item["dataset_version"] for item in history.list_history(saved["dataset_key"])["items"]])
        self.assertEqual(saved["id"],history.history_entry(repeated["job_id"])["profile_id"])
    def test_failed_and_ad_hoc_exports_are_recorded(self):
        config=full_config(self.output,profiles=["rag"],sources=["db:Notes"],include_review=False)
        self.approve_everything(config)
        with mock.patch.object(service.ExportRun,"write",side_effect=OSError("disk full at /home/fake")):snapshot=incremental.start(config,pin=self.pin,wait=True)
        self.assertEqual(jobs.FAILED,snapshot["state"])
        done=incremental.start(config,pin=self.pin,wait=True)
        self.assertEqual(jobs.DONE,done["state"])
        items=history.list_history("adhoc")["items"]
        self.assertEqual([("done",done["job_id"]),("failed",snapshot["job_id"])],[(item["state"],item["export_id"]) for item in items])
        self.assertNotIn("/home/fake",json.dumps(items));self.assertIsNone(items[0]["profile_id"])
        self.assertEqual({"total":0,"by_split":{}},history.history_entry(snapshot["job_id"])["records"])
@unittest.skipUnless(db_driver.has_sqlcipher(),"sqlcipher3 not installed")
class EncryptedMetadataTests(ExportCase):
    encrypted=True
    def setUp(self):
        super().setUp()
        self.keyring_patch=mock.patch.object(saved_profiles,"keyring_module",lambda:None);self.keyring_patch.start()
    def tearDown(self):
        self.keyring_patch.stop();history.forget_unsaved();incremental._trackers.clear()
        super().tearDown()
    def test_profile_key_and_history_live_in_the_encrypted_database(self):
        saved=saved_profiles.save_profile(PROFILE_MARKER,full_config(self.output,profiles=["rag"],sources=["db:Notes"],include_review=False))
        self.assertEqual(("encrypted",True),(saved["key_store"],saved["pseudonyms_stable"]))
        stored=secret_store.get(saved_profiles.SECRET_PREFIX+saved["id"])
        self.assertEqual(stored,bytes(service.session_pseudonym_key(saved["dataset_key"])).hex())
        self.approve_everything(saved["settings"])
        snapshot=incremental.start_from_profile(saved["id"],{},pin=self.pin,wait=True)
        self.assertEqual(jobs.DONE,snapshot["state"],snapshot["message"])
        self.assertEqual(1,history.list_history(saved["dataset_key"])["total"])
        self.assertNotIn(stored,json.dumps([snapshot,saved_profiles.get_profile(saved["id"]),history.history_entry(snapshot["job_id"])]))
        service.forget_session_keys()
        self.assertEqual(stored,bytes(service.session_pseudonym_key(saved["dataset_key"])).hex())
        common_db.wait_idle(5)
        self.assertEqual("encrypted",db_driver.file_kind(common_db.db_path()))
        for name in (common_db.db_path(),common_db.db_path()+"-wal"):
            if os.path.isfile(name):
                with open(name,"rb") as handle:raw=handle.read()
                for marker in (stored.encode(),PROFILE_MARKER.encode(),b"AiExportProfiles",b"AiExportHistory",snapshot["job_id"].encode(),saved["id"].encode()):self.assertNotIn(marker,raw)
        security.lock_now("test")
        with self.assertRaises(common_db.DatabaseLocked):history.list_history()
        with self.assertRaises(ValueError):incremental.start_from_profile(saved["id"],{},pin=self.pin)
        self.assertIsNone(saved_profiles.load_key(saved["id"],"session"))
        with self.assertRaises(saved_profiles.KeyUnavailable):saved_profiles.load_key(saved["id"],"encrypted")
if __name__=="__main__":unittest.main()
