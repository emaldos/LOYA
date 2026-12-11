import os,sqlite3,unittest
from _isolate import ROOT,IsolatedData
from Cores import common_db
from Cores.Services import scan_import,targets_service
from Cores.Services.profiles import ingest,list_import
FIXTURES=os.path.join(ROOT,"tests","fixtures","scans")
def fixture(name):
    with open(os.path.join(FIXTURES,name),encoding="utf-8") as handle:return handle.read()
def values_of(stored):return [entry["value"] for entry in (stored if isinstance(stored,list) else [stored])]
class _Isolated(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        con=sqlite3.connect(common_db.db_path());common_db.ensure_schema(con);con.close()
        ok,message,row=targets_service.Store().create_profile_target("ACME","organization")
        self.assertTrue(ok,message)
        self.target_id=row["id"]
    def tearDown(self):self.iso.stop()
    def row(self):return targets_service.Store().get_target(self.target_id)
class BatchTests(_Isolated):
    def test_preview_changes_nothing_and_apply_logs_the_import(self):
        batch={"source":"osint","format":"list","label":"recon.txt","fields":{"network.ipv4_addresses":["10.0.0.5","10.0.0.5","bad"],"online.domains":["acme.example"]}}
        plan=ingest.preview(self.target_id,batch,"operator")
        self.assertEqual((2,1,1),(plan["counts"]["values_new"],plan["counts"]["values_dup"],plan["counts"]["invalid"]))
        self.assertEqual("Not a valid IPv4 address",plan["invalid"][0]["reason"])
        self.assertEqual(["add","add"],[row["action"] for row in plan["rows"]])
        self.assertEqual({},self.row()["profile"]["fields"])
        revision=self.row()["revision"]
        summary=ingest.apply(plan["plan_id"])
        row=self.row()
        self.assertEqual(revision+1,row["revision"])
        stored=row["profile"]["fields"]["network.ipv4_addresses"][0]
        log=row["profile"]["imports"][-1]
        self.assertEqual(("osint",log["id"]),(stored["source"],stored["import_id"]))
        self.assertEqual({"values":2,"records":0,"ports":0,"skipped":1},log["counts"])
        self.assertEqual(("osint","list","recon.txt","operator"),(log["source"],log["format"],log["label"],log["by"]))
        self.assertEqual(summary["import_id"],log["id"])
        self.assertEqual("10.0.0.5",row["values"]["IPv4"])
        with self.assertRaises(ValueError):ingest.apply(plan["plan_id"])
        again=ingest.preview(self.target_id,batch,"operator")
        self.assertEqual((0,3),(again["counts"]["values_new"],again["counts"]["values_dup"]))
    def test_scalars_are_kept_and_unknown_fields_are_reported(self):
        ingest.apply_batch(self.target_id,{"source":"ai","fields":{"company.company_name":"ACME Corp"}})
        plan=ingest.preview(self.target_id,{"source":"ai","fields":{"company.company_name":"Other Corp","nope.nothing":["x"],"element:Wordlist":["/usr/share/wordlists/rockyou.txt"]}},"ai")
        reasons={item["path"]:item["reason"] for item in plan["invalid"]}
        self.assertIn("kept",reasons["company.company_name"])
        self.assertEqual("Unknown field",reasons["nope.nothing"])
        self.assertEqual(1,plan["counts"]["values_new"])
    def test_records_match_merge_and_link_ports_and_findings(self):
        batch={"source":"nmap","fields":{},"records":{"hosts":[{"match":{"ipv4_addresses":"10.0.0.5"},"fields":{"host_name":"web01","hostnames":["web01.acme.example"]}}],"findings":[{"match":{"title":"Old TLS"},"fields":{"title":"Old TLS","severity":"Medium","affected_hosts":[{"match":{"ipv4_addresses":"10.0.0.5"}}]}}]},"ports":[{"host_match":{"ipv4_addresses":"10.0.0.5"},"port":22,"protocol":"tcp","status":"open","service":"ssh"},{"host_match":{"ipv4_addresses":"10.0.0.9"},"port":80,"status":"filtered"}]}
        summary=ingest.apply_batch(self.target_id,batch,"operator")
        self.assertEqual((3,2),(summary["counts"]["records_new"],summary["counts"]["ports_new"]))
        profile=self.row()["profile"]
        hosts={record["fields"]["host_name"]["value"]:record for record in profile["records"]["hosts"]}
        self.assertEqual({"web01","10.0.0.9"},set(hosts))
        self.assertEqual(["10.0.0.5"],values_of(hosts["web01"]["fields"]["ipv4_addresses"]))
        self.assertEqual([hosts["web01"]["id"]],values_of(profile["records"]["findings"][0]["fields"]["affected_hosts"]))
        ports={entry["port"]:entry for entry in profile["ports"]}
        self.assertEqual((hosts["web01"]["id"],"10.0.0.5","open"),(ports[22]["host_id"],ports[22]["host_address"],ports[22]["status"]))
        self.assertEqual((hosts["10.0.0.9"]["id"],"filtered"),(ports[80]["host_id"],ports[80]["status"]))
        again=ingest.apply_batch(self.target_id,{"source":"nmap","records":{"hosts":[{"match":{"hostnames":"web01.acme.example"},"fields":{"ipv6_addresses":["2001:db8::5"]}}]},"ports":[{"host_match":{"ipv4_addresses":"10.0.0.5"},"port":22,"status":"closed"}]})
        self.assertEqual((0,1,0,1),(again["counts"]["records_new"],again["counts"]["records_updated"],again["counts"]["ports_new"],again["counts"]["ports_updated"]))
        profile=self.row()["profile"]
        web=next(record for record in profile["records"]["hosts"] if record["id"]==hosts["web01"]["id"])
        self.assertEqual(["2001:db8::5"],values_of(web["fields"]["ipv6_addresses"]))
        self.assertEqual("closed",next(entry for entry in profile["ports"] if entry["port"]==22)["status"])
        self.assertEqual(["nmap"],sorted({entry["source"] for entry in profile["imports"]}))
    def test_bad_batches_and_missing_profiles_are_refused(self):
        with self.assertRaises(ValueError):ingest.preview(self.target_id,["not","a","batch"])
        with self.assertRaises(ValueError):ingest.preview("missing",{"fields":{}})
        plan=ingest.preview(self.target_id,{"records":{"nothing":[{"fields":{}}],"hosts":["x"]}})
        self.assertEqual(2,plan["counts"]["invalid"])
class ListImportTests(_Isolated):
    def test_kinds_build_batches(self):
        batch=list_import.batch("cidr","10.0.0.0/24\n2001:db8::/48\nbad")
        self.assertEqual({"network.ipv4_ranges":["10.0.0.0/24","bad"],"network.ipv6_ranges":["2001:db8::/48"]},batch["fields"])
        self.assertEqual(["bad domain","c.example.com"],list_import.batch("subdomains","bad domain\n*.c.example.com\nc.example.com")["fields"]["network.subdomains"])
        plan=ingest.preview(self.target_id,list_import.batch("subdomains","bad domain\n*.c.example.com\nc.example.com"),"operator")
        self.assertEqual((1,1,1),(plan["counts"]["values_new"],plan["counts"]["invalid"],plan["counts"]["warnings"]))
        self.assertEqual(("bad domain","*.c.example.com"),(plan["invalid"][0]["value"],plan["warnings"][0]["value"]))
        self.assertEqual(["a.example","b.example"],list_import.batch("domains","a.example, b.example")["fields"]["online.domains"])
        with self.assertRaises(ValueError):list_import.batch("nope","x")
        with self.assertRaises(ValueError):list_import.batch("ipv4","  ")
        self.assertEqual("10.0.0.1\n10.0.0.2",list_import.first_column("ip,name\n10.0.0.1,a\n10.0.0.2,b\n","ipv4_list"))
    def test_employees_csv_creates_departments_and_links_them(self):
        text="full_name,work_email,job_title,department,phone\nAda Lovelace,ada@acme.example,CFO,Finance,+1 555 0100\nBob,bob@acme.example,,Finance,\n"
        plan=ingest.preview(self.target_id,list_import.batch("employees_csv",text),"operator")
        self.assertEqual(3,plan["counts"]["records_new"])
        ingest.apply(plan["plan_id"])
        profile=self.row()["profile"]
        department=profile["records"]["departments"][0]
        self.assertEqual("Finance",department["fields"]["department_name"]["value"])
        ada=next(record for record in profile["records"]["employees"] if record["fields"]["full_name"]["value"]=="Ada Lovelace")
        self.assertEqual(department["id"],ada["fields"]["department"]["value"])
        self.assertEqual(["ada@acme.example"],values_of(ada["fields"]["work_emails"]))
        self.assertEqual("list_import",ada["source"])
    def test_files_are_checked(self):
        path=os.path.join(self.dir,"list.exe")
        with open(path,"w") as handle:handle.write("x")
        with self.assertRaises(ValueError):list_import.read_file(path)
        path=os.path.join(self.dir,"list.csv")
        with open(path,"w",encoding="utf-8",newline="") as handle:handle.write("ip\n10.0.0.1\n")
        self.assertEqual(("ip\n10.0.0.1\n",True),list_import.read_file(path))
class ScanIntoProfileTests(_Isolated):
    def preview(self,name,**options):return scan_import.preview(fixture(name),"auto",targets_service.Store(),dict({"destination":"profile","target_id":self.target_id},**options))
    def test_nmap_lands_in_the_profile(self):
        plan=self.preview("nmap.xml")
        self.assertEqual(("profile","nmap_xml"),(plan["destination"],plan["format"]))
        self.assertEqual(3,plan["counts"]["records_new"])
        summary=scan_import.apply(plan["plan_id"],{"destination":"profile","target_id":self.target_id},targets_service.Store())
        self.assertEqual(plan["counts"]["ports_new"],summary["counts"]["ports_new"])
        row=self.row()
        hosts={record["fields"]["host_name"]["value"]:record for record in row["profile"]["records"]["hosts"]}
        self.assertEqual({"web01.corp.example.com","192.0.2.20","v6.example.com"},set(hosts))
        web=hosts["web01.corp.example.com"]
        self.assertEqual("Up",web["fields"]["host_status"]["value"])
        ports=[(entry["port"],entry["status"]) for entry in row["profile"]["ports"] if entry["host_id"]==web["id"]]
        self.assertEqual([(22,"open"),(80,"open"),(8080,"closed")],sorted(ports))
        self.assertEqual("nmap",row["profile"]["imports"][-1]["source"])
        self.assertEqual(1,len(targets_service.Store().targets))
        with self.assertRaises(ValueError):scan_import.apply(plan["plan_id"],{},targets_service.Store())
    def test_nuclei_findings_and_ffuf_applications(self):
        plan=self.preview("nuclei.jsonl")
        scan_import.apply(plan["plan_id"],{"destination":"profile"},targets_service.Store())
        plan=self.preview("ffuf.json")
        scan_import.apply(plan["plan_id"],{"destination":"profile"},targets_service.Store())
        profile=self.row()["profile"]
        findings=profile["records"]["findings"]
        self.assertTrue(findings)
        self.assertTrue(all(record["fields"]["status"]["value"]=="New" and record["fields"]["affected_hosts"] for record in findings))
        self.assertIn("Medium",[record["fields"].get("severity",{}).get("value") for record in findings])
        application=profile["records"]["applications"][0]
        self.assertEqual("http://192.0.2.50",application["fields"]["application_name"]["value"])
        self.assertIn("http://192.0.2.50/admin",values_of(application["fields"]["urls"]))
    def test_scope_and_a_missing_profile(self):
        plan=self.preview("nmap.xml",scope="192.0.2.16/28")
        self.assertEqual(1,plan["counts"]["records_new"])
        with self.assertRaises(ValueError):scan_import.preview(fixture("nmap.xml"),"auto",targets_service.Store(),{"destination":"profile"})
class OsintHookTests(_Isolated):
    def test_normalize_keeps_the_osint_keys(self):
        clean=ingest.normalize_batch({"source":"h8mail","credentials":[{"secret":"x"},"junk"],"held":[{"reason":"personal"}],"raw_output":"raw","confidence":"HIGH","osint":True,"unchecked":True})
        self.assertEqual(([{"secret":"x"}],[{"reason":"personal"}],"raw","high",True,True),(clean["credentials"],clean["held"],clean["raw_output"],clean["confidence"],clean["osint"],clean["unchecked"]))
        plain=ingest.normalize_batch({"source":"osint","confidence":"sure","osint":"yes","raw_output":"  "})
        self.assertFalse({"credentials","held","raw_output","confidence","osint","unchecked"}&set(plain))
    def test_people_tools_need_the_osint_gate(self):
        with self.assertRaises(ValueError):ingest.preview(self.target_id,{"source":"theharvester","records":{"employees":[{"match":{"work_emails":"a@acme.example"},"fields":{"full_name":"A B","work_emails":["a@acme.example"]}}]}},"operator")
        with self.assertRaises(ValueError):ingest.commit(targets_service.Store(),self.target_id,{"source":"osint","osint":True,"fields":{"online.domains":["acme.example"]}})
        self.assertEqual({},self.row()["profile"]["fields"])
    def test_infra_tool_hints_mark_values_unchecked(self):
        ingest.commit(targets_service.Store(),self.target_id,{"source":"subfinder","confidence":"high","unchecked":True,"fields":{"network.subdomains":["a.acme.example"]}})
        entry=self.row()["profile"]["fields"]["network.subdomains"][0]
        self.assertEqual((True,"high"),(entry["unchecked"],entry["confidence"]))
if __name__=="__main__":unittest.main()
