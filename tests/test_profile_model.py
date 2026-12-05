import json,sqlite3,unittest
from _isolate import ROOT,IsolatedData
from Cores import common_db
from Cores.Services.profiles import element_config,model,resolve
def new_row(name="ACME"):return {"id":"t1","name":name,"status":"not_used","schema":2,"kind":"host","revision":1,"values":{},"profile":model.empty_profile()}
class _Isolated(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.iso.start()
        with sqlite3.connect(common_db.db_path()) as con:common_db.ensure_schema(con)
        self.config=element_config.load()
        self.row=new_row()
    def tearDown(self):self.iso.stop()
    def host(self,name="web01",**fields):
        record,created,errors=model.upsert_record(self.row,"hosts",dict({"host_name":name},**fields),"manual")
        self.assertEqual([],errors);self.assertTrue(created)
        return record
class ValueTests(_Isolated):
    def test_add_values_dedupes_and_keeps_provenance(self):
        first=model.add_values(self.row,"network.ipv4_addresses",["10.0.0.5","10.0.0.6","bad"],"manual")
        self.assertEqual(["10.0.0.5","10.0.0.6"],[entry["value"] for entry in first["added"]])
        self.assertEqual([{"value":"bad","error":"Not a valid IPv4 address"}],first["invalid"])
        entry=first["added"][0]
        self.assertRegex(entry["id"],r"^v_[0-9a-f]{12}$")
        self.assertEqual(("manual",["manual"]),(entry["source"],entry["seen_by"]))
        second=model.add_values(self.row,"network.ipv4_addresses",["10.0.0.5"],"nmap",import_id="i_000000000001")
        self.assertEqual(["10.0.0.5"],second["duplicates"])
        stored=self.row["profile"]["fields"]["network.ipv4_addresses"][0]
        self.assertEqual((entry["id"],"manual",["manual","nmap"],""),(stored["id"],stored["source"],stored["seen_by"],stored["import_id"]))
    def test_record_fields_need_the_record(self):
        record=self.host()
        result=model.add_values(self.row,"hosts.ipv4_addresses",["10.0.0.10"],"manual",record_id=record["id"])
        self.assertEqual(1,len(result["added"]))
        with self.assertRaises(ValueError):model.add_values(self.row,"hosts.ipv4_addresses",["10.0.0.11"],"manual")
        with self.assertRaises(ValueError):model.add_values(self.row,"hosts.nothing",["x"],"manual",record_id=record["id"])
    def test_remove_and_scalars(self):
        added=model.add_values(self.row,"online.domains",["acme.example","acme.test"],"manual")["added"]
        self.assertEqual(1,model.remove_values(self.row,"online.domains",[added[0]["id"]]))
        self.assertEqual(["acme.test"],[entry["value"] for entry in self.row["profile"]["fields"]["online.domains"]])
        self.assertEqual("",model.set_scalar(self.row,"company.company_name","ACME Corp","manual"))
        self.assertEqual("ACME Corp",self.row["profile"]["fields"]["company.company_name"]["value"])
        self.assertTrue(model.set_scalar(self.row,"company.employee_count","many","manual"))
        self.assertTrue(model.set_scalar(self.row,"online.domains","x.example","manual"))
        self.assertEqual("",model.set_scalar(self.row,"company.company_name","","manual"))
        self.assertNotIn("company.company_name",self.row["profile"]["fields"])
    def test_direct_values(self):
        result=model.add_values(self.row,"element:Wordlist",["/usr/share/wordlists/rockyou.txt","/usr/share/wordlists/rockyou.txt"],"manual")
        self.assertEqual(1,len(result["added"]));self.assertEqual(1,len(result["duplicates"]))
        self.assertIn("Wordlist",self.row["profile"]["element_values"])
        self.assertEqual(1,len(model.add_values(self.row,"element:LPORT",["0"],"manual")["invalid"]))
class RecordTests(_Isolated):
    def test_title_is_required_and_match_merges(self):
        record,created,errors=model.upsert_record(self.row,"hosts",{"host_type":"Server"},"manual")
        self.assertIsNone(record);self.assertEqual("hosts.host_name",errors[0]["path"])
        first=self.host("web01",ipv4_addresses=["10.0.0.5"])
        record,created,errors=model.upsert_record(self.row,"hosts",{"host_name":"ignored","hostnames":["web01.acme.example"]},"nmap",match={"ipv4_addresses":"10.0.0.5"},import_id="i_000000000002")
        self.assertEqual([],errors);self.assertFalse(created);self.assertEqual(first["id"],record["id"])
        self.assertEqual(["web01.acme.example"],[entry["value"] for entry in record["fields"]["hostnames"]])
        self.assertEqual(1,len(self.row["profile"]["records"]["hosts"]))
    def test_refs_must_exist_and_are_cleared_on_remove(self):
        record=self.host()
        model.merge_ports(self.row,[{"port":22,"host_id":record["id"]}],"manual")
        cert,_created,errors=model.upsert_record(self.row,"certificates",{"common_name":"acme","linked_host":record["id"]},"manual")
        self.assertEqual([],errors)
        _record,_created,errors=model.upsert_record(self.row,"certificates",{"common_name":"x","linked_host":"r_000000000000"},"manual")
        self.assertEqual("That record does not exist",errors[0]["message"])
        self.assertTrue(model.remove_record(self.row,"hosts",record["id"]))
        self.assertNotIn("linked_host",self.row["profile"]["records"]["certificates"][0]["fields"])
        self.assertEqual("",self.row["profile"]["ports"][0]["host_id"])
        self.assertFalse(model.remove_record(self.row,"hosts",record["id"]))
class PortTests(_Isolated):
    def test_merge_keeps_manual_fields_and_tracks_status(self):
        result=model.merge_ports(self.row,[{"port":443,"service":"https","product":"nginx","version":"1.24"}],"manual",manual=True)
        port_id=result["added"][0]
        self.assertEqual(["product","service","version"],self.row["profile"]["ports"][0]["manual_fields"])
        result=model.merge_ports(self.row,[{"port":443,"proto":"tcp","service":"http","version":"1.25","status":"filtered"}],"nmap")
        entry=self.row["profile"]["ports"][0]
        self.assertEqual([port_id],result["updated"])
        self.assertEqual(("https","1.24","filtered",["manual","nmap"]),(entry["service"],entry["version"],entry["status"],entry["seen_by"]))
        self.assertEqual(entry["status_changed_at"],entry["last_seen_at"])
        result=model.merge_ports(self.row,[{"port":70000},{"port":22,"protocol":"icmp"},{"port":22,"status":"weird"}],"nmap")
        self.assertEqual(2,len(result["invalid"]));self.assertEqual("unknown",self.row["profile"]["ports"][-1]["status"])
        self.assertTrue(model.merge_ports(self.row,[{"port":23,"status":"weird"}],"manual",manual=True)["invalid"])
        self.assertEqual(2,model.remove_ports(self.row,[entry["id"] for entry in self.row["profile"]["ports"]]))
    def test_ports_are_keyed_by_host(self):
        record=self.host()
        model.merge_ports(self.row,[{"port":22},{"port":22,"host_id":record["id"]}],"nmap")
        self.assertEqual(2,len(self.row["profile"]["ports"]))
        self.assertTrue(model.merge_ports(self.row,[{"port":22,"host_id":"r_ffffffffffff"}],"nmap")["invalid"])
    def test_a_port_seen_again_is_no_longer_stale(self):
        model.merge_ports(self.row,[{"port":22},{"port":80}],"nmap")
        for entry in self.row["profile"]["ports"]:entry.update(stale=True,stale_since="2026-01-01T00:00:00+00:00")
        model.merge_ports(self.row,[{"port":22}],"naabu")
        first,second=self.row["profile"]["ports"]
        self.assertEqual((False,False),("stale" in first,"stale_since" in first))
        self.assertEqual((True,"2026-01-01T00:00:00+00:00"),(second["stale"],second["stale_since"]))
        self.assertEqual(["naabu","nmap"],first["seen_by"])
    def test_a_known_service_or_product_stays_over_unknown_and_weaker_sources(self):
        model.merge_ports(self.row,[{"port":80,"service":"http","product":"Apache httpd","version":"2.4.41"}],"nmap")
        model.merge_ports(self.row,[{"port":80,"service":"https","product":"Apache/2.4.41 (Ubuntu)"}],"httpx")
        entry=self.row["profile"]["ports"][0]
        self.assertEqual(("http","Apache httpd","2.4.41"),(entry["service"],entry["product"],entry["version"]))
        model.merge_ports(self.row,[{"port":80,"service":"unknown","product":"unknown"}],"nmap")
        self.assertEqual(("http","Apache httpd"),(entry["service"],entry["product"]))
        model.merge_ports(self.row,[{"port":80,"service":"http-proxy","product":"nginx"}],"nmap")
        self.assertEqual(("http-proxy","nginx"),(entry["service"],entry["product"]))
        model.merge_ports(self.row,[{"port":8080,"service":"unknown"}],"nmap")
        model.merge_ports(self.row,[{"port":8080,"service":"http","product":"nginx"}],"httpx")
        other=self.row["profile"]["ports"][1]
        self.assertEqual(("http","nginx"),(other["service"],other["product"]))
        model.merge_ports(self.row,[{"port":8443,"service":"https","product":"Caddy"}],"httpx")
        model.merge_ports(self.row,[{"port":8443,"service":"https","product":"caddy/2"}],"httpx")
        self.assertEqual("caddy/2",self.row["profile"]["ports"][2]["product"])
        model.merge_ports(self.row,[{"port":80,"product":"Corrected"}],"ai")
        self.assertEqual("Corrected",entry["product"])
class SourceAndSpeedTests(_Isolated):
    def test_every_importer_source_is_kept(self):
        for source in ("httpx","subfinder","amass","assetfinder","dnsx","naabu","theharvester","crtsh","holehe","nessus","openvas","burp","zap","nikto","testssl","sslscan","netexec","enum4linux","bloodhound","gobuster","feroxbuster","wpscan","secretsdump","potfile","responder","kerbrute"):
            self.assertIn(source,model.SOURCES)
            self.assertEqual(source,model.new_entry("x",source)["source"])
        self.assertEqual("api",model.new_entry("x","no_such_tool")["source"])
    def test_import_counts_hold_stale_ports(self):
        import_id=model.add_import(self.row,"nmap","nmap_xml","scan","operator")
        self.assertEqual({"values":0,"records":0,"ports":0,"skipped":0},self.row["profile"]["imports"][0]["counts"])
        self.assertTrue(model.set_import_counts(self.row,import_id,{"ports":4,"skipped":1}))
        self.assertEqual({"values":0,"records":0,"ports":4,"skipped":1},self.row["profile"]["imports"][0]["counts"])
        self.assertTrue(model.set_import_counts(self.row,import_id,{"ports":4,"stale":2}))
        self.assertEqual({"values":0,"records":0,"ports":4,"skipped":0,"stale":2},self.row["profile"]["imports"][0]["counts"])
    def test_record_lookups_follow_list_changes(self):
        hosts=[self.host("web%02d"%number) for number in range(30)]
        model.upsert_record(self.row,"hosts",{"hostnames":["a.example"]},"manual",record_id=hosts[10]["id"])
        self.assertEqual(["a.example"],[entry["value"] for entry in self.row["profile"]["records"]["hosts"][10]["fields"]["hostnames"]])
        self.assertTrue(model.remove_record(self.row,"hosts",hosts[3]["id"]))
        records=self.row["profile"]["records"]["hosts"]
        del records[0]
        record,created,errors=model.upsert_record(self.row,"hosts",{"hostnames":["b.example"]},"manual",record_id=hosts[20]["id"])
        self.assertEqual([],errors);self.assertFalse(created);self.assertIs(record,records[18])
        self.assertEqual("Record not found",model.upsert_record(self.row,"hosts",{"hostnames":["c.example"]},"manual",record_id=hosts[0]["id"])[2][0]["message"])
        _record,_created,errors=model.upsert_record(self.row,"certificates",{"common_name":"one","linked_host":hosts[3]["id"]},"manual")
        self.assertEqual("That record does not exist",errors[0]["message"])
        _record,_created,errors=model.upsert_record(self.row,"certificates",{"common_name":"two","linked_host":hosts[29]["id"]},"manual")
        self.assertEqual([],errors)
        records.append({"id":"r_00000000abcd","fields":{"host_name":{"id":"v_000000000001","value":"late"}}})
        _record,_created,errors=model.upsert_record(self.row,"certificates",{"common_name":"three","linked_host":"r_00000000abcd"},"manual")
        self.assertEqual([],errors)
        self.assertEqual(29,len(records))
class ClockTests(unittest.TestCase):
    def test_timestamps_always_move_forward_even_on_a_coarse_clock(self):
        stamps=[model._now() for _ in range(2000)]
        self.assertEqual(stamps,sorted(set(stamps)))
        self.assertTrue(all(len(stamp)==len(stamps[0]) for stamp in stamps))
class ElementWriteTests(_Isolated):
    def test_add_element_value_goes_to_the_first_single_feed(self):
        found=model.add_element_value(self.row,"IPv4","10.0.0.5","manual",self.config)
        self.assertEqual("network.ipv4_addresses",found["path"])
        state=resolve.candidates(self.row,["IPv4"],self.config)["ipv4"]
        self.assertEqual(found["candidate_id"],state["candidates"][0]["id"])
        found=model.add_element_value(self.row,"Wordlist","/w.txt","manual",self.config)
        self.assertEqual("element:Wordlist",found["path"])
        with self.assertRaises(ValueError):model.add_element_value(self.row,"LPORT","x","manual",self.config)
    def test_an_old_style_pin_drops_when_the_operator_adds_a_value(self):
        model.add_values(self.row,"network.ipv4_addresses",["10.0.0.5"],"nmap")
        model.legacy_set_value(self.row,"IPv4","10.0.0.5","api",self.config)
        model.project(self.row,self.config)
        self.assertIn("ipv4",self.row["profile"]["defaults"])
        model.add_values(self.row,"network.ipv4_addresses",["10.0.0.9"],"manual")
        model.project(self.row,self.config)
        self.assertNotIn("ipv4",self.row["profile"]["defaults"])
        self.assertEqual("choose",resolve.candidates(self.row,["IPv4"],self.config)["ipv4"]["state"])
    def test_legacy_set_value_pins_and_never_deletes(self):
        model.add_values(self.row,"network.ipv4_addresses",["10.0.0.5","10.0.0.6"],"nmap")
        model.legacy_set_value(self.row,"IPv4","10.0.0.6","api",self.config)
        self.assertEqual("legacy_api",self.row["profile"]["defaults"]["ipv4"]["by"])
        model.project(self.row,self.config)
        self.assertEqual("10.0.0.6",self.row["values"]["IPv4"])
        model.legacy_set_value(self.row,"IPv4","10.0.0.1, 10.0.0.2","api",self.config)
        model.project(self.row,self.config)
        self.assertEqual("10.0.0.1, 10.0.0.2",self.row["values"]["IPv4"])
        self.assertTrue(self.row["profile"]["element_values"]["IPv4"][0]["unchecked"])
        model.legacy_set_value(self.row,"IPv4","","api",self.config)
        self.assertNotIn("ipv4",self.row["profile"]["defaults"])
        self.assertEqual(2,len(self.row["profile"]["fields"]["network.ipv4_addresses"]))
    def test_legacy_write_of_a_user_element(self):
        model.legacy_set_value(self.row,"RHOST","10.0.0.9","api",self.config)
        model.project(self.row,self.config)
        self.assertEqual({"RHOST":"10.0.0.9"},self.row["values"])
class DocumentTests(_Isolated):
    def test_apply_document_keeps_provenance_and_is_atomic(self):
        model.add_values(self.row,"network.ipv4_addresses",["10.0.0.5"],"nmap")
        kept=self.row["profile"]["fields"]["network.ipv4_addresses"][0]
        errors=model.apply_document(self.row,{"fields":{"network.ipv4_addresses":[{"id":kept["id"],"value":"10.0.0.5"},"10.0.0.7"],"company.company_name":"ACME"}})
        self.assertEqual([],errors)
        stored=self.row["profile"]["fields"]["network.ipv4_addresses"]
        self.assertEqual((kept["id"],"nmap"),(stored[0]["id"],stored[0]["source"]))
        self.assertEqual("manual",stored[1]["source"])
        before=json.dumps(self.row)
        errors=model.apply_document(self.row,{"fields":{"network.ipv4_addresses":["nope"],"company.company_name":"x"}})
        self.assertEqual([{"path":"network.ipv4_addresses","record_id":"","index":0,"message":"Not a valid IPv4 address"}],errors)
        self.assertEqual(before,json.dumps(self.row))
        self.assertTrue(model.apply_document(self.row,{"fields":{"nowhere.field":"x"}}))
    def test_records_in_a_document_can_reference_each_other(self):
        errors=model.apply_document(self.row,{"records":{"departments":[{"id":"r_aaaaaaaaaaaa","fields":{"department_name":"IT"}}],"employees":[{"fields":{"full_name":"Alice","department":"r_aaaaaaaaaaaa","work_emails":["alice@acme.example"]}}]}})
        self.assertEqual([],errors)
        employee=self.row["profile"]["records"]["employees"][0]
        self.assertEqual("r_aaaaaaaaaaaa",employee["fields"]["department"]["value"])
        errors=model.apply_document(self.row,{"records":{"departments":[]}})
        self.assertEqual([],errors)
        self.assertNotIn("department",self.row["profile"]["records"]["employees"][0]["fields"])
    def test_masked_secret_entries_keep_the_stored_value(self):
        model.add_values(self.row,"element:Password",["Winter2024!"],"manual")
        entry=self.row["profile"]["element_values"]["Password"][0]
        masked=model.mask_secret_values(json.loads(json.dumps(self.row)),self.config)
        sent=masked["profile"]["element_values"]
        self.assertEqual(model.MASK,sent["Password"][0]["value"])
        self.assertEqual([],model.apply_document(self.row,{"element_values":sent}))
        self.assertEqual(("Winter2024!",entry["id"]),(self.row["profile"]["element_values"]["Password"][0]["value"],self.row["profile"]["element_values"]["Password"][0]["id"]))
    def test_ports_extra_defaults_and_dates(self):
        errors=model.apply_document(self.row,{"ports":[{"port":22,"service":"ssh"},{"port":22}],"extra":[{"label":"Floor","value":"3"}],"fields":{"scope.start_date":"2026-02-01","scope.end_date":"2026-01-01"}})
        self.assertEqual({"ports","scope.end_date"},{error["path"] for error in errors})
        self.assertEqual([],model.apply_document(self.row,{"ports":[{"port":22,"service":"ssh"}],"extra":[{"label":"Floor","value":"3"}],"defaults":{"Ports":{"ids":["p_x"]}}}))
        self.assertRegex(self.row["profile"]["extra"][0]["id"],r"^x_")
        model.project(self.row,self.config)
        self.assertNotIn("ports",self.row["profile"]["defaults"])
    def test_saved_documents_keep_or_clear_the_stale_mark(self):
        model.merge_ports(self.row,[{"port":22},{"port":80},{"port":443}],"nmap")
        for entry in self.row["profile"]["ports"]:entry.update(stale=True,stale_since="2026-01-01T00:00:00+00:00")
        ports=[dict(entry) for entry in self.row["profile"]["ports"]]
        ports[0].pop("stale");ports[0].pop("stale_since");ports[1]["stale"]=False
        self.assertEqual([],model.apply_document(self.row,{"ports":ports+[{"port":8080,"stale":True,"stale_since":"2026-02-02T00:00:00+00:00"}]}))
        saved=self.row["profile"]["ports"]
        self.assertEqual([(True,"2026-01-01T00:00:00+00:00"),(False,""),(True,"2026-01-01T00:00:00+00:00"),(True,"2026-02-02T00:00:00+00:00")],[(bool(entry.get("stale")),entry.get("stale_since","")) for entry in saved])
        self.assertNotIn("stale_since",saved[1])
class ProjectionTests(_Isolated):
    def test_values_and_services(self):
        model.add_values(self.row,"network.ipv4_addresses",["10.0.0.5","10.0.0.6"],"manual")
        model.add_values(self.row,"network.ipv4_ranges",["10.0.0.0/24","10.0.1.0/24"],"manual")
        model.merge_ports(self.row,[{"port":443,"service":"https","product":"nginx","version":"1.24"},{"port":22,"status":"closed"},{"port":80}],"nmap")
        model.project(self.row,self.config)
        self.assertEqual("10.0.0.5",self.row["values"]["IPv4"])
        self.assertEqual("10.0.0.0/24 10.0.1.0/24",self.row["values"]["CIDR"])
        self.assertEqual("80,443",self.row["values"]["Ports"])
        self.assertEqual([{"port":443,"proto":"tcp","service":"https","version":"nginx 1.24"},{"port":80,"proto":"tcp","service":"","version":""}],self.row["services"])
        model.set_default(self.row,"IPv4",[resolve.candidates(self.row,["IPv4"],self.config)["ipv4"]["candidates"][1]["id"]])
        model.project(self.row,self.config)
        self.assertEqual("10.0.0.6",self.row["values"]["IPv4"])
    def test_a_migration_pin_drops_when_a_new_value_arrives(self):
        model.add_values(self.row,"element:IPv4",["10.0.0.5"],"migrated")
        state=resolve.candidates(self.row,["IPv4"],self.config)["ipv4"]
        self.row["profile"]["defaults"]["ipv4"]={"ids":[state["candidates"][0]["id"]],"by":"migration","at":"2000-01-01T00:00:00+00:00"}
        model.project(self.row,self.config)
        self.assertIn("ipv4",self.row["profile"]["defaults"])
        model.add_values(self.row,"network.ipv4_addresses",["10.0.0.9"],"manual")
        model.project(self.row,self.config)
        self.assertNotIn("ipv4",self.row["profile"]["defaults"])
    def test_summary_validation_and_size(self):
        model.add_values(self.row,"online.domains",["acme.example"],"manual")
        self.host()
        model.merge_ports(self.row,[{"port":22}],"nmap")
        found=model.summary(self.row,self.config)
        self.assertEqual({"hosts":1,"ports_open":1,"employees":0,"domains":1,"applications":0,"findings":0,"values":2},found["counts"])
        self.assertEqual({"ipv4":"","domain":"acme.example","url":""},found["headline"])
        self.assertEqual([],model.validate_row(self.row))
        self.assertTrue(model.validate_row({"id":"x","name":"y","schema":1}))
        self.row["profile"]["fields"]["overview.notes"]={"value":"x"*(model.PROFILE_BYTES_MAX+10)}
        self.assertIn("fields",model.check_size(self.row))
        import_id=model.add_import(self.row,"nmap","nmap_xml","scan.xml","operator")
        self.assertRegex(import_id,r"^i_[0-9a-f]{12}$")
        for _index in range(model.IMPORTS_MAX+5):model.add_import(self.row,"nmap","nmap_xml","scan.xml","operator")
        self.assertEqual(model.IMPORTS_MAX,len(self.row["profile"]["imports"]))
        self.assertTrue(model.set_import_counts(self.row,self.row["profile"]["imports"][-1]["id"],{"values":3}))
if __name__=="__main__":unittest.main()
