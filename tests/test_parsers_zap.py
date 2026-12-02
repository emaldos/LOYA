import os,unittest
from _isolate import ROOT
from Cores.Services import parsers,scan_import
FIXTURES=os.path.join(ROOT,"tests","fixtures","parsers")
def fixture(name):
    with open(os.path.join(FIXTURES,name),encoding="utf-8") as handle:return handle.read()
class ZapTests(unittest.TestCase):
    def test_detected_xml_and_json(self):
        self.assertEqual("zap",scan_import.detect(fixture("zap.xml")))
        self.assertEqual("zap",scan_import.detect(fixture("zap.json")))
        self.assertIn({"id":"zap","label":"OWASP ZAP report (XML or JSON)","group":"Web"},parsers.formats())
    def test_xml_alerts(self):
        parsed=parsers.parse(fixture("zap.xml"))
        host=parsed["hosts"][0]
        self.assertEqual(("","app.example.com",[443]),(host["ip"],host["hostname"],[port["port"] for port in host["ports"]]))
        self.assertEqual(1,parsed["finding_count"])
        finding=host["findings"][0]
        self.assertEqual(("Missing Anti-clickjacking Header","medium","https://app.example.com/","ZAP plugin 10020, CWE-1021"),(finding["name"],finding["severity"],finding["matched"],finding["reference"]))
        self.assertNotIn("<p>",finding["description"]+finding["solution"])
        self.assertIn("Seen at 2 URLs",finding["description"])
        self.assertNotIn("abc123",str(parsed))
        self.assertNotIn("session=abc",str(parsed))
        urls=parsed["records"]["applications"][0]["fields"]["urls"]
        self.assertEqual(["https://app.example.com","https://app.example.com/","https://app.example.com/account","https://app.example.com/static/app.js"],urls)
    def test_json_alerts(self):
        parsed=parsers.parse(fixture("zap.json"))
        host=parsed["hosts"][0]
        self.assertEqual(("198.51.100.40",[8080]),(host["ip"],[port["port"] for port in host["ports"]]))
        finding=host["findings"][0]
        self.assertEqual(("high",["CVE-2099-0202"],"http://198.51.100.40:8080/greet?name=x"),(finding["severity"],finding["cves"],finding["matched"]))
        self.assertNotIn("<script>",str(parsed))
    def test_malformed(self):
        with self.assertRaises(ValueError):parsers.parse('{"@programName":"ZAP","site":[',"zap")
        with self.assertRaises(ValueError):parsers.parse('<OWASPZAPReport><site name="https://a.example.com">',"zap")
        parsed=parsers.parse('{"@programName":"ZAP","site":[1,"x",{"@name":"https://a.example.com","alerts":[null,{"riskcode":"9"}]}]}',"zap")
        self.assertEqual(0,parsed["finding_count"])
