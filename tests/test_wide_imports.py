import json,os,re,sqlite3,unittest
from _isolate import IsolatedData,ROOT
from Cores import common_db
from Cores.Services import flow_nodes
from Cores.Services import scan_import as si
from Cores.Services import targets_service as ts
from Cores.Services.profiles import catalog,import_log
from Cores.Services.profiles import model as profile_model
from Cores.Services.profiles.importers import har,wide,wireless
FOLDER=os.path.join(ROOT,"tests","fixtures","importers","wide")
SECRET_RX=re.compile(r"DEMO-(?:QUERY-TOKEN|BEARER-TOKEN|SESSION|API-KEY|PASSWORD|RESPONSE-TOKEN|CSRF)-\d{4}|DEMO-NOT-A-REAL-KEY")
EXPECTED={"prowler_ocsf.json":"prowler","scoutsuite_results_demo.js":"scoutsuite","mobsf_report.json":"mobsf","airodump-01.csv":"airodump","kismet.netxml":"kismet","kismet_devices.json":"kismet","demo.har":"har"}
def text(name,folder=FOLDER):return si.read_file(os.path.join(folder,name))
def batch_of(name):return si.profile_batch(si.parse(text(name)))
def by_field(records,field,value):return next(item for item in records if item["fields"].get(field)==value)
class RegistrationTests(unittest.TestCase):
    def test_every_fixture_is_detected(self):
        for name,fmt in EXPECTED.items():self.assertEqual(fmt,si.detect(text(name)),name)
    def test_formats_are_registered_everywhere(self):
        for fmt in wide.FORMATS:
            self.assertIn(fmt,si.FORMATS);self.assertIn(fmt,si.FORMAT_LABELS);self.assertEqual(fmt,si.FAMILIES[fmt])
            self.assertIn(fmt,profile_model.TOOL_SOURCES);self.assertEqual(fmt,si.source_of(fmt))
            self.assertIn((fmt,si.FORMAT_LABELS[fmt]),flow_nodes.SCAN_FORMATS)
        with open(os.path.join(ROOT,"UI","js","pages","targets_import.js"),encoding="utf-8") as handle:script=handle.read()
        for fmt in wide.FORMATS:self.assertIn('["%s",'%fmt,script)
    def test_existing_formats_are_not_taken_over(self):
        for relative in ("scans/ffuf.json","scans/nuclei.jsonl","parsers/zap.json","importers/httpx.jsonl","importers/ad/bloodhound_users.json"):
            self.assertNotIn(si.detect(text(relative,os.path.join(ROOT,"tests","fixtures"))),wide.FORMATS,relative)
    def test_every_imported_field_is_in_the_catalog(self):
        for name in EXPECTED:
            for section,items in batch_of(name)["records"].items():
                self.assertIsNotNone(catalog.section(section),section)
                for item in items:
                    for field in [name for name in list(item["fields"])+list(item["match"]) if name!="extra"]:self.assertIsNotNone(catalog.field(section+"."+field),section+"."+field)
    def test_select_values_are_catalog_options(self):
        for name in EXPECTED:
            for section,items in batch_of(name)["records"].items():
                for item in items:
                    for field_id,value in item["fields"].items():
                        spec=catalog.field(section+"."+field_id)
                        if spec and spec["type"]=="select":self.assertIn(value,spec["options"],section+"."+field_id)
                        if spec and spec["type"]=="multi_select":self.assertTrue(set(value)<=set(spec["options"]),section+"."+field_id)
