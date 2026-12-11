import copy,unittest
from _osint_fixture import OsintCase
from Cores.Services.osint import history,model
from Cores.Services.profiles import ingest
from Cores.Services.profiles import model as profile_model
class DiffTests(unittest.TestCase):
    def row(self):
        row={"id":"t1","profile":profile_model.empty_profile()}
        profile_model.add_values(row,"online.domains",["example.com"],"manual")
        record,_created,_errors=profile_model.upsert_record(row,"employees",{"full_name":"Jane Example","job_title":"Analyst","work_emails":["jane@example.com"]},"manual")
        return row,record
    def test_added_changed_removed(self):
        before,record=self.row()
        after=copy.deepcopy(before)
        profile_model.upsert_record(after,"employees",{"job_title":"IT Manager"},"manual",record["id"])
        profile_model.add_values(after,"online.domains",["example.org"],"manual")
        profile_model.remove_values(after,"employees.work_emails",[after["profile"]["records"]["employees"][0]["fields"]["work_emails"][0]["id"]],record["id"])
        changes=history.diff(history.snapshot(before),history.snapshot(after))
        found={(item["change"],item["path"],item["old_value"],item["new_value"]) for item in changes}
        self.assertIn(("changed","employees.job_title","Analyst","IT Manager"),found)
        self.assertIn(("added","online.domains","","example.org"),found)
        self.assertIn(("removed","employees.work_emails","jane@example.com",""),found)
        job=next(item for item in changes if item["path"]=="employees.job_title")
        self.assertEqual(model.record_ref("employees",record["id"]),job["ref"])
    def test_a_new_record_is_one_row(self):
        before={"id":"t1","profile":profile_model.empty_profile()}
        after,_record=self.row()
        changes=[item for item in history.diff(history.snapshot(before),history.snapshot(after)) if item["path"].startswith("employees")]
        self.assertEqual([("added","employees","Jane Example")],[(item["change"],item["path"],item["new_value"]) for item in changes])
    def test_non_osint_sections_are_ignored(self):
        row={"id":"t1","profile":profile_model.empty_profile()}
        profile_model.add_values(row,"overview.tags",["external"],"manual")
        self.assertEqual({},history.snapshot(row))
class StoreTests(OsintCase):
    def test_record_list_trim_and_delete(self):
        original=history.HISTORY_MAX
        history.HISTORY_MAX=3
        try:
            history.record(self.workspace_id,self.target_id,[{"ref":"tgt:"+self.target_id,"path":"online.domains","change":"added","old_value":"","new_value":"d%d.example.com"%number} for number in range(5)],"amass","i_000000000001","operator")
        finally:history.HISTORY_MAX=original
        items=history.list_for(self.workspace_id,self.target_id)
        self.assertEqual(["d4.example.com","d3.example.com","d2.example.com"],[item["new_value"] for item in items])
        self.assertEqual(("amass","i_000000000001","operator"),(items[0]["source"],items[0]["import_id"],items[0]["by"]))
        with model.connection() as con:self.assertEqual(3,history.delete_target(self.workspace_id,self.target_id,con))
    def test_imports_write_history_with_values(self):
        ingest.commit(self.store(),self.target_id,{"source":"whois","format":"whois","label":"whois example.com","records":{"domains":[{"match":{"domain_name":"example.com"},"fields":{"domain_name":"example.com","registrar":"Example Registrar"}}]}})
        ingest.commit(self.store(),self.target_id,{"source":"manual","records":{"domains":[{"match":{"domain_name":"example.com"},"fields":{"name_servers":["ns1.example.com"]}}]}})
        items=history.list_for(self.workspace_id,self.target_id)
        self.assertEqual(1,len(items))
        self.assertEqual(("added","domains","example.com","whois"),(items[0]["change"],items[0]["path"],items[0]["new_value"],items[0]["source"]))
    def test_record_change_works_without_encryption(self):
        before={"id":self.target_id,"profile":profile_model.empty_profile()}
        after=copy.deepcopy(before)
        profile_model.add_values(after,"online.domains",["example.com"],"manual")
        self.assertEqual(1,history.record_change(self.workspace_id,self.target_id,before,after))
        self.assertEqual(["example.com"],[item["new_value"] for item in history.list_for(self.workspace_id,self.target_id)])
    def test_record_change_skips_while_locked(self):
        from unittest import mock
        from Cores import common_db
        with mock.patch.object(common_db,"db_locked",lambda path=None:True):self.assertEqual(0,history.record_change(self.workspace_id,self.target_id,{"id":self.target_id,"profile":{}},self.row()))
if __name__=="__main__":unittest.main()
