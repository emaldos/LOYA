import copy,json,os,re,sqlite3,tempfile,unittest
from _isolate import ROOT,IsolatedData
from Cores import common_db
from Cores.Services import scan_import,targets_service
from Cores.Services.profiles import catalog,element_config,ingest
from Cores.Services.profiles.importers import osint,recon,screenshots
FIXTURES=os.path.join(ROOT,"tests","fixtures","importers","osint")
EXPECTED={"sherlock.txt":"sherlock","sherlock.csv":"sherlock","maigret.json":"maigret","spiderfoot.json":"spiderfoot","spiderfoot.csv":"spiderfoot","recon_ng.json":"recon_ng","exiftool.json":"exiftool","metagoofil.txt":"metagoofil","whois.txt":"whois","dnsrecon.json":"dnsrecon","asnmap.jsonl":"asnmap","h8mail.csv":"h8mail","h8mail.json":"h8mail","theharvester.txt":"theharvester_text","holehe.txt":"holehe_text"}
SECRETS=("FakePass-0100","FakePass-0200","FakePass-0300","0123456789abcdef0123456789abcdef")
PERSONAL_RX=re.compile(r"@(?:"+"|".join(re.escape(domain) for domain in recon.PERSONAL_MAIL_DOMAINS)+r")\b",re.I)
GPS_RX=re.compile(r"40\.0001|-75\.0001")
HARVESTER_411_JSON={"asns":["AS64500"],"emails":["info@example.com","jane.example@example.com","someone@gmail.com"],"hosts":["*.example.com:203.0.113.5","dev.example.com","mail.example.com:198.51.100.7","vpn.example.com:203.0.113.9, 203.0.113.10","www.example.com:192.0.2.10"],"ips":["192.0.2.10","198.51.100.7"],"people":[{"name":"Jane Example","title":"IT Manager","email":"jane.example@example.com"},{"name":"Private Person","email":"private.person@gmail.com"}],"urls":["https://www.example.com/login"],"shodan":[]}
HARVESTER_XML_JSON={"emails":["info@example.com","jane.example@example.com","someone@gmail.com"],"hosts":["*.example.com:203.0.113.5","mail.example.com:198.51.100.7","vpn.example.com:203.0.113.9, 203.0.113.10","www.example.com:192.0.2.10","dev.example.com"],"shodan":[]}
PNG=b"\x89PNG\r\n\x1a\n"+b"\x00"*24
def fixture(name):
    with open(os.path.join(FIXTURES,name),encoding="utf-8") as handle:return handle.read()
def batch_of(name,options=None):return scan_import.profile_batch(scan_import.parse(fixture(name),"auto",options))
def harvester_json_batch(data):return scan_import.profile_batch(scan_import.parse(json.dumps(data),"theharvester"))
def same_batch(test,expected,batch):
    for key in ("fields","records","warnings","held","confidence","source"):test.assertEqual(expected.get(key),batch.get(key),key)
def stored_part(batch):return json.dumps({"fields":batch["fields"],"records":batch["records"],"warnings":batch["warnings"]})
def records(batch,section):return batch["records"].get(section) or []
def values(record,field_id):
    raw=record["fields"].get(field_id)
    return raw if isinstance(raw,list) else [raw]
