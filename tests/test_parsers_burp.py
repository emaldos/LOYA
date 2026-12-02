import os,sqlite3,unittest
from _isolate import ROOT,IsolatedData
from Cores import common_db
from Cores.Services import parsers,scan_import,targets_service
FIXTURES=os.path.join(ROOT,"tests","fixtures","parsers")
def fixture(name):
    with open(os.path.join(FIXTURES,name),encoding="utf-8") as handle:return handle.read()
def values_of(stored):return [entry["value"] for entry in (stored if isinstance(stored,list) else [stored])]
class BurpTests(unittest.TestCase):
    def test_detected_with_its_dtd(self):
        self.assertEqual("burp",scan_import.detect(fixture("burp.xml")))
        self.assertIn({"id":"burp","label":"Burp Suite issues XML","group":"Web"},parsers.formats())
    def test_issues_become_findings_without_requests(self):
        parsed=parsers.parse(fixture("burp.xml"))
        self.assertEqual(1,parsed["host_count"])
        host=parsed["hosts"][0]
        self.assertEqual(("192.0.2.30","shop.example.com",["https://shop.example.com"]),(host["ip"],host["hostname"],host["urls"]))
        self.assertEqual([443],[port["port"] for port in host["ports"]])
        names={finding["name"]:finding for finding in host["findings"]}
        self.assertEqual({"SQL injection","Cookie without HttpOnly flag set"},set(names))
        sql=names["SQL injection"]
        self.assertEqual(("high",["CVE-2099-0101"],"https://shop.example.com/search","Burp issue type 1049088"),(sql["severity"],sql["cves"],sql["matched"],sql["reference"]))
        self.assertIn("Use parameterized queries.",sql["solution"])
        self.assertNotIn("<b>",sql["description"])
        self.assertIn("Location: /search [q parameter]",sql["description"])
        text=str(parsed)
        for secret in ("dXNlcjpwYXNz","R0VUIC9zZWFyY2g","session=secret"):self.assertNotIn(secret,text)
        application=parsed["records"]["applications"][0]["fields"]
        self.assertEqual(["https://shop.example.com","https://shop.example.com/search","https://shop.example.com/login","https://shop.example.com/contact"],application["urls"])
    def test_entity_in_dtd_still_refused(self):
        text='<?xml version="1.0"?><!DOCTYPE issues [<!ENTITY a "b">]><issues burpVersion="1"><issue><name>&a;</name></issue></issues>'
        with self.assertRaises(ValueError) as caught:parsers.parse(text,"burp")
        self.assertIn("refused",str(caught.exception))
    def test_malformed(self):
        with self.assertRaises(ValueError):parsers.parse('<issues burpVersion="1"><issue><host>https://a.example.com',"burp")
class BurpIngestTests(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        con=sqlite3.connect(common_db.db_path());common_db.ensure_schema(con);con.close()
        ok,message,row=targets_service.Store().create_profile_target("ACME","organization")
        self.assertTrue(ok,message)
        self.target_id=row["id"]
    def tearDown(self):self.iso.stop()
    def test_into_one_profile(self):
        plan=scan_import.preview(fixture("burp.xml"),"auto",targets_service.Store(),{"destination":"profile","target_id":self.target_id})
        scan_import.apply(plan["plan_id"],{"destination":"profile"},targets_service.Store())
        profile=targets_service.Store().get_target(self.target_id)["profile"]
        findings={values_of(record["fields"]["title"])[0]:record for record in profile["records"]["findings"]}
        self.assertEqual(["High"],values_of(findings["SQL injection"]["fields"]["severity"]))
        self.assertIn("Source: Burp issue type 1049088",values_of(findings["SQL injection"]["fields"]["business_impact"])[0])
        self.assertEqual(1,len(profile["records"]["applications"]))
        self.assertEqual("burp",profile["imports"][-1]["source"])
