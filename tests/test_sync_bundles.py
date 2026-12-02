import os,shutil,sys,tempfile,unittest
from unittest import mock
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _sync_devices import FAST_KDF,PASSPHRASE,SyncCase
from Cores.Services.projects import store as project_store
from Cores.Services.sync import bundle,crypto
from Cores.Services.sync import folder as sync_folder
from Cores.Services.sync import service as sync_service
SPACE="sp_"+"a"*20
DEVICE="dv_"+"b"*20
class FolderLayout(unittest.TestCase):
    def setUp(self):
        self.base=tempfile.mkdtemp(prefix="loya_sync_folder_")
        self.folder=sync_folder.Folder(self.base,SPACE)
    def tearDown(self):shutil.rmtree(self.base,ignore_errors=True)
    def test_layout_and_sequence_names(self):
        kdf=crypto.new_kdf(FAST_KDF)
        self.folder.write_space(1,kdf,"check")
        path=self.folder.write_bundle(DEVICE,7,b"x")
        self.assertEqual(os.path.join(self.base,"loya-sync",SPACE,"bundles",DEVICE,"0000000007.loyasync"),path)
        self.assertEqual([DEVICE],self.folder.devices())
        self.assertEqual([7],self.folder.sequences(DEVICE))
        self.assertEqual(1,self.folder.read_space()["epoch"])
        with open(os.path.join(self.base,"loya-sync",SPACE,"space.json"),encoding="utf-8") as handle:text=handle.read()
        self.assertNotIn("project",text);self.assertNotIn("client",text)
    def test_a_bundle_is_never_overwritten(self):
        self.folder.write_bundle(DEVICE,1,b"first")
        with self.assertRaises(sync_folder.FolderError):self.folder.write_bundle(DEVICE,1,b"second")
        self.assertEqual(b"first",self.folder.read_bundle(DEVICE,1))
    def test_ids_cannot_leave_the_folder(self):
        with self.assertRaises(sync_folder.FolderError):self.folder.bundle_path("../../evil",1)
        with self.assertRaises(sync_folder.FolderError):sync_folder.Folder(self.base,"../x")
        os.makedirs(os.path.join(self.base,"loya-sync",SPACE,"bundles","not-a-device"))
        self.assertEqual([],self.folder.devices())
    def test_oversized_files_are_refused_before_reading(self):
        self.folder.write_bundle(DEVICE,1,b"x"*2048)
        with mock.patch.object(bundle,"BUNDLE_MAX",1024):
            with self.assertRaises(bundle.BundleTooLarge):self.folder.read_bundle(DEVICE,1)
    def test_folder_inside_the_data_folder_is_refused(self):
        from Cores import common_db
        with self.assertRaises(sync_folder.FolderError):sync_folder.validate_base(common_db.data_dir())
        with self.assertRaises(sync_folder.FolderError):sync_folder.validate_base("relative/path")
class Caps(unittest.TestCase):
    def setUp(self):
        self.key=crypto.derive_space_key(PASSPHRASE,crypto.new_kdf(FAST_KDF))
        self.private,self.public=crypto.new_device()
    def test_record_cap(self):
        records=[{"kind":"task","uid":"sr_%d"%index,"op":"delete","hash":"","base_hash":"","seen":[],"data":None} for index in range(5)]
        with mock.patch.object(bundle,"RECORDS_MAX",4):
            with self.assertRaises(bundle.BundleTooLarge):bundle.build(bundle.header_fields(SPACE,1,DEVICE,1),records,self.key,self.private)
            with self.assertRaises(bundle.BundleTooLarge):bundle.validate_records(records)
    def test_unpacked_size_cap(self):
        blob=bundle.build(bundle.header_fields(SPACE,1,DEVICE,1),[{"kind":"note","uid":"sr_1","op":"upsert","hash":"a"*64,"base_hash":"","seen":[],"data":{"content":"x"*100000}}],self.key,self.private)
        with mock.patch.object(bundle,"PLAIN_MAX",50000):
            with self.assertRaises(bundle.BundleTooLarge):bundle.open_bundle(blob,{"space":SPACE,"device":DEVICE,"seq":1},{1:self.key},self.public)
    def test_malformed_records_are_refused(self):
        for item in ({"kind":"Task!","uid":"x","op":"upsert","hash":"","base_hash":"","data":{}},{"kind":"task","uid":"x","op":"drop","hash":"","base_hash":""},{"kind":"task","uid":"x","op":"upsert","hash":"zz","base_hash":"","data":{}},{"kind":"task","uid":"x","op":"upsert","hash":"","base_hash":""}):
            with self.assertRaises(bundle.BundleError):bundle.validate_records([item])