class DetectTests(unittest.TestCase):
    def test_every_fixture_is_detected(self):
        for name,fmt in EXPECTED.items():
            with self.subTest(name=name):self.assertEqual(fmt,scan_import.detect(fixture(name)))
    def test_formats_are_registered_with_a_family_and_a_label(self):
        for fmt in set(EXPECTED.values())|set(screenshots.FORMATS):
            self.assertIn(fmt,scan_import.FORMATS)
            self.assertIn(fmt,scan_import.FORMAT_LABELS)
            self.assertIn(fmt,scan_import.FAMILIES)
        for fmt in set(EXPECTED.values()):self.assertTrue(scan_import.is_osint(fmt),fmt)
        self.assertFalse(scan_import.is_osint("nmap_xml"))
        self.assertEqual("theharvester",scan_import.FAMILIES["theharvester_text"])
        self.assertEqual("theharvester",scan_import.FAMILIES["theharvester_xml"])
        self.assertTrue(scan_import.is_osint("theharvester_xml"))
        self.assertEqual("holehe",scan_import.FAMILIES["holehe_text"])
    def test_existing_formats_are_not_taken(self):
        for folder,expected in ((os.path.join(ROOT,"tests","fixtures","importers"),{"theharvester.json":"theharvester","holehe.csv":"holehe","amass.json":"amass","crtsh.json":"crtsh","dnsx.jsonl":"dnsx","subfinder.txt":"subfinder","httpx.jsonl":"httpx","naabu.jsonl":"naabu"}),(os.path.join(ROOT,"tests","fixtures","scans"),{"nmap_normal.txt":"nmap","nuclei.jsonl":"nuclei","ffuf.json":"ffuf","masscan.json":"masscan_json","masscan_list.txt":"masscan_list"})):
            for name,fmt in expected.items():
                with open(os.path.join(folder,name),encoding="utf-8") as handle:self.assertEqual(fmt,scan_import.detect(handle.read()),name)
    def test_plain_text_is_not_taken(self):
        for text in ("just some words","[*] something else\n[+] nothing here","Domain: words only",'{"hello":"world"}',"[1, 2, 3]"):
            self.assertEqual("",osint.detect(text,text),text)
            self.assertEqual("",recon.detect_text(text),text)
class BatchShapeTests(unittest.TestCase):
    def test_every_batch_has_the_shape_and_tool_defaults(self):
        for name,fmt in EXPECTED.items():
            with self.subTest(name=name):
                batch=batch_of(name)
                family=scan_import.FAMILIES[fmt]
                self.assertEqual(family,batch["source"])
                self.assertTrue(batch["osint"])
                self.assertTrue(batch["unchecked"])
                self.assertEqual(osint.TOOL_CONFIDENCE[family],batch["confidence"])
                for section,items in batch["records"].items():
                    for item in items:self.assertEqual({"match","fields"},set(item)-{"confidence"},section)
                for path,items in batch["fields"].items():self.assertIsInstance(items,list,path)
                for item in batch.get("held") or []:
                    self.assertIn(item["reason"],("personal","out_of_scope","low_confidence","conflict"))
                    self.assertRegex(item["kind"],r"^[a-z_]{1,30}$")
                    self.assertTrue(item["label"])
                    self.assertIsInstance(item["batch"],dict)
                for item in batch.get("credentials") or []:self.assertIn(item["kind"],("password","hash"))
    def test_no_personal_values_and_no_secrets_outside_held_and_credentials(self):
        for name in EXPECTED:
            with self.subTest(name=name):
                batch=batch_of(name)
                stored=json.dumps({"fields":batch["fields"],"records":batch["records"]})
                self.assertIsNone(PERSONAL_RX.search(stored))
                self.assertIsNone(GPS_RX.search(stored))
                self.assertNotIn("Example Street",stored)
                for secret in SECRETS:self.assertNotIn(secret,stored_part(batch))
                for secret in SECRETS:self.assertNotIn(secret,json.dumps(batch.get("held") or []))
    def test_parse_result_can_be_shown_without_secrets(self):
        parsed=scan_import.parse(fixture("h8mail.csv"),"auto")
        shown=json.dumps(scan_import.without_secrets(parsed))
        for secret in SECRETS:self.assertNotIn(secret,shown)
        self.assertTrue(parsed["credentials"])
