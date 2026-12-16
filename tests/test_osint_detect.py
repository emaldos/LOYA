import time,unittest
import _isolate
from Cores.Services.osint import detect
JWT="eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c"
AWS_KEY="AKIA"+"IOSFODNN7EXAMPLE"
def first(value):
    found=detect.detect(value)["matches"]
    return found[0] if found else None
class DetectShapeTests(unittest.TestCase):
    def test_every_match_has_the_contract_fields(self):
        for value in ("192.168.1.40","example.com","jane@example.com","@jdoe","#recon","AS15169","CVE-2021-44228",JWT):
            for match in detect.detect(value)["matches"]:
                for key in ("type","confidence","label","normalized","reason"):self.assertIn(key,match,value)
                self.assertIn(match["confidence"],detect.CONFIDENCE)
    def test_plain_words_match_nothing(self):
        for value in ("hello world","Jane Example","999.1.1.1","12:30","v1.2","a..b.com","-leading.com",""):self.assertEqual(detect.detect(value)["matches"],[],value)
    def test_bad_input_is_refused(self):
        for value in (None,{"a":1},["x"],True,"x"*(detect.VALUE_MAX+1)):
            with self.assertRaises(ValueError):detect.detect(value)
class AddressTests(unittest.TestCase):
    def test_ipv4_range_labels(self):
        cases={"192.168.1.40":"private","10.9.8.7":"private","172.16.0.1":"private","100.64.1.1":"CGNAT","127.0.0.1":"loopback","169.254.10.1":"link local","192.0.2.5":"documentation","198.51.100.7":"documentation","203.0.113.9":"documentation","224.0.0.1":"multicast","8.8.8.8":"public"}
        for value,name in cases.items():
            match=first(value)
            self.assertEqual((match["type"],match["kind"],match["confidence"],match["range"]),("host","ipv4","sure",name),value)
        self.assertEqual(first("192.168.1.40")["reason"],"An IPv4 address in a private range (RFC 1918)")
    def test_ipv6_range_labels(self):
        cases={"::1":"loopback","fe80::1":"link local","fd00::5":"unique local","2001:db8::5":"documentation","ff02::1":"multicast","2606:4700::1111":"public"}
        for value,name in cases.items():
            match=first(value)
            self.assertEqual((match["kind"],match["confidence"],match["range"]),("ipv6","sure",name),value)
        self.assertEqual(first("2001:0DB8:0000:0000:0000:0000:0000:0005")["normalized"],"2001:db8::5")
    def test_cidr_and_ranges(self):
        match=first("10.0.0.7/24")
        self.assertEqual((match["type"],match["normalized"],match["addresses"],match["range"]),("cidr","10.0.0.0/24",256,"private"))
        self.assertEqual(first("10.0.0.1-20")["addresses"],20)
        self.assertEqual(first("2001:db8::/32")["range"],"documentation")
        self.assertIsNone(first("10.0.0.0/33"))
        self.assertIsNone(first("10.0.0.20-1"))
    def test_mac(self):
        self.assertEqual(first("00-1A-2B-3C-4D-5E")["normalized"],"00:1a:2b:3c:4d:5e")
        self.assertEqual(first("001a.2b3c.4d5e")["normalized"],"00:1a:2b:3c:4d:5e")
        self.assertIn("locally administered",first("02:00:00:00:00:01")["reason"])
        self.assertIsNone(first("00:1A:2B:3C:4D"))
class NameTests(unittest.TestCase):
    def test_domain_confidence(self):
        self.assertEqual((first("Example.COM.")["normalized"],first("example.com")["confidence"]),("example.com","sure"))
        self.assertEqual(first("api.dev.example.co.uk")["label"],"Subdomain")
        self.assertEqual(first("report.pdf")["confidence"],"maybe")
        self.assertEqual(first("node.zzzzzz")["confidence"],"likely")
    def test_idn_domain_is_normalized_to_punycode(self):
        match=first("bücher.example")
        self.assertEqual((match["normalized"],match["display"],match["confidence"]),("xn--bcher-kva.example","bücher.example","sure"))
    def test_email(self):
        match=first("Jane.Doe+osint@Example.com")
        self.assertEqual((match["type"],match["confidence"],match["normalized"]),("email","sure","jane.doe+osint@example.com"))
        for value in ("jane@@example.com",".jane@example.com","jane@localhost","jane@example"):self.assertNotEqual((first(value) or {}).get("type"),"email",value)
    def test_url_and_profile_link(self):
        self.assertEqual((first("https://example.com/a?b=1")["type"],first("https://example.com/a?b=1")["host"]),("url","example.com"))
        match=first("https://github.com/jdoe")
        self.assertEqual((match["type"],match["entity_type"],match["platform"]),("account","account","GitHub"))
        self.assertIsNone(first("https://exa mple.com"))
        self.assertIsNone(first("http://example.com:99999/"))
    def test_phone_is_sure_only_with_a_known_country_code(self):
        self.assertEqual((first("+971 50 123 4567")["confidence"],first("+971 50 123 4567")["normalized"]),("sure","+971501234567"))
        self.assertEqual(first("(050) 123-4567")["confidence"],"likely")
        self.assertEqual(first("0501234567")["confidence"],"maybe")
        self.assertIsNone(first("2026-12-17"))
    def test_handle_tag_asn_cve(self):
        self.assertEqual((first("@j_doe")["type"],first("@j_doe")["entity_type"]),("username","username"))
        self.assertEqual((first("#Recon")["type"],first("#Recon")["normalized"]),("tag","#recon"))
        self.assertIsNone(first("#123"))
        self.assertEqual((first("as64512")["normalized"],first("as64512")["range"]),("AS64512","private use"))
        self.assertIsNone(first("AS4294967296"))
        self.assertEqual(first("cve-2021-44228")["normalized"],"CVE-2021-44228")
        self.assertIsNone(first("CVE-1980-0001"))
