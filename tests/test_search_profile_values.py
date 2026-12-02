import json,sqlite3,unittest
from _isolate import IsolatedData
from Cores import common_db
from Cores.Services import dashboard_service,search_service,targets_service
from Cores.Services.profiles import model
class ProfileReaderTests(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.iso.start()
        con=sqlite3.connect(common_db.db_path());common_db.ensure_schema(con);con.close()
        store=targets_service.Store()
        ok,message,row=store.create_profile_target("ACME","organization",{"fields":{"network.ipv4_addresses":["10.0.0.5","10.0.0.6","10.0.0.7"],"online.domains":["acme.example"]},"records":{"hosts":[{"fields":{"host_name":"web01","hostnames":["web01.acme.example","mail.acme.example"]}}],"employees":[{"fields":{"full_name":"Ann Lee","work_emails":["ann@acme.example","ann.lee@acme.example"]}}]},"element_values":{"Password":["Winter2024!"]}},"in_progress")
        self.assertTrue(ok,message)
        self.target_id=row["id"]
        targets_service.Store().set_live_target(self.target_id)
    def tearDown(self):self.iso.stop()
    def test_search_finds_values_past_the_first(self):
        for query in ("mail.acme","ann.lee@","10.0.0.7"):
            found=[item for item in search_service.global_search(query) if item["kind"]=="target"]
            self.assertEqual([self.target_id],[item["id"] for item in found],query)
            self.assertIn(query.rstrip("@"),found[0]["preview"])
    def test_search_never_matches_or_shows_a_secret(self):
        self.assertEqual([],[item for item in search_service.global_search("Winter2024") if item["kind"]=="target"])
        values=search_service.profile_search_values(targets_service.Store().get_target(self.target_id),None)
        self.assertNotIn("Winter2024!",json.dumps(values))
    def test_search_values_are_capped(self):
        row={"profile":{"fields":{"network.hostnames":[{"value":"h%d.example"%index} for index in range(search_service.PROFILE_SEARCH_VALUES_MAX+50)]}}}
        self.assertEqual(search_service.PROFILE_SEARCH_VALUES_MAX,len(search_service.profile_search_values(row)))
    def test_dashboard_live_widget_shows_kind_counts_and_several_values(self):
        target=dashboard_service._live_target()["target"]
        self.assertEqual(("organization","Organization"),(target["kind"],target["kind_label"]))
        self.assertEqual((1,1),(target["counts"]["hosts"],target["counts"]["employees"]))
        by_key={item["key"]:item for item in target["values"]}
        self.assertEqual((3,"choose"),(by_key["IPv4"]["count"],by_key["IPv4"]["state"]))
        self.assertEqual(1,by_key["Domain"]["count"])
        self.assertNotIn("Winter2024!",json.dumps(target))
if __name__=="__main__":unittest.main()