class ToolTests(unittest.TestCase):
    def test_sherlock_holds_non_work_platforms(self):
        for name in ("sherlock.txt","sherlock.csv"):
            batch=batch_of(name)
            kept={record["fields"]["platform"] for record in records(batch,"social_accounts")}
            self.assertTrue(kept<=set(recon.WORK_PLATFORMS),name)
            self.assertIn("GitHub",kept)
            held=[item for item in batch["held"] if item["type"]=="account"]
            self.assertEqual(["jexample on Reddit"],[item["label"] for item in held])
            self.assertEqual("personal",held[0]["reason"])
        self.assertNotIn("Twitter",json.dumps(batch_of("sherlock.csv")))
    def test_maigret_profile_fields_are_held(self):
        batch=batch_of("maigret.json")
        self.assertEqual(["jexample on GitHub"],[record["fields"]["account_name"] for record in records(batch,"social_accounts")])
        detail=next(item for item in batch["held"] if item["kind"]=="profile_data")
        self.assertIn("fullname",detail["label"]);self.assertEqual({},detail["batch"])
    def test_spiderfoot_maps_event_types(self):
        batch=batch_of("spiderfoot.json")
        self.assertEqual(["info@example.com"],batch["fields"]["company.business_emails"])
        self.assertEqual(["AS64500"],[record["fields"]["asn"] for record in records(batch,"asns")])
        self.assertEqual(["192.0.2.0/24"],records(batch,"asns")[0]["fields"]["ranges"])
        breach=records(batch,"breaches")[0]["fields"]
        self.assertEqual(("ExampleBreach2019",["Email addresses","Passwords"]),(breach["breach_name"],breach["data_classes"]))
        self.assertEqual([{"match":{"work_emails":"jane.example@example.com"}}],breach["affected_employees"])
        self.assertEqual([{"kind":"password","username":"jane.example@example.com","secret":"FakePass-0100","note":"SpiderFoot: ExampleBreach2019","breach":"ExampleBreach2019"}],batch["credentials"])
        self.assertEqual("CN=Example CA, O=Example Trust",records(batch,"certificates")[0]["fields"]["issuer"])
        self.assertEqual({"email","person","account","gps",""},{item["type"] if item["kind"]!="gps" else "gps" for item in batch["held"]})
        self.assertNotIn("other.example.net",stored_part(batch))
        csv_batch=batch_of("spiderfoot.csv")
        self.assertEqual(["api.example.com"],csv_batch["fields"]["network.subdomains"])
        self.assertNotIn("wrong.example.com",stored_part(csv_batch))
    def test_recon_ng_tables(self):
        batch=batch_of("recon_ng.json")
        employee=records(batch,"employees")[0]["fields"]
        self.assertEqual(("Jane Example","IT Manager",["+1 555 0100"]),(employee["full_name"],employee["job_title"],employee["work_phones"]))
        self.assertEqual(["example-org/example-tools"],[record["fields"]["repository_name"] for record in records(batch,"repositories")])
        self.assertEqual({("password","FakePass-0100"),("hash","0123456789abcdef0123456789abcdef")},{(item["kind"],item["secret"]) for item in batch["credentials"]})
        self.assertEqual([443],[port["port"] for port in batch["ports"]])
        self.assertEqual(["192.0.2.0/24"],batch["fields"]["network.ipv4_ranges"])
        self.assertIn("sam.sample@gmail.com",[item["label"] for item in batch["held"]])
    def test_exiftool_documents_and_held_people_and_gps(self):
        batch=batch_of("exiftool.json")
        documents={record["fields"]["title"]:record["fields"] for record in records(batch,"documents")}
        self.assertEqual({"report.pdf","photo.jpg","budget.docx"},set(documents))
        self.assertEqual("Image",documents["photo.jpg"]["document_type"])
        self.assertEqual(["Jane Example"],documents["report.pdf"]["authors"])
        self.assertIn("Example PDF Library 1.0",documents["report.pdf"]["software"])
        self.assertIn("C:\\Users\\jexample\\Documents\\budget.docx",documents["budget.docx"]["internal_paths"])
        self.assertNotIn("D:/work",json.dumps(documents))
        gps=[item for item in batch["held"] if item["kind"]=="gps"]
        self.assertEqual(1,len(gps));self.assertEqual("personal",gps[0]["reason"])
        people={item["label"]:item["reason"] for item in batch["held"] if item["type"] in ("person","username")}
        self.assertEqual("low_confidence",people["Jane Example"]);self.assertIn("admin.example",people)
    def test_metagoofil_documents(self):
        batch=batch_of("metagoofil.txt")
        self.assertEqual(["https://www.example.com/files/annual-report-2025.pdf","https://www.example.com/docs/network-policy.pdf","https://www.example.com/docs/budget.docx"],[record["fields"]["public_url"] for record in records(batch,"documents")])
    def test_whois_domain_and_dropped_registrant(self):
        batch=batch_of("whois.txt")
        domain=records(batch,"domains")[0]["fields"]
        self.assertEqual(("example.com","Example Registrar, Inc.","1995-08-14","2027-08-13",["ns1.example.com","ns2.example.com"],"Enabled"),(domain["domain_name"],domain["registrar"],domain["registration_date"],domain["expiry_date"],domain["name_servers"],domain["dnssec_status"]))
        self.assertEqual(["Example Corp"],batch["fields"]["company.legal_name"])
        stored=stored_part(batch)
        for value in ("Jane Example","Example Street","5550100","jane.example@example.com"):self.assertNotIn(value,stored)
    def test_whois_network(self):
        text="NetRange:       192.0.2.0 - 192.0.2.255\nCIDR:           192.0.2.0/24\nNetName:        EXAMPLE-NET\nOriginAS:       AS64500\nOrganization:   Example Corp\nOrgName:        Example Corp\nCountry:        US\n# ARIN WHOIS data and services are subject to the Terms of Use\n"
        self.assertEqual("whois",scan_import.detect(text))
        batch=scan_import.profile_batch(scan_import.parse(text,"auto"))
        self.assertEqual([{"match":{"asn":"AS64500"},"fields":{"asn":"AS64500","holder":"Example Corp","country":"US","registry":"ARIN","ranges":["192.0.2.0/24"],"source_note":"whois"}}],records(batch,"asns"))
    def test_dnsrecon_records(self):
        domain=records(batch_of("dnsrecon.json"),"domains")[0]["fields"]
        self.assertEqual("v=spf1 mx include:_spf.example.com -all",domain["spf_record"])
        self.assertTrue(domain["dmarc_policy"].startswith("v=DMARC1"))
        self.assertIn("MX example.com mail.example.com",domain["dns_records"])
        self.assertNotIn("_dmarc.example.com",domain["subdomains"])
    def test_asnmap_ranges(self):
        batch=batch_of("asnmap.jsonl")
        self.assertEqual(["AS64500","AS64501"],batch["fields"]["network.asn"])
        self.assertEqual(["192.0.2.0/24","2001:db8::/32"],records(batch,"asns")[0]["fields"]["ranges"])
        self.assertEqual(["2001:db8::/32"],batch["fields"]["network.ipv6_ranges"])
    def test_h8mail_breaches_and_credentials(self):
        batch=batch_of("h8mail.csv")
        self.assertEqual({"ExampleBreach2019","example-leak-2020"},{record["fields"]["breach_name"] for record in records(batch,"breaches")})
        personal=[item for item in batch["credentials"] if item.get("held_reason")=="personal"]
        self.assertEqual(["jane.home@gmail.com"],[item["username"] for item in personal])
        self.assertTrue(all(item["breach"]=="example-leak-2020" for item in batch["credentials"]))
        self.assertEqual(2,len([item for item in batch["held"] if item["type"]=="breach"]))
        self.assertNotIn("192.0.2.55",stored_part(batch))
        self.assertEqual(["FakePass-0300"],[item["secret"] for item in batch_of("h8mail.json")["credentials"]])
    def test_theharvester_stdout_matches_the_json_parser(self):
        batch=batch_of("theharvester.txt")
        self.assertEqual(["jane.example@example.com"],[record["fields"]["work_emails"][0] for record in records(batch,"employees")])
        self.assertEqual(["info@example.com"],batch["fields"]["company.business_emails"])
        self.assertEqual(["www.example.com","mail.example.com","dev.example.com"],batch["fields"]["network.hostnames"])
        self.assertEqual({"someone@gmail.com":"personal","Jane Example":"low_confidence"},{item["label"]:item["reason"] for item in batch["held"]})
    def test_theharvester_411_stdout_reads_wildcard_hosts_and_every_section(self):
        text=fixture("theharvester_411.txt")
        self.assertEqual("theharvester_text",scan_import.detect(text))
        parsed=scan_import.parse(text,"auto")
        self.assertEqual({"203.0.113.5":"","198.51.100.7":"mail.example.com","203.0.113.9":"vpn.example.com","203.0.113.10":"vpn.example.com","192.0.2.10":"www.example.com"},{host["ip"]:host["hostname"] for host in parsed["hosts"]})
        batch=scan_import.profile_batch(parsed)
        same_batch(self,harvester_json_batch(HARVESTER_411_JSON),batch)
        self.assertEqual(["*.example.com","dev.example.com","mail.example.com","vpn.example.com","www.example.com"],batch["fields"]["network.hostnames"])
        self.assertEqual(["jane.example@example.com"],[record["fields"]["work_emails"][0] for record in records(batch,"employees")])
        self.assertEqual(["info@example.com"],batch["fields"]["company.business_emails"])
        self.assertEqual(["AS64500"],batch["fields"]["network.asn"])
        self.assertEqual({"someone@gmail.com":"personal","Jane Example":"low_confidence","Private Person":"personal"},{item["label"]:item["reason"] for item in batch["held"]})
        jane=next(item for item in batch["held"] if item["label"]=="Jane Example")
        self.assertEqual({"full_name":"Jane Example","job_title":"IT Manager","work_emails":["jane.example@example.com"]},jane["batch"]["records"]["employees"][0]["fields"])
        self.assertNotIn("login",stored_part(batch))
    def test_theharvester_stdout_layouts_end_sections_at_banner_lines_only(self):
        text="[*] Hosts found: 2\n---------------------\n*.example.com:203.0.113.5\nwww.example.com:192.0.2.10\n* theHarvester 4.11.1 *\nlate.example.com\n"
        batch=scan_import.profile_batch(scan_import.parse(text,"theharvester_text"))
        self.assertEqual(["*.example.com","www.example.com"],batch["fields"]["network.hostnames"])
        people="[*] People found: 3\n---------------------\n{'name': 'A B', 'title': 'CTO'}\n{'broken\nJohn Sample - Engineer\n"
        held=scan_import.profile_batch(scan_import.parse(people,"theharvester_text"))["held"]
        self.assertEqual(["A B","John Sample"],[item["label"] for item in held])
    def test_theharvester_xml_matches_the_json_file(self):
        text=fixture("theharvester.xml")
        self.assertEqual("theharvester_xml",scan_import.detect(text))
        self.assertEqual("theharvester_xml",scan_import.detect("\n  "+text))
        batch=batch_of("theharvester.xml")
        self.assertEqual("theharvester_xml",batch["format"])
        same_batch(self,harvester_json_batch(HARVESTER_XML_JSON),batch)
        self.assertEqual(["*.example.com","mail.example.com","vpn.example.com","www.example.com","dev.example.com"],batch["fields"]["network.hostnames"])
        self.assertNotIn("shodan-only",stored_part(batch));self.assertNotIn("intranet",stored_part(batch))
        self.assertEqual({"someone@gmail.com":"personal"},{item["label"]:item["reason"] for item in batch["held"]})
    def test_theharvester_xml_is_parsed_safely_and_nmap_xml_stays_nmap(self):
        with open(os.path.join(ROOT,"tests","fixtures","importers","nmap_rich.xml"),encoding="utf-8") as handle:nmap=handle.read()
        self.assertEqual("nmap_xml",scan_import.detect(nmap))
        with self.assertRaises(ValueError):scan_import.parse(nmap,"theharvester_xml")
        with self.assertRaises(ValueError):scan_import.parse(fixture("theharvester.xml"),"nmap_xml")
        entity='<?xml version="1.0"?><!DOCTYPE theHarvester [<!ENTITY name "www">]><theHarvester><host>&name;.example.com</host></theHarvester>'
        self.assertEqual("theharvester_xml",scan_import.detect(entity))
        with self.assertRaisesRegex(ValueError,"entity"):scan_import.parse(entity,"theharvester_xml")
        for broken in ("<theHarvester><host>cut.example.com</host>","<theHarvester>"+"<host>"*5000,"","not xml"):
            with self.assertRaises(ValueError):scan_import.parse(broken,"theharvester_xml")
        many="<theHarvester>"+"".join("<host>h%d.example.com</host>"%index for index in range(recon.NAMES_MAX+50))+"</theHarvester>"
        self.assertEqual(recon.NAMES_MAX,len(scan_import.profile_batch(scan_import.parse(many,"auto"))["fields"]["network.hostnames"]))
    def test_terminal_import_names_are_not_taken_as_the_username_or_email(self):
        bare="[+] GitHub: https://www.github.com/jexample\n\nTotal Websites Username Detected On : 1\n"
        named=scan_import.profile_batch(scan_import.parse(bare,"sherlock",{"file_name":"sherlock-job1.txt","label":"sherlock-job1.txt"}))
        self.assertEqual(["jexample on GitHub"],[record["fields"]["account_name"] for record in records(named,"social_accounts")])
        given=scan_import.profile_batch(scan_import.parse(bare,"sherlock",{"username":"jdoe","file_name":"sherlock-job1.txt"}))
        self.assertEqual(["jdoe on GitHub"],[record["fields"]["account_name"] for record in records(given,"social_accounts")])
        self.assertEqual("jdoe",osint._option_username({"file_name":"jdoe.csv"}))
        self.assertEqual("",osint._option_username({"file_name":"sherlock-job1.txt","label":"maigret_out.json"}))
        boxless="\n".join(line for line in fixture("holehe.txt").splitlines() if "jane.example@example.com" not in line)
        with self.assertRaises(ValueError):scan_import.parse(boxless,"holehe_text",{"file_name":"holehe-job1.txt"})
        batch=scan_import.profile_batch(scan_import.parse(boxless,"auto",{"email":"jane.example@example.com","file_name":"holehe-job1.txt"}))
        self.assertEqual(2,len(records(batch,"social_accounts")))
    def test_holehe_stdout_reads_the_email_box(self):
        batch=batch_of("holehe.txt")
        self.assertEqual(["jane.example@example.com on github","jane.example@example.com on wordpress"],[record["fields"]["account_name"] for record in records(batch,"social_accounts")])
        self.assertNotIn("instagram",stored_part(batch))
        personal=scan_import.profile_batch(scan_import.parse(fixture("holehe.txt").replace("jane.example@example.com","jane.home@gmail.com"),"auto"))
        self.assertEqual([],records(personal,"social_accounts"))
        self.assertEqual(2,len(personal["held"]))
