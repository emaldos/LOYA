import sqlite3,unittest
from _isolate import IsolatedData
from test_scan_import import fixture,run_import,target
from Cores import common_db
from Cores.Bridge import profiles_api
from Cores.Services import targets_service as ts
from Cores.Services.profiles import import_log
WEB="web01.corp.example.com"
def values_of(stored):return [entry["value"] for entry in (stored if isinstance(stored,list) else [stored])]
class ScanImportUndoTests(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        con=sqlite3.connect(common_db.db_path());common_db.ensure_schema(con);con.close()
        self.api=profiles_api.ProfilesAPI()
    def tearDown(self):self.iso.stop()
    def web(self):return target(ts.Store(),WEB)
    def test_the_import_logs_the_fields_it_wrote(self):
        run_import(fixture("nmap.xml"))
        row=self.web()
        meta=row["profile"]["imports"][0]
        self.assertEqual((3,3),(meta["counts"]["values"],meta["counts"]["ports"]))
        for path in ("network.ipv4_addresses","network.hostnames","online.domains"):
            self.assertEqual({meta["id"]},{entry["import_id"] for entry in row["profile"]["fields"][path]},path)
        detail=self.api.import_detail(row["id"],meta["id"])
        self.assertEqual({"values":3,"records":0,"ports":3,"stale":0},detail["remaining"])
        self.assertEqual({"192.0.2.10",WEB,"corp.example.com"},{item["value"] for item in detail["rows"] if item["kind"]=="value"})
    def test_undo_removes_the_network_and_domain_fields_with_the_ports(self):
        run_import(fixture("nmap.xml"))
        row=self.web()
        result=self.api.import_undo(row["id"],row["profile"]["imports"][0]["id"])
        self.assertEqual({"values":3,"records":0,"ports":3,"stale":0},result["undone"])
        after=self.web()
        self.assertEqual(({},[],{}),(after["profile"]["fields"],after["profile"]["ports"],after["values"]))
    def test_undo_keeps_what_the_user_had_before_and_added_after(self):
        ok,message,made=ts.Store().create_profile_target(WEB,"host")
        self.assertTrue(ok,message)
        self.api.add_values(made["id"],"network.ipv4_addresses",["192.0.2.10","10.9.9.9"])
        run_import(fixture("nmap.xml"))
        row=self.web()
        self.assertEqual(made["id"],row["id"])
        meta=row["profile"]["imports"][-1]
        self.assertEqual(["",""],[entry["import_id"] for entry in row["profile"]["fields"]["network.ipv4_addresses"]])
        self.api.add_values(row["id"],"online.domains",["later.example.com"])
        self.api.add_values(row["id"],"network.hostnames",["manual.corp.example.com"])
        self.api.import_undo(row["id"],meta["id"])
        fields=self.web()["profile"]["fields"]
        self.assertEqual(["192.0.2.10","10.9.9.9"],values_of(fields["network.ipv4_addresses"]))
        self.assertEqual(["later.example.com"],values_of(fields["online.domains"]))
        self.assertEqual(["manual.corp.example.com"],values_of(fields["network.hostnames"]))
    def test_a_second_import_of_the_same_scan_claims_nothing_of_the_first(self):
        run_import(fixture("nmap.xml"))
        run_import(fixture("nmap.xml"),{"mode":"update"})
        row=self.web()
        first=row["profile"]["imports"][0]
        self.assertEqual({first["id"]},{entry["import_id"] for entry in row["profile"]["fields"]["network.ipv4_addresses"]})
        for later in row["profile"]["imports"][1:]:self.assertEqual(0,import_log.detail(row,later["id"])["remaining"]["values"])
    def test_a_host_without_ports_still_gets_an_import_that_can_be_undone(self):
        text="Nmap scan report for quiet.corp.example.com (192.0.2.77)\nHost is up (0.0010s latency).\n"
        run_import(text,fmt="nmap")
        row=target(ts.Store(),"quiet.corp.example.com")
        self.assertIsNotNone(row)
        meta=row["profile"]["imports"][0]
        self.assertEqual(0,meta["counts"]["ports"])
        self.assertGreaterEqual(meta["counts"]["values"],1)
        self.api.import_undo(row["id"],meta["id"])
        self.assertEqual({},target(ts.Store(),"quiet.corp.example.com")["profile"]["fields"])
if __name__=="__main__":unittest.main()
