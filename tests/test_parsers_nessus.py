import os,sqlite3,unittest
from _isolate import ROOT,IsolatedData
from Cores import common_db
from Cores.Services import parsers,scan_import,targets_service
from Cores.Services.parsers import nessus
FIXTURES=os.path.join(ROOT,"tests","fixtures","parsers")
def fixture(name):
    with open(os.path.join(FIXTURES,name),encoding="utf-8") as handle:return handle.read()
def values_of(stored):return [entry["value"] for entry in (stored if isinstance(stored,list) else [stored])]
class DetectParseTests(unittest.TestCase):
    def test_detected_and_listed(self):
        self.assertEqual("nessus",scan_import.detect(fixture("sample.nessus")))
        self.assertIn("nessus",scan_import.FORMATS)
        self.assertIn({"id":"nessus","label":"Nessus (.nessus v2)","group":"Vulnerability scanners"},parsers.formats())
    def test_nmap_xml_still_detected(self):
        self.assertEqual("nmap_xml",scan_import.detect('<?xml version="1.0"?><nmaprun scanner="nmap"></nmaprun>'))
    def test_hosts_ports_and_findings(self):
        parsed=parsers.parse(fixture("sample.nessus"))
        hosts={host["ip"]:host for host in parsed["hosts"]}
        self.assertEqual({"192.0.2.10","198.51.100.20"},set(hosts))
        web=hosts["192.0.2.10"]
        self.assertEqual("web01.example.com",web["hostname"])
        self.assertIn("web01",web["hostnames"])
        self.assertEqual([22,80,443],[port["port"] for port in web["ports"]])
        self.assertEqual({"os":"Linux Kernel 5.15","mac":"00:00:5e:00:53:01"},web["details"])
        names={finding["name"]:finding for finding in web["findings"]}
        self.assertEqual({"SSL Certificate Cannot Be Trusted","Example Web Server Outdated"},set(names))
        outdated=names["Example Web Server Outdated"]
        self.assertEqual(("high",["CVE-2099-0001","CVE-2099-0002"],"Nessus plugin 90001","80/tcp"),(outdated["severity"],outdated["cves"],outdated["reference"],outdated["matched"]))
        self.assertNotIn("<b>",names["SSL Certificate Cannot Be Trusted"]["description"])
        self.assertEqual(["critical","high"],sorted(finding["severity"] for finding in hosts["198.51.100.20"]["findings"]))
        self.assertEqual(4,parsed["finding_count"])
    def test_malformed_and_wrong_input(self):
        with self.assertRaises(ValueError):parsers.parse("<NessusClientData_v2><Report><ReportHost name='192.0.2.1'>","nessus")
        with self.assertRaises(ValueError):parsers.parse('<?xml version="1.0"?><nmaprun></nmaprun>',"nessus")
    def test_clean_text_defuses_markup(self):
        self.assertEqual("one two\n\nthree",nessus.clean_text("<p>one   two</p>\n\n\n<!-- x -->three"))
class XmlSafetyTests(unittest.TestCase):
    def test_billion_laughs_refused(self):
        text='<?xml version="1.0"?><!DOCTYPE lolz [<!ENTITY lol "lol"><!ENTITY lol2 "&lol;&lol;&lol;&lol;">]><NessusClientData_v2><Report><ReportHost name="&lol2;"/></Report></NessusClientData_v2>'
        with self.assertRaises(ValueError) as caught:parsers.parse(text,"nessus")
        self.assertIn("refused",str(caught.exception))
    def test_external_entity_refused(self):
        text='<?xml version="1.0"?><!DOCTYPE r [<!ENTITY ext SYSTEM "file:///etc/passwd">]><NessusClientData_v2><Report><ReportHost name="&ext;"/></Report></NessusClientData_v2>'
        with self.assertRaises(ValueError):parsers.parse(text,"nessus")
    def test_plain_doctype_refused(self):
        with self.assertRaises(ValueError):parsers.parse('<?xml version="1.0"?><!DOCTYPE NessusClientData_v2><NessusClientData_v2></NessusClientData_v2>',"nessus")
class CapTests(unittest.TestCase):
    def test_finding_cap(self):
        items="".join('<ReportItem port="80" protocol="tcp" severity="2" pluginID="%d" pluginName="F%d"/>'%(index,index) for index in range(scan_import.HOST_FINDINGS_MAX+20))
        parsed=parsers.parse('<NessusClientData_v2><Report><ReportHost name="192.0.2.5">'+items+'</ReportHost></Report></NessusClientData_v2>',"nessus")
        self.assertEqual(scan_import.HOST_FINDINGS_MAX,parsed["finding_count"])
class IngestTests(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        con=sqlite3.connect(common_db.db_path());common_db.ensure_schema(con);con.close()
        ok,message,row=targets_service.Store().create_profile_target("ACME","organization")
        self.assertTrue(ok,message)
        self.target_id=row["id"]
    def tearDown(self):self.iso.stop()
    def test_into_one_profile(self):
        plan=scan_import.preview(fixture("sample.nessus"),"auto",targets_service.Store(),{"destination":"profile","target_id":self.target_id})
        self.assertEqual("nessus",plan["format"])
        scan_import.apply(plan["plan_id"],{"destination":"profile"},targets_service.Store())
        profile=targets_service.Store().get_target(self.target_id)["profile"]
        findings={values_of(record["fields"]["title"])[0]:record for record in profile["records"]["findings"]}
        self.assertEqual(3,len(findings))
        outdated=findings["Example Web Server Outdated"]
        self.assertEqual(["High"],values_of(outdated["fields"]["severity"]))
        self.assertEqual(2,len(outdated["fields"]["affected_hosts"]))
        impact=values_of(outdated["fields"]["business_impact"])[0]
        self.assertIn("CVE ids: CVE-2099-0001, CVE-2099-0002",impact)
        self.assertIn("Source: Nessus plugin 90001",impact)
        self.assertEqual(["Upgrade to the current release."],values_of(outdated["fields"]["corrective_action"]))
        self.assertEqual(2,len(profile["records"]["hosts"]))
        self.assertEqual({22,80,443},{port["port"] for port in profile["ports"] if port["host_address"]=="192.0.2.10"})
    def test_per_host_targets(self):
        plan=scan_import.preview(fixture("sample.nessus"),"nessus",targets_service.Store(),{})
        self.assertEqual({"192.0.2.10","198.51.100.20"},{row["key"] for row in plan["rows"]})
        self.assertEqual(4,plan["finding_count"])
if __name__=="__main__":unittest.main()
