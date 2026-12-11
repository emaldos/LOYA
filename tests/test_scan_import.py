import base64,json,os,sqlite3,unittest
from _isolate import ROOT,IsolatedData
from Cores import common_db,recycle_bin
from Cores.Services import targets_service as ts
from Cores.Services import scan_import as si
from Cores.Bridge import api
from Cores.Services.profiles import element_config
FIXTURES=os.path.join(ROOT,"tests","fixtures","scans")
def fixture(name):
    with open(os.path.join(FIXTURES,name),encoding="utf-8") as handle:return handle.read()
def target(store,name):return next((t for t in store.targets if t["name"].lower()==name.lower()),None)
def run_import(text,options=None,choices=None,fmt="auto"):
    preview=si.preview(text,fmt,ts.Store(),options)
    merged=dict(options or {});merged.update(choices or {})
    return preview,si.apply(preview["plan_id"],merged,ts.Store())
class _Isolated(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        con=sqlite3.connect(common_db.db_path());common_db.ensure_schema(con);con.close()
    def tearDown(self):self.iso.stop()
class DetectAndParseTests(unittest.TestCase):
    def test_every_fixture_is_detected(self):
        expected={"nmap_normal.txt":"nmap","nmap.xml":"nmap_xml","nmap_grep.gnmap":"nmap_grep","masscan_list.txt":"masscan_list","masscan.json":"masscan_json","masscan.xml":"masscan_xml","nuclei.jsonl":"nuclei","ffuf.json":"ffuf"}
        self.assertEqual(sorted(expected),sorted(os.listdir(FIXTURES)))
        for name,fmt in expected.items():self.assertEqual(fmt,si.detect(fixture(name)),name)
    def test_nmap_xml_hosts_ports_and_ipv6(self):
        hosts={h["ip"]:h for h in si.parse(fixture("nmap.xml"))["hosts"]}
        self.assertEqual({"192.0.2.10","192.0.2.20","192.0.2.30","2001:db8::5"},set(hosts))
        web=hosts["192.0.2.10"]
        self.assertEqual("web01.corp.example.com",web["hostname"])
        self.assertEqual([(22,"open","ssh"),(80,"open","http"),(8080,"closed","http-proxy")],[(p["port"],p["state"],p["service"]) for p in web["ports"]])
        self.assertEqual("down",hosts["192.0.2.30"]["state"])
    def test_masscan_formats_merge_ports_per_host(self):
        for name in ("masscan_list.txt","masscan.json","masscan.xml"):
            hosts={h["ip"]:sorted(p["port"] for p in h["ports"]) for h in si.parse(fixture(name))["hosts"]}
            self.assertEqual({"203.0.113.5":[80,443],"203.0.113.9":[22]},hosts,name)
        banner=next(p for p in si.parse(fixture("masscan_list.txt"))["hosts"][0]["ports"] if p["port"]==80)
        self.assertEqual(("http","nginx/1.24.0"),(banner["service"],banner["version"]))
    def test_nuclei_and_ffuf_findings_and_urls(self):
        nuclei={h["ip"]:h for h in si.parse(fixture("nuclei.jsonl"))["hosts"]}
        app=nuclei["198.51.100.20"]
        self.assertEqual("app.example.com",app["hostname"]);self.assertEqual(["https://app.example.com"],app["urls"])
        self.assertEqual(["info","medium"],[f["severity"] for f in app["findings"]])
        self.assertEqual([22],[p["port"] for p in nuclei["198.51.100.21"]["ports"]])
        ffuf=si.parse(fixture("ffuf.json"))["hosts"]
        self.assertEqual(1,len(ffuf));self.assertEqual(["http://192.0.2.50"],ffuf[0]["urls"])
        self.assertEqual(["/admin (301)","/login (200)"],[f["name"] for f in ffuf[0]["findings"]])
    def test_oversized_and_malicious_input_is_refused(self):
        with self.assertRaises(ValueError):si.parse("x"*(si.SCAN_MAX+1))
        bomb='<?xml version="1.0"?><!DOCTYPE lolz [<!ENTITY lol "lol"><!ENTITY lol2 "&lol;&lol;&lol;&lol;">]><nmaprun><host><address addr="&lol2;" addrtype="ipv4"/></host></nmaprun>'
        with self.assertRaises(ValueError) as err:si.parse(bomb)
        self.assertIn("entity",str(err.exception))
        external='<?xml version="1.0"?><!DOCTYPE nmaprun [<!ENTITY xxe SYSTEM "file:///etc/passwd">]><nmaprun><host><address addr="&xxe;" addrtype="ipv4"/></host></nmaprun>'
        with self.assertRaises(ValueError):si.parse(external)
        with self.assertRaises(ValueError):si.detect("just some words")
    def test_an_unknown_xml_encoding_is_refused_as_unreadable(self):
        for fmt in ("nmap_xml","masscan_xml"):
            with self.assertRaises(ValueError) as err:si.parse('<?xml version="1.0" encoding="U99999TF-8"?><nmaprun><host><address addr="192.0.2.1" addrtype="ipv4"/></host></nmaprun>',fmt)
            self.assertIn("could not be read",str(err.exception))
        with self.assertRaises(ValueError):si.detect('{"hello":"world"}')
class PlanAndApplyTests(_Isolated):
    def test_nmap_xml_creates_targets_with_ipv4_ports_and_host(self):
        preview,summary=run_import(fixture("nmap.xml"))
        self.assertEqual({"create":3,"update":0,"skip":1},preview["summary"])
        self.assertEqual([],preview["new_elements"])
        self.assertEqual(3,summary["created"])
        store=ts.Store()
        web=target(store,"web01.corp.example.com")
        self.assertEqual({"IPv4":"192.0.2.10","Ports":"22,80","Port":"22","Host":"web01.corp.example.com","Domain":"corp.example.com"},web["values"])
        self.assertEqual(("host",["192.0.2.10"]),(web["kind"],[entry["value"] for entry in web["profile"]["fields"]["network.ipv4_addresses"]]))
        self.assertEqual(["nmap"],[entry["source"] for entry in web["profile"]["imports"]])
        self.assertEqual("2001:db8::5",target(store,"v6.example.com")["values"]["IPv6"])
        self.assertEqual({"IPv4":"192.0.2.20","Ports":"445","Port":"445"},target(store,"192.0.2.20")["values"])
        self.assertIsNone(target(store,"192.0.2.30"))
        self.assertEqual([(22,"ssh","OpenSSH 8.9p1"),(80,"http","nginx 1.18.0")],[(s["port"],s["service"],s["version"]) for s in web["services"]])
    def test_the_builtin_ipv4_wins_over_a_user_rhost_element(self):
        ts.Store().add_key("RHOST",0)
        preview,summary=run_import(fixture("masscan_list.txt"))
        self.assertEqual([],preview["new_elements"])
        store=ts.Store()
        self.assertEqual({"IPv4":"203.0.113.5","Ports":"80,443","Port":"80"},target(store,"203.0.113.5")["values"])
        self.assertIn("RHOST",store.values)
    def test_values_survive_the_store_prune(self):
        run_import(fixture("nmap_grep.gnmap"))
        for _ in range(2):
            store=ts.Store()
            self.assertEqual({"IPv4":"198.51.100.7","Ports":"22,3306","Port":"22","Host":"db01.example.com","Domain":"example.com"},target(store,"db01.example.com")["values"])
    def test_matches_existing_targets_by_ip_then_hostname(self):
        store=ts.Store();store.add_key("RHOST",0);store.add_key("Ports",0)
        store.upsert_target(None,"Web box","not_used",{"RHOST":"192.0.2.10","Ports":"8443"})
        store.upsert_target(None,"v6.example.com","not_used",{})
        preview,summary=run_import(fixture("nmap.xml"))
        rows={r["key"]:r for r in preview["rows"]}
        self.assertEqual(("update","Web box"),(rows["192.0.2.10"]["action"],rows["192.0.2.10"]["target_name"]))
        self.assertEqual(("update","v6.example.com"),(rows["2001:db8::5"]["action"],rows["2001:db8::5"]["target_name"]))
        self.assertEqual((2,1),(summary["updated"],summary["created"]))
        store=ts.Store()
        self.assertEqual("22,80,8443",target(store,"Web box")["values"]["Ports"])
        self.assertIsNone(target(store,"web01.corp.example.com"))
    def test_skip_mode_leaves_existing_targets_alone(self):
        store=ts.Store();store.add_key("IPv4",0)
        store.upsert_target(None,"known","not_used",{"IPv4":"192.0.2.20"})
        preview,summary=run_import(fixture("nmap.xml"),{"mode":"skip"})
        self.assertEqual("Already a target",next(r for r in preview["rows"] if r["key"]=="192.0.2.20")["reason"])
        self.assertEqual({"IPv4":"192.0.2.20"},target(ts.Store(),"known")["values"])
    def test_scope_filter_elements_include_and_live(self):
        preview,summary=run_import(fixture("nmap.xml"),{"scope":"192.0.2.0/28","elements":["IPv4","Ports"]},{"include":["192.0.2.10"],"live":"192.0.2.10"})
        reasons={r["key"]:r["reason"] for r in preview["rows"]}
        self.assertEqual("Outside the scope",reasons["192.0.2.20"])
        self.assertEqual("Outside the scope",reasons["2001:db8::5"])
        self.assertEqual(1,summary["created"])
        store=ts.Store()
        self.assertEqual(["web01.corp.example.com"],[t["name"] for t in store.targets])
        web=store.targets[0]
        self.assertEqual({"IPv4":"192.0.2.10","Ports":"22,80","Port":"22"},web["values"]);self.assertEqual("live",web["status"])
        self.assertEqual("web01.corp.example.com",summary["live"])
        with self.assertRaises(ValueError):si.preview(fixture("nmap.xml"),"auto",ts.Store(),{"scope":"not-a-range"})
    def test_nuclei_and_ffuf_fill_url(self):
        run_import(fixture("nuclei.jsonl"))
        run_import(fixture("ffuf.json"))
        store=ts.Store()
        self.assertEqual("https://app.example.com",target(store,"app.example.com")["values"]["URL"])
        self.assertEqual("http://192.0.2.50",target(store,"192.0.2.50")["values"]["URL"])
    def test_preview_changes_nothing_and_expired_plan_is_refused(self):
        preview=si.preview(fixture("nmap.xml"),"auto",ts.Store())
        self.assertEqual([],ts.Store().targets);self.assertEqual(sorted(element_config.visible_builtin_names()),sorted(ts.Store().values))
        again=si.preview("","auto",ts.Store(),{"mode":"skip"},preview["plan_id"])
        self.assertEqual(preview["plan_id"],again["plan_id"])
        si.forget(preview["plan_id"])
        with self.assertRaises(ValueError):si.apply(preview["plan_id"],{},ts.Store())
    def test_services_survive_the_recycle_bin(self):
        run_import(fixture("nmap.xml"))
        store=ts.Store();web=target(store,"web01.corp.example.com")
        self.assertTrue(store.delete_target(web["id"])[0])
        entry=recycle_bin.list_entries(entity_type="target")[0]
        self.assertTrue(recycle_bin.restore_entry(entry["id"])[0])
        self.assertEqual(2,len(target(ts.Store(),"web01.corp.example.com")["services"]))
class BridgeTests(_Isolated):
    def test_preview_from_a_staged_file_and_apply(self):
        staged=api._stage_upload("scan.xml",base64.b64encode(fixture("nmap.xml").encode()).decode())
        targets_api=api.TargetsAPI()
        preview=targets_api.scan_preview("","auto",None,"",staged)
        self.assertEqual("nmap_xml",preview["format"])
        summary=targets_api.scan_apply(preview["plan_id"],{"include":["192.0.2.20"]})
        self.assertEqual(1,summary["created"])
        self.assertEqual(["192.0.2.20"],[t["name"] for t in targets_api.targets()])
        with self.assertRaises(ValueError):targets_api.scan_preview("","auto",None,"",os.path.join(self.dir,"elsewhere.xml"))
class OsintFormatTests(_Isolated):
    OSINT=os.path.join(ROOT,"tests","fixtures","importers","osint")
    def test_osint_formats_are_listed_and_detected(self):
        for name,fmt in (("whois.txt","whois"),("asnmap.jsonl","asnmap"),("theharvester.txt","theharvester_text"),("holehe.txt","holehe_text")):
            with open(os.path.join(self.OSINT,name),encoding="utf-8") as handle:self.assertEqual(fmt,si.detect(handle.read()),name)
        from Cores.Services import parsers
        listed={item["id"] for item in parsers.formats()}
        self.assertTrue({"sherlock","maigret","spiderfoot","recon_ng","exiftool","metagoofil","whois","dnsrecon","asnmap","h8mail","gowitness","aquatone","eyewitness"}<=listed)
    def test_folder_preview_keeps_screenshots_for_the_plan(self):
        preview=si.preview("","auto",ts.Store(),{"folder":os.path.join(self.OSINT,"gowitness")})
        self.assertEqual("gowitness",preview["format"])
        self.assertEqual({"192.0.2.10","192.0.2.20","evil.example.com"},{row["ip"] or row["hostname"] for row in preview["rows"]})
        shots=si.plan_screenshots(preview["plan_id"])
        self.assertEqual(2,len(shots))
        self.assertEqual({"https://www.example.com/","http://192.0.2.20/"},{item["url"] for item in shots})
        si.forget(preview["plan_id"])
        with self.assertRaises(ValueError):si.plan_screenshots(preview["plan_id"])
if __name__=="__main__":unittest.main()
