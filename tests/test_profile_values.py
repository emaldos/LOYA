import json,os,unittest
from _isolate import ROOT
from Cores.Services.profiles import values
FIXTURE=os.path.join(ROOT,"tests","fixtures","profile_value_cases.json")
class SharedCaseTests(unittest.TestCase):
    def test_every_shared_case(self):
        with open(FIXTURE,encoding="utf-8") as handle:cases=json.load(handle)
        self.assertGreater(len(cases),40)
        for case in cases:
            field={"options":case["options"]} if "options" in case else None
            value,error,_warning=values.normalize(case["type"],case["input"],field)
            label=f"{case['type']} {case['input']!r}"
            self.assertEqual(case["ok"],not error,label)
            self.assertEqual(case["value"],value,label)
            self.assertEqual(case["error"],error,label)
    def test_the_fixture_covers_every_field_type(self):
        with open(FIXTURE,encoding="utf-8") as handle:types={case["type"] for case in json.load(handle)}
        self.assertEqual(set(values.FIELD_TYPES)-{"record_ref_list"},types)
class NormalizeTests(unittest.TestCase):
    def test_cidr_rules(self):
        self.assertEqual(("10.0.0.0/24","","Host bits were cleared"),values.normalize("cidr_list","10.0.0.9/24"))
        self.assertEqual(("10.0.0.0/24","",""),values.normalize("cidr_list","10.0.0.0/24",{"ip_version":4}))
        self.assertTrue(values.normalize("cidr_list","2001:db8::/32",{"ip_version":4})[1])
    def test_limits_from_the_field(self):
        self.assertTrue(values.normalize("list","x"*33,{"max":32})[1])
        self.assertEqual((32,"",""),values.normalize("number","32",{"min":0,"max":4095}))
        self.assertTrue(values.normalize("number","4096",{"min":0,"max":4095})[1])
        self.assertTrue(values.normalize("number",True)[1])
    def test_formats(self):
        self.assertEqual(("AS13335","",""),values.normalize("list","as13335",{"format":"asn"}))
        self.assertTrue(values.normalize("list","13335",{"format":"asn"})[1])
        self.assertEqual(("MX 10 mail.acme.example","",""),values.normalize("list","mx 10 mail.acme.example",{"format":"dns_record"}))
        self.assertTrue(values.normalize("list","BOGUS x",{"format":"dns_record"})[1])
        self.assertEqual(("acme.example","",""),values.normalize("text","ACME.example",{"format":"domain"}))
        self.assertTrue(values.normalize("text","ab"*32,{"format":"sha256"})[1]=="")
        self.assertTrue(values.normalize("text","xyz",{"format":"hex"})[1])
        self.assertEqual("",values.normalize("text","report:12/finding:abc",{"format":"report_link"})[1])
    def test_element_value_types(self):
        self.assertEqual(("443",""),values.normalize_element("port","443"))
        self.assertEqual(("8000-8100",""),values.normalize_element("port","8000-8100"))
        self.assertTrue(values.normalize_element("port","0")[1])
        self.assertTrue(values.normalize_element("port","90-80")[1])
        self.assertTrue(values.normalize_element("port","22,80")[1])
        self.assertEqual(("tun0",""),values.normalize_element("interface","tun0"))
        self.assertTrue(values.normalize_element("interface","bad name")[1])
        self.assertEqual(("/usr/share/wordlists/rockyou.txt",""),values.normalize_element("path","/usr/share/wordlists/rockyou.txt"))
        self.assertEqual(("  spaced secret ",""),values.normalize_element("secret","  spaced secret \n"))
        self.assertEqual(("10.0.0.5",""),values.normalize_element("ip","10.0.0.5"))
        self.assertTrue(values.normalize_element("ipv4","::1")[1])
        self.assertTrue(values.normalize_element("unknown","x")[1])
        for value_type in values.ELEMENT_VALUE_TYPES:self.assertIsInstance(values.normalize_element(value_type,"x"),tuple)
class DedupeAndBulkTests(unittest.TestCase):
    def test_dedupe_keys(self):
        self.assertEqual(values.dedupe_key("list","ACME"),values.dedupe_key("list","acme"))
        self.assertEqual(values.dedupe_key("ipv6_list","2001:DB8::1"),values.dedupe_key("ipv6_list","2001:db8:0::1"))
        self.assertEqual("5551234567",values.dedupe_key("phone_list","+1 555 123 4567")[1:])
        self.assertEqual(values.dedupe_key("email_list","A@B.example"),values.dedupe_key("email_list","a@b.example"))
        self.assertEqual(values.dedupe_key("mac_list","AA-BB-CC-DD-EE-FF"),values.dedupe_key("mac_list","aa:bb:cc:dd:ee:ff"))
        self.assertEqual("443",values.dedupe_key("port","0443"))
        self.assertNotEqual(values.dedupe_key("path","/A"),values.dedupe_key("path","/a"))
    def test_split_rules(self):
        self.assertEqual(["10.0.0.1","10.0.0.2","10.0.0.3","10.0.0.4"],values.split_bulk("ipv4_list","10.0.0.1, 10.0.0.2;10.0.0.3\n10.0.0.4"))
        self.assertEqual(["two words","next"],values.split_bulk("list","two words\n\nnext\n"))
        self.assertEqual(["+1 555 1234","+44 20 7946"],values.split_bulk("phone_list","+1 555 1234, +44 20 7946"))
    def test_parse_bulk_reports_valid_invalid_and_duplicates(self):
        result=values.parse_bulk("ipv4_list","10.0.0.1\n10.0.0.2\n10.0.0.1\nnope\n10.0.0.9",existing=[{"value":"10.0.0.9"}])
        self.assertEqual(["10.0.0.1","10.0.0.2"],result["valid"])
        self.assertEqual(["10.0.0.1","10.0.0.9"],result["duplicates"])
        self.assertEqual([{"value":"nope","error":"Not a valid IPv4 address"}],result["invalid"])
        self.assertEqual(5,result["total"])
    def test_parse_bulk_for_element_value_types(self):
        result=values.parse_bulk("interface","eth0 tun0 eth0")
        self.assertEqual(["eth0","tun0"],result["valid"]);self.assertEqual(["eth0"],result["duplicates"])
        result=values.parse_bulk("cidr_list","10.0.0.7/24")
        self.assertEqual([{"value":"10.0.0.0/24","warning":"Host bits were cleared"}],result["warnings"])
if __name__=="__main__":unittest.main()
