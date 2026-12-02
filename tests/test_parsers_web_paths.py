import os,sqlite3,unittest
from _isolate import ROOT,IsolatedData
from Cores import common_db
from Cores.Services import parsers,scan_import,targets_service
FIXTURES=os.path.join(ROOT,"tests","fixtures","parsers")
def fixture(name):
    with open(os.path.join(FIXTURES,name),encoding="utf-8") as handle:return handle.read()
def urls_of(parsed):return parsed["records"]["applications"][0]["fields"]["urls"]
class GobusterTests(unittest.TestCase):
    def test_detected(self):
        for name in ("gobuster_dir.txt","gobuster_paths.txt","gobuster_dns.txt"):self.assertEqual("gobuster",scan_import.detect(fixture(name)),name)
        self.assertEqual("subfinder",scan_import.detect("www.example.com\nmail.example.com\n"))
        self.assertEqual("gobuster",scan_import.detect("[+] Url: http://www.example.com\n/admin (Status: 301)\n"))
    def test_dir_with_banner(self):
        parsed=parsers.parse(fixture("gobuster_dir.txt"))
        host=parsed["hosts"][0]
        self.assertEqual(("www.example.com",["http://www.example.com"],[80]),(host["hostname"],host["urls"],[port["port"] for port in host["ports"]]))
        self.assertEqual(["http://www.example.com","http://www.example.com/admin","http://www.example.com/images","http://www.example.com/robots.txt","http://www.example.com/server-status"],urls_of(parsed))
        self.assertIn({"label":"HTTP status","value":"403 http://www.example.com/server-status"},parsed["records"]["applications"][0]["fields"]["extra"])
        self.assertEqual(0,parsed["finding_count"])
    def test_paths_need_the_url(self):
        with self.assertRaises(ValueError) as caught:parsers.parse(fixture("gobuster_paths.txt"))
        self.assertIn("Enter the URL gobuster scanned",str(caught.exception))
        parsed=scan_import.parse(fixture("gobuster_paths.txt"),"gobuster",{"base_url":"https://203.0.113.5:8443"})
        self.assertEqual(["https://203.0.113.5:8443","https://203.0.113.5:8443/admin","https://203.0.113.5:8443/login.php"],urls_of(parsed))
        self.assertEqual("203.0.113.5",parsed["hosts"][0]["ip"])
    def test_dns(self):
        parsed=parsers.parse(fixture("gobuster_dns.txt"))
        hosts={host["ip"]:host["hostname"] for host in parsed["hosts"]}
        self.assertEqual({"192.0.2.90":"dev.example.com","198.51.100.91":"mail.example.com","2001:db8::91":"mail.example.com"},hosts)
        self.assertEqual(["dev.example.com","mail.example.com","vpn.example.com"],parsed["fields"]["network.subdomains"])
class FeroxbusterTests(unittest.TestCase):
    def test_detected(self):
        self.assertEqual("feroxbuster",scan_import.detect(fixture("feroxbuster.txt")))
        self.assertEqual("feroxbuster",scan_import.detect(fixture("feroxbuster.json")))
        self.assertIn({"id":"feroxbuster","label":"feroxbuster (text or JSON)","group":"Web"},parsers.formats())
    def test_text(self):
        parsed=parsers.parse(fixture("feroxbuster.txt"))
        self.assertEqual(("198.51.100.100",[80]),(parsed["hosts"][0]["ip"],[port["port"] for port in parsed["hosts"][0]["ports"]]))
        self.assertEqual(["http://198.51.100.100","http://198.51.100.100/","http://198.51.100.100/js","http://198.51.100.100/js/app.js","http://198.51.100.100/.htaccess"],urls_of(parsed))
    def test_json_skips_headers(self):
        parsed=parsers.parse(fixture("feroxbuster.json"))
        self.assertEqual(["https://portal.example.com","https://portal.example.com/","https://portal.example.com/api/health"],urls_of(parsed))
        self.assertNotIn("secretvalue",str(parsed))
class WebPathIngestTests(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        con=sqlite3.connect(common_db.db_path());common_db.ensure_schema(con);con.close()
        ok,message,row=targets_service.Store().create_profile_target("ACME","organization")
        self.assertTrue(ok,message)
        self.target_id=row["id"]
    def tearDown(self):self.iso.stop()
    def test_paths_go_into_applications(self):
        for name in ("gobuster_dir.txt","feroxbuster.json"):
            plan=scan_import.preview(fixture(name),"auto",targets_service.Store(),{"destination":"profile","target_id":self.target_id})
            scan_import.apply(plan["plan_id"],{"destination":"profile"},targets_service.Store())
        profile=targets_service.Store().get_target(self.target_id)["profile"]
        urls={url["value"] for record in profile["records"]["applications"] for url in record["fields"]["urls"]}
        self.assertTrue({"http://www.example.com/admin","https://portal.example.com/api/health"}<=urls,urls)
        self.assertEqual(["gobuster","feroxbuster"],[entry["source"] for entry in profile["imports"][-2:]])
