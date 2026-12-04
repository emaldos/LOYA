import json,os,time,unittest
from unittest import mock
from _isolate import IsolatedData
from Cores import common_db,crypto_store,db_driver,doc_store,settings_lock
from Cores.Services import security_service as sec
from Cores.Services.profiles import shards
FAST_KDF={"name":"argon2id","m_kib":8192,"t":1,"p":1} if crypto_store.has_argon2() else {"name":"scrypt","n":2**14,"r":8,"p":1}
EPIN="4821937650"
def host(index,note=""):
    return {"id":"t%05d"%index,"name":"host-%d"%index,"status":"not_used","engagement_status":"not_started","values":{},"created":"2026-12-01T00:00:00+00:00","updated":"2026-12-01T00:00:00+00:00","schema":2,"kind":"host","revision":1,"profile":{"fields":{"network.ipv4_addresses":[{"id":"v_%012x"%index,"value":"10.0.%d.%d"%(index//250,index%250),"note":note}]},"records":{},"ports":[],"element_values":{},"defaults":{},"extra":[],"imports":[]}}
def hosts(count):return [host(index) for index in range(count)]
class Base(unittest.TestCase):
    encrypted=False
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        common_db.set_locked(False)
        with common_db.connection() as con:common_db.ensure_schema(con)
        shards.clear_cache();shards._CLEANED.clear()
        if self.encrypted:
            if not db_driver.has_sqlcipher():self.skipTest("sqlcipher3 not installed")
            self._kdf=sec._KDF;sec._KDF=FAST_KDF;sec.clear_session_pin()
            ok,message=sec.set_encryption(True,new_pin=EPIN);self.assertTrue(ok,message)
    def tearDown(self):
        if self.encrypted:
            sec.clear_session_pin();common_db.set_locked(False);sec._KDF=self._kdf
        shards.clear_cache()
        self.iso.stop()
    def target(self,workspace="default"):
        if workspace=="default":return os.path.join(self.dir,"Targets.json")
        return os.path.join(self.dir,"Profiles",workspace,"Targets.json")
    def rel(self,path):return os.path.relpath(path,self.dir).replace("\\","/")
    def raw_doc(self,path):
        if self.encrypted:
            row=doc_store._row(self.rel(path))
            return row[0] if row else None
        if not os.path.isfile(path):return None
        with open(path,encoding="utf-8") as handle:return handle.read()
    def manifest(self,path):return shards.parse_manifest(self.raw_doc(path))
    def shard_names(self,workspace="default"):
        prefix="Profiles/%s/targets/"%workspace
        if self.encrypted:return sorted(name for name in doc_store.list_names(prefix))
        folder=os.path.join(self.dir,"Profiles",workspace,"targets")
        return sorted(prefix+name for name in os.listdir(folder)) if os.path.isdir(folder) else []
    def put_plain(self,path,rows):
        text=json.dumps(rows,ensure_ascii=False,indent=2)
        if self.encrypted:doc_store.put_raw(self.rel(path),text)
        else:
            os.makedirs(os.path.dirname(path),exist_ok=True)
            with open(path,"w",encoding="utf-8") as handle:handle.write(text)
        return text
    def split(self,rows,workspace="default"):
        path=self.target(workspace)
        self.put_plain(path,rows)
        result=shards.switch_on(workspace,path)
        self.assertTrue(result["ok"],result)
        return path
class EngineFiles(Base):
    def test_doc_patterns_match_segment_by_segment(self):
        for rel in ("Profiles/ab12/targets/t1.3-abcdef.json","Profiles/ab12/Targets.json","graph_layouts.json","ai_sessions/x.json"):self.assertTrue(doc_store.is_doc_path(os.path.join(self.dir,*rel.split("/"))),rel)
        for rel in ("Profiles/ab12/targets/x/t1.json","Profiles/a/b/Targets.json","targets/t1.json","Profiles/ab12/targets/.json"):self.assertFalse(doc_store.is_doc_path(os.path.join(self.dir,*rel.split("/"))),rel)
        self.assertEqual("default",doc_store.workspace_of("Targets.json"));self.assertEqual("ab12",doc_store.workspace_of("Profiles/ab12/Targets.json"));self.assertIsNone(doc_store.workspace_of("Profiles/default/Targets.json"));self.assertIsNone(doc_store.workspace_of("Targes.json"))
    def test_manifest_round_trip_through_every_read_path(self):
        rows=hosts(30)
        path=self.split(rows)
        self.assertIsNotNone(self.manifest(path))
        self.assertTrue(doc_store.is_sharded(path))
        self.assertEqual(30,len(self.shard_names()))
        self.assertEqual(rows,doc_store.read_json(path,[]))
        self.assertEqual(rows,json.loads(doc_store.get_raw("Targets.json")[0]))
        self.assertEqual(rows,settings_lock.read_json(path,[]))
        self.assertEqual(rows,settings_lock.load_json(path,[]))
        self.assertTrue(doc_store.active(path))
        self.assertTrue(doc_store.exists(path))
    def test_a_workspace_folder_holds_its_own_parts(self):
        path=self.split(hosts(5),"ab12cd")
        self.assertEqual(5,len(self.shard_names("ab12cd")))
        self.assertEqual(hosts(5),doc_store.read_json(path,[]))
    def test_only_changed_profiles_are_written(self):
        rows=hosts(20)
        path=self.split(rows)
        before=self.manifest(path)
        rows[7]=host(7,"changed")
        self.assertTrue(doc_store.write_json(path,rows))
        after=self.manifest(path)
        self.assertEqual(before["generation"]+1,after["generation"])
        changed=[key for key in after["order"] if after["shards"][key]["doc"]!=before["shards"][key]["doc"]]
        self.assertEqual(["t00007"],changed)
        shards.clear_cache()
        self.assertEqual(rows,doc_store.read_json(path,[]))
    def test_unchanged_rows_write_nothing(self):
        rows=hosts(10)
        path=self.split(rows)
        mark=doc_store.signature(path)
        with mock.patch.object(shards,"_write_file",side_effect=AssertionError("written")),mock.patch.object(doc_store,"put_raw",side_effect=AssertionError("written")):self.assertTrue(doc_store.write_json(path,hosts(10)))
        self.assertEqual(mark,doc_store.signature(path))
    def test_signature_changes_on_every_write(self):
        rows=hosts(4)
        path=self.split(rows)
        seen={doc_store.signature(path)}
        for index in range(3):
            rows[0]=host(0,"n%d"%index);time.sleep(0.01)
            self.assertTrue(doc_store.write_json(path,rows))
            seen.add(doc_store.signature(path))
        self.assertEqual(4,len(seen))
    def test_order_removal_and_addition(self):
        rows=hosts(8)
        path=self.split(rows)
        rows=[rows[3],rows[1]]+[host(100)]+rows[5:]
        self.assertTrue(doc_store.write_json(path,rows))
        shards.clear_cache()
        self.assertEqual(rows,doc_store.read_json(path,[]))
        self.assertEqual([row["id"] for row in rows],self.manifest(path)["order"])
    def test_odd_rows_round_trip_exactly(self):
        rows=[{"id":"Abc","name":"a"},{"id":"abc","name":"b"},{"id":"CON","name":"c"},{"id":"a/../b","name":"d"},{"id":"x","name":"e"},{"id":"x","name":"dup"},{"name":"no id"},{"name":"no id"},"text",7,None,[1,2],{"id":12,"name":"number id"},{"id":"ü-ñ","name":"ünïcödé ✓"}]
        path=self.split(rows)
        shards.clear_cache()
        self.assertEqual(rows,doc_store.read_json(path,[]))
        keys=self.manifest(path)["order"]
        self.assertEqual(len(keys),len({key.lower() for key in keys}))
        rows[5]={"id":"x","name":"dup changed"}
        self.assertTrue(doc_store.write_json(path,rows))
        shards.clear_cache()
        self.assertEqual(rows,doc_store.read_json(path,[]))
    def test_an_empty_list_stays_split_and_reads_empty(self):
        path=self.split(hosts(3))
        self.assertTrue(doc_store.write_json(path,[]))
        self.assertEqual([],doc_store.read_json(path,None))
        self.assertIsNotNone(self.manifest(path))
    def test_writing_a_non_list_stores_one_document(self):
        path=self.split(hosts(3))
        self.assertTrue(doc_store.write_json(path,{"odd":True}))
        self.assertIsNone(self.manifest(path))
        self.assertEqual({"odd":True},doc_store.read_json(path,None))
    def test_remove_takes_every_part(self):
        path=self.split(hosts(6))
        self.assertTrue(doc_store.remove(path))
        self.assertFalse(doc_store.exists(path))
        self.assertEqual([],self.shard_names())
        self.assertEqual("missing",doc_store.read_json(path,"missing"))
    def test_the_parse_cache_rereads_only_changed_parts(self):
        rows=hosts(25)
        path=self.split(rows)
        shards.clear_cache()
        asked=[]
        real=shards._fetch
        def counting(names,con=None):
            asked.append(len(names));return real(names,con)
        with mock.patch.object(shards,"_fetch",counting):
            self.assertEqual(rows,doc_store.read_json(path,[]))
            self.assertEqual(rows,doc_store.read_json(path,[]))
            rows[2]=host(2,"from another process")
            with mock.patch.object(shards,"_remember",lambda rel,plan:None):self.assertTrue(doc_store.write_json(path,rows))
            self.assertEqual(rows,doc_store.read_json(path,[]))
        self.assertEqual([25,1],asked)
    def test_cached_text_is_never_shared_with_a_caller(self):
        path=self.split(hosts(3))
        first=doc_store.read_json(path,[])
        first[0]["name"]="mutated by a caller"
        self.assertEqual("host-0",doc_store.read_json(path,[])[0]["name"])
    def test_a_missing_part_is_recovered_from_the_copy_taken_before_the_split(self):
        rows=hosts(6)
        path=self.split(rows)
        name=next(name for name in self.shard_names() if "/t00004." in name)
        self.drop(name)
        shards.clear_cache()
        with mock.patch.object(shards.time,"sleep"):self.assertEqual(rows,doc_store.read_json(path,[]))
        self.assertEqual(1,shards.status("default")["damage"]["recovered"])
    def test_a_missing_part_without_any_copy_drops_only_that_profile(self):
        rows=hosts(6)
        path=self.split(rows)
        rows[4]=host(4,"newer than the copy")
        self.assertTrue(doc_store.write_json(path,rows))
        with common_db.connection() as con:con.execute("DELETE FROM ProfileStoreBackups WHERE kind='pre_shard'")
        name=next(name for name in self.shard_names() if "/t00004." in name and self.manifest(path)["shards"]["t00004"]["doc"] in name)
        self.drop(name)
        shards.clear_cache()
        with mock.patch.object(shards.time,"sleep"):found=doc_store.read_json(path,[])
        if self.encrypted:
            self.assertEqual(rows[:4]+rows[5:],found)
            self.assertEqual(1,shards.status("default")["damage"]["missing"])
        else:
            self.assertEqual(rows[:4]+[host(4)]+rows[5:],found)
            self.assertEqual(1,shards.status("default")["damage"]["recovered"])
    def test_a_part_with_other_content_is_read_but_reported(self):
        rows=hosts(3)
        path=self.split(rows)
        name=next(name for name in self.shard_names() if "/t00001." in name)
        self.replace_text(name,json.dumps(host(1,"edited by hand")))
        shards.clear_cache()
        with mock.patch.object(shards.time,"sleep"):self.assertEqual("edited by hand",doc_store.read_json(path,[])[1]["profile"]["fields"]["network.ipv4_addresses"][0]["note"])
        self.assertEqual(1,shards.status("default")["damage"]["parts"])
        with self.assertRaises(shards.ShardError):shards._snapshot("Targets.json",strict=True)
    def drop(self,name):
        if self.encrypted:
            con=doc_store._con()
            try:con.execute("DELETE FROM AppDocs WHERE name=?",(name,));con.commit()
            finally:con.close()
        else:os.remove(os.path.join(self.dir,*name.split("/")))
    def replace_text(self,name,text):
        if self.encrypted:doc_store.put_raw(name,text)
        else:
            with open(os.path.join(self.dir,*name.split("/")),"w",encoding="utf-8") as handle:handle.write(text)
    def test_a_failed_write_keeps_the_last_good_state(self):
        rows=hosts(5)
        path=self.split(rows)
        before=self.raw_doc(path);names=self.shard_names()
        changed=[host(0,"lost")]+rows[1:]
        if self.encrypted:
            real=doc_store.put_raw
            def failing(rel,text,mtime=None,con=None):
                if rel=="Targets.json":raise RuntimeError("disk full")
                return real(rel,text,mtime,con)
            with mock.patch.object(doc_store,"put_raw",failing):self.assertFalse(doc_store.write_json(path,changed))
        else:
            real=shards._write_file
            def failing(full,text,sync=False):
                if os.path.basename(full)=="Targets.json":raise OSError("disk full")
                return real(full,text,sync)
            with mock.patch.object(shards,"_write_file",failing):self.assertFalse(doc_store.write_json(path,changed))
        self.assertEqual(before,self.raw_doc(path))
        self.assertEqual(names,self.shard_names())
        shards.clear_cache()
        self.assertEqual(rows,doc_store.read_json(path,[]))
    def test_a_crash_between_part_writes_and_the_index_leaves_the_old_state(self):
        if self.encrypted:self.skipTest("one transaction in the database")
        rows=hosts(5)
        path=self.split(rows)
        names=self.shard_names()
        real=shards._write_file
        def crash(full,text,sync=False):
            if os.path.basename(full)=="Targets.json":raise KeyboardInterrupt()
            return real(full,text,sync)
        with mock.patch.object(shards,"_write_file",crash),mock.patch.object(shards,"_remove_file",lambda full:True):
            with self.assertRaises(KeyboardInterrupt):shards._write_files("Targets.json",[host(0,"x")]+rows[1:])
        leftovers=sorted(set(self.shard_names())-set(names))
        self.assertEqual(1,len(leftovers))
        shards.clear_cache()
        self.assertEqual(rows,doc_store.read_json(path,[]))
        self.assertEqual(0,shards.cleanup(path))
        with mock.patch.object(shards,"GRACE_SECONDS",0):self.assertEqual(1,shards.cleanup(path))
        self.assertEqual(names,self.shard_names())
        self.assertEqual(rows,doc_store.read_json(path,[]))
    def test_orphans_are_removed_and_referenced_parts_kept(self):
        rows=hosts(4)
        path=self.split(rows)
        names=self.shard_names()
        for stray in ("Profiles/default/targets/zz.99-abcdef.json","Profiles/default/targets/_manifest.7-abcdef.json"):self.replace_text(stray,"{}")
        with mock.patch.object(shards,"GRACE_SECONDS",0):removed=shards.cleanup(path)
        self.assertEqual(2,removed)
        self.assertEqual(names,self.shard_names())
        shards.clear_cache()
        self.assertEqual(rows,doc_store.read_json(path,[]))
    def test_retired_parts_wait_for_the_grace_time(self):
        if self.encrypted:self.skipTest("the database drops them in the same transaction")
        rows=hosts(3)
        path=self.split(rows)
        old=self.manifest(path)["shards"]["t00000"]["doc"]
        rows[0]=host(0,"one");self.assertTrue(doc_store.write_json(path,rows))
        self.assertIn("Profiles/default/"+old,self.shard_names())
        self.assertIn(old,self.manifest(path)["retired"])
        with mock.patch.object(shards,"GRACE_SECONDS",0):
            rows[1]=host(1,"two");self.assertTrue(doc_store.write_json(path,rows))
        self.assertNotIn("Profiles/default/"+old,self.shard_names())
    def test_a_writer_that_lost_the_race_tries_again(self):
        if self.encrypted:self.skipTest("the database serialises writers")
        rows=hosts(3)
        path=self.split(rows)
        calls=[]
        real=shards._mark
        def moving(full):
            calls.append(full)
            return ("moved",len(calls)) if len(calls)==2 else real(full)
        with mock.patch.object(shards,"_mark",moving):self.assertTrue(doc_store.write_json(path,[host(0,"x")]+rows[1:]))
        self.assertGreater(len(calls),2)
        shards.clear_cache()
        self.assertEqual("x",doc_store.read_json(path,[])[0]["profile"]["fields"]["network.ipv4_addresses"][0]["note"])
    def test_save_changed_contract(self):
        rows=hosts(5)
        self.split(rows)
        rows[1]=host(1,"c")
        self.assertTrue(shards.save_changed("default",rows,changed={"t00001"},removed={"t00003"},order=["t00004","t00000","t00001","t00002"]))
        self.assertEqual(["t00004","t00000","t00001","t00002"],[row["id"] for row in doc_store.read_json(self.target(),[])])
    def test_an_offline_copy_assembles_from_its_parts(self):
        rows=hosts(5)
        path=self.split(rows)
        manifest=self.manifest(path)
        def text_of(name):
            if self.encrypted:return doc_store._row(name)[0]
            with open(os.path.join(self.dir,*name.split("/")),encoding="utf-8") as handle:return handle.read()
        texts={name:text_of(name) for name in self.shard_names()}
        self.assertEqual(rows,shards.assemble_offline("Targets.json",manifest,texts.get))
        texts.pop(next(name for name in texts if "/t00002." in name))
        self.assertEqual(rows[:2]+rows[3:],shards.assemble_offline("Targets.json",manifest,texts.get))
        self.assertIsNone(shards.assemble_offline("Targets.json",hosts(2),texts.get))
    def test_profile_rows_signature_matches_signature(self):
        path=self.split(hosts(2))
        self.assertEqual(doc_store.signature(path),doc_store.profile_rows_signature(path))
    def test_small_plain_workspaces_keep_one_document(self):
        path=self.target()
        self.assertTrue(doc_store.write_json(path,hosts(3)))
        self.assertIsNone(self.manifest(path))
        self.assertFalse(doc_store.is_sharded(path))
        self.assertEqual(hosts(3),doc_store.read_json(path,[]))
        self.assertEqual(hosts(3),json.loads(doc_store.get_raw("Targets.json")[0]))
class EngineDatabase(EngineFiles):
    encrypted=True
    def test_nothing_is_left_on_disk(self):
        path=self.split(hosts(5))
        self.assertFalse(os.path.exists(path))
        self.assertFalse(os.path.isdir(os.path.join(self.dir,"Profiles","default","targets")))
        self.assertEqual(5,len(self.shard_names()))
    def test_parts_and_index_are_one_transaction(self):
        rows=hosts(4)
        path=self.split(rows)
        names=self.shard_names();before=self.raw_doc(path)
        real=doc_store.put_raw
        def failing(rel,text,mtime=None,con=None):
            if rel=="Targets.json":raise RuntimeError("stop")
            return real(rel,text,mtime,con)
        with mock.patch.object(doc_store,"put_raw",failing):self.assertFalse(doc_store.write_json(path,[host(9)]+rows))
        self.assertEqual(names,self.shard_names())
        self.assertEqual(before,self.raw_doc(path))
    def test_locked_reads_return_the_default(self):
        path=self.split(hosts(2))
        common_db.set_session_key(None)
        self.assertEqual("locked",doc_store.read_json(path,"locked"))
        self.assertFalse(doc_store.write_json(path,[]))
if __name__=="__main__":unittest.main()
