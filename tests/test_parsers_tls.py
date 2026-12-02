import os,sqlite3,unittest
from _isolate import ROOT,IsolatedData
from Cores import common_db
from Cores.Services import parsers,scan_import,targets_service
FIXTURES=os.path.join(ROOT,"tests","fixtures","parsers")
def fixture(name):
    with open(os.path.join(FIXTURES,name),encoding="utf-8") as handle:return handle.read()
def values_of(stored):return [entry["value"] for entry in (stored if isinstance(stored,list) else [stored])]
def by_name(host):return {finding["name"]:finding for finding in host["findings"]}
class TestsslTests(unittest.TestCase):
    def test_detected(self):
        self.assertEqual("testssl",scan_import.detect(fixture("testssl.json")))
        self.assertEqual("testssl",scan_import.detect(fixture("testssl_pretty.json")))
        self.assertIn({"id":"testssl","label":"testssl.sh JSON","group":"TLS"},parsers.formats())
    def test_flat_json(self):
        parsed=parsers.parse(fixture("testssl.json"))
        host=parsed["hosts"][0]
        self.assertEqual(("192.0.2.70","www.example.com",[(443,"http")]),(host["ip"],host["hostname"],[(port["port"],port["service"]) for port in host["ports"]]))
        names=by_name(host)
        self.assertEqual({"SSLv3 protocol offered","TLS 1.0 protocol offered","TLS SWEET32: VULNERABLE, uses 64 bit block ciphers"},set(names))
        self.assertEqual(("high",["CVE-2014-3566"]),(names["SSLv3 protocol offered"]["severity"],names["SSLv3 protocol offered"]["cves"]))
        certificate=parsed["records"]["certificates"][0]
        fields=certificate["fields"]
        self.assertEqual(("www.example.com",["www.example.com","example.com"],"Example Test CA","2024-01-01","2099-01-01","04A1B2C3","Weak"),(fields["common_name"],fields["subject_alt_names"],fields["issuer"],fields["valid_from"],fields["valid_until"],fields["serial_number"],fields["configuration_status"]))
        self.assertEqual("5ef2a1c0d9b7e4f3a2c1b0d9e8f7a6b5c4d3e2f1a0b9c8d7e6f5a4b3c2d1e0f9",certificate["match"]["sha256_fingerprint"])
        self.assertEqual({"match":{"ipv4_addresses":"192.0.2.70","hostnames":"www.example.com"}},fields["linked_host"])
    def test_pretty_json(self):
        parsed=parsers.parse(fixture("testssl_pretty.json"))
        host=parsed["hosts"][0]
        self.assertEqual(("203.0.113.80","mail.example.com",["mail.example.com","mx1.example.com"]),(host["ip"],host["hostname"],host["hostnames"]))
        self.assertEqual([(465,"smtp")],[(port["port"],port["service"]) for port in host["ports"]])
        names=by_name(host)
        self.assertEqual(["CVE-2014-0160"],names["TLS heartbleed: VULNERABLE (NOT ok)"]["cves"])
        self.assertNotIn("SSLv2 protocol offered",names)
        self.assertEqual("Self-signed",parsed["records"]["certificates"][0]["fields"]["configuration_status"])
    def test_malformed(self):
        with self.assertRaises(ValueError):parsers.parse('[{"id":"SSLv3","ip":"a/192.0.2.1","port":"443","severity":"HIGH","finding":"offered"',"testssl")
        parsed=parsers.parse('{"scanResult":[1,{"ip":"192.0.2.9","port":"x","protocols":[null,{"id":"SSLv3"}]}]}',"testssl")
        self.assertEqual(0,parsed["finding_count"])
class SslscanTests(unittest.TestCase):
    def test_detected(self):
        self.assertEqual("sslscan",scan_import.detect(fixture("sslscan.xml")))
        self.assertIn({"id":"sslscan","label":"sslscan XML","group":"TLS"},parsers.formats())
    def test_weaknesses_and_certificate(self):
        parsed=parsers.parse(fixture("sslscan.xml"))
        host=parsed["hosts"][0]
        self.assertEqual(("secure.example.com",[443]),(host["hostname"],[port["port"] for port in host["ports"]]))
        names=by_name(host)
        self.assertEqual({"TLS 1.0 protocol offered","Weak TLS cipher suites offered","Insecure TLS renegotiation","Self-signed TLS certificate","Expired TLS certificate","Weak TLS certificate key","Weak TLS certificate signature"},set(names))
        ciphers=names["Weak TLS cipher suites offered"]
        self.assertIn("DES-CBC3-SHA",ciphers["description"])
        self.assertIn("RC4-SHA",ciphers["description"])
        self.assertNotIn("ECDHE-RSA-AES256-GCM-SHA384",ciphers["description"])
        self.assertEqual(["CVE-2016-2183","CVE-2015-2808"],ciphers["cves"])
        fields=parsed["records"]["certificates"][0]["fields"]
        self.assertEqual(("secure.example.com",["secure.example.com","www.secure.example.com"],"2024-01-01","2025-01-01","Expired"),(fields["common_name"],fields["subject_alt_names"],fields["valid_from"],fields["valid_until"],fields["configuration_status"]))
    def test_heartbleed_and_malformed(self):
        parsed=parsers.parse('<document title="SSLScan Results"><ssltest host="192.0.2.8" port="8443"><heartbleed sslversion="TLSv1.2" vulnerable="1"/><compression supported="1"/></ssltest></document>',"sslscan")
        names=by_name(parsed["hosts"][0])
        self.assertEqual(("critical",["CVE-2014-0160"]),(names["Heartbleed (OpenSSL heartbeat read overrun)"]["severity"],names["Heartbleed (OpenSSL heartbeat read overrun)"]["cves"]))
        self.assertIn("TLS compression enabled (CRIME)",names)
        with self.assertRaises(ValueError):parsers.parse('<document title="SSLScan Results"><ssltest host="a"',"sslscan")
