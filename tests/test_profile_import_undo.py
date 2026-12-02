import copy,sqlite3,unittest
from unittest import mock
from _isolate import IsolatedData
from Cores import common_db
from Cores.Bridge import profiles_api
from Cores.Services import targets_service
from Cores.Services.profiles import drafts,import_log,ingest,model
def values_of(stored):return [entry["value"] for entry in (stored if isinstance(stored,list) else [stored])]
class _Isolated(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        con=sqlite3.connect(common_db.db_path());common_db.ensure_schema(con);con.close()
        ok,message,row=targets_service.Store().create_profile_target("ACME","organization")
        self.assertTrue(ok,message)
        self.target_id=row["id"]
        self.api=profiles_api.ProfilesAPI()
    def tearDown(self):self.iso.stop()
    def row(self):return targets_service.Store().get_target(self.target_id)
class ImportUndoTests(_Isolated):
    def test_detail_lists_what_the_import_added_and_undo_takes_it_back(self):
        self.api.add_values(self.target_id,"network.ipv4_addresses",["10.0.0.1"])
        first=ingest.apply_batch(self.target_id,{"source":"nmap","fields":{"network.ipv4_addresses":["10.0.0.5"]},"records":{"hosts":[{"match":{"ipv4_addresses":"10.0.0.5"},"fields":{"host_name":"web01"}}]},"ports":[{"host_match":{"ipv4_addresses":"10.0.0.5"},"port":22,"status":"open","service":"ssh"}]},"operator")
        second=ingest.apply_batch(self.target_id,{"source":"nmap","fields":{"network.ipv4_addresses":["10.0.0.6"]}},"operator")
        detail=self.api.import_detail(self.target_id,first["import_id"])
        self.assertEqual({"values":1,"records":1,"ports":1,"stale":0},detail["remaining"])
        self.assertTrue(detail["can_undo"])
        self.assertEqual({"value","record","port"},{item["kind"] for item in detail["rows"]})
        self.assertIn("22/tcp ssh on 10.0.0.5",[item["value"] for item in detail["rows"]])
        revision=self.row()["revision"]
        with self.assertRaises(ValueError) as caught:self.api.import_undo(self.target_id,first["import_id"],revision-1)
        self.assertIn("conflict",str(caught.exception))
        result=self.api.import_undo(self.target_id,first["import_id"],revision)
        self.assertEqual({"values":1,"records":1,"ports":1,"stale":0},result["undone"])
        profile=self.row()["profile"]
        self.assertEqual(["10.0.0.1","10.0.0.6"],values_of(profile["fields"]["network.ipv4_addresses"]))
        self.assertNotIn("hosts",profile["records"])
        self.assertEqual([],profile["ports"])
        log=import_log.find(self.row(),first["import_id"])
        self.assertTrue(log["undone_at"])
        again=self.api.import_detail(self.target_id,first["import_id"])
        self.assertFalse(again["can_undo"])
        with self.assertRaises(ValueError):self.api.import_undo(self.target_id,first["import_id"])
        self.assertTrue(self.api.import_detail(self.target_id,second["import_id"])["can_undo"])
        with self.assertRaises(ValueError):self.api.import_detail(self.target_id,"i_000000000000")
    def test_values_added_to_an_existing_record_are_removed_and_the_record_stays(self):
        ingest.apply_batch(self.target_id,{"source":"nmap","records":{"hosts":[{"match":{"ipv4_addresses":"10.0.0.5"},"fields":{"host_name":"web01"}}]}},"operator")
        later=ingest.apply_batch(self.target_id,{"source":"httpx","records":{"hosts":[{"match":{"ipv4_addresses":"10.0.0.5"},"fields":{"hostnames":["web01.acme.example"]}}]}},"operator")
        detail=self.api.import_detail(self.target_id,later["import_id"])
        self.assertEqual(({"values":1,"records":0,"ports":0,"stale":0},"web01.acme.example"),(detail["remaining"],detail["rows"][0]["value"]))
        self.api.import_undo(self.target_id,later["import_id"])
        host=self.row()["profile"]["records"]["hosts"][0]
        self.assertNotIn("hostnames",host["fields"])
        self.assertEqual("web01",host["fields"]["host_name"]["value"])
    def test_a_rescan_undo_clears_the_stale_marks_it_set(self):
        ingest.apply_batch(self.target_id,{"source":"nmap","ports":[{"host_match":{"ipv4_addresses":"10.0.0.5"},"port":22,"status":"open"},{"host_match":{"ipv4_addresses":"10.0.0.5"},"port":80,"status":"open"}]},"operator")
        rescan=ingest.apply_batch(self.target_id,{"source":"nmap","ports":[{"host_match":{"ipv4_addresses":"10.0.0.5"},"port":22,"status":"open"}],"rescan":{"hosts":[{"ipv4_addresses":"10.0.0.5"}],"scanned":{"tcp":[[1,1000]]}}},"operator")
        stale=[entry for entry in self.row()["profile"]["ports"] if entry.get("stale")]
        self.assertEqual([80],[entry["port"] for entry in stale])
        detail=self.api.import_detail(self.target_id,rescan["import_id"])
        self.assertEqual(1,detail["remaining"]["stale"])
        self.api.import_undo(self.target_id,rescan["import_id"])
        self.assertFalse(any(entry.get("stale") for entry in self.row()["profile"]["ports"]))
        self.assertEqual(2,len(self.row()["profile"]["ports"]))
    def test_secret_element_values_are_masked_in_the_detail(self):
        config={"elements":{"password":{"secret":True}}}
        row={"profile":model.empty_profile()}
        import_id=model.add_import(row,"ai","list","","ai")
        row["profile"]["element_values"]["Password"]=[model.new_entry("hunter2","ai",import_id)]
        detail=import_log.detail(row,import_id,config)
        self.assertEqual(model.MASK,detail["rows"][0]["value"])
        self.assertNotIn("hunter2",repr(detail))
class BulkImportTests(_Isolated):
    def test_a_bulk_add_saved_from_the_editor_is_logged_and_can_be_undone(self):
        view=self.api.get(self.target_id)
        document=copy.deepcopy(view["document"])
        bulk_id=model.new_id("i")
        document["fields"]["network.ipv4_addresses"]=[{"id":"v_aaaaaaaaaaaa","value":"10.0.0.7","source":"list_import","import_id":bulk_id},{"id":"v_bbbbbbbbbbbb","value":"10.0.0.8","source":"list_import","import_id":bulk_id}]
        document["imports"]=list(document["imports"])+[{"id":bulk_id,"source":"list_import","format":"bulk","label":"Bulk add to IPv4 addresses","counts":{"values":2}},{"id":model.new_id("i"),"source":"manual","format":"bulk","label":"Empty"},{"id":model.new_id("i"),"format":"nmap","label":"Forged"}]
        saved=self.api.save(self.target_id,{"name":"ACME","kind":"organization","document":document},view["revision"])
        imports=saved["document"]["imports"]
        self.assertEqual([bulk_id],[item["id"] for item in imports])
        self.assertEqual(("bulk","operator",2),(imports[0]["format"],imports[0]["by"],imports[0]["counts"]["values"]))
        self.assertEqual([bulk_id,bulk_id],[entry["import_id"] for entry in saved["document"]["fields"]["network.ipv4_addresses"]])
        self.api.import_undo(self.target_id,bulk_id,saved["revision"])
        self.assertNotIn("network.ipv4_addresses",self.row()["profile"]["fields"])
    def test_an_unknown_import_id_on_a_value_is_dropped(self):
        view=self.api.get(self.target_id)
        document=copy.deepcopy(view["document"])
        document["fields"]["network.ipv4_addresses"]=[{"id":"v_aaaaaaaaaaaa","value":"10.0.0.7","import_id":"i_123456789abc"}]
        saved=self.api.save(self.target_id,{"name":"ACME","document":document},view["revision"])
        self.assertEqual("",saved["document"]["fields"]["network.ipv4_addresses"][0]["import_id"])
class DraftTests(_Isolated):
    def test_drafts_are_kept_only_when_the_database_is_encrypted(self):
        self.assertFalse(drafts.available())
        self.assertEqual({"stored":False},self.api.draft_save(self.target_id,{"state":{"name":"x"}},3))
        self.assertIsNone(self.api.draft_get(self.target_id))
        with mock.patch.object(drafts,"available",return_value=True):
            stored=self.api.draft_save(self.target_id,{"state":{"name":"ACME 2"}},3)
            self.assertTrue(stored["stored"])
            found=self.api.draft_get(self.target_id)
            self.assertEqual(({"state":{"name":"ACME 2"}},3),(found["data"],found["revision"]))
            self.assertTrue(self.api.draft_save("new",{"state":{"name":"Fresh"}})["stored"])
            self.assertEqual("Fresh",self.api.draft_get("")["data"]["state"]["name"])
            self.assertTrue(self.api.draft_drop(self.target_id))
            self.assertIsNone(self.api.draft_get(self.target_id))
            with self.assertRaises(ValueError):self.api.draft_get("bad key with spaces")
            for number in range(drafts.DRAFTS_PER_WORKSPACE_MAX+3):drafts.save("default",f"t_{number}",{"n":number})
            con=sqlite3.connect(common_db.db_path());count=con.execute("SELECT COUNT(*) FROM ProfileDrafts").fetchone()[0];con.close()
            self.assertEqual(drafts.DRAFTS_PER_WORKSPACE_MAX,count)
            self.assertEqual({"stored":False,"reason":"too_large"},drafts.save("default","big",{"text":"x"*(drafts.DRAFT_BYTES_MAX+1)}))
            self.assertGreater(drafts.drop_workspace("default"),0)
class UpgradeNoticeTests(_Isolated):
    def test_the_notice_shows_once_after_an_upgrade(self):
        self.assertFalse(self.api.upgrade_notice()["show"])
        with mock.patch.object(targets_service._profile_migrate,"backup_workspaces",return_value=["default"]):
            notice=self.api.upgrade_notice()
            self.assertEqual((True,True),(notice["show"],notice["active_has_backup"]))
            self.assertTrue(self.api.dismiss_upgrade_notice())
            self.assertFalse(self.api.upgrade_notice()["show"])
if __name__=="__main__":unittest.main()
