import json,os,unittest,zipfile
from unittest import mock
from _isolate import IsolatedData
from Cores import common_db,db_driver,doc_store,recycle_bin,target_profiles
from Cores.Services import security_service as sec
from Cores.Services import targets_service as ts
from Cores.Services import work_export as we
from Cores.Services import work_import as wi
from Cores.Services.profiles import migrate,shards
from test_profile_shards import Base,host,hosts,FAST_KDF,EPIN
class SwitchFiles(Base):
    def setUp(self):
        super().setUp()
        self.patches=[mock.patch.object(shards,"SHARD_MIN_PROFILES",5)]
        for patch in self.patches:patch.start()
    def tearDown(self):
        for patch in self.patches:patch.stop()
        super().tearDown()
    def store_rows(self,workspace=None):return [row for row in ts.Store(workspace).targets]
    def backup_rows(self,workspace="default"):
        with common_db.connection() as con:
            return {row[0]:row[1] for row in con.execute("SELECT kind,data FROM ProfileStoreBackups WHERE workspace_id=?",(workspace,)).fetchall()}
    def test_a_small_workspace_keeps_one_document(self):
        self.put_plain(self.target(),hosts(4))
        self.assertEqual(4,len(self.store_rows()))
        self.assertIsNone(self.manifest(self.target()))
        self.assertEqual([],self.shard_names())
    def test_the_profile_count_switches_it_on_at_the_next_load(self):
        original=self.put_plain(self.target(),hosts(4))
        store=ts.Store()
        ok,_message,_row=store.create_profile_target("new one","host")
        self.assertTrue(ok)
        self.assertIsNone(self.manifest(self.target()))
        before=json.loads(self.raw_doc(self.target()))
        rows=self.store_rows()
        self.assertIsNotNone(self.manifest(self.target()))
        self.assertEqual(5,len(self.shard_names()))
        self.assertEqual(before,doc_store.read_json(self.target(),[]))
        self.assertEqual(5,len(rows))
        self.assertEqual(before,json.loads(self.backup_rows()["pre_shard"]))
        self.assertNotEqual(original,self.backup_rows()["pre_shard"])
        status=ts.storage_status()
        self.assertEqual(("sharded",5,True),(status["mode"],status["profiles"],status["last_parity"]["ok"]))
    def test_the_size_switches_it_on(self):
        self.put_plain(self.target(),hosts(2))
        with mock.patch.object(shards,"SHARD_MIN_BYTES",500):ts.Store()
        self.assertIsNotNone(self.manifest(self.target()))
    def test_a_store_works_the_same_on_split_storage(self):
        self.put_plain(self.target(),hosts(6))
        store=ts.Store()
        self.assertIsNotNone(self.manifest(self.target()))
        target_id="t00002"
        self.assertTrue(store.mutate(target_id,lambda work:work.__setitem__("name","renamed"))[0])
        self.assertTrue(store.set_live_target(target_id)[0])
        self.assertTrue(store.delete_target("t00004")[0])
        ok,_message,created=store.create_profile_target("added","host")
        self.assertTrue(ok)
        shards.clear_cache()
        fresh=ts.Store()
        names={row["id"]:row["name"] for row in fresh.targets}
        self.assertEqual("renamed",names[target_id]);self.assertNotIn("t00004",names);self.assertIn(created["id"],names)
        self.assertEqual("live",fresh.get_target(target_id)["status"])
        stale=ts.Store()
        self.assertTrue(ts.Store().mutate("t00001",lambda work:work.__setitem__("name","other window"))[0])
        self.assertTrue(stale.mutate("t00003",lambda work:work.__setitem__("name","stale window"))[0])
        names={row["id"]:row["name"] for row in ts.Store().targets}
        self.assertEqual(("other window","stale window"),(names["t00001"],names["t00003"]))
    def test_a_failed_parity_check_keeps_one_document_and_stops_after_three_tries(self):
        original=self.put_plain(self.target(),hosts(6))
        calls=[]
        real=shards.switch_on
        def counted(*arguments,**keywords):
            calls.append(1);return real(*arguments,**keywords)
        with mock.patch.object(shards,"_parity",side_effect=shards.ShardError("Parity check failed at profile 3.")),mock.patch.object(shards,"switch_on",counted):
            for _round in range(5):self.assertEqual(6,len(self.store_rows()))
        self.assertEqual(3,len(calls))
        self.assertEqual(original,self.raw_doc(self.target()))
        self.assertEqual([],[name for name in self.shard_names() if not name.endswith(".tmp")])
        status=ts.storage_status()
        self.assertEqual(("single",3),(status["mode"],status["attempts"]))
        self.assertIn("Parity check failed",status["last_error"])
        self.assertFalse(status["last_parity"]["ok"])
        self.assertTrue(ts.store_split()["ok"])
        self.assertEqual("sharded",ts.storage_status()["mode"])
    def test_store_as_one_document_again_and_back(self):
        self.put_plain(self.target(),hosts(7))
        rows=self.store_rows()
        self.assertEqual("sharded",ts.storage_status()["mode"])
        result=ts.store_as_one_document()
        self.assertTrue(result["ok"],result)
        self.assertEqual(rows,json.loads(self.raw_doc(self.target())))
        self.assertEqual([],self.shard_names())
        self.assertEqual(rows,self.store_rows())
        status=ts.storage_status()
        self.assertEqual(("single",True),(status["mode"],status["kept_as_one"]))
        self.assertTrue(ts.store_split()["ok"])
        self.assertEqual(("sharded",False),(ts.storage_status()["mode"],ts.storage_status()["kept_as_one"]))
        self.assertEqual(rows,self.store_rows())
    def test_store_as_one_document_refuses_when_a_part_is_missing(self):
        self.put_plain(self.target(),hosts(6))
        self.store_rows()
        name=self.shard_names()[0]
        if self.encrypted:
            con=doc_store._con()
            try:con.execute("DELETE FROM AppDocs WHERE name=?",(name,));con.commit()
            finally:con.close()
        else:os.remove(os.path.join(self.dir,*name.split("/")))
        result=ts.store_as_one_document()
        self.assertFalse(result["ok"])
        self.assertIn("cannot be read",result["message"])
        self.assertIsNotNone(self.manifest(self.target()))
    def test_an_older_one_document_backup_loads_and_splits_again(self):
        self.put_plain(self.target(),hosts(8))
        self.store_rows()
        older=[host(index,"older") for index in range(6)]
        self.put_plain(self.target(),older)
        shards.clear_cache()
        rows=self.store_rows()
        self.assertEqual([row["id"] for row in older],[row["id"] for row in rows])
        self.assertIsNotNone(self.manifest(self.target()))
        self.assertEqual(older,doc_store.read_json(self.target(),[]))
        with mock.patch.object(shards,"GRACE_SECONDS",0):shards.cleanup(self.target())
        self.assertEqual(6,len(self.shard_names()))
    def test_a_crash_while_splitting_leaves_the_one_document(self):
        original=self.put_plain(self.target(),hosts(6))
        if self.encrypted:
            with mock.patch.object(shards,"_parity",side_effect=KeyboardInterrupt()):
                with self.assertRaises(KeyboardInterrupt):shards.switch_on("default")
            self.assertEqual([],self.shard_names())
        else:
            real=shards._replace
            def crash(source,target):
                if os.path.basename(target)=="Targets.json":raise KeyboardInterrupt()
                return real(source,target)
            with mock.patch.object(shards,"_replace",crash),mock.patch.object(shards,"_remove_file",lambda full:True):
                with self.assertRaises(KeyboardInterrupt):shards.switch_on("default")
            self.assertEqual(7,len(self.shard_names()))
        self.assertEqual(original,self.raw_doc(self.target()))
        shards.clear_cache()
        self.assertEqual(hosts(6),doc_store.read_json(self.target(),[]))
        rows=self.store_rows()
        self.assertIsNotNone(self.manifest(self.target()))
        with mock.patch.object(shards,"GRACE_SECONDS",0):shards.cleanup(self.target())
        self.assertEqual(6,len(self.shard_names()))
        shards.clear_cache()
        self.assertEqual(rows,self.store_rows())
    def test_recycle_bin_delete_and_restore(self):
        self.put_plain(self.target(),hosts(6))
        store=ts.Store()
        self.assertTrue(store.delete_target("t00003")[0])
        self.assertNotIn("t00003",[row["id"] for row in doc_store.read_json(self.target(),[])])
        with common_db.connection() as con:entry_id=con.execute("SELECT id FROM RecycleBin WHERE entity_type=?",(recycle_bin.TYPE_TARGET,)).fetchone()[0]
        self.assertEqual((True,"Restored"),recycle_bin.restore_entry(entry_id))
        shards.clear_cache()
        rows=doc_store.read_json(self.target(),[])
        self.assertIn("t00003",[row["id"] for row in rows])
        self.assertEqual(6,len(rows))
        self.assertIsNotNone(self.manifest(self.target()))
    def test_a_failed_restore_keeps_the_recycle_bin_entry(self):
        self.put_plain(self.target(),hosts(6))
        self.assertTrue(ts.Store().delete_target("t00003")[0])
        with common_db.connection() as con:entry_id=con.execute("SELECT id FROM RecycleBin").fetchone()[0]
        with mock.patch.object(shards,"_write_db" if self.encrypted else "_write_files",side_effect=OSError("disk full")):ok,_message=recycle_bin.restore_entry(entry_id)
        self.assertFalse(ok)
        with common_db.connection() as con:self.assertEqual(1,con.execute("SELECT COUNT(*) FROM RecycleBin").fetchone()[0])
    def test_deleting_a_workspace_drops_its_parts_and_copies(self):
        ok,_message,workspace=target_profiles.create_profile("Client")
        self.assertTrue(ok)
        self.put_plain(self.target(workspace),hosts(6))
        self.store_rows(workspace)
        self.assertEqual(6,len(self.shard_names(workspace)))
        self.assertIn("pre_shard",self.backup_rows(workspace))
        self.assertTrue(ts.delete_profile(workspace)[0])
        self.assertEqual({},self.backup_rows(workspace))
        self.assertEqual([],self.shard_names(workspace))
    def test_an_upgrade_backup_of_split_storage_holds_the_rows(self):
        self.put_plain(self.target(),hosts(6))
        self.store_rows()
        old=[{"id":"old%d"%index,"name":"legacy-%d"%index,"values":{}} for index in range(2)]
        self.assertTrue(doc_store.write_json(self.target(),doc_store.read_json(self.target(),[])+old))
        with common_db.connection() as con:con.execute("DELETE FROM TargetsV1Backup")
        ts.Store()
        with common_db.connection() as con:text=con.execute("SELECT data FROM TargetsV1Backup WHERE doc_name='Targets.json'").fetchone()[0]
        self.assertEqual(8,len(json.loads(text)))
        self.assertIsNone(shards.parse_manifest(text))
    def test_work_export_carries_whole_lists_and_import_writes_parts(self):
        self.put_plain(self.target(),hosts(6))
        rows=self.store_rows()
        out=os.path.join(self.dir,"..",os.path.basename(self.dir)+"_work.zip")
        self.addCleanup(lambda:os.path.isfile(out) and os.remove(out))
        we.export_work_zip(out,pin=EPIN if self.encrypted else None)
        with zipfile.ZipFile(out) as archive:
            names=archive.namelist()
            exported=json.loads(archive.read("docs/Targets.json"))
        self.assertFalse([name for name in names if "/targets/" in name])
        self.assertEqual(rows,exported)
        self.assertTrue(ts.store_as_one_document()["ok"])
        self.assertTrue(ts.store_split()["ok"])
        changed=self.store_rows()[:3]
        self.assertTrue(doc_store.write_json(self.target(),changed))
        wi.apply(out,mode="merge",clash="skip")
        shards.clear_cache()
        merged=doc_store.read_json(self.target(),[])
        self.assertEqual(sorted(row["id"] for row in rows),sorted(row["id"] for row in merged))
        self.assertIsNotNone(self.manifest(self.target()))
        wi.apply(out,mode="replace")
        shards.clear_cache()
        self.assertEqual(sorted(row["id"] for row in rows),sorted(row["id"] for row in doc_store.read_json(self.target(),[])))
    def test_a_save_projects_and_writes_only_changed_profiles_while_nothing_else_changed(self):
        from Cores.Services.profiles import element_config,model
        self.put_plain(self.target(),hosts(8))
        store=ts.Store()
        calls=[]
        real=model.project
        def counted(row,config):
            calls.append(row.get("id"));return real(row,config)
        change=lambda name:(lambda work:work.__setitem__("name",name))
        with mock.patch.object(model,"project",counted):
            self.assertTrue(store.mutate("t00001",change("first"))[0])
            self.assertEqual(8,len(calls))
            calls.clear();manifest=self.manifest(self.target())
            self.assertTrue(store.mutate("t00002",change("second"))[0])
            self.assertEqual(["t00002"],calls)
            after=self.manifest(self.target())
            self.assertEqual(["t00002"],[key for key in after["order"] if after["shards"][key]["doc"]!=manifest["shards"][key]["doc"]])
            calls.clear()
            self.assertTrue(ts.Store().mutate("t00003",change("third"))[0])
            self.assertEqual(["t00003"],calls)
            calls.clear()
            element_config._write_state(element_config._read_state())
            self.assertTrue(ts.Store().mutate("t00004",change("fourth"))[0])
            self.assertEqual(8,len(calls))
            calls.clear()
            self.assertTrue(doc_store.write_json(self.target(),doc_store.read_json(self.target(),[])))
            other=doc_store.read_json(self.target(),[]);other[5]["name"]="written elsewhere"
            self.assertTrue(doc_store.write_json(self.target(),other))
            self.assertTrue(ts.Store().mutate("t00006",change("sixth"))[0])
            self.assertEqual(8,len(calls))
        shards.clear_cache()
        names={row["id"]:row["name"] for row in ts.Store().targets}
        self.assertEqual(("first","second","third","fourth","written elsewhere","sixth"),tuple(names["t0000%d"%index] for index in range(1,7)))
    def test_reused_parts_never_take_another_profile(self):
        path=self.split([{"id":"x","name":"one"},{"id":"x","name":"two"},{"id":"x_d2","name":"real x_d2"},{"id":"y","name":"y"}])
        rows=[{"id":"x_d2","name":"real x_d2"},{"id":"x","name":"two"},{"id":"x","name":"one"},{"id":"y","name":"y changed"}]
        self.assertTrue(shards.write(path,rows,{"y"}))
        shards.clear_cache()
        self.assertEqual(rows,doc_store.read_json(path,[]))
        keys=self.manifest(path)["order"]
        self.assertEqual(len(keys),len(set(keys)))
