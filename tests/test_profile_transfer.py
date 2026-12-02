import csv,json,os,sqlite3,unittest
from _isolate import IsolatedData
from Cores import common_db,recycle_bin
from Cores.Services import settings_service,targets_service
from Cores.Services.profiles import element_config,model,transfer
def values_of(stored):return [entry["value"] for entry in (stored if isinstance(stored,list) else [stored])]
class _Isolated(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        con=sqlite3.connect(common_db.db_path());common_db.ensure_schema(con);con.close()
        store=targets_service.Store()
        ok,message,row=store.create_profile_target("ACME","organization",{"fields":{"network.ipv4_addresses":["10.0.0.5"],"company.company_name":"ACME Corp"},"records":{"hosts":[{"id":"r_000000000001","fields":{"host_name":"web01","ipv4_addresses":["10.0.0.5"]}}]},"ports":[{"port":22,"protocol":"tcp","status":"open","host_id":"r_000000000001"}],"element_values":{"Password":["hunter2"],"RHOST":["10.0.0.5"]}},"in_progress")
        self.assertTrue(ok,message)
        self.target_id=row["id"]
    def tearDown(self):self.iso.stop()
    def store(self):return targets_service.Store()
    def row(self,target_id=None):return self.store().get_target(target_id or self.target_id)
    def write(self,name,data):
        folder=os.path.join(self.dir,"files");os.makedirs(folder,exist_ok=True)
        path=os.path.join(folder,name)
        with open(path,"w",encoding="utf-8",newline="") as handle:handle.write(data if isinstance(data,str) else json.dumps(data))
        return path
    def exported(self,**options):
        return json.loads(transfer.json_text(transfer.export_rows(self.store()),None,**options))
class ExportTests(_Isolated):
    def test_document_shape_leaves_out_state_and_secrets(self):
        element_config.set_element("RHOST",{"value_type":"ipv4","choices":["10.0.0.9"]})
        document=self.exported()
        self.assertEqual(("loya-profiles",2,1),(document["format"],document["version"],len(document["profiles"])))
        profile=document["profiles"][0]
        self.assertEqual({"id","name","kind","engagement_status","created","updated","profile"},set(profile))
        self.assertEqual(("organization","in_progress"),(profile["kind"],profile["engagement_status"]))
        self.assertNotIn("Password",profile["profile"]["element_values"])
        self.assertEqual(["10.0.0.5"],values_of(profile["profile"]["element_values"]["RHOST"]))
        rhost=next(item for item in document["elements"] if item["name"]=="RHOST")
        self.assertEqual(("ipv4",["10.0.0.9"]),(rhost["value_type"],rhost["choices"]))
        self.assertEqual(["hunter2"],values_of(self.exported(include_secret_values=True)["profiles"][0]["profile"]["element_values"]["Password"]))
        self.assertEqual([],self.exported(include_element_config=False)["elements"])
    def test_csv_is_a_flat_summary(self):
        rows=list(csv.reader(transfer.csv_text(transfer.export_rows(self.store())).splitlines()))
        self.assertEqual(["name","kind","engagement_status"],rows[0][:3])
        self.assertIn("IPv4",rows[0])
        self.assertEqual("10.0.0.5",rows[1][rows[0].index("IPv4")])
    def test_csv_leaves_out_secret_columns_unless_asked(self):
        hidden=list(csv.reader(transfer.csv_text(transfer.export_rows(self.store())).splitlines()))
        self.assertNotIn("Password",hidden[0])
        self.assertNotIn("hunter2",sum(hidden,[]))
        shown=list(csv.reader(transfer.csv_text(transfer.export_rows(self.store()),True).splitlines()))
        self.assertEqual("hunter2",shown[1][shown[0].index("Password")])
        path=os.path.join(self.dir,"out.csv")
        transfer.export_file(path,transfer.export_rows(self.store()),{"format":"csv"})
        with open(path,encoding="utf-8-sig") as handle:self.assertNotIn("hunter2",handle.read())
        transfer.export_file(path,transfer.export_rows(self.store()),{"format":"csv","include_secret_values":True})
        with open(path,encoding="utf-8-sig") as handle:self.assertIn("hunter2",handle.read())
    def test_csv_cells_that_look_like_formulas_are_quoted_and_read_back(self):
        text=transfer.csv_text([{"name":"=cmd|' /C calc'!A0","kind":"host","values":{"Note_X":"@SUM(1)","Flag_X":"-p 22","Tab_X":"	x","Plain_X":"a-b"}}])
        rows=list(csv.reader(text.splitlines()))
        cells=dict(zip(rows[0],rows[1]))
        self.assertEqual(("'=cmd|' /C calc'!A0","'@SUM(1)","'-p 22","a-b"),(cells["name"],cells["Note_X"],cells["Flag_X"],cells["Plain_X"]))
        parsed=transfer.parse_text(text,True)["rows"][0]
        self.assertEqual(("=cmd|' /C calc'!A0","@SUM(1)","-p 22","a-b"),(parsed["name"],parsed["values"]["Note_X"],parsed["values"]["Flag_X"],parsed["values"]["Plain_X"]))
    def test_the_pin_gate(self):
        from unittest import mock
        from Cores.Services import security_service
        with mock.patch.object(common_db,"encryption_configured",return_value=False):self.assertEqual((True,""),transfer.export_allowed(None))
        with mock.patch.object(common_db,"encryption_configured",return_value=True),mock.patch.object(security_service,"verify_pin",side_effect=lambda pin:pin=="246810"),mock.patch.object(security_service,"log_audit_event") as audit:
            self.assertFalse(transfer.export_allowed(None)[0])
            self.assertFalse(transfer.export_allowed("1111")[0])
            self.assertTrue(transfer.export_allowed("246810")[0])
            transfer.audit_export(3,"json")
            self.assertIn("profiles export",audit.call_args_list[-1].args[1])
class ImportTests(_Isolated):
    def preview(self,data,name="profiles.json"):return transfer.preview_file(self.write(name,data),self.store())
    def test_round_trip_into_a_new_workspace_row_keeps_provenance(self):
        document=self.exported()
        document["profiles"][0]["id"]="0123456789abcdef";document["profiles"][0]["name"]="ACME copy"
        plan=self.preview(document)
        self.assertEqual((1,0),(len(plan["new"]),len(plan["dups"])))
        self.assertEqual({"sections":4,"values":5,"hosts":1,"ports":1,"employees":0,"records":1},plan["new"][0]["counts"])
        self.assertEqual("",plan["new"][0]["match"])
        result=transfer.apply(plan["plan_id"],{},self.store())
        self.assertEqual(1,result["added"])
        row=self.row("0123456789abcdef")
        original=self.row()
        self.assertEqual(original["profile"]["fields"]["network.ipv4_addresses"][0]["id"],row["profile"]["fields"]["network.ipv4_addresses"][0]["id"])
        self.assertEqual("manual",row["profile"]["fields"]["network.ipv4_addresses"][0]["source"])
        self.assertEqual("r_000000000001",row["profile"]["ports"][0]["host_id"])
        self.assertEqual(("import","loya-profiles","profiles.json"),(row["profile"]["imports"][-1]["source"],row["profile"]["imports"][-1]["format"],row["profile"]["imports"][-1]["label"]))
        self.assertEqual(("not_used",1),(row["status"],row["revision"]))
        with self.assertRaises(ValueError):transfer.apply(plan["plan_id"],{},self.store())
    def test_merge_unions_values_matches_records_and_remaps_refs(self):
        document=self.exported()
        incoming=document["profiles"][0]["profile"]
        incoming["fields"]["network.ipv4_addresses"].append({"id":"v_00000000000a","value":"10.0.0.6","source":"nmap","seen_by":["nmap"]})
        incoming["records"]["hosts"][0]["id"]="r_0000000000ff"
        incoming["records"]["hosts"][0]["fields"]["hostnames"]=[{"id":"v_00000000000b","value":"web01.acme.example"}]
        incoming["ports"]=[{"id":"p_00000000000c","port":443,"protocol":"tcp","status":"open","host_id":"r_0000000000ff","service":"https"}]
        plan=self.preview(document)
        self.assertEqual("id",plan["dups"][0]["match"])
        self.assertEqual((4,1,1,False),(plan["dups"][0]["existing"]["counts"]["sections"],plan["dups"][0]["existing"]["counts"]["hosts"],plan["dups"][0]["incoming"]["counts"]["ports"],plan["dups"][0]["existing"]["archived"]))
        self.assertEqual(6,plan["dups"][0]["existing"]["counts"]["values"])
        result=transfer.apply(plan["plan_id"],{plan["dups"][0]["index"]:"Merge"},self.store())
        self.assertEqual(1,result["merged"])
        profile=self.row()["profile"]
        self.assertEqual(["10.0.0.5","10.0.0.6"],values_of(profile["fields"]["network.ipv4_addresses"]))
        self.assertIn("import",profile["fields"]["network.ipv4_addresses"][0]["seen_by"])
        self.assertEqual(1,len(profile["records"]["hosts"]))
        self.assertEqual(["web01.acme.example"],values_of(profile["records"]["hosts"][0]["fields"]["hostnames"]))
        self.assertEqual({("r_000000000001",22),("r_000000000001",443)},{(entry["host_id"],entry["port"]) for entry in profile["ports"]})
        self.assertEqual(["hunter2"],values_of(profile["element_values"]["Password"]))
    def test_merge_keeps_pins_on_records_whose_ids_change(self):
        from Cores.Services.profiles import resolve,values
        document=self.exported()
        incoming=document["profiles"][0]["profile"]
        incoming["records"]["hosts"][0]["id"]="r_0000000000ff"
        incoming["records"]["hosts"][0]["fields"]["hostnames"]=[{"id":"v_00000000000b","value":"web01.acme.example"},{"id":"v_00000000000d","value":"www.acme.example"}]
        incoming["ports"]=[{"id":"p_00000000000c","port":443,"protocol":"tcp","status":"open","host_id":"r_0000000000ff","service":"https"}]
        pinned=resolve.candidate_id("record","hosts.hostnames","r_0000000000ff",values.dedupe_key("hostname","www.acme.example"))
        incoming["defaults"]={"host":{"ids":[pinned],"by":"user","at":"2026-01-01T00:00:00+00:00"},"port":{"ids":["p_00000000000c"],"by":"user","at":"2026-01-01T00:00:00+00:00"},"ghost":{"ids":["c_000000000000"],"by":"user","at":"2026-01-01T00:00:00+00:00"}}
        plan=self.preview(document)
        transfer.apply(plan["plan_id"],{plan["dups"][0]["index"]:"Merge"},self.store())
        row=self.row()
        expected=resolve.candidate_id("record","hosts.hostnames","r_000000000001",values.dedupe_key("hostname","www.acme.example"))
        self.assertEqual([expected],row["profile"]["defaults"]["host"]["ids"])
        self.assertEqual("user",row["profile"]["defaults"]["host"]["by"])
        port_id=next(entry["id"] for entry in row["profile"]["ports"] if entry["port"]==443)
        self.assertEqual([port_id],row["profile"]["defaults"]["port"]["ids"])
        self.assertNotIn("ghost",row["profile"]["defaults"])
        state=resolve.candidates(row,["Host"])["host"]
        self.assertEqual(("default",[expected]),(state["state"],state["default_ids"]))
    def test_replace_sends_the_old_profile_to_the_recycle_bin(self):
        document=self.exported()
        document["profiles"][0]["profile"]["fields"]={"online.domains":[{"id":"v_00000000000d","value":"acme.example"}]}
        document["profiles"][0]["kind"]="host"
        plan=self.preview(document)
        revision=self.row()["revision"]
        result=transfer.apply(plan["plan_id"],{str(plan["dups"][0]["index"]):"Replace"},self.store())
        self.assertEqual(1,result["replaced"])
        row=self.row()
        self.assertEqual((["online.domains"],"host",revision+1),(list(row["profile"]["fields"]),row["kind"],row["revision"]))
        entries=recycle_bin.list_entries(entity_type="target")
        self.assertEqual(1,len(entries))
        self.assertEqual(("Profiles import",self.target_id),(entries[0]["source"],entries[0]["entity_key"]))
        self.assertIn("network.ipv4_addresses",entries[0]["payload"]["target"]["profile"]["fields"])
    def test_replace_keeps_secret_values_the_file_leaves_out_and_the_old_row_can_be_restored(self):
        document=self.exported()
        self.assertNotIn("Password",document["profiles"][0]["profile"]["element_values"])
        document["profiles"][0]["profile"]["fields"]={"online.domains":[{"id":"v_00000000000d","value":"acme.example"}]}
        plan=self.preview(document)
        result=transfer.apply(plan["plan_id"],{plan["dups"][0]["index"]:"Replace"},self.store())
        self.assertEqual(1,result["replaced"])
        row=self.row()
        self.assertEqual(["hunter2"],values_of(row["profile"]["element_values"]["Password"]))
        self.assertEqual(["ACME"],result["secrets_kept"])
        self.assertTrue(any("Password" in warning for warning in result["warnings"]))
        entries=recycle_bin.list_entries(entity_type="target")
        self.assertEqual(1,len(entries))
        self.assertEqual("ACME (before import)",entries[0]["payload"]["target"]["name"])
        ok,message=recycle_bin.restore_entry(entries[0]["id"])
        self.assertTrue(ok,message)
        restored=next(item for item in self.store().targets if item["name"]=="ACME (before import)")
        self.assertNotEqual(self.target_id,restored["id"])
        self.assertIn("network.ipv4_addresses",restored["profile"]["fields"])
        self.assertEqual("ACME",self.row()["name"])
    def test_replace_with_secret_values_in_the_file_uses_the_file(self):
        document=self.exported(include_secret_values=True)
        document["profiles"][0]["profile"]["element_values"]["Password"]=[{"id":"v_000000000010","value":"swordfish"}]
        plan=self.preview(document)
        result=transfer.apply(plan["plan_id"],{0:"Replace"},self.store())
        self.assertEqual([],result["secrets_kept"])
        self.assertEqual(["swordfish"],values_of(self.row()["profile"]["element_values"]["Password"]))
    def test_a_failed_import_leaves_the_store_as_it_was(self):
        from unittest import mock
        store=self.store()
        ok,message,beta=store.create_profile_target("Beta","host",{"fields":{"network.ipv4_addresses":["10.0.0.9"]}})
        self.assertTrue(ok,message)
        document=self.exported()
        document["profiles"].insert(0,{"name":"Fresh","kind":"host","profile":{"fields":{"network.ipv4_addresses":[{"id":"v_000000000011","value":"10.0.0.20"}]}}})
        for item in document["profiles"][1:]:item["profile"]["fields"]={"online.domains":[{"id":"v_000000000012","value":"replaced.example"}]}
        store=self.store()
        plan=transfer.preview_file(self.write("profiles.json",document),store)
        before_rows=json.loads(json.dumps(store.targets))
        before_snapshots=json.loads(json.dumps(store._snapshots))
        real_put=recycle_bin.put_entry
        calls=[]
        def failing_put(*args,**kwargs):
            calls.append(args)
            return real_put(*args,**kwargs) if len(calls)==1 else (False,"disk full")
        with mock.patch.object(recycle_bin,"put_entry",side_effect=failing_put):
            with self.assertRaises(ValueError):transfer.apply(plan["plan_id"],{dup["index"]:"Replace" for dup in plan["dups"]},store)
        self.assertEqual(2,len(calls))
        self.assertEqual(before_rows,json.loads(json.dumps(store.targets)))
        self.assertEqual(before_snapshots,json.loads(json.dumps(store._snapshots)))
        self.assertEqual([],recycle_bin.list_entries(entity_type="target"))
        self.assertEqual(sorted(["ACME","Beta"]),sorted(row["name"] for row in self.store().targets))
    def test_a_failed_save_leaves_the_store_as_it_was(self):
        from unittest import mock
        document=self.exported()
        document["profiles"][0]["profile"]["fields"]={"online.domains":[{"id":"v_000000000013","value":"replaced.example"}]}
        store=self.store()
        plan=transfer.preview_file(self.write("profiles.json",document),store)
        before_rows=json.loads(json.dumps(store.targets))
        with mock.patch.object(store,"save_targets",return_value=False):
            with self.assertRaises(ValueError):transfer.apply(plan["plan_id"],{0:"Replace"},store)
        self.assertEqual(before_rows,json.loads(json.dumps(store.targets)))
        self.assertEqual([],recycle_bin.list_entries(entity_type="target"))
    def test_copy_skip_and_overwrite_alias(self):
        document=self.exported()
        plan=self.preview(document)
        result=transfer.apply(plan["plan_id"],{0:"Copy"},self.store())
        self.assertEqual(1,result["copied"])
        names=sorted(row["name"] for row in self.store().targets)
        self.assertEqual(["ACME","ACME (imported)"],names)
        copy_row=next(row for row in self.store().targets if row["name"]=="ACME (imported)")
        self.assertNotEqual(self.target_id,copy_row["id"])
        plan=self.preview(document)
        self.assertEqual(1,transfer.apply(plan["plan_id"],{0:"Skip"},self.store())["skipped"])
        self.assertEqual("Replace",transfer._decision("Overwrite"))
    def test_old_exports_upgrade(self):
        rows=[{"id":"aaaaaaaaaaaaaaaa","name":"Old box","status":"live","values":{"IPv4":"10.9.9.9","Ports":"22,80","RHOST":"10.9.9.9"},"services":[{"port":22,"proto":"tcp","service":"ssh","version":"OpenSSH"}]}]
        plan=self.preview(rows)
        self.assertEqual(("targets",1),(plan["format"],len(plan["new"])))
        transfer.apply(plan["plan_id"],{},self.store())
        row=self.row("aaaaaaaaaaaaaaaa")
        self.assertEqual(("10.9.9.9","22,80","not_used"),(row["values"]["IPv4"],row["values"]["Ports"],row["status"]))
        self.assertEqual("ssh",next(entry for entry in row["profile"]["ports"] if entry["port"]==22)["service"])
        text="name,status,IPv4,values_json\nCsv box,live,10.8.8.8,\"{\"\"Domain\"\":\"\"acme.example\"\"}\"\n"
        plan=self.preview(text,"targets.csv")
        self.assertEqual(("csv","Csv box"),(plan["format"],plan["new"][0]["name"]))
        transfer.apply(plan["plan_id"],{},self.store())
        row=next(item for item in self.store().targets if item["name"]=="Csv box")
        self.assertEqual(("10.8.8.8","acme.example"),(row["values"]["IPv4"],row["values"]["Domain"]))
    def test_invalid_values_and_masked_entries_are_left_out(self):
        document=self.exported(include_secret_values=True)
        document["profiles"][0]["id"]="bbbbbbbbbbbbbbbb";document["profiles"][0]["name"]="Other"
        profile=document["profiles"][0]["profile"]
        profile["fields"]["network.ipv4_addresses"].append({"id":"v_00000000000e","value":"999.1.1.1"})
        profile["element_values"]["Password"]=[{"id":"v_00000000000f","value":model.MASK,"masked":True}]
        profile["records"]["hosts"].append({"id":"r_000000000002","fields":{"ipv4_addresses":["10.0.0.7"]}})
        plan=self.preview(document)
        self.assertTrue(plan["warnings"])
        transfer.apply(plan["plan_id"],{},self.store())
        row=self.row("bbbbbbbbbbbbbbbb")
        self.assertEqual(["10.0.0.5"],values_of(row["profile"]["fields"]["network.ipv4_addresses"]))
        self.assertNotIn("Password",row["profile"]["element_values"])
        self.assertEqual(1,len(row["profile"]["records"]["hosts"]))
    def test_element_config_is_added_but_existing_settings_stay(self):
        element_config.set_element("Wordlist",{"choices":["/a.txt"]})
        document=self.exported()
        document["profiles"]=[]
        document["elements"]=[{"name":"Target_IP","value_type":"ipv4","multi":True,"multi_mode":"join","separator":",","choices":["10.1.1.1"],"feeds":["network.ipv4_addresses"]},{"name":"Wordlist","builtin_id":"wordlist","value_type":"text","multi":True,"choices":["/a.txt","/b.txt"]}]
        document["port_statuses"]=[{"id":"tested","label":"Tested"}]
        plan=self.preview(document)
        self.assertEqual({"new":["Target_IP"],"changed":["Wordlist"]},plan["elements"])
        result=transfer.apply(plan["plan_id"],{},self.store())
        self.assertEqual(["Target_IP"],result["elements_added"])
        target=element_config.element("Target_IP")
        self.assertEqual(("ipv4",True,",",["network.ipv4_addresses"]),(target["value_type"],target["multi"],target["separator"],target["feeds"]))
        self.assertIn("Target_IP",self.store().values)
        wordlist=element_config.element("Wordlist")
        self.assertEqual((False,["/a.txt","/b.txt"]),(wordlist["multi"],[choice["value"] for choice in wordlist["choices"]]))
        self.assertIn("tested",[status["id"] for status in element_config.port_statuses()])
    def test_bad_files(self):
        with self.assertRaises(ValueError):self.preview("not json")
        with self.assertRaises(ValueError):self.preview({"hello":"world"})
class CountTests(unittest.TestCase):
    def test_filled_sections_count_fields_records_and_ports_once(self):
        profile={"fields":{"network.ipv4_addresses":[{"id":"v_1","value":"10.0.0.5"}],"network.cidr_ranges":[],"online.domains":[{"id":"v_2","value":"acme.example"}]},"records":{"employees":[{"id":"r_1","fields":{}},{"id":"r_2","fields":{}}],"hosts":[]},"ports":[{"port":22}],"element_values":{}}
        self.assertEqual(4,transfer.filled_sections(profile))
        counts=transfer.profile_counts(profile)
        self.assertEqual((4,2,0,1,2),(counts["sections"],counts["values"],counts["hosts"],counts["ports"],counts["employees"]))
        self.assertEqual(0,transfer.profile_counts({})["sections"])
class SettingsDelegationTests(_Isolated):
    def test_targets_class_uses_transfer(self):
        path=os.path.join(self.dir,"out.json")
        settings_service.Targets().export_json(path,settings_service.Targets().load())
        with open(path,encoding="utf-8") as handle:self.assertEqual("loya-profiles",json.load(handle)["format"])
        plan=settings_service.Targets().preview(path)
        self.assertEqual(1,len(plan["dups"]))
    def test_target_values_import_carries_element_settings(self):
        tv=settings_service.TargetValues()
        path=self.write("values.json",{"Target_IP":{"priority":3,"value_type":"ipv4","multi":"true","separator":"\\n","choices":["10.1.1.1"],"feeds":["network.ipv4_addresses"]}})
        incoming=tv.parse_json(path)
        self.assertEqual("\n",incoming["Target_IP"]["config"]["separator"])
        base=tv.load()
        tv.apply_plan(base,tv.build_plan(incoming,base),{})
        self.assertTrue(tv.save(base))
        self.assertEqual([],tv.config_errors)
        target=element_config.element("Target_IP")
        self.assertEqual(("ipv4",True,"\n",["10.1.1.1"]),(target["value_type"],target["multi"],target["separator"],[choice["value"] for choice in target["choices"]]))
        out=os.path.join(self.dir,"values_out.json")
        tv.export_json(out,tv.load())
        with open(out,encoding="utf-8") as handle:self.assertEqual("ipv4",json.load(handle)["Target_IP"]["value_type"])
        csv_path=self.write("values.csv","key,priority,value_type,choices\nShare_Name,1,text,a|b\n")
        self.assertEqual({"value_type":"text","choices":["a","b"]},tv.parse_csv(csv_path)["Share_Name"]["config"])
if __name__=="__main__":unittest.main()
