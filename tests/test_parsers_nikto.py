import os,unittest
from _isolate import ROOT
from Cores.Services import parsers,scan_import
FIXTURES=os.path.join(ROOT,"tests","fixtures","parsers")
def fixture(name):
    with open(os.path.join(FIXTURES,name),encoding="utf-8") as handle:return handle.read()
class NiktoTests(unittest.TestCase):
    def test_detected_xml_and_json(self):
        self.assertEqual("nikto",scan_import.detect(fixture("nikto.xml")))
        self.assertEqual("nikto",scan_import.detect(fixture("nikto.json")))
        self.assertIn({"id":"nikto","label":"nikto (XML or JSON)","group":"Web"},parsers.formats())
    def test_xml_with_external_dtd_line(self):
        parsed=parsers.parse(fixture("nikto.xml"))
        host=parsed["hosts"][0]
        self.assertEqual(("192.0.2.50","www.example.com"),(host["ip"],host["hostname"]))
        self.assertEqual([("http","Apache/2.4.29 (Ubuntu)")],[(port["service"],port["product"]) for port in host["ports"]])
        names={finding["name"]:finding for finding in host["findings"]}
        self.assertIn("The anti-clickjacking X-Frame-Options header is not present.",names)
        self.assertIn("This might be interesting.",names)
        self.assertTrue(all(finding["severity"]=="info" for finding in host["findings"]))
        outdated=next(finding for finding in host["findings"] if finding["name"].startswith("Apache/2.4.29"))
        self.assertEqual(["CVE-2099-0301"],outdated["cves"])
        self.assertEqual("nikto test 600050",outdated["reference"])
        self.assertIn("http://www.example.com/admin/",parsed["records"]["applications"][0]["fields"]["urls"])
    def test_json(self):
        parsed=parsers.parse(fixture("nikto.json"))
        host=parsed["hosts"][0]
        self.assertEqual(("198.51.100.60",["https://intranet.example.com"]),(host["ip"],host["urls"]))
        self.assertEqual(["https"],[port["service"] for port in host["ports"]])
        indexing=next(finding for finding in host["findings"] if finding["name"]=="Directory indexing found.")
        self.assertEqual((["CVE-2099-0302"],"https://intranet.example.com/backup/"),(indexing["cves"],indexing["matched"]))
    def test_internal_subset_entity_refused(self):
        with self.assertRaises(ValueError):parsers.parse('<?xml version="1.0"?><!DOCTYPE niktoscan [<!ENTITY x SYSTEM "file:///etc/passwd">]><niktoscan><scandetails targetip="&x;"/></niktoscan>',"nikto")
    def test_malformed(self):
        with self.assertRaises(ValueError):parsers.parse('[{"host":"a.example.com","vulnerabilities":[',"nikto")
        with self.assertRaises(ValueError):parsers.parse("<niktoscan><scandetails",'nikto')
