import json,sqlite3,unittest
from unittest import mock
from _isolate import IsolatedData
from Cores import common_db
from Cores.Services import search_service,targets_service,loot_service,playbooks_service,reports_service,archive_service
from Cores.Services.projects import store as project_store
SECRET="Zebra-Secret-91"
class SearchIndexTests(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.iso.start()
        con=sqlite3.connect(common_db.db_path());common_db.ensure_schema(con);con.close()
        search_service.invalidate_search_index()
        store=targets_service.Store()
        ok,message,row=store.create_profile_target("Quasar Corp","organization",{"fields":{"online.domains":["quasar.example"]},"records":{"hosts":[{"fields":{"host_name":"nebula-web01","hostnames":["nebula.quasar.example"]}}],"employees":[{"fields":{"full_name":"Orla Vantage"}}]},"element_values":{"Password":[SECRET]}},"in_progress")
        self.assertTrue(ok,message)
        self.target_id=row["id"]
        self.project=project_store.create({"name":"Halcyon engagement","client":"Halcyon Bank","code":"PO-7781","workspace_id":project_store.active_workspace_id()})
        self.report=reports_service.create_report({"title":"Pelican external test","findings":[{"title":"Marmalade header missing","severity":"medium"}]})
        self.loot=loot_service.add({"username":"svc_kestrel","secret":SECRET,"kind":"password","target_id":self.target_id,"source":"responder"})["item"]
        self.chain=playbooks_service.create_playbook("Zircon sweep","zircon")
    def tearDown(self):
        search_service.invalidate_search_index()
        self.iso.stop()
    def found(self,query,**keywords):return {(row["kind"],str(row["id"])) for row in search_service.global_search(query,**keywords)}
    def test_every_new_kind_is_found(self):
        self.assertIn(("project",str(self.project["id"])),self.found("Halcyon"))
        self.assertIn(("project",str(self.project["id"])),self.found("PO-7781"))
        self.assertIn(("report",str(self.report["id"])),self.found("Pelican"))
        finding=self.report["findings"][0]
        rows=[row for row in search_service.global_search("Marmalade") if row["kind"]=="finding"]
        self.assertEqual([(finding["id"],self.report["id"])],[(row["id"],row["report_id"]) for row in rows])
        self.assertIn("Pelican external test",rows[0]["preview"])
        self.assertIn(("chain",str(self.chain)),self.found("Zircon"))
        self.assertIn(("tool","b_nmap"),self.found("nmap"))
        self.assertIn(("loot",str(self.loot["id"])),self.found("kestrel"))
        records=[row for row in search_service.global_search("nebula-web") if row["kind"]=="record"]
        self.assertEqual([(self.target_id,"hosts")],[(row["id"],row["section"]) for row in records])
        self.assertIn("Quasar Corp",records[0]["preview"])
        self.assertIn(("record",self.target_id),self.found("Orla Vantage"))
    def test_loot_and_profile_secrets_never_reach_the_index_or_the_results(self):
        self.assertEqual([],search_service.global_search(SECRET))
        self.assertEqual([],search_service.global_search(SECRET[:8]))
        rows=search_service.global_search("kestrel")
        self.assertNotIn(SECRET,json.dumps(rows))
        self.assertNotIn(SECRET,json.dumps(search_service._search_index,default=str))
    def test_legacy_secret_values_match_in_the_app_only_and_are_never_shown(self):
        class Store:
            targets=[{"id":"t9","name":"DC09","values":{"IP":"10.9.9.9","Password":"Winter2031!","Pin":"8841"}}]
        with mock.patch.object(targets_service,"Store",Store):
            found=[row for row in search_service.global_search("Winter2031") if row["kind"]=="target"]
            self.assertEqual(["t9"],[row["id"] for row in found])
            self.assertNotIn("Winter2031",json.dumps(found))
            self.assertEqual([],[row for row in search_service.global_search("Winter2031",hide_secret_values=True) if row["kind"]=="target"])
            hits=[row for row in search_service.global_search("DC09",hide_secret_values=True) if row["kind"]=="target"]
            self.assertEqual(1,len(hits))
            self.assertIn("10.9.9.9",hits[0]["preview"])
            self.assertNotIn("Winter2031",json.dumps(search_service._search_index,default=str))
    def test_archived_items_and_kind_filter(self):
        archive_service.archive("reports",[self.report["id"]])
        self.assertNotIn(("report",str(self.report["id"])),self.found("Pelican"))
        self.assertEqual(set(),{row for row in self.found("Marmalade") if row[0]=="finding"})
        self.assertIn(("report",str(self.report["id"])),self.found("Pelican",include_archived=True))
        self.assertEqual({"project"},{row["kind"] for row in search_service.global_search("Halcyon",kinds=["project"])})
        self.assertEqual([],search_service.global_search("Halcyon",kinds=["note"]))
    def test_index_is_reused_until_a_store_changes(self):
        search_service.global_search("Halcyon")
        calls=[]
        original=search_service._note_entries
        def counted():
            calls.append(1)
            return original()
        sources=tuple((name,signature,counted if name=="note" else build) for name,signature,build in search_service.SEARCH_SOURCES)
        with mock.patch.object(search_service,"SEARCH_SOURCES",sources):
            search_service.invalidate_search_index()
            search_service.global_search("Halcyon");search_service.global_search("Pelican");search_service.global_search("nmap")
            self.assertEqual(1,len(calls))
            with common_db.connection(common_db.db_path()) as con:con.execute("INSERT INTO Notes(note_name,group_name,tags,content) VALUES('Gondola note','Recon','','<p>x</p>')")
            self.assertIn("Gondola note",[row["title"] for row in search_service.global_search("Gondola")])
            self.assertEqual(2,len(calls))
    def test_a_failing_source_leaves_the_others_and_is_not_cached(self):
        def broken():raise RuntimeError("boom")
        sources=tuple((name,signature,broken if name=="report" else build) for name,signature,build in search_service.SEARCH_SOURCES)
        with mock.patch.object(search_service,"SEARCH_SOURCES",sources):
            search_service.invalidate_search_index()
            self.assertIn(("project",str(self.project["id"])),self.found("Halcyon"))
            self.assertEqual(set(),{row for row in self.found("Pelican") if row[0]=="report"})
            self.assertNotIn("report",search_service._search_index)
    def test_scores_match_the_old_fuzzy_rules(self):
        self.assertEqual(100,search_service._fuzzy_score("acme","Acme corp"))
        self.assertEqual(88,search_service._fuzzy_score("corp","a corp"))
        self.assertEqual(0,search_service._fuzzy_score("zz","Acme"))
        self.assertGreater(search_service._fuzzy_score("acp","Acme corp"),0)
if __name__=="__main__":unittest.main()