class HostileInputTests(unittest.TestCase):
    def test_broken_input_raises_value_error_only(self):
        samples=["","{","[{\"SourceFile\":","x"*1000,"[*] Checking username","Domain Name:\nRegistrar:","\x00\x01\x02","["*5000+"]"*5000,"Target,Type,Data\n\"unterminated","username,url_user,exists\n"+"a"*200000]
        for fmt in tuple(osint.PARSERS)+("theharvester_text","theharvester_xml","holehe_text")+screenshots.FORMATS:
            for text in samples:
                try:scan_import.parse(text,fmt)
                except ValueError:pass
    def test_huge_fields_are_cut(self):
        text=json.dumps([{"SourceFile":"a.pdf","PDF:Author":"A "*100000,"PDF:Producer":"P"*100000}])
        batch=scan_import.profile_batch(scan_import.parse(text,"exiftool"))
        fields=records(batch,"documents")[0]["fields"]
        self.assertLessEqual(len(fields["authors"][0]),300);self.assertLessEqual(len(fields["software"][0]),300)
    def test_size_cap(self):
        with self.assertRaises(ValueError):scan_import.parse("a"*(scan_import.SCAN_MAX+1),"whois")
class ScreenshotTests(unittest.TestCase):
    def folder(self,name):return os.path.join(FIXTURES,name)
    def test_folders_parse_with_sealed_screenshot_entries(self):
        for name,count in (("gowitness",2),("aquatone",1),("eyewitness",1)):
            with self.subTest(name=name):
                parsed=scan_import.parse("","auto",{"folder":self.folder(name)})
                self.assertEqual(name,parsed["format"])
                self.assertEqual(count,len(parsed["screenshots"]))
                for item in parsed["screenshots"]:
                    self.assertEqual({"url","path","sha256","size","type"},set(item))
                    self.assertTrue(os.path.realpath(item["path"]).startswith(os.path.realpath(self.folder(name))))
                    self.assertRegex(item["sha256"],r"^[0-9a-f]{64}$")
                    self.assertEqual("png",item["type"])
                batch=scan_import.profile_batch(parsed)
                self.assertTrue(records(batch,"applications"))
                self.assertTrue(records(batch,"hosts"))
    def test_text_detection_and_no_folder_warning(self):
        for name,report in (("gowitness","gowitness.jsonl"),("aquatone","aquatone_session.json"),("eyewitness","report.html")):
            with open(os.path.join(self.folder(name),report),encoding="utf-8") as handle:text=handle.read()
            self.assertEqual(name,scan_import.detect(text))
            parsed=scan_import.parse(text,"auto")
            self.assertNotIn("screenshots",parsed)
            self.assertIn(screenshots.NO_FOLDER_REASON,[item["reason"] for item in parsed["warnings"]])
    def test_bad_screenshots_are_refused(self):
        gowitness=scan_import.parse("","auto",{"folder":self.folder("gowitness")})
        self.assertIn(("whois.txt","Outside the report folder"),[(item["value"],item["reason"]) for item in gowitness["warnings"]])
        aquatone=scan_import.parse("","auto",{"folder":self.folder("aquatone")})
        self.assertIn("Not a PNG or JPEG image",[item["reason"] for item in aquatone["warnings"]])
        with tempfile.TemporaryDirectory() as folder:
            with open(os.path.join(folder,"big.png"),"wb") as handle:handle.write(PNG+b"\x00"*(screenshots.SCREENSHOT_MAX))
            found,reason=screenshots.resolve_screenshot(os.path.realpath(folder),"big.png")
            self.assertIsNone(found);self.assertIn("Larger",reason)
            with open(os.path.join(folder,"ok.jpg"),"wb") as handle:handle.write(b"\xff\xd8\xff\xe0"+b"\x00"*20)
            self.assertEqual("jpg",screenshots.resolve_screenshot(os.path.realpath(folder),"ok.jpg")[0]["type"])
            try:os.symlink(os.path.join(folder,"ok.jpg"),os.path.join(folder,"link.jpg"))
            except (OSError,NotImplementedError):pass
            else:
                found,reason=screenshots.resolve_screenshot(os.path.realpath(folder),"link.jpg")
                self.assertIsNone(found);self.assertEqual("A link, not a file",reason)
    def test_gowitness_sqlite_is_read_only(self):
        with tempfile.TemporaryDirectory() as folder:
            os.mkdir(os.path.join(folder,"screenshots"))
            with open(os.path.join(folder,"screenshots","a.png"),"wb") as handle:handle.write(PNG)
            path=os.path.join(folder,"gowitness.sqlite3")
            con=sqlite3.connect(path)
            con.executescript("CREATE TABLE results(id INTEGER PRIMARY KEY,url TEXT,final_url TEXT,response_code INTEGER,title TEXT,file_name TEXT,failed NUMERIC,html TEXT);CREATE TABLE headers(id INTEGER PRIMARY KEY,result_id INTEGER,key TEXT,value TEXT);CREATE TABLE technologies(id INTEGER PRIMARY KEY,result_id INTEGER,value TEXT);INSERT INTO results VALUES(1,'https://www.example.com','https://www.example.com/',200,'Example Portal','a.png',0,'<html>');INSERT INTO headers VALUES(1,1,'Server','nginx');INSERT INTO technologies VALUES(1,1,'Nginx');")
            con.commit();con.close()
            before=os.path.getmtime(path)
            parsed=scan_import.parse("","gowitness",{"folder":folder})
            self.assertEqual(os.path.getmtime(path),before)
            self.assertEqual(1,len(parsed["screenshots"]))
            application=records(scan_import.profile_batch(parsed),"applications")[0]["fields"]
            self.assertEqual("Example Portal (https://www.example.com)",application["application_name"])
            self.assertEqual(["Nginx"],application["technology_stack"])
    def test_gowitness_sqlite_in_a_wsl_or_network_folder_gets_a_uri_sqlite_accepts(self):
        self.assertEqual("file:////wsl.localhost/kali-linux/home/kali/scan%20one/gowitness.sqlite3?mode=ro&immutable=1",screenshots._sqlite_uri("\\\\wsl.localhost\\kali-linux\\home\\kali\\scan one\\gowitness.sqlite3",True))
        self.assertEqual("file:////server/share/a%23b%3F.db?mode=ro&immutable=1",screenshots._sqlite_uri("//server/share/a#b?.db",True))
        self.assertEqual("file:////wsl.localhost/kali-linux/g.db?mode=ro&immutable=1",screenshots._sqlite_uri("\\\\?\\UNC\\wsl.localhost\\kali-linux\\g.db",True))
        with tempfile.TemporaryDirectory() as folder:
            path=os.path.join(folder,"gowitness.sqlite3")
            sqlite3.connect(path).close()
            self.assertTrue(screenshots._sqlite_uri(path,False).startswith("file:"))
            self.assertTrue(screenshots._sqlite_uri(path,False).endswith("?mode=ro&immutable=1"))
    @unittest.skipUnless(os.name=="nt","needs a Windows share path")
    def test_gowitness_sqlite_opens_through_a_unc_path(self):
        with tempfile.TemporaryDirectory() as folder:
            path=os.path.join(folder,"gowitness.sqlite3")
            con=sqlite3.connect(path)
            con.executescript("CREATE TABLE results(id INTEGER PRIMARY KEY,url TEXT,final_url TEXT,response_code INTEGER,title TEXT,file_name TEXT,failed NUMERIC);INSERT INTO results VALUES(1,'https://www.example.com','https://www.example.com/',200,'Example Portal','a.png',0);")
            con.commit();con.close()
            drive,rest=os.path.splitdrive(os.path.realpath(path))
            unc="\\\\localhost\\"+drive[0]+"$"+rest
            if not os.path.isfile(unc):self.skipTest("the admin share is not reachable")
            entries=screenshots._gowitness_database(unc)
            self.assertEqual(1,len(entries))
            self.assertIn("https://www.example.com",json.dumps(entries))
    def test_folder_must_exist(self):
        with self.assertRaises(ValueError):scan_import.parse("","auto",{"folder":os.path.join(FIXTURES,"missing")})
        with self.assertRaises(ValueError):scan_import.parse("","auto",{"folder":"relative/folder"})