class NmapScriptTests(unittest.TestCase):
    def test_vulners_and_ssl_enum_ciphers(self):
        parsed=parsers.parse(fixture("nmap_nse.xml"))
        self.assertEqual("nmap_xml",parsed["format"])
        host=parsed["hosts"][0]
        names=by_name(host)
        vulners=names["Known vulnerabilities in openssh 7.4"]
        self.assertEqual(("critical",["CVE-2099-1001","CVE-2099-1002"],"22/tcp","nmap vulners script"),(vulners["severity"],vulners["cves"],vulners["matched"],vulners["reference"]))
        self.assertIn("3 known vulnerabilities",vulners["description"])
        self.assertIn("2 with a public exploit",vulners["description"])
        self.assertEqual("medium",names["TLS 1.0 protocol offered"]["severity"])
        ciphers=names["Weak TLS cipher suites offered"]
        self.assertIn("TLS_RSA_WITH_3DES_EDE_CBC_SHA",ciphers["description"])
        self.assertIn("SWEET32",ciphers["description"])
        self.assertEqual(["CVE-2016-2183"],ciphers["cves"])
        self.assertEqual("Weak",host["details"]["certificates"][0]["configuration_status"])
    def test_vulners_text_output_only(self):
        text='<nmaprun><host><address addr="192.0.2.111" addrtype="ipv4"/><ports><port protocol="tcp" portid="80"><state state="open"/><service name="http" product="Apache httpd" version="2.4.49"/><script id="vulners" output="&#xa;  cpe:/a:apache:http_server:2.4.49: &#xa;    \tCVE-2099-2001\t7.5\thttps://vulners.example.com/cve/CVE-2099-2001\t*EXPLOIT*&#xa;    \tCVE-2099-2002\t4.3\thttps://vulners.example.com/cve/CVE-2099-2002"/></port></ports></host></nmaprun>'
        host=parsers.parse(text,"nmap_xml")["hosts"][0]
        finding=host["findings"][0]
        self.assertEqual(("Known vulnerabilities in http_server 2.4.49","high",["CVE-2099-2001","CVE-2099-2002"]),(finding["name"],finding["severity"],finding["cves"]))
    def test_plain_nmap_xml_unchanged(self):
        parsed=parsers.parse('<nmaprun><host><address addr="192.0.2.112" addrtype="ipv4"/><ports><port protocol="tcp" portid="22"><state state="open"/></port></ports></host></nmaprun>',"nmap_xml")
        self.assertEqual((0,{}),(parsed["finding_count"],parsed["records"]))
class TlsIngestTests(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        con=sqlite3.connect(common_db.db_path());common_db.ensure_schema(con);con.close()
        ok,message,row=targets_service.Store().create_profile_target("ACME","organization")
        self.assertTrue(ok,message)
        self.target_id=row["id"]
    def tearDown(self):self.iso.stop()
    def apply(self,name):
        plan=scan_import.preview(fixture(name),"auto",targets_service.Store(),{"destination":"profile","target_id":self.target_id})
        scan_import.apply(plan["plan_id"],{"destination":"profile"},targets_service.Store())
        return targets_service.Store().get_target(self.target_id)["profile"]
    def test_certificates_and_findings(self):
        self.apply("sslscan.xml")
        profile=self.apply("nmap_nse.xml")
        certificates={values_of(record["fields"]["common_name"])[0]:record["fields"] for record in profile["records"]["certificates"]}
        self.assertEqual(["Expired"],values_of(certificates["secure.example.com"]["configuration_status"]))
        self.assertEqual(["Weak"],values_of(certificates["ssh.example.com"]["configuration_status"]))
        findings={values_of(record["fields"]["title"])[0]:record for record in profile["records"]["findings"]}
        self.assertEqual(2,len(findings["TLS 1.0 protocol offered"]["fields"]["affected_hosts"]))
        self.assertIn("CVE ids: CVE-2099-1001, CVE-2099-1002",values_of(findings["Known vulnerabilities in openssh 7.4"]["fields"]["business_impact"])[0])
        self.assertEqual(["sslscan","nmap"],[entry["source"] for entry in profile["imports"][-2:]])
