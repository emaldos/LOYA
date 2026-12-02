import os,sqlite3,unittest
from _isolate import ROOT,IsolatedData
from Cores import common_db
from Cores.Services import parsers,scan_import,targets_service
FIXTURES=os.path.join(ROOT,"tests","fixtures","parsers")
def fixture(name):
    with open(os.path.join(FIXTURES,name),encoding="utf-8") as handle:return handle.read()
def values_of(stored):return [entry["value"] for entry in (stored if isinstance(stored,list) else [stored])]
class OpenvasTests(unittest.TestCase):
    def test_detected_and_listed(self):
        self.assertEqual("openvas",scan_import.detect(fixture("openvas.xml")))
        self.assertEqual("openvas",scan_import.detect('<get_reports_response status="200"><report id="x"><report id="x"><results/></report></report></get_reports_response>'))
        self.assertIn({"id":"openvas","label":"OpenVAS or Greenbone XML report","group":"Vulnerability scanners"},parsers.formats())
    def test_hosts_ports_and_findings(self):
        parsed=parsers.parse(fixture("openvas.xml"))
        hosts={host["ip"]:host for host in parsed["hosts"]}
        self.assertEqual({"192.0.2.10","198.51.100.20"},set(hosts))
        web=hosts["192.0.2.10"]
        self.assertEqual("web01.example.com",web["hostname"])
        self.assertEqual({"os":"Linux Kernel"},web["details"])
        self.assertEqual([80,443],[port["port"] for port in web["ports"]])
        self.assertEqual([22],[port["port"] for port in hosts["198.51.100.20"]["ports"]])
        names={finding["name"]:finding for finding in web["findings"]}
        outdated=names["Example Web Server Outdated"]
        self.assertEqual(("high",["CVE-2099-0001","CVE-2099-0002"],"80/tcp","Upgrade to the current release."),(outdated["severity"],outdated["cves"],outdated["matched"],outdated["solution"]))
        self.assertIn("OpenVAS NVT 1.3.6.1.4.1.25623.1.0.900001",outdated["reference"])
        self.assertIn("Remote code execution.",outdated["description"])
        self.assertNotIn("Secret123",str(parsed))
        self.assertNotIn("<b>",names["TLS Certificate Expired"]["description"])
        self.assertEqual(["critical"],[finding["severity"] for finding in hosts["198.51.100.20"]["findings"]])
        self.assertEqual(3,parsed["finding_count"])
    def test_malformed_and_wrong_input(self):
        with self.assertRaises(ValueError):parsers.parse('<report format_id="x"><report><results><result><host>192.0.2.1',"openvas")
        with self.assertRaises(ValueError):parsers.parse("<issues burpVersion='1'></issues>","openvas")
    def test_finding_cap(self):
        results="".join('<result><host>192.0.2.5</host><port>80/tcp</port><nvt oid="1.%d"><name>F%d</name></nvt><threat>Medium</threat><severity>5.0</severity></result>'%(index,index) for index in range(scan_import.HOST_FINDINGS_MAX+10))
        parsed=parsers.parse('<report format_id="x"><report><results>'+results+'</results></report></report>',"openvas")
        self.assertEqual(scan_import.HOST_FINDINGS_MAX,parsed["finding_count"])
class OpenvasIngestTests(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        con=sqlite3.connect(common_db.db_path());common_db.ensure_schema(con);con.close()
        ok,message,row=targets_service.Store().create_profile_target("ACME","organization")
        self.assertTrue(ok,message)
        self.target_id=row["id"]
    def tearDown(self):self.iso.stop()
    def test_into_one_profile(self):
        plan=scan_import.preview(fixture("openvas.xml"),"auto",targets_service.Store(),{"destination":"profile","target_id":self.target_id})
        scan_import.apply(plan["plan_id"],{"destination":"profile"},targets_service.Store())
        profile=targets_service.Store().get_target(self.target_id)["profile"]
        findings={values_of(record["fields"]["title"])[0]:record for record in profile["records"]["findings"]}
        self.assertEqual({"Example Web Server Outdated","TLS Certificate Expired","Example OS Unsupported"},set(findings))
        impact=values_of(findings["Example Web Server Outdated"]["fields"]["business_impact"])[0]
        self.assertIn("CVE ids: CVE-2099-0001, CVE-2099-0002",impact)
        self.assertEqual(["Critical"],values_of(findings["Example OS Unsupported"]["fields"]["severity"]))
        self.assertEqual("openvas",profile["imports"][-1]["source"])