class CatalogFitTests(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.iso.start()
        con=sqlite3.connect(common_db.db_path());common_db.ensure_schema(con);con.close()
        ok,message,row=targets_service.Store().create_profile_target("Example Corp","organization")
        self.assertTrue(ok,message)
        self.row=targets_service.Store().get_target(row["id"])
    def tearDown(self):self.iso.stop()
    def test_records_and_held_batches_fit_the_catalog(self):
        for section in ("asns","breaches"):self.assertIsNotNone(catalog.section(section),section)
        config=element_config.load()
        for name in EXPECTED:
            with self.subTest(name=name):
                batch=batch_of(name)
                result=ingest.run(copy.deepcopy(self.row),ingest.normalize_batch(batch),"",config)
                self.assertEqual([],result["invalid"])
                for item in batch.get("held") or []:
                    if not item["batch"]:continue
                    held=dict(item["batch"],source=batch["source"])
                    self.assertEqual([],ingest.run(copy.deepcopy(self.row),ingest.normalize_batch(held),"",config)["invalid"],item["label"])
    def test_theharvester_wildcard_host_is_refused_the_same_way_in_every_format(self):
        config=element_config.load()
        for name,batch in (("stdout",batch_of("theharvester_411.txt")),("xml",batch_of("theharvester.xml")),("json",harvester_json_batch(HARVESTER_411_JSON))):
            with self.subTest(name=name):
                result=ingest.run(copy.deepcopy(self.row),ingest.normalize_batch(batch),"",config)
                self.assertEqual(["*.example.com"],[item.get("value") for item in result["invalid"]],result["invalid"])
if __name__=="__main__":unittest.main()