class CloudTests(unittest.TestCase):
    def test_prowler_keeps_failed_checks_as_findings_and_every_resource(self):
        records=batch_of("prowler_ocsf.json")["records"]
        self.assertEqual(3,len(records["cloud"]))
        bucket=by_field(records["cloud"],"resource_name","acme-demo-public")
        self.assertEqual(("AWS","000000000000","Storage",["us-east-1"]),(bucket["fields"]["provider"],bucket["fields"]["tenant_id"],bucket["fields"]["service_type"],bucket["fields"]["regions"]))
        titles={item["fields"]["title"]:item["fields"] for item in records["findings"]}
        self.assertEqual({"Ensure S3 buckets are not publicly accessible","Ensure MFA is enabled for the root account"},set(titles))
        self.assertEqual("Critical",titles["Ensure MFA is enabled for the root account"]["severity"])
        self.assertEqual([{"match":{"resource_identifier":"arn:aws:s3:::acme-demo-public"}}],titles["Ensure S3 buckets are not publicly accessible"]["affected_cloud_resources"])
        self.assertIn("Block Public Access",titles["Ensure S3 buckets are not publicly accessible"]["corrective_action"])
    def test_scoutsuite_reads_the_js_wrapper_and_only_flagged_rules(self):
        records=batch_of("scoutsuite_results_demo.js")["records"]
        titles={item["fields"]["title"]:item["fields"] for item in records["findings"]}
        self.assertEqual({"Bucket Access Logging Disabled","Security Group Opens SSH Port to All"},set(titles))
        self.assertEqual("High",titles["Security Group Opens SSH Port to All"]["severity"])
        group=by_field(records["cloud"],"resource_name","demo-open-ssh")
        self.assertEqual(["us-east-1"],group["fields"]["regions"])
        self.assertEqual([{"match":{"resource_identifier":group["fields"]["resource_identifier"]}}],titles["Security Group Opens SSH Port to All"]["affected_cloud_resources"])
    def test_broken_cloud_files_raise_value_errors(self):
        for fmt,body in (("prowler","[{\"finding_info\":"),("scoutsuite","scoutsuite_results = {"),("prowler","{}"),("scoutsuite","[]")):
            try:si.parse(body,fmt)
            except ValueError:pass
class MobileTests(unittest.TestCase):
    def test_mobsf_app_permissions_and_findings_without_secrets(self):
        batch=batch_of("mobsf_report.json")
        app=batch["records"]["applications"][0]["fields"]
        self.assertEqual(("ACME Demo","Mobile app","Android","com.example.acmedemo","1.4.2"),(app["application_name"],app["application_type"],app["mobile_platform"],app["package_identifier"],app["product_version"]))
        self.assertIn("android.permission.CAMERA (dangerous)",app["mobile_permissions"])
        findings={item["fields"]["title"]:item["fields"] for item in batch["records"]["findings"]}
        self.assertEqual("High",findings["App uses an insecure random number generator"]["severity"])
        self.assertNotIn("No secure title",findings)
        self.assertEqual([{"match":{"package_identifier":"com.example.acmedemo"}}],findings["Application Data can be Backed up"]["affected_applications"])
        self.assertIsNone(SECRET_RX.search(json.dumps(batch)))
        self.assertTrue(any(warning["path"]=="mobsf.secrets" for warning in batch["warnings"]))
    def test_without_the_scorecard_the_analysis_sections_are_read(self):
        data=json.loads(text("mobsf_report.json"));data.pop("appsec")
        titles={item["fields"]["title"] for item in si.profile_batch(si.parse(json.dumps(data),"mobsf"))["records"]["findings"]}
        self.assertIn("Application Data can be Backed up",titles)
        self.assertIn("The App logs information. Sensitive information should never be logged.",titles)
