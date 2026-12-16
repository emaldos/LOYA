import copy,sqlite3,unittest
from datetime import datetime,timedelta,timezone
from _isolate import IsolatedData
from Cores import common_db
from Cores.Bridge import profiles_api
from Cores.Services import targets_service
from Cores.Services.profiles import import_log,incoming,ingest,model
NMAP_BATCH={"source":"nmap","format":"nmap-xml","label":"Live cast: Nmap (scan.xml)","fields":{"network.ipv4_addresses":["10.0.0.5"]},"records":{"hosts":[{"match":{"ipv4_addresses":"10.0.0.5"},"fields":{"host_name":"web01"}}]},"ports":[{"host_match":{"ipv4_addresses":"10.0.0.5"},"port":22,"status":"open","service":"ssh"}]}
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
class ImportLogReadTests(_Isolated):
    def test_empty_profile_has_an_empty_log(self):
        result=self.api.import_log(self.target_id)
        self.assertEqual([],result["items"])
        self.assertEqual(0,result["total"])
        self.assertEqual(self.target_id,result["target_id"])
    def test_newest_first_with_counts_state_and_limit(self):
        first=ingest.apply_batch(self.target_id,copy.deepcopy(NMAP_BATCH),"operator")
        second=ingest.apply_batch(self.target_id,{"source":"subfinder","label":"subfinder list","fields":{"network.ipv4_addresses":["10.0.0.6"]}},"operator")
        result=self.api.import_log(self.target_id)
        self.assertEqual([second["import_id"],first["import_id"]],[item["id"] for item in result["items"]])
        self.assertEqual(2,result["total"])
        self.assertEqual(self.row()["revision"],result["revision"])
        cast=result["items"][1]
        self.assertTrue(cast["cast"])
        self.assertEqual("nmap",cast["tool"])
        self.assertEqual({"values":1,"records":1,"ports":1,"stale":0},cast["remaining"])
        self.assertEqual("applied",cast["state"])
        self.assertTrue(cast["can_undo"])
        self.assertIsNone(cast["job"])
        plain=result["items"][0]
        self.assertFalse(plain["cast"])
        self.assertEqual("",plain["tool"])
        self.assertEqual([second["import_id"]],[item["id"] for item in self.api.import_log(self.target_id,1)["items"]])
        self.assertEqual(2,self.api.import_log(self.target_id,1)["total"])
        self.assertEqual(2,len(self.api.import_log(self.target_id,"junk")["items"]))
    def test_the_read_changes_nothing(self):
        ingest.apply_batch(self.target_id,copy.deepcopy(NMAP_BATCH),"operator")
        before=copy.deepcopy(self.row())
        self.api.import_log(self.target_id,20)
        self.assertEqual(before,self.row())
    def test_review_state_counts_unchecked_items_and_undo_marks_undone(self):
        done=ingest.apply_batch(self.target_id,copy.deepcopy(NMAP_BATCH),"operator")
        store=targets_service.Store()
        row=store.get_target(self.target_id)
        for entry in import_log._entries(model.ensure_profile(row)["fields"]["network.ipv4_addresses"]):
            if entry.get("import_id")==done["import_id"]:entry["unchecked"]=True
        self.assertEqual({done["import_id"]:1},incoming.unchecked_counts(row))
        item=incoming.recent(row)["items"][0]
        self.assertEqual(("review",1),(item["state"],item["unchecked"]))
        self.api.import_undo(self.target_id,done["import_id"],self.row()["revision"])
        item=self.api.import_log(self.target_id)["items"][0]
        self.assertEqual("undone",item["state"])
        self.assertFalse(item["can_undo"])
        self.assertIn("undone already",item["undo_note"])
        self.assertEqual({"values":0,"records":0,"ports":0,"stale":0},item["remaining"])
    def test_bulk_adds_stay_out_of_the_strip(self):
        row=self.row()
        model.ensure_profile(row)["imports"].append({"id":"i_000000000001","source":"manual","format":"bulk","label":"Bulk add","imported_at":"2026-12-17T00:00:00+00:00","by":"operator","counts":{}})
        self.assertEqual([],incoming.recent(row)["items"])
    def test_secret_element_values_never_leave(self):
        done=ingest.apply_batch(self.target_id,copy.deepcopy(NMAP_BATCH),"operator")
        text=repr(self.api.import_log(self.target_id))
        self.assertNotIn("10.0.0.5",text)
        self.assertNotIn("rows",self.api.import_log(self.target_id)["items"][0])
        self.assertIn(done["import_id"],text)
    def test_unknown_profile_is_refused(self):
        with self.assertRaises(ValueError):self.api.import_log("nope")
class CastJobLinkTests(unittest.TestCase):
    def meta(self,label="Live cast: Nmap (scan.xml)",when="2026-12-17T01:00:10+00:00"):return {"id":"i_1","label":label,"imported_at":when}
    def job(self,**extra):return dict({"job_key":"j1","session_id":"s1","label":"nmap","state":"done","command":"sudo nmap -oX scan.xml 10.0.0.5","ended_at":"2026-12-17T01:00:08+00:00","profile":{"target_id":"t1","name":"ACME"}},**extra)
    def test_cast_tool_reads_the_cast_label_only(self):
        self.assertEqual("nmap",incoming.cast_tool(self.meta()))
        self.assertEqual("masscan",incoming.cast_tool(self.meta("Live cast: masscan (screen output)")))
        self.assertEqual("",incoming.cast_tool(self.meta("nmap scan.xml")))
        self.assertEqual("",incoming.cast_tool(self.meta("Live cast: Unknown (x)")))
    def test_the_job_that_ended_just_before_the_cast_is_linked(self):
        found=incoming.job_for(self.meta(),"nmap","t1",[self.job(job_key="old",ended_at="2026-12-17T00:59:00+00:00"),self.job()])
        self.assertEqual(("j1","s1"),(found["job_key"],found["session_id"]))
    def test_other_tools_profiles_states_and_far_jobs_are_not_linked(self):
        late=(datetime(2026,12,17,1,0,10,tzinfo=timezone.utc)-timedelta(seconds=incoming.JOB_WINDOW_SECONDS+1)).isoformat()
        for job in (self.job(command="masscan -p80 10.0.0.5"),self.job(profile={"target_id":"t2","name":"Other"}),self.job(state="running"),self.job(ended_at=late),self.job(ended_at="2026-12-17T01:00:30+00:00"),self.job(ended_at="")):
            self.assertIsNone(incoming.job_for(self.meta(),"nmap","t1",[job]),job)
        self.assertIsNone(incoming.job_for(self.meta(),"","t1",[self.job()]))
        self.assertIsNone(incoming.job_for(self.meta(),"nmap","t1",None))
    def test_a_job_without_a_bound_profile_still_links(self):
        self.assertEqual("j1",incoming.job_for(self.meta(),"nmap","t1",[self.job(profile=None)])["job_key"])
if __name__=="__main__":unittest.main()
