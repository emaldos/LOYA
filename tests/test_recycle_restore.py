import sqlite3,unittest
from _isolate import IsolatedData
from Cores import common_db,recycle_bin
from Cores import target_profiles
class ProfileRestoreNameTests(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.iso.start()
        con=sqlite3.connect(common_db.db_path());common_db.ensure_schema(con);con.close()
        self.path=target_profiles.profile_targets_json_path()
    def tearDown(self):self.iso.stop()
    def targets(self):return recycle_bin._read_json(self.path,[])
    def bin_entry(self,name,target_id):
        ok,entry_id=recycle_bin.put_entry(recycle_bin.TYPE_TARGET,name,{"target":{"id":target_id,"name":name,"status":"not_used","values":{"IPv4":"10.0.0.5"}},"profile_id":""},source="Targets",entity_key=target_id)
        self.assertTrue(ok,entry_id)
        return entry_id
    def test_a_profile_with_a_taken_name_is_restored_under_a_suffixed_name(self):
        recycle_bin._write_json(self.path,[{"id":"live1","name":"ACME","status":"not_used","values":{}}])
        first=self.bin_entry("ACME","gone1");second=self.bin_entry("acme","gone2");third=self.bin_entry("ACME","gone3")
        for entry_id in (first,second,third):self.assertEqual((True,"Restored"),recycle_bin.restore_entry(entry_id))
        self.assertEqual(["ACME","ACME (restored)","acme (restored 2)","ACME (restored 3)"],[target["name"] for target in self.targets()])
        self.assertEqual("10.0.0.5",self.targets()[1]["values"]["IPv4"])
        self.assertEqual([],recycle_bin.list_entries(entity_type="target"))
    def test_a_free_name_is_kept(self):
        entry_id=self.bin_entry("Fresh","gone4")
        self.assertEqual((True,"Restored"),recycle_bin.restore_entry(entry_id))
        self.assertEqual(["Fresh"],[target["name"] for target in self.targets()])
    def test_the_restored_name_helper(self):
        self.assertEqual("Box",recycle_bin._restored_name("Box",{"other"}))
        self.assertEqual("Box (restored)",recycle_bin._restored_name("Box",{"box"}))
        self.assertEqual("Box (restored 3)",recycle_bin._restored_name("Box",{"box","box (restored)","box (restored 2)"}))
if __name__=="__main__":unittest.main()