class SecretTests(unittest.TestCase):
    def test_secrets_never_carry_the_raw_value(self):
        for value in (AWS_KEY,JWT,"ghp_"+"a1B2"*9,"-----BEGIN RSA PRIVATE KEY-----\nMIIB\n-----END RSA PRIVATE KEY-----","$2b$12$"+"abcdefghijklmnopqrstuv"+"J8Zb1Yq9N3m1x1x1x1x1x1x1x1x1x1x"):
            match=first(value)
            self.assertEqual((match["type"],match["secret"],match["confidence"]),("secret",True,"sure"),value[:12])
            self.assertNotIn(value,repr(match))
    def test_jwt_needs_a_real_header(self):
        self.assertNotEqual((first("eyJub3Rqc29u.eyJub3Rqc29u.sig") or {}).get("type"),"secret")
    def test_raw_hex_hash_has_hashcat_modes_and_is_not_sure(self):
        match=first("5f4dcc3b5aa765d61d8327deb882cf99")
        self.assertEqual((match["type"],match["confidence"],match["secret"]),("hash","likely",False))
        self.assertIn(0,[item["hashcat_mode"] for item in match["candidates"]])
        self.assertEqual(first("e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855")["hashcat_mode"],1400)
    def test_card_needs_luhn(self):
        self.assertEqual(first("4111 1111 1111 1111")["kind"],"card")
        self.assertNotIn("4111111111111111",repr(first("4111 1111 1111 1111")))
        self.assertNotEqual((first("4111 1111 1111 1112") or {}).get("kind"),"card")
        self.assertTrue(detect.luhn("378282246310005"))
class ScanTests(unittest.TestCase):
    def test_scan_finds_items_with_positions(self):
        text="Seen 10.0.0.5 and jane@example.com, key="+AWS_KEY+" on https://example.com/login. Call +971 50 123 4567"
        found=detect.scan(text)["items"]
        kinds={item["kind"] for item in found}
        self.assertTrue({"ipv4","email","aws_key","url","phone"}<=kinds,kinds)
        for item in found:self.assertTrue(0<=item["start"]<item["end"]<=len(text))
        key=[item for item in found if item["kind"]=="aws_key"][0]
        self.assertEqual(text[key["start"]:key["end"]],AWS_KEY)
    def test_redact_removes_every_secret(self):
        text="token "+JWT+" and "+AWS_KEY+" stay out"
        safe=detect.redact(text,detect.secrets_in(text))
        self.assertEqual(safe,"token [redacted] and [redacted] stay out")
    def test_private_key_block_is_one_secret(self):
        text="before\n-----BEGIN OPENSSH PRIVATE KEY-----\nAAAA\nBBBB\n-----END OPENSSH PRIVATE KEY-----\nafter 10.0.0.9"
        secrets=detect.secrets_in(text)
        self.assertEqual(len(secrets),1)
        self.assertEqual(detect.redact(text,secrets),"before\n[redacted]\nafter 10.0.0.9")
    def test_tags_of(self):
        self.assertEqual(detect.tags_of("see #Recon and #phase2, not #123 or a#b or &#x27;"),["#recon","#phase2"])
    def test_long_hostile_input_stays_fast(self):
        hostile=" ".join(("a."*60+"a "+"1."*80+" "+"@"*200+" "+"#a"*200+" "+"+1 "*50+"eyJ"+"a"*300+"."+"-"*200+" "+"0:"*80) for _repeat in range(350))
        self.assertGreater(len(hostile),200000)
        started=time.perf_counter()
        detect.scan(hostile)
        self.assertLess(time.perf_counter()-started,5)
        started=time.perf_counter()
        for value in ("a."*2000+"com","1"*4000,"@"+"a."*2000,"+"+"1 "*3000,"eyJ"+"a"*3000+"."+"eyJ"+"b"*3000+".","0:"*3000,"a@"+"b."*3000):detect.detect(value)
        self.assertLess(time.perf_counter()-started,2)
    def test_scan_limits(self):
        with self.assertRaises(ValueError):detect.scan("x"*(detect.SCAN_MAX+1))
        found=detect.scan(" ".join("10.0.%d.%d"%(high,low) for high in range(4) for low in range(250)),50)
        self.assertEqual((len(found["items"]),found["truncated"]),(50,True))
if __name__=="__main__":unittest.main()