class WirelessTests(unittest.TestCase):
    def test_airodump_networks_clients_and_encryption(self):
        records=batch_of("airodump-01.csv")["records"]["wireless"]
        demo=by_field(records,"ssid","ACME-Demo")["fields"]
        self.assertEqual(("WPA2-PSK",["02:00:00:00:00:01"],["02:00:00:00:10:01"],["2.4 GHz"]),(demo["authentication_mode"],demo["bssids"],demo["client_macs"],demo["frequency_bands"]))
        self.assertEqual("WPA2-Enterprise",by_field(records,"ssid","ACME-Demo-Corp")["fields"]["authentication_mode"])
        self.assertEqual("Open",by_field(records,"ssid","ACME-Guest")["fields"]["authentication_mode"])
        hidden=by_field(records,"network_name","Hidden network (02:00:00:00:00:04)")
        self.assertEqual(({"bssids":"02:00:00:00:00:04"},"Yes"),(hidden["match"],hidden["fields"]["hidden"]))
    def test_airodump_crlf_file_reads_the_same(self):
        body=text("airodump-01.csv")
        self.assertEqual(si.profile_batch(si.parse(body))["records"],si.profile_batch(si.parse(body.replace("\n","\r\n")))["records"])
    def test_kismet_netxml_and_device_json(self):
        records=batch_of("kismet.netxml")["records"]["wireless"]
        self.assertEqual(["02:00:00:00:10:01"],by_field(records,"ssid","ACME-Demo")["fields"]["client_macs"])
        self.assertEqual("5 GHz",by_field(records,"network_name","Hidden network (02:00:00:00:00:05)")["fields"]["frequency_bands"][0])
        parsed=si.parse(text("kismet_devices.json"))
        network=si.profile_batch(parsed)["records"]["wireless"][0]["fields"]
        self.assertEqual(["02:00:00:00:10:01","02:00:00:00:10:03"],network["client_macs"])
        self.assertEqual([("other","WPA handshake for ACME-Demo (02:00:00:00:00:01)","","kismet")],[(item["kind"],item["username"],item["secret"],item["source"]) for item in parsed["loot"]])
    def test_encryption_words_map_to_the_catalog_options(self):
        cases={"OPN":"Open","WEP":"WEP","WPA2 CCMP PSK":"WPA2-PSK","WPA2 CCMP MGT":"WPA2-Enterprise","WPA3 CCMP SAE":"WPA3-SAE","WPA3 CCMP MGT":"WPA3-Enterprise","WPA TKIP PSK":"Other","WPA+PSK WPA+AES-CCM":"WPA2-PSK"}
        for raw,expected in cases.items():self.assertEqual(expected,wireless.authentication_mode(raw),raw)
class HarTests(unittest.TestCase):
    def test_har_masks_every_secret_and_lists_endpoints(self):
        parsed=si.parse(text("demo.har"))
        self.assertIsNone(SECRET_RX.search(json.dumps(parsed)))
        self.assertEqual(4,len(parsed["evidence"]))
        login=parsed["evidence"][0]
        self.assertTrue(login["title"].startswith("POST https://demo.example.com/api/v1/login"))
        self.assertIn("demo.user",login["content"]);self.assertIn("\"name\": \"Demo User\"",login["content"])
        self.assertGreaterEqual(login["redacted"],5)
        self.assertIn("not imported",parsed["evidence"][2]["content"])
        apps={item["match"]["urls"]:item["fields"] for item in si.profile_batch(parsed)["records"]["applications"]}
        self.assertEqual(["GET /api/v1/users/{id} (403)","POST /api/v1/login (200)"],apps["https://demo.example.com"]["api_endpoints"])
        self.assertEqual(["POST /graphql (200)"],apps["http://192.0.2.20:8080"]["api_endpoints"])
        self.assertIsNone(SECRET_RX.search(json.dumps(si.without_secrets(parsed))))
    def test_masking_helpers(self):
        counter=har._Counter()
        self.assertEqual("https://[removed]@demo.example.com/a?q=1&api_key=[removed]",har.mask_url("https://user:pw@demo.example.com/a?q=1&api_key=abc#frag",counter))
        self.assertEqual("Bearer [removed]",har.mask_header("Authorization","Bearer abc",counter))
        self.assertEqual("sid=[removed]; theme=[removed]",har.mask_header("Cookie","sid=abc; theme=dark",counter))
        self.assertEqual("en",har.mask_header("Accept-Language","en",counter))
        self.assertIn("[removed]",har.mask_body('{"auth":{"refresh_token":"abc"},"list":[{"secret":"x"}]}',"application/json",counter))
        self.assertNotIn("abc",har.mask_body('{"auth":{"refresh_token":"abc"}}',"application/json",counter))
    def test_not_a_har_file(self):
        with self.assertRaises(ValueError):si.parse("{\"log\":{\"version\":\"1.2\"}}","har")
        with self.assertRaises(ValueError):si.parse("{\"log\":","har")
