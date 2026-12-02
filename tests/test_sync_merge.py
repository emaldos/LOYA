import json,os,sys,unittest
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _sync_devices import PASSPHRASE,SyncCase
from Cores.Services import targets_service
from Cores.Services.projects import store as project_store
from Cores.Services.sync import merge
from Cores.Services.sync import service as sync_service
H0,HA,HB,HC="0"*64,"a"*64,"b"*64,"c"*64
def op(hash_value,base,seen=()):return {"hash":hash_value,"base_hash":base,"seen":list(seen)}
class DecideMatrix(unittest.TestCase):
    def test_only_remote_changed_applies(self):self.assertEqual(merge.APPLY,merge.decide({"base_hash":H0,"local_hash":H0},H0,op(HB,H0),"dv_a","dv_b"))
    def test_new_record_applies(self):self.assertEqual(merge.APPLY,merge.decide(None,"",op(HB,""),"dv_a","dv_b"))
    def test_identical_change_is_same(self):self.assertEqual(merge.SAME,merge.decide({"base_hash":H0,"local_hash":H0},HB,op(HB,H0),"dv_a","dv_b"))
    def test_both_changed_is_a_conflict(self):self.assertEqual(merge.CONFLICT,merge.decide({"base_hash":H0,"local_hash":H0},HA,op(HB,H0),"dv_a","dv_b"))
    def test_delete_against_edit_is_a_conflict(self):
        self.assertEqual(merge.CONFLICT,merge.decide({"base_hash":H0,"local_hash":H0},HA,op("",H0),"dv_a","dv_b"))
        self.assertEqual(merge.CONFLICT,merge.decide({"base_hash":H0,"local_hash":H0},"",op(HB,H0),"dv_a","dv_b"))
    def test_concurrent_with_an_accepted_change_is_a_conflict(self):self.assertEqual(merge.CONFLICT,merge.decide({"base_hash":HA,"local_hash":HA},HA,op(HB,H0),"dv_a","dv_b"))
    def test_resolution_that_saw_my_version_applies(self):self.assertEqual(merge.APPLY,merge.decide({"base_hash":HB,"local_hash":HB},HB,op(HA,HA,[HB]),"dv_a","dv_b"))
    def test_two_keep_mine_resolutions_converge_on_the_lower_device(self):
        state={"base_hash":HA,"local_hash":HA,"remote_hash":HB}
        self.assertEqual(merge.KEEP,merge.decide(state,HA,op(HB,HB,[HA]),"dv_a","dv_b"))
        self.assertEqual(merge.APPLY,merge.decide({"base_hash":HB,"local_hash":HB,"remote_hash":HA},HB,op(HA,HA,[HB]),"dv_b","dv_a"))
    def test_export_only_changed_records(self):
        record={"kind":"task","uid":"sr_1","data":{"title":"x"}}
        current=merge.record_hash("task",record["data"])
        self.assertIsNone(merge.export_op(record,{"local_hash":current,"base_hash":current},current))
        made=merge.export_op(record,{"local_hash":H0,"base_hash":H0,"remote_hash":HB},current)
        self.assertEqual((current,H0,[HB]),(made["hash"],made["base_hash"],made["seen"]))
        self.assertIsNotNone(merge.export_op(record,{"local_hash":merge.FORCE_EXPORT,"base_hash":current},current))
class Diffs(unittest.TestCase):
    def test_secret_fields_are_masked(self):
        rows=merge.field_diff("loot",{"username":"admin","secret":"hunter2"},{"username":"admin","secret":"s3cret"})
        self.assertEqual([{"field":"secret","local":merge.MASK,"remote":merge.MASK,"secret":True}],rows)
        rows=merge.field_diff("element",{"value":"a","secret":True},{"value":"b","secret":True})
        self.assertNotIn("a",json.dumps([row["local"] for row in rows]))
    def test_pick_fields(self):
        self.assertEqual({"title":"mine","due":"2026-12-09"},merge.pick_fields({"title":"mine","due":"2026-12-01"},{"title":"theirs","due":"2026-12-09"},{"due":"theirs"}))
    def test_profile_preview_masks_secret_elements(self):
        local={"profile":{"fields":{"company.company_name":[{"value":"ACME"}]},"records":{},"ports":[],"element_values":{"Password":[{"value":"hunter2"}],"RHOST":[{"value":"10.0.0.5"}]}}}
        remote={"profile":{"fields":{"company.company_name":[{"value":"ACME Corp"}]},"records":{},"ports":[{"port":443,"protocol":"tcp","service":"https"}],"element_values":{"Password":[{"value":"s3cret"}],"RHOST":[{"value":"10.0.0.6"}]}}}
        rows=merge.profile_preview(local,remote,lambda name:name.lower()=="password")
        text=json.dumps(rows)
        self.assertNotIn("hunter2",text);self.assertNotIn("s3cret",text)
        self.assertEqual({"Fields","Ports","Elements"},{row["area"] for row in rows})
        rhost=next(row for row in rows if row["label"]=="RHOST")
        self.assertEqual(["10.0.0.5","10.0.0.6"],rhost["merged"])
