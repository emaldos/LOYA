import os,sqlite3,time,unittest
from _isolate import ROOT,IsolatedData
from _osint_fixture import allow_osint
from Cores import common_db
from Cores.Services import scan_import,targets_service
from Cores.Services.profiles import ingest,list_import
from Cores.Services.profiles.importers import nmap_xml
FIXTURES=os.path.join(ROOT,"tests","fixtures","importers")
def fixture(name):
    with open(os.path.join(FIXTURES,name),encoding="utf-8") as handle:return handle.read()
def values_of(stored):return [entry["value"] for entry in (stored if isinstance(stored,list) else [stored])]
def value_of(record,field_id):return values_of(record["fields"][field_id])
def build_scan(count):
    parts=['<?xml version="1.0"?><!DOCTYPE nmaprun><nmaprun scanner="nmap">']
    for index in range(count):
        parts.append('<host><status state="up"/><address addr="10.%d.%d.%d" addrtype="ipv4"/><hostnames><hostname name="h%d.example.com"/></hostnames><ports>'%(index//65536,(index//256)%256,index%256,index))
        for port in (22,80,443):parts.append('<port protocol="tcp" portid="%d"><state state="open"/><service name="svc" product="Product" version="1.%d"/></port>'%(port,index))
        parts.append('</ports></host>')
    return "".join(parts)+'</nmaprun>'
class _Isolated(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        con=sqlite3.connect(common_db.db_path());common_db.ensure_schema(con);con.close()
        ok,message,row=targets_service.Store().create_profile_target("ACME","organization")
        self.assertTrue(ok,message)
        self.target_id=row["id"]
    def tearDown(self):self.iso.stop()
    def profile(self):return targets_service.Store().get_target(self.target_id)["profile"]
    def records(self,section):return self.profile()["records"].get(section) or []
    def scan(self,name,**options):
        plan=scan_import.preview(fixture(name),"auto",targets_service.Store(),dict({"destination":"profile","target_id":self.target_id},**options))
        summary=scan_import.apply(plan["plan_id"],{"destination":"profile"},targets_service.Store())
        return plan,summary
class DetectTests(unittest.TestCase):
    def test_every_fixture_is_detected(self):
        expected={"nmap_rich.xml":"nmap_xml","nmap_rescan.xml":"nmap_xml","httpx.jsonl":"httpx","subfinder.txt":"subfinder","subfinder.jsonl":"subfinder","amass.json":"amass","amass_graph.txt":"amass","dnsx.jsonl":"dnsx","naabu.jsonl":"naabu","theharvester.json":"theharvester","crtsh.json":"crtsh","holehe.csv":"holehe"}
        for name,fmt in expected.items():self.assertEqual(fmt,scan_import.detect(fixture(name)),name)
        for fmt in set(expected.values()):self.assertIn(fmt,scan_import.FORMATS)
    def test_unknown_input_is_still_refused(self):
        for text in ("just some words","1.2.3.4\n5.6.7.8",'{"hello":"world"}',"Host: a (\n"*1000):
            with self.assertRaises(ValueError):scan_import.detect(text)
    def test_entities_are_refused_by_the_nmap_parser(self):
        bomb='<?xml version="1.0"?><!DOCTYPE lolz [<!ENTITY lol "lol"><!ENTITY lol2 "&lol;&lol;&lol;">]><nmaprun><host><address addr="&lol2;" addrtype="ipv4"/></host></nmaprun>'
        external='<?xml version="1.0"?><!DOCTYPE nmaprun [<!ENTITY xxe SYSTEM "file:///etc/passwd">]><nmaprun><host><address addr="&xxe;" addrtype="ipv4"/></host></nmaprun>'
        parameter='<?xml version="1.0"?><!DOCTYPE nmaprun [<!ENTITY % remote SYSTEM "http://192.0.2.1/x.dtd">%remote;]><nmaprun/>'
        for text in (bomb,external,parameter):
            with self.assertRaises(ValueError) as error:nmap_xml.parse(text)
            self.assertIn("entity",str(error.exception))
        with self.assertRaises(ValueError):nmap_xml.parse('<?xml version="1.0"?><nmaprun><host>')
    def test_holehe_needs_the_email(self):
        with self.assertRaises(ValueError):scan_import.parse(fixture("holehe.csv"),"holehe")
        parsed=scan_import.parse(fixture("holehe.csv"),"holehe",{"label":"holehe_1764316800_ada@example.com_results.csv"})
        self.assertEqual(["ada@example.com on github","ada@example.com on wordpress"],[item["fields"]["account_name"] for item in parsed["records"]["social_accounts"]])
    def test_sources_fall_back_to_an_allowed_value(self):
        self.assertEqual("nmap",scan_import.source_of("nmap_xml"))
        for fmt in ("httpx","subfinder","crtsh","holehe"):self.assertIn(scan_import.source_of(fmt),(fmt,"osint"))
    def test_every_tool_is_its_own_source_in_the_model(self):
        from Cores.Services.profiles import model
        for fmt,family in scan_import.FAMILIES.items():self.assertEqual(family,scan_import.source_of(fmt))
        self.assertTrue(set(scan_import.FAMILIES.values())<=set(model.TOOL_SOURCES))
class NmapIntoProfileTests(_Isolated):
    def test_nmap_xml_keeps_os_mac_names_versions_cpe_certificates_and_smb(self):
        plan,summary=self.scan("nmap_rich.xml")
        self.assertEqual(0,plan["counts"]["invalid"],plan["invalid"])
        host=self.records("hosts")[0]
        self.assertEqual(["dc01.corp.example.com","ldap.corp.example.com","dc01"],value_of(host,"hostnames"))
        self.assertEqual(["00:11:22:aa:bb:cc"],value_of(host,"mac_addresses"))
        self.assertEqual(["Example Devices"],value_of(host,"manufacturer"))
        self.assertEqual(["Windows Server 2019 Standard 17763"],value_of(host,"operating_system"))
        self.assertIn("cpe:/a:openbsd:openssh:9.6p1",value_of(host,"installed_software"))
        ports={entry["port"]:entry for entry in self.profile()["ports"]}
        self.assertEqual(("OpenSSH","9.6p1 Ubuntu 3",host["id"]),(ports[22]["product"],ports[22]["version"],ports[22]["host_id"]))
        certificate=self.records("certificates")[0]
        self.assertEqual(["dc01.corp.example.com"],value_of(certificate,"common_name"))
        self.assertEqual(["dc01.corp.example.com","portal.example.com"],value_of(certificate,"subject_alt_names"))
        self.assertEqual(["2026-01-01","2027-01-01",host["id"]],value_of(certificate,"valid_from")+value_of(certificate,"valid_until")+value_of(certificate,"linked_host"))
        self.assertEqual(["0123456789abcdef"*4],value_of(certificate,"sha256_fingerprint"))
        self.assertEqual(["corp.example.com"],value_of(self.records("domains")[0],"domain_name"))
        self.assertEqual("nmap",self.profile()["imports"][-1]["source"])
    def test_a_rescan_marks_missing_ports_stale_and_clears_them_when_seen_again(self):
        self.scan("nmap_rich.xml")
        plan,summary=self.scan("nmap_rescan.xml")
        self.assertEqual(2,plan["counts"]["ports_stale"])
        self.assertEqual(2,summary["counts"]["ports_stale"])
        self.assertIn("stale",[row["action"] for row in plan["rows"]])
        ports={entry["port"]:entry for entry in self.profile()["ports"]}
        self.assertEqual((False,True,True),(bool(ports[22].get("stale")),ports[443]["stale"],ports[445]["stale"]))
        self.assertEqual("9.7p1",ports[22]["version"])
        plan,_summary=self.scan("nmap_rich.xml")
        self.assertEqual(0,plan["counts"]["ports_stale"])
        self.assertFalse(any(entry.get("stale") for entry in self.profile()["ports"]))
    def test_a_rescan_leaves_ports_outside_the_scanned_range_alone(self):
        self.scan("nmap_rich.xml")
        batch={"source":"nmap","format":"nmap_xml","ports":[{"host_match":{"ipv4_addresses":"192.0.2.10"},"port":8443,"protocol":"tcp","status":"open"},{"host_match":{"ipv4_addresses":"192.0.2.10"},"port":53,"protocol":"udp","status":"open"}]}
        ingest.apply(ingest.preview(self.target_id,batch)["plan_id"])
        plan,_summary=self.scan("nmap_rescan.xml")
        self.assertEqual(2,plan["counts"]["ports_stale"])
        ports={(entry["port"],entry["protocol"]):entry for entry in self.profile()["ports"]}
        self.assertFalse(ports[(8443,"tcp")].get("stale"))
        self.assertFalse(ports[(53,"udp")].get("stale"))
    def test_an_address_only_scan_keeps_the_host_name(self):
        self.scan("nmap_rich.xml")
        text='{"ip":"192.0.2.10","port":8443,"protocol":"tcp"}\n'
        plan=scan_import.preview(text,"naabu",targets_service.Store(),{"destination":"profile","target_id":self.target_id})
        scan_import.apply(plan["plan_id"],{"destination":"profile"},targets_service.Store())
        self.assertEqual(["dc01.corp.example.com"],value_of(self.records("hosts")[0],"host_name"))
    def test_one_profile_per_host_links_ports_to_the_host_record(self):
        self.scan("nmap_rich.xml")
        before=len(self.profile()["ports"])
        plan=scan_import.preview(fixture("nmap_rescan.xml"),"auto",targets_service.Store(),{})
        self.assertEqual(self.target_id,plan["rows"][0]["target_id"])
        scan_import.apply(plan["plan_id"],{"include":[row["key"] for row in plan["rows"]]},targets_service.Store())
        ports=self.profile()["ports"]
        self.assertEqual(before,len(ports))
        self.assertTrue(all(entry.get("host_id") for entry in ports))
    def test_large_scans_ingest_in_linear_time(self):
        text=build_scan(1500)
        started=time.perf_counter()
        plan=scan_import.preview(text,"auto",targets_service.Store(),{"destination":"profile","target_id":self.target_id})
        summary=scan_import.apply(plan["plan_id"],{"destination":"profile"},targets_service.Store())
        self.assertLess(time.perf_counter()-started,10)
        self.assertEqual((1500,4500),(summary["counts"]["records_new"],summary["counts"]["ports_new"]))
        started=time.perf_counter()
        plan=scan_import.preview(text,"auto",targets_service.Store(),{"destination":"profile","target_id":self.target_id})
        summary=scan_import.apply(plan["plan_id"],{"destination":"profile"},targets_service.Store())
        self.assertLess(time.perf_counter()-started,10)
        self.assertEqual((0,4500,0),(summary["counts"]["records_new"],summary["counts"]["ports_updated"],summary["counts"]["ports_stale"]))
class ReconIntoProfileTests(_Isolated):
    def test_httpx_builds_applications_with_their_stack(self):
        plan,_summary=self.scan("httpx.jsonl")
        self.assertEqual(0,plan["counts"]["invalid"],plan["invalid"])
        applications={value_of(record,"application_name")[0]:record for record in self.records("applications")}
        portal=applications["Example Portal (https://app.example.com)"]
        self.assertEqual(["https://app.example.com","https://app.example.com/login"],value_of(portal,"urls"))
        self.assertEqual(["Nginx:1.24.0","HSTS","nginx/1.24.0","React"],value_of(portal,"technology_stack"))
        self.assertEqual(["200 https://app.example.com","302 https://app.example.com/login"],[item["value"] for item in portal["extra"]])
        host=next(record for record in self.records("hosts") if "198.51.100.20" in value_of(record,"ipv4_addresses"))
        self.assertEqual([host["id"]],value_of(portal,"hosting_host"))
        self.scan("httpx.jsonl")
        self.assertEqual(2,len(applications["Example Portal (https://app.example.com)"]["extra"]))
        self.assertEqual(2,len(next(record for record in self.records("applications") if record["id"]==portal["id"])["extra"]))
    def test_subdomain_tools_fill_subdomains_and_domain_records(self):
        for name in ("subfinder.txt","subfinder.jsonl","amass.json","amass_graph.txt"):self.scan(name)
        subdomains=values_of(self.profile()["fields"]["network.subdomains"])
        self.assertEqual(["www.example.com","mail.example.com","api.example.com","vpn.example.com","portal.example.com","cdn.example.com","alias.example.com"],subdomains)
        self.assertNotIn("*.dev.example.com",subdomains)
        domains=self.records("domains")
        self.assertEqual(1,len(domains))
        self.assertEqual(subdomains,value_of(domains[0],"subdomains"))
        self.assertEqual({"203.0.113.7"},{address for record in self.records("hosts") for address in values_of(record["fields"].get("ipv4_addresses") or [])})
        plan=scan_import.preview(fixture("subfinder.txt"),"assetfinder",targets_service.Store(),{"destination":"profile","target_id":self.target_id})
        self.assertEqual(["*.dev.example.com"],[item["value"] for item in plan["warnings"]])
    def test_dnsx_and_naabu_give_hosts_and_ports(self):
        self.scan("dnsx.jsonl");self.scan("naabu.jsonl")
        hosts=self.records("hosts")
        www=next(record for record in hosts if "198.51.100.21" in values_of(record["fields"].get("ipv4_addresses") or []))
        self.assertEqual(["2001:db8::21"],value_of(www,"ipv6_addresses"))
        self.assertEqual(["www.example.com","shop.example.com"],value_of(www,"hostnames"))
        ports=sorted((entry["port"],entry["host_id"]==www["id"]) for entry in self.profile()["ports"])
        self.assertEqual([(22,True),(443,True),(8080,False)],ports)
    def test_theharvester_emails_become_work_email_employees(self):
        allow_osint(self,self.target_id)
        plan,_summary=self.scan("theharvester.json")
        self.assertEqual(["someone@gmail.com"],[item["value"] for item in plan["warnings"]])
        employees=self.records("employees")
        self.assertEqual([["ada@example.com"],["bob@example.com"]],[value_of(record,"work_emails") for record in employees])
        self.assertEqual({"work_emails","full_name"},set(employees[0]["fields"]))
        self.assertEqual(["www.example.com","mail.example.com","vpn.example.com"],values_of(self.profile()["fields"]["network.hostnames"]))
        vpn=next(record for record in self.records("hosts") if "vpn.example.com" in value_of(record,"hostnames"))
        self.assertEqual(["203.0.113.9","203.0.113.10"],value_of(vpn,"ipv4_addresses"))
    def test_crtsh_certificates_keep_the_newest_details_and_every_name(self):
        plan,_summary=self.scan("crtsh.json")
        self.assertEqual(0,plan["counts"]["invalid"],plan["invalid"])
        certificates={value_of(record,"common_name")[0]:record for record in self.records("certificates")}
        apex=certificates["example.com"]
        self.assertEqual(["example.com","www.example.com","*.example.com","api.example.com"],value_of(apex,"subject_alt_names"))
        self.assertEqual((["0c2d"],["2026-07-01"]),(value_of(apex,"serial_number"),value_of(apex,"valid_until")))
        domain=self.records("domains")[0]
        self.assertEqual([domain["id"]],value_of(certificates["vpn.example.com"],"linked_domain"))
        self.assertNotIn("*.example.com",values_of(self.profile()["fields"]["network.subdomains"]))
    def test_holehe_accounts_link_to_the_employee(self):
        allow_osint(self,self.target_id)
        plan,_summary=self.scan("holehe.csv",email="ada@example.com")
        self.assertEqual(0,plan["counts"]["invalid"],plan["invalid"])
        employee=self.records("employees")[0]
        accounts=self.records("social_accounts")
        self.assertEqual([["GitHub"],["Other"]],[value_of(record,"platform") for record in accounts])
        self.assertEqual([[employee["id"]]]*2,[value_of(record,"employee") for record in accounts])
        self.assertEqual(["wordpress"],value_of(accounts[1],"other_platform"))
class CsvRecordsTests(_Isolated):
    def test_mapped_columns_create_records(self):
        ingest.apply(ingest.preview(self.target_id,{"records":{"employees":[{"match":{"full_name":"Ada Lovelace"},"fields":{"full_name":"Ada Lovelace"}}]}})["plan_id"])
        mapping={"Name":"host_name","IP":"ipv4_addresses","OS":"operating_system","Owner":"owner","Tags":"hosts.installed_software"}
        batch=list_import.batch("csv_records",fixture("records.csv"),"hosts.csv","list_import",True,mapping,"hosts")
        plan=ingest.preview(self.target_id,batch)
        self.assertEqual((2,0),(plan["counts"]["records_new"],plan["counts"]["invalid"]),plan["invalid"])
        ingest.apply(plan["plan_id"])
        hosts={value_of(record,"host_name")[0]:record for record in self.records("hosts")}
        employee=self.records("employees")[0]
        self.assertEqual([employee["id"]],value_of(hosts["web01"],"owner"))
        self.assertEqual(["dmz","public"],value_of(hosts["web01"],"installed_software"))
        self.assertEqual(["192.0.2.11"],value_of(hosts["db01"],"ipv4_addresses"))
        again=ingest.preview(self.target_id,list_import.batch("csv_records",fixture("records.csv"),"","list_import",True,mapping,"hosts"))
        self.assertEqual(0,again["counts"]["records_new"])
    def test_a_link_to_a_missing_record_names_the_title(self):
        batch=list_import.batch("csv_records",fixture("records.csv"),"hosts.csv","list_import",True,{"Name":"host_name","Owner":"owner"},"hosts")
        plan=ingest.preview(self.target_id,batch)
        self.assertEqual([("hosts.owner","Ada Lovelace")],[(item["path"],item["value"]) for item in plan["invalid"]])
    def test_bad_mappings_are_refused(self):
        text=fixture("records.csv")
        for mapping,section in (({},"hosts"),({"Missing":"host_name"},"hosts"),({"Name":"nope"},"hosts"),({"Name":"host_name","OS":"employees.job_title"},"hosts"),({"Name":"network.ipv4_addresses"},""),({"OS":"operating_system"},"hosts"),({"Name":"host_name","IP":"host_name"},"hosts")):
            with self.assertRaises(ValueError,msg=str(mapping)):list_import.batch("csv_records",text,"","list_import",True,mapping,section)
        self.assertEqual(["Name","IP","OS","Owner","Tags"],list_import.csv_columns(text)["columns"])
        self.assertIn("host_name",[field["id"] for field in list_import.mapping_fields("hosts")])
if __name__=="__main__":unittest.main()