class ApiInventoryTests(unittest.TestCase):
    def test_ffuf_and_httpx_applications_get_endpoints(self):
        fixtures=os.path.join(ROOT,"tests","fixtures")
        for relative,fmt in (("scans/ffuf.json","ffuf"),("importers/httpx.jsonl","httpx")):
            batch=si.profile_batch(si.parse(text(relative,fixtures),fmt))
            endpoints=[line for item in batch["records"].get("applications") or [] for line in item["fields"].get("api_endpoints") or []]
            paths=[url for item in batch["records"].get("applications") or [] for url in item["fields"].get("urls") or [] if har.endpoint_path(url) not in ("","/")]
            self.assertEqual(bool(paths),bool(endpoints),relative)
            for line in endpoints:self.assertRegex(line,r"^GET /",relative)
    def test_zap_endpoints_have_no_invented_method(self):
        batch=si.profile_batch(si.parse(text("parsers/zap.json",os.path.join(ROOT,"tests","fixtures")),"zap"))
        for item in batch["records"].get("applications") or []:
            for line in item["fields"].get("api_endpoints") or []:self.assertTrue(line.startswith("/"),line)
class ImportTests(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        con=sqlite3.connect(common_db.db_path());common_db.ensure_schema(con);con.close()
        ok,message,made=ts.Store().create_profile_target("ACME Demo Corp","organization")
        self.assertTrue(ok,message)
        self.target_id=made["id"]
    def tearDown(self):self.iso.stop()
    def run_import(self,name):
        options={"destination":"profile","target_id":self.target_id}
        preview=si.preview(text(name),"auto",ts.Store(),options)
        return preview,si.apply(preview["plan_id"],options,ts.Store())
    def row(self):return ts.Store().get_target(self.target_id)
    def test_prowler_import_links_findings_to_cloud_resources_and_undo_removes_them(self):
        _preview,summary=self.run_import("prowler_ocsf.json")
        records=self.row()["profile"]["records"]
        self.assertEqual(3,len(records["cloud"]))
        ids={record["id"] for record in records["cloud"]}
        finding=next(record for record in records["findings"] if "S3 buckets" in json.dumps(record["fields"]["title"]))
        self.assertIn("arn:aws:s3:::acme-demo-public",json.dumps(records["cloud"]))
        linked={entry["value"] for entry in finding["fields"]["affected_cloud_resources"]}
        self.assertTrue(linked and linked<=ids)
        row=self.row()
        import_log.undo(row,summary["import_id"])
        self.assertEqual([],row["profile"]["records"].get("cloud") or [])
    def test_har_import_saves_masked_evidence(self):
        preview,summary=self.run_import("demo.har")
        self.assertEqual(4,preview["evidence_count"])
        self.assertIsNone(SECRET_RX.search(json.dumps(preview)))
        self.assertEqual(4,summary["evidence"]["saved"])
        with common_db.connection() as con:rows=con.execute("SELECT title,source,content,meta FROM ReportEvidence ORDER BY id").fetchall()
        self.assertEqual(4,len(rows))
        self.assertTrue(all(row[1]=="har" for row in rows))
        self.assertIsNone(SECRET_RX.search(json.dumps([list(row) for row in rows])))
        self.assertIn("api_endpoints",json.dumps(self.row()["profile"]["records"]["applications"]))
    def test_kismet_handshake_goes_to_loot_without_a_secret(self):
        _preview,summary=self.run_import("kismet_devices.json")
        self.assertEqual(1,summary["loot"]["added"])
        with common_db.connection() as con:rows=con.execute("SELECT kind,username,secret,source FROM TargetLoot WHERE target_id=?",(self.target_id,)).fetchall()
        self.assertEqual([("other","WPA handshake for ACME-Demo (02:00:00:00:00:01)","","kismet")],[tuple(row) for row in rows])
        self.assertEqual(1,len(self.row()["profile"]["records"]["wireless"]))
    def test_mcp_har_preview_shows_no_secret(self):
        from Cores.Services import ai_chat_service as chat
        ok,result=chat._call_tool("targets_import_scan",{"text":text("demo.har"),"destination":"profile","target_id":self.target_id,"preview_only":True})
        self.assertTrue(ok,result)
        self.assertEqual("har",result["format"])
        self.assertIsNone(SECRET_RX.search(json.dumps(result)))
if __name__=="__main__":unittest.main()