class Integration(SyncCase):
    devices=("a","b")
    def setUp(self):
        super().setUp()
        ok,message,row=targets_service.Store().create_profile_target("ACME","organization",{"fields":{"company.company_name":"ACME Corp"},"element_values":{"RHOST":["10.0.0.5"]}},"in_progress")
        self.assertTrue(ok,message)
        self.target=row["id"]
        self.project=project_store.create({"name":"Acme 2026","target_ids":[self.target]})
        self.task=project_store.task_add(self.project["id"],"Retest")
        self.space=sync_service.create(self.project["id"],self.share,PASSPHRASE,{"device_label":"Alice"})
        self.use("b")
        sync_service.join(self.share,PASSPHRASE,{"device_label":"Bob"})
        self.project_b=project_store.by_uid(self.project["uid"])
        self.space_b=sync_service.space_for_project(self.project_b["id"])
    def test_delete_against_edit_and_take_theirs(self):
        task_b=project_store.tasks(self.project_b["id"])[0]
        project_store.task_update(task_b["id"],{"title":"Retest web"})
        sync_service.sync_now(self.space_b["id"])
        self.use("a")
        project_store.task_delete(self.task["id"])
        result=sync_service.sync_now(self.space["id"])
        self.assertEqual(1,result["conflicts"])
        item=sync_service.conflicts(self.space["id"])[0]
        self.assertEqual(("task",True,False),(item["kind"],item["local_deleted"],item["remote_deleted"]))
        sync_service.resolve(item["id"],"theirs")
        self.assertEqual(["Retest web"],[task["title"] for task in project_store.tasks(self.project["id"])])
        sync_service.sync_now(self.space["id"])
        self.use("b")
        sync_service.sync_now(self.space_b["id"])
        self.assertEqual(["Retest web"],[task["title"] for task in project_store.tasks(self.project_b["id"])])
        self.assertEqual([],sync_service.conflicts(self.space_b["id"]))
    def test_unchanged_delete_applies(self):
        self.use("a")
        project_store.task_delete(self.task["id"])
        sync_service.sync_now(self.space["id"])
        self.use("b")
        sync_service.sync_now(self.space_b["id"])
        self.assertEqual([],project_store.tasks(self.project_b["id"]))
    def edit_profile(self,company,host):
        store=targets_service.Store()
        row=next(item for item in store.targets if item["id"]==self.target)
        ok,message,_row=store.save_profile_document(self.target,{"document":{"fields":{"company.company_name":company},"element_values":{"RHOST":[host]}}},row["revision"])
        self.assertTrue(ok,message)
    def test_profile_conflict_merge_keeps_both_sides(self):
        self.edit_profile("ACME Bob","10.0.0.7")
        sync_service.sync_now(self.space_b["id"])
        self.use("a")
        self.edit_profile("ACME Alice","10.0.0.8")
        sync_service.sync_now(self.space["id"])
        item=sync_service.conflicts(self.space["id"])[0]
        self.assertEqual("profile",item["kind"])
        self.assertIn("merge",[choice["id"] for choice in item["choices"]])
        self.assertTrue(any(row["label"]=="RHOST" for row in item["sections"]))
        sync_service.resolve(item["id"],"merge")
        values=json.dumps(next(row for row in targets_service.Store().targets if row["id"]==self.target)["profile"])
        self.assertIn("10.0.0.7",values);self.assertIn("10.0.0.8",values)
        sync_service.sync_now(self.space["id"])
        self.use("b")
        sync_service.sync_now(self.space_b["id"])
        values=json.dumps(next(row for row in targets_service.Store().targets if row["id"]==self.target)["profile"])
        self.assertIn("10.0.0.7",values);self.assertIn("10.0.0.8",values)
        self.assertEqual([],sync_service.conflicts(self.space_b["id"]))
    def test_flat_merge_picks_fields(self):
        project_store.update(self.project_b["id"],{"client":"Bob client","code":"BOB"})
        sync_service.sync_now(self.space_b["id"])
        self.use("a")
        project_store.update(self.project["id"],{"client":"Alice client","code":"ALI"})
        sync_service.sync_now(self.space["id"])
        item=sync_service.conflicts(self.space["id"])[0]
        sync_service.resolve(item["id"],"merge",{"fields":{"code":"theirs"}})
        project=project_store.get(self.project["id"])
        self.assertEqual(("Alice client","BOB"),(project["client"],project["code"]))
if __name__=="__main__":unittest.main()