class SwitchDatabase(SwitchFiles):
    encrypted=True
class EncryptionSwitch(Base):
    def test_split_storage_moves_into_the_database_and_back(self):
        if not db_driver.has_sqlcipher():self.skipTest("sqlcipher3 not installed")
        with mock.patch.object(shards,"SHARD_MIN_PROFILES",5):
            self.put_plain(self.target(),hosts(9))
            rows=ts.Store().targets
            self.assertEqual(9,len(self.shard_names()))
            self._kdf=sec._KDF;sec._KDF=FAST_KDF;sec.clear_session_pin()
            self.addCleanup(lambda:(sec.clear_session_pin(),common_db.set_locked(False),setattr(sec,"_KDF",self._kdf)))
            ok,message=sec.set_encryption(True,new_pin=EPIN);self.assertTrue(ok,message)
            self.encrypted=True
            shards.clear_cache()
            self.assertFalse(os.path.exists(self.target()))
            for folder,_dirs,files in os.walk(self.dir):
                for name in files:
                    with open(os.path.join(folder,name),"rb") as handle:self.assertNotIn(b"host-3",handle.read(),name)
            self.assertEqual(9,len(self.shard_names()))
            self.assertEqual(rows,ts.Store().targets)
            self.assertTrue(ts.Store().mutate("t00001",lambda work:work.__setitem__("name","while encrypted"))[0])
            rows=ts.Store().targets
            sec.unlock(EPIN)
            ok,message=sec.set_encryption(False,pin=EPIN);self.assertTrue(ok,message)
            self.encrypted=False
            shards.clear_cache()
            self.assertTrue(os.path.isfile(self.target()))
            self.assertIsNotNone(self.manifest(self.target()))
            self.assertEqual(rows,ts.Store().targets)
            self.assertEqual("while encrypted",ts.Store().get_target("t00001")["name"])
if __name__=="__main__":unittest.main()