class SequenceOrder(SyncCase):
    devices=("a","b")
    def setUp(self):
        super().setUp()
        self.project=project_store.create({"name":"Acme 2026"})
        self.space=sync_service.create(self.project["id"],self.share,PASSPHRASE,{"device_label":"Alice"})
        project_store.task_add(self.project["id"],"Second")
        sync_service.sync_now(self.space["id"])
        project_store.task_add(self.project["id"],"Third")
        sync_service.sync_now(self.space["id"])
        self.folder=sync_folder.Folder(self.share,self.space["uid"])
        self.alice=sync_service.status(self.space["id"])["device_id"]
    def path(self,sequence):return self.folder.bundle_path(self.alice,sequence)
    def titles(self):
        project=project_store.by_uid(self.project["uid"])
        return [task["title"] for task in project_store.tasks(project["id"])] if project else None
    def test_a_gap_waits_for_the_missing_bundle(self):
        self.assertEqual([1,2,3],self.folder.sequences(self.alice))
        hidden=self.path(2)+".hidden"
        os.replace(self.path(2),hidden)
        self.use("b")
        joined=sync_service.join(self.share,PASSPHRASE,{"device_label":"Bob"})
        self.assertEqual([],self.titles())
        self.assertEqual([{"device_id":self.alice,"label":"Alice","next":2}],joined["waiting"])
        self.assertEqual([{"device_id":self.alice,"label":"Alice","next":2}],joined["last_run"]["imported"]["waiting"])
        os.replace(hidden,self.path(2))
        result=sync_service.sync_now(joined["id"])
        self.assertEqual(["Second","Third"],self.titles())
        self.assertEqual([],result["waiting"])
    def test_replayed_or_moved_bundles_are_ignored(self):
        self.use("b")
        joined=sync_service.join(self.share,PASSPHRASE,{"device_label":"Bob"})
        self.assertEqual(["Second","Third"],self.titles())
        shutil.copyfile(self.path(1),self.path(4))
        result=sync_service.sync_now(joined["id"])
        self.assertEqual(1,len(result["last_run"]["imported"]["errors"]))
        self.assertEqual(["Second","Third"],self.titles())
        shutil.copyfile(self.path(4),self.path(4)+".bak")
        os.remove(self.path(4))
        again=sync_service.sync_now(joined["id"])
        self.assertEqual(0,again["last_run"]["imported"]["bundles"])
    def test_tampered_bundle_in_the_folder_is_refused_and_retried(self):
        with open(self.path(3),"rb") as handle:good=handle.read()
        with open(self.path(3),"wb") as handle:handle.write(good[:-3]+b"xyz")
        self.use("b")
        joined=sync_service.join(self.share,PASSPHRASE,{"device_label":"Bob"})
        self.assertEqual(["Second"],self.titles())
        self.assertEqual(1,len(joined["last_run"]["imported"]["errors"]))
        with open(self.path(3),"wb") as handle:handle.write(good)
        sync_service.sync_now(joined["id"])
        self.assertEqual(["Second","Third"],self.titles())
    def test_unknown_device_folder_is_ignored(self):
        intruder="dv_"+"e"*20
        private,_public=crypto.new_device()
        self.folder.write_bundle(intruder,1,bundle.build(bundle.header_fields(self.space["uid"],1,intruder,1),[{"kind":"task","uid":"sr_x","op":"upsert","hash":"a"*64,"base_hash":"","seen":[],"data":{"title":"Evil"}}],os.urandom(32),private))
        self.use("b")
        joined=sync_service.join(self.share,PASSPHRASE,{"device_label":"Bob"})
        self.assertNotIn("Evil",self.titles())
        self.assertIn({"device_id":intruder,"reason":"unknown"},joined["last_run"]["imported"]["ignored"])
if __name__=="__main__":unittest.main()
