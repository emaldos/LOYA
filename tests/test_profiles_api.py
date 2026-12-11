import base64,json,os,sqlite3,unittest
from unittest import mock
from _isolate import ROOT,IsolatedData
from _osint_fixture import allow_osint
from Cores import common_db
from Cores.Bridge import api
from Cores.Bridge import profiles_api
from Cores.Services import security_service,targets_service
from Cores.Services.profiles import element_config,model,transfer
def values_of(stored):return [entry["value"] for entry in (stored if isinstance(stored,list) else [stored])]
def errors_of(error):
    message=str(error.exception)
    return json.loads(message[message.index("errors:")+7:])
class _Isolated(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        con=sqlite3.connect(common_db.db_path());common_db.ensure_schema(con);con.close()
        self.api=profiles_api.ProfilesAPI()
        self.view=self.api.create({"name":"ACME","kind":"host","engagement_status":"in_progress","document":None})
        self.target_id=self.view["id"]
    def tearDown(self):self.iso.stop()
    def stage(self,name,text):return api._stage_upload(name,base64.b64encode(text.encode()).decode())
class ProfileTests(_Isolated):
    def test_create_get_and_the_view_shape(self):
        view=self.api.get(self.target_id)
        self.assertEqual({"id","name","kind","status","engagement_status","archived","created","updated","revision","workspace_id","document","elements","counts","headline"},set(view))
        self.assertEqual(("ACME","host","in_progress",1),(view["name"],view["kind"],view["engagement_status"],view["revision"]))
        self.assertEqual(set(model.empty_profile()),set(view["document"]))
        self.assertIn("IPv4",[element["name"] for element in view["elements"]])
        self.assertEqual(["ACME"],[summary["name"] for summary in self.api.list()])
        self.assertIn("ipv4",self.api.list()[0]["headline"])
        self.assertTrue(self.api.catalog()["sections"])
        with self.assertRaises(ValueError) as error:self.api.create({"name":"acme"})
        self.assertEqual("name",errors_of(error)[0]["path"])
        with self.assertRaises(ValueError) as error:self.api.get("nope")
        self.assertIn("active workspace",str(error.exception))
    def test_save_conflict_and_field_errors(self):
        document=self.view["document"]
        document["fields"]["network.ipv4_addresses"]=[{"value":"10.0.0.5"}]
        saved=self.api.save(self.target_id,{"name":"ACME","kind":"network","document":document},1)
        self.assertEqual((2,"network"),(saved["revision"],saved["kind"]))
        with self.assertRaises(ValueError) as error:self.api.save(self.target_id,{"document":document},1)
        self.assertTrue(str(error.exception).startswith("conflict:"))
        document=saved["document"]
        document["fields"]["network.ipv4_addresses"].append({"value":"999.0.0.1"})
        with self.assertRaises(ValueError) as error:self.api.save(self.target_id,{"document":document},2)
        self.assertEqual(("network.ipv4_addresses",1),(errors_of(error)[0]["path"],errors_of(error)[0]["index"]))
    def test_values_records_ports_and_defaults(self):
        result=self.api.add_values(self.target_id,"network.ipv4_addresses",["10.0.0.5","10.0.0.6","x"],"")
        self.assertEqual((2,1,2),(len(result["added"]),len(result["invalid"]),result["profile"]["revision"]))
        revision=result["profile"]["revision"]
        self.assertEqual(revision,self.api.add_values(self.target_id,"network.ipv4_addresses",["bad"])["profile"]["revision"])
        view=self.api.remove_values(self.target_id,"network.ipv4_addresses",[result["added"][1]["id"]])
        self.assertEqual(["10.0.0.5"],values_of(view["document"]["fields"]["network.ipv4_addresses"]))
        view=self.api.upsert_record(self.target_id,"hosts",{"host_name":"web01","ipv4_addresses":["10.0.0.7"]})
        host=view["document"]["records"]["hosts"][0]
        with self.assertRaises(ValueError) as error:self.api.upsert_record(self.target_id,"hosts",{"ipv4_addresses":["10.0.0.8"]})
        self.assertIn("errors:",str(error.exception))
        view=self.api.merge_ports(self.target_id,[{"port":443,"protocol":"tcp","status":"open","service":"https","host_id":host["id"]},{"port":22}])
        self.assertEqual(2,len(view["document"]["ports"]))
        with self.assertRaises(ValueError):self.api.merge_ports(self.target_id,[{"port":70000}])
        ipv4=next(element for element in view["elements"] if element["name"]=="IPv4")
        self.assertEqual(2,ipv4["candidate_count"])
        candidates=self.api.run_candidates(["nmap {IPv4}"],self.target_id)["elements"][0]["candidates"]
        view=self.api.set_default(self.target_id,"IPv4",[candidates[1]["id"]])
        self.assertEqual([candidates[1]["id"]],next(element for element in view["elements"] if element["name"]=="IPv4")["default_ids"])
        self.assertEqual("10.0.0.7",self.api.get(self.target_id)["headline"]["ipv4"])
        view=self.api.remove_ports(self.target_id,[entry["id"] for entry in view["document"]["ports"]])
        self.assertEqual([],view["document"]["ports"])
        view=self.api.remove_record(self.target_id,"hosts",host["id"])
        self.assertNotIn("hosts",view["document"]["records"])
        with self.assertRaises(ValueError):self.api.remove_record(self.target_id,"hosts",host["id"])
    def test_secret_values_are_masked_and_revealed_on_request(self):
        result=self.api.add_values(self.target_id,"element:Password",["hunter2"])
        self.assertEqual(model.MASK,result["added"][0]["value"])
        entry=result["profile"]["document"]["element_values"]["Password"][0]
        self.assertEqual((model.MASK,True),(entry["value"],entry["masked"]))
        self.assertEqual("hunter2",self.api.reveal_value(self.target_id,"password",entry["id"]))
        document=result["profile"]["document"]
        saved=self.api.save(self.target_id,{"document":document},result["profile"]["revision"])
        self.assertEqual("hunter2",self.api.reveal_value(self.target_id,"Password",saved["document"]["element_values"]["Password"][0]["id"]))
        with self.assertRaises(ValueError):self.api.reveal_value(self.target_id,"Password","v_000000000000")
    def test_live_engagement_and_delete(self):
        self.assertEqual("live",self.api.set_live(self.target_id)[0]["status"])
        self.assertEqual("compromised",self.api.set_engagement_status(self.target_id,"compromised")[0]["engagement_status"])
        self.assertTrue(self.api.delete(self.target_id))
        self.assertEqual([],self.api.list())
class RunTests(_Isolated):
    def test_run_candidates_and_new_values(self):
        self.api.add_values(self.target_id,"network.ipv4_addresses",["10.0.0.5","10.0.0.6"])
        result=self.api.run_candidates(["nmap {IPv4} -p {LPORT}"],self.target_id)
        self.assertEqual({"profile","profiles","names","elements","needs_card"},set(result))
        states={element["name"]:element["state"] for element in result["elements"]}
        self.assertEqual({"IPv4":"choose","LPORT":"choose"},states)
        self.assertTrue(result["needs_card"])
        added=self.api.add_element_value(self.target_id,"IPv4","10.0.0.9")
        self.assertEqual(("network.ipv4_addresses",True),(added["path"],added["candidate_id"].startswith("c_")))
        remembered=self.api.add_element_value(self.target_id,"LPORT","9001",True)
        self.assertIn("9001",[choice["value"] for choice in element_config.element("LPORT")["choices"]])
        self.assertEqual("element:LPORT",remembered["path"])
        self.assertEqual("choice",self.api.add_element_value("","Wordlist","/usr/share/wordlists/rockyou.txt",True)["path"])
        with self.assertRaises(ValueError):self.api.add_element_value("","IPv4","10.0.0.1")
        with self.assertRaises(ValueError):self.api.add_element_value(self.target_id,"IPv4","nope")
    def test_parse_list_ports_and_statuses(self):
        parsed=self.api.parse_list("ipv4_list","10.0.0.1, 10.0.0.1 bad")
        self.assertEqual((["10.0.0.1"],["10.0.0.1"],1,3),(parsed["valid"],parsed["duplicates"],len(parsed["invalid"]),parsed["total"]))
        staged=self.stage("list.csv","ip,name\n10.0.0.2,a\n10.0.0.3,b\n")
        self.assertEqual(["10.0.0.2","10.0.0.3"],self.api.parse_list("network.ipv4_addresses","",staged)["valid"])
        with self.assertRaises(ValueError):self.api.parse_list("nothing","x")
        self.assertTrue(any(port["port"]==22 and port["builtin"] for port in self.api.known_ports()))
        self.assertIn(8081,[port["port"] for port in self.api.add_known_ports([{"port":8081,"protocol":"tcp","service":"admin"}]) if not port["builtin"]])
        statuses=self.api.set_port_statuses([{"id":"tested","label":"Tested"}])
        self.assertEqual({"id":"tested","label":"Tested","builtin":False,"in_use":False},next(item for item in statuses if item["id"]=="tested"))
        self.api.merge_ports(self.target_id,[{"port":22,"status":"tested"}])
        self.assertTrue(next(item for item in self.api.port_statuses() if item["id"]=="tested")["in_use"])
        with self.assertRaises(ValueError):self.api.set_port_statuses([])
class ImportExportTests(_Isolated):
    def test_ingest_and_list_import(self):
        plan=self.api.ingest_preview(self.target_id,{"source":"osint","fields":{"online.domains":["acme.example"]}})
        self.assertEqual(1,plan["counts"]["values_new"])
        self.assertEqual(1,self.api.ingest_apply(plan["plan_id"])["counts"]["values_new"])
        plan=self.api.list_import_preview(self.target_id,"ipv4","",self.stage("hosts.txt","10.0.0.1\n10.0.0.2\nnope\n"))
        self.assertEqual((2,1),(plan["counts"]["values_new"],plan["counts"]["invalid"]))
        summary=self.api.ingest_apply(plan["plan_id"],None)
        self.assertEqual("list_import",summary["source"])
        self.assertEqual("hosts.txt",self.api.get(self.target_id)["document"]["imports"][-1]["label"])
    def test_csv_records_import_with_a_column_mapping(self):
        with open(os.path.join(ROOT,"tests","fixtures","importers","records.csv"),encoding="utf-8") as handle:text=handle.read()
        staged=self.stage("hosts.csv",text)
        self.assertEqual(["Name","IP","OS","Owner","Tags"],self.api.csv_columns("",staged)["columns"])
        self.assertEqual(["Name","IP","OS","Owner","Tags"],self.api.csv_columns(text)["columns"])
        self.assertIn("host_name",[field["id"] for field in self.api.mapping_fields("hosts")])
        with self.assertRaises(ValueError):self.api.mapping_fields("network")
        mapping={"Name":"host_name","IP":"ipv4_addresses","OS":"operating_system"}
        plan=self.api.list_import_preview(self.target_id,"csv_records","",staged,mapping,"hosts")
        self.assertEqual((2,0),(plan["counts"]["records_new"],plan["counts"]["invalid"]),plan["invalid"])
        self.api.ingest_apply(plan["plan_id"],None)
        self.assertEqual(["db01","web01"],sorted(record["fields"]["host_name"][0]["value"] if isinstance(record["fields"]["host_name"],list) else record["fields"]["host_name"]["value"] for record in self.api.get(self.target_id)["document"]["records"]["hosts"]))
        with self.assertRaises(ValueError):self.api.list_import_preview(self.target_id,"csv_records",text)
    def test_holehe_scan_takes_the_email_from_the_file_label(self):
        allow_osint(self,self.target_id)
        with open(os.path.join(ROOT,"tests","fixtures","importers","holehe.csv"),encoding="utf-8") as handle:text=handle.read()
        targets=api.TargetsAPI()
        staged=self.stage("holehe_1764316800_ada@example.com_results.csv",text)
        plan=targets.scan_preview("","holehe",{"destination":"profile","target_id":self.target_id},"",staged)
        self.assertEqual(0,plan["counts"]["invalid"],plan["invalid"])
        self.assertGreaterEqual(plan["counts"]["records_new"],1)
        plan=targets.scan_preview(text,"holehe",{"destination":"profile","target_id":self.target_id,"email":"ada@example.com"},"","")
        self.assertGreaterEqual(plan["counts"]["records_new"],1)
        with self.assertRaises(ValueError):targets.scan_preview(text,"holehe",{"destination":"profile","target_id":self.target_id},"","")
    def test_export_with_the_pin_gate_and_import_back(self):
        self.api.add_values(self.target_id,"element:Password",["hunter2"])
        out=os.path.join(self.dir,"out","acme.json")
        with mock.patch.object(api,"_save_dialog",return_value=None):self.assertIsNone(self.api.export([],{"format":"json"}))
        with mock.patch.object(transfer,"encryption_on",return_value=True),mock.patch.object(security_service,"plain_export_allowed",side_effect=lambda pin,what,log_success=True:(pin=="246810" and what=="profiles export","Wrong PIN")),mock.patch.object(security_service,"log_audit_event") as audit,mock.patch.object(api,"_save_dialog",return_value=out) as dialog:
            with self.assertRaises(ValueError):self.api.export([self.target_id],{"format":"json"})
            dialog.assert_not_called()
            result=self.api.export([self.target_id],{"format":"json","pin":"246810","include_secret_values":True})
            self.assertEqual({"path":out,"count":1},result)
            self.assertIn("profiles export",audit.call_args_list[-1].args[1])
        with open(out,encoding="utf-8") as handle:document=json.load(handle)
        self.assertEqual(["hunter2"],values_of(document["profiles"][0]["profile"]["element_values"]["Password"]))
        with self.assertRaises(ValueError):self.api.export(["missing"],{})
        with open(out,encoding="utf-8") as handle:staged=self.stage("acme.json",handle.read())
        plan=self.api.import_preview(staged)
        self.assertEqual(("id",0),(plan["dups"][0]["match"],len(plan["new"])))
        result=self.api.import_apply(plan["plan_id"],{"0":"Copy"})
        self.assertEqual(1,result["copied"])
        self.assertEqual(["ACME","ACME (imported)"],sorted(summary["name"] for summary in self.api.list()))
        with mock.patch.object(api,"_open_dialog",return_value=None):self.assertIsNone(self.api.import_preview(""))
    def test_import_apply_passes_the_kept_secret_names_through(self):
        self.api.add_values(self.target_id,"element:Password",["hunter2"])
        self.api.add_values(self.target_id,"network.ipv4_addresses",["10.0.0.5"])
        text=transfer.json_text(transfer.export_rows(targets_service.Store()))
        self.assertNotIn("hunter2",text)
        plan=self.api.import_preview(self.stage("acme.json",text))
        dup=plan["dups"][0]
        self.assertEqual(("id",1,2),(dup["match"],dup["incoming"]["counts"]["values"],dup["existing"]["counts"]["values"]))
        result=self.api.import_apply(plan["plan_id"],{"0":"Replace"})
        self.assertEqual((1,["ACME"]),(result["replaced"],result["secrets_kept"]))
        self.assertNotIn("hunter2",json.dumps(result))
        self.assertEqual("hunter2",self.api.reveal_value(self.target_id,"Password",self.api.get(self.target_id)["document"]["element_values"]["Password"][0]["id"]))
class TargetsApiTests(_Isolated):
    def test_keys_carry_element_settings_and_hidden_builtins(self):
        targets=api.TargetsAPI()
        element_config.set_element("SSID",{"hidden":True})
        rows={row["key"]:row for row in targets.keys()}
        ipv4=rows["IPv4"]
        self.assertEqual({"key","priority","manual","links","last_seen","builtin_id","value_type","multi","multi_mode","separator","choices_count","feeds","hidden","modified","secret"},set(ipv4))
        self.assertEqual(("ipv4","ipv4",False,False),(ipv4["builtin_id"],ipv4["value_type"],ipv4["hidden"],ipv4["modified"]))
        self.assertEqual((True,True),(rows["SSID"]["hidden"],rows["SSID"]["modified"]))
        self.assertTrue(rows["Password"]["secret"])
        self.assertEqual(3,rows["LPORT"]["choices_count"])
    def test_element_config_patch_choices_separator_and_reset(self):
        targets=api.TargetsAPI()
        view=targets.element_config("LPORT")
        self.assertTrue(all(choice["builtin"] and not choice["hidden"] for choice in view["choices"]))
        self.assertFalse(view["modified"])
        choices=[dict(choice,hidden=choice["value"]=="8080") for choice in view["choices"]]+[{"id":"c_123456789abc","value":"9001","label":"mine"}]
        view=targets.set_element_config("LPORT",{"multi":True,"separator":"\n","choices":choices,"default_choice":"c_123456789abc"})
        self.assertEqual((True,"\n",True),(view["multi"],view["separator"],view["modified"]))
        shown={choice["value"]:choice for choice in view["choices"]}
        self.assertEqual((True,True,False),(shown["8080"]["hidden"],shown["8080"]["builtin"],shown["9001"]["builtin"]))
        self.assertEqual(shown["9001"]["id"],view["default_choice"])
        self.assertEqual("\n",targets.set_element_config("LPORT",{"separator":"\\n"})["separator"])
        view=targets.reset_element("LPORT")
        self.assertEqual((False,False),(view["multi"],view["modified"]))
        with self.assertRaises(ValueError):targets.set_element_config("IPv4",{"value_type":"text"})
        targets.add_key("Target_IP",0)
        self.assertEqual("ipv4",targets.set_element_config("Target_IP",{"value_type":"ipv4","feeds":["network.ipv4_addresses"]})["value_type"])
    def test_feed_options_suggestions_workspaces_and_backup(self):
        targets=api.TargetsAPI()
        options=targets.element_feed_options("ipv4")
        ipv4=next(option for option in options if option["path"]=="network.ipv4_addresses")
        self.assertEqual("IPv4 addresses",ipv4["label"])
        self.assertNotIn("network.ipv6_addresses",[option["path"] for option in options])
        self.assertTrue(all(set(option)=={"path","label","section_label"} for option in options))
        self.assertIn({"path":"ports","label":"Ports","section_label":"Ports and services"},targets.element_feed_options("port"))
        self.assertIn("Loot",[option["section_label"] for option in targets.element_feed_options("secret")])
        targets.add_key("RHOST",0)
        self.assertIn({"name":"RHOST","builtin_id":"ipv4","builtin_name":"IPv4"},targets.adopt_suggestions())
        view=targets.adopt_builtin("ipv4","RHOST")
        self.assertEqual(("RHOST","ipv4"),(view["name"],view["builtin_id"]))
        self.assertEqual(targets.list_profiles(),targets.list_workspaces())
        created=targets.create_workspace("Second")
        second=next(item for item in created if item["name"]=="Second")
        self.assertEqual("Third",next(item for item in targets.rename_workspace(second["id"],"Third") if item["id"]==second["id"])["name"])
        targets.switch_workspace(second["id"])
        targets.switch_workspace("default")
        self.assertNotIn(second["id"],[item["id"] for item in targets.delete_workspace(second["id"])])
        with self.assertRaises(ValueError):targets.restore_targets_backup()
    def test_restore_returns_the_count(self):
        with mock.patch.object(targets_service,"restore_targets_backup",return_value={"restored":2,"recycled":1}):
            result=api.TargetsAPI().restore_targets_backup()
        self.assertEqual(2,result["restored"]);self.assertIn("Restored 2 targets",result["message"])
    def test_scan_into_a_profile_through_the_bridge(self):
        with open(os.path.join(ROOT,"tests","fixtures","scans","nmap.xml"),encoding="utf-8") as handle:text=handle.read()
        targets=api.TargetsAPI()
        plan=targets.scan_preview(text,"auto",{"destination":"profile","target_id":self.target_id},"","")
        self.assertEqual({"plan_id","target_id","target_name","source","format","label","counts","rows","invalid","warnings","destination","format_label","host_count","port_count","finding_count","record_count","held_count","credential_count","screenshot_count"},set(plan))
        summary=targets.scan_apply(plan["plan_id"],{"destination":"profile","target_id":self.target_id})
        self.assertEqual(3,summary["counts"]["records_new"])
        self.assertEqual(3,len(self.api.get(self.target_id)["document"]["records"]["hosts"]))
    def test_live_target_and_mini(self):
        self.api.add_values(self.target_id,"network.ipv4_addresses",["10.0.0.5","10.0.0.6"])
        self.api.set_live(self.target_id)
        live=api.SearchAPI().live_target()
        self.assertEqual({"name","map","names","choices","target_id","kind"},set(live))
        self.assertEqual((self.target_id,"host",2),(live["target_id"],live["kind"],live["choices"]["ipv4"]))
        self.assertNotIn("ipv4",live["map"])
        self.assertIsInstance(api.MiniApi().profiles,profiles_api.MiniProfilesAPI)
    def test_settings_import_export_of_profiles(self):
        bridge=api.ImportExportAPI()
        out=os.path.join(self.dir,"out","profiles.csv")
        self.assertFalse(bridge.export_needs_pin("targets","json")["needs_pin"])
        with mock.patch.object(common_db,"encryption_configured",return_value=True):self.assertTrue(bridge.export_needs_pin("targets","csv")["needs_pin"])
        with mock.patch.object(api,"_save_dialog",return_value=out):self.assertEqual(out,bridge.export_targets("csv"))
        with open(out,encoding="utf-8-sig") as handle:self.assertTrue(handle.read().startswith("name,kind,engagement_status"))
        staged=self.stage("old.json",json.dumps([{"name":"Old box","values":{"IPv4":"10.1.1.1"}},{"name":"ACME","values":{}}]))
        picked=bridge.pick_targets_import("json",staged)
        self.assertEqual((1,1),(len(picked["plan"]["new"]),len(picked["plan"]["dups"])))
        result=bridge.apply_targets_import(picked["path"],"json",{"0":"Skip"})
        self.assertEqual((1,1),(result["added"],result["skipped"]))
        self.assertEqual("10.1.1.1",next(summary for summary in self.api.list() if summary["name"]=="Old box")["headline"]["ipv4"])
        picked=bridge.pick_targets_import("json",self.stage("again.json",json.dumps([{"name":"Old box","values":{"IPv4":"10.1.1.2"}},{"name":"ACME","values":{}}])))
        self.assertEqual(2,len(picked["plan"]["dups"]))
        result=bridge.apply_targets_import(picked["path"],"json",{"0":"Copy","1":"Merge"})
        self.assertEqual((1,1,0),(result["copied"],result["merged"],result["bad"]))
        self.assertIn("Old box (imported)",[summary["name"] for summary in self.api.list()])
        picked=bridge.pick_targets_import("json",self.stage("third.json",json.dumps([{"name":"ACME","values":{}}])))
        self.assertEqual(1,bridge.apply_targets_import(picked["path"],"json",{"0":"Overwrite"})["replaced"])
class RunValueTests(_Isolated):
    def second(self,name="Other"):
        return self.api.create({"name":name,"kind":"host","engagement_status":"in_progress","document":None})["id"]
    def test_run_candidates_many_returns_one_result_per_profile(self):
        other=self.second()
        self.api.add_values(self.target_id,"network.ipv4_addresses",["10.0.0.5","10.0.0.6"])
        self.api.add_values(other,"network.ipv4_addresses",["10.9.0.1"])
        many=self.api.run_candidates_many(["nmap {IPv4}","curl {URL}"],[self.target_id,other,"nope",other])
        self.assertEqual({self.target_id,other},set(many))
        one=self.api.run_candidates(["nmap {IPv4}","curl {URL}"],self.target_id)
        self.assertEqual([(element["name"],element["state"],element["steps"],[candidate["value"] for candidate in element["candidates"]]) for element in one["elements"]],[(element["name"],element["state"],element["steps"],[candidate["value"] for candidate in element["candidates"]]) for element in many[self.target_id]["elements"]])
        self.assertEqual(({"IPv4":"choose","URL":"missing"},True),({element["name"]:element["state"] for element in many[self.target_id]["elements"]},many[self.target_id]["needs_card"]))
        self.assertEqual(("Other",{"IPv4":"single","URL":"missing"},False),(many[other]["profile"]["name"],{element["name"]:element["state"] for element in many[other]["elements"]},many[other]["needs_card"]))
        with self.assertRaises(ValueError):self.api.run_candidates_many(["{IPv4}"],["t%d"%index for index in range(profiles_api.RUN_TARGETS_MAX+1)])
    def test_last_used_is_stored_per_element_and_offered_with_the_candidates(self):
        self.api.add_values(self.target_id,"network.ipv4_addresses",["10.0.0.5","10.0.0.6"])
        first=self.api.run_candidates(["nmap {IPv4}"],self.target_id)["elements"][0]
        self.assertEqual([],first["last_ids"])
        second_id=first["candidates"][1]["id"]
        saved=self.api.set_last_used(self.target_id,"ipv4",[second_id,"bad id!",second_id])
        self.assertEqual(("IPv4","ipv4",[second_id]),(saved["element"],saved["lower"],saved["ids"]))
        row=self.api._get_store().get_target(self.target_id)
        self.assertEqual([second_id],row["profile"]["last_used"]["ipv4"]["ids"])
        self.assertEqual([],model.validate_row(row))
        self.assertEqual([second_id],self.api.run_candidates(["nmap {IPv4}"],self.target_id)["elements"][0]["last_ids"])
        self.assertEqual([second_id],self.api.run_candidates_many(["nmap {IPv4}"],[self.target_id])[self.target_id]["elements"][0]["last_ids"])
        self.api.remove_values(self.target_id,"network.ipv4_addresses",[entry["id"] for entry in self.api.get(self.target_id)["document"]["fields"]["network.ipv4_addresses"] if entry["value"]=="10.0.0.6"])
        self.assertEqual([],self.api.run_candidates(["nmap {IPv4}"],self.target_id)["elements"][0]["last_ids"])
        document=self.api.get(self.target_id)["document"]
        document["fields"]["network.hostnames"]=[{"value":"web01"}]
        self.api.save(self.target_id,{"document":document},self.api.get(self.target_id)["revision"])
        self.assertIn("ipv4",self.api._get_store().get_target(self.target_id)["profile"]["last_used"])
        self.api.set_last_used(self.target_id,"IPv4",[])
        self.assertNotIn("ipv4",self.api._get_store().get_target(self.target_id)["profile"]["last_used"])
        with self.assertRaises(ValueError):self.api.set_last_used("nope","IPv4",["c_1"])
    def test_last_used_after_a_run_keeps_the_open_editor_revision(self):
        self.api.add_values(self.target_id,"network.ipv4_addresses",["10.0.0.5","10.0.0.6"])
        editor=profiles_api.ProfilesAPI()
        opened=editor.get(self.target_id)
        candidate_id=self.api.run_candidates(["nmap {IPv4}"],self.target_id)["elements"][0]["candidates"][1]["id"]
        self.api.set_last_used(self.target_id,"IPv4",[candidate_id])
        after=self.api.get(self.target_id)
        self.assertEqual((opened["revision"],opened["updated"]),(after["revision"],after["updated"]))
        document=opened["document"]
        document["fields"]["network.hostnames"]=[{"value":"web01"}]
        saved=editor.save(self.target_id,{"document":document},opened["revision"])
        self.assertEqual(opened["revision"]+1,saved["revision"])
        row=self.api._get_store().get_target(self.target_id)
        self.assertEqual([candidate_id],row["profile"]["last_used"]["ipv4"]["ids"])
        self.assertIn("web01",[entry["value"] for entry in row["profile"]["fields"]["network.hostnames"]])
    def test_store_mutate_without_bump_still_saves(self):
        store=targets_service.Store()
        before=store.get_target(self.target_id)
        ok,message,result=store.mutate(self.target_id,lambda work:work["profile"].setdefault("last_used",{}).update({"ipv4":{"ids":[],"at":"x"}}) or "done",bump=False)
        self.assertEqual((True,"done"),(ok,result))
        fresh=targets_service.Store().get_target(self.target_id)
        self.assertEqual((before["revision"],before["updated"]),(fresh["revision"],fresh["updated"]))
        self.assertIn("ipv4",fresh["profile"]["last_used"])
        ok,_message,_result=store.mutate(self.target_id,lambda work:None)
        self.assertEqual(before["revision"]+1,targets_service.Store().get_target(self.target_id)["revision"])
    def test_asset_candidates_list_every_address_but_no_secret(self):
        self.api.add_values(self.target_id,"network.ipv4_addresses",["10.0.0.5","10.0.0.6"])
        self.api.add_values(self.target_id,"online.domains",["acme.example","shop.acme.example"])
        self.api.add_values(self.target_id,"element:Password",["Winter2024!"])
        found=self.api.asset_candidates("",[self.target_id])
        values=[item["value"] for item in found[self.target_id]]
        self.assertEqual(["10.0.0.5","10.0.0.6","acme.example","shop.acme.example"],[value for value in values if value in ("10.0.0.5","10.0.0.6","acme.example","shop.acme.example")])
        self.assertNotIn("Winter2024!",json.dumps(found))
        with self.assertRaises(ValueError):self.api.asset_candidates("../../evil",[self.target_id])
if __name__=="__main__":unittest.main()
