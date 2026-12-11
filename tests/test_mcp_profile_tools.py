import json,os,threading,time,unittest,zipfile
from unittest import mock
from _isolate import IsolatedData,ROOT
from Cores import common_db
from Cores.Bridge import mcp_app_tools as app
from Cores.Bridge import mcp_profile_tools as tools
from Cores.Services import ai_service as ai
from Cores.Services import ai_chat_service as chat
from Cores.Services import security_service as security
from Cores.Services import terminal_service as terminal
from Cores.Services import templates_service as templates
SECRETS=("Winter2024!","Spring2024!","LootSecret-test-1")
EXPECTED_KEYS={"profile_catalog":"targets_read","profile_get":"targets_read","profile_run_candidates":"targets_read","profile_create":"targets_add","profile_values_add":"targets_edit","profile_record_upsert":"targets_edit","profile_ports_set":"targets_edit","profile_set_default":"targets_edit","profile_ingest":"targets_edit","profile_import_detail":"targets_read","profile_import_undo":"targets_edit","profile_values_remove":"targets_delete","profile_record_remove":"targets_delete","profile_ports_remove":"targets_delete","element_config_get":"parameter_read","element_config_set":"parameter_edit","element_config_reset":"parameter_edit"}
def call(_tool,**args):
    ok,result=chat._call_tool(_tool,args)
    if not ok:raise AssertionError(f"{_tool} failed: {result}")
    return result
def fails(_tool,**args):
    ok,result=chat._call_tool(_tool,args)
    return None if ok else str(result)
class Base(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData();self.isolated.start()
        ai.revoke_session_grant()
        terminal.clear_ai_requests()
    def tearDown(self):
        terminal.clear_ai_requests()
        common_db.set_locked(False)
        ai.revoke_session_grant()
        self.isolated.stop()
    def seed(self):
        made=call("profile_create",name="web01",kind="host",fields={"network.ipv4_addresses":["10.0.0.5","10.0.0.6"],"online.domains":["acme.example"]},records={"hosts":[{"fields":{"host_name":"web01","ipv4_addresses":["10.0.0.5"]}},{"host_name":"web02","ipv4_addresses":["10.0.0.7"]}]},ports=[{"port":22,"protocol":"tcp","status":"open","service":"ssh"},{"port":443,"protocol":"tcp","status":"open","service":"https"}])
        self.assertTrue(made["created"],made)
        self.target_id=made["profile"]["id"]
        call("profile_values_add",target_id=self.target_id,field="element:Password",values=["Winter2024!","Spring2024!"])
        loot=call("loot_add",secret="LootSecret-test-1",username="alice",kind="password",target_id=self.target_id)
        self.loot_ref="loot:"+str(loot["item"]["id"])
        call("targets_set_live",target_id=self.target_id)
        other=call("profile_create",name="db01",fields={"network.ipv4_addresses":["10.0.0.20"]})
        self.other_id=other["profile"]["id"]
        return made
    def record_id(self,name):return next(item["id"] for item in call("profile_get",target_id=self.target_id,sections=["hosts"])["records"]["hosts"]["items"] if item["title"]==name)
    def assert_no_secret(self,value):
        text=json.dumps(value,default=str)
        for secret in SECRETS:self.assertNotIn(secret,text)
    def command(self,text,title="cmd"):
        return call("commands_create",note_name=title,category="Recon",sub_category="Profiles",command=text)["id"]
    def queued(self):return [row["command"] for row in terminal.list_ai_requests(True)]
class RegistryTest(Base):
    def test_every_tool_is_registered_once_under_its_existing_key(self):
        names={tool.name for tool in chat._list_tools()}
        self.assertEqual(sorted(EXPECTED_KEYS),sorted(tools.all_tool_names()))
        for name,key in EXPECTED_KEYS.items():
            self.assertIn(name,names)
            self.assertEqual(key,ai.permission_key(name),name)
            self.assertEqual(1,sum(name in listed for listed in ai.PERMISSION_TOOL_MAP.values()),name)
        self.assertEqual("deny",ai.get_permission_levels()["targets_delete"])
        self.assertEqual(218,len(names))
    def test_every_tool_is_exercised_here(self):
        with open(__file__,encoding="utf-8") as handle:source=handle.read().split("class ToolsTest",1)[1]
        for name in tools.all_tool_names():self.assertIn('"'+name+'"',source,name)
class ToolsTest(Base):
    def test_catalog(self):
        catalog=call("profile_catalog")
        self.assertIn("hosts",[section["id"] for section in catalog["sections"]])
        self.assertIn("host",[kind["id"] for kind in catalog["kinds"]])
        self.assertIn("open",[status["id"] for status in catalog["port_statuses"]])
        self.assertLess(len(json.dumps(catalog)),20_000)
        self.assertNotIn("known_ports",catalog)
        listed=next(section for section in catalog["sections"] if section["id"]=="hosts")
        self.assertNotIn("fields",listed);self.assertGreater(listed["fields_total"],0)
        named=call("profile_catalog",section="hosts")
        self.assertEqual((["hosts"],listed["fields_total"]),([section["id"] for section in named["sections"]],len(named["sections"][0]["fields"])))
        field=next(item for item in named["sections"][0]["fields"] if item["id"]=="ipv4_addresses")
        self.assertIn("IPv4",field["elements"])
        ports=call("profile_catalog",section="ports")
        self.assertLessEqual(len(ports["known_ports"]),tools.KNOWN_PORTS_SHOWN);self.assertGreaterEqual(ports["known_ports_total"],len(ports["known_ports"]))
        self.assertIn("Unknown section",fails("profile_catalog",section="nope"))
    def test_create_and_read_a_profile(self):
        self.seed()
        view=call("profile_get",target_id=self.target_id)
        self.assertEqual(["10.0.0.5","10.0.0.6"],view["fields"]["network.ipv4_addresses"])
        self.assertEqual(2,view["records"]["hosts"]["total"]);self.assertEqual(2,view["ports"]["total"])
        self.assertEqual("host",view["summary"]["kind"])
        self.assertEqual({app.MASK},{entry["value"] for entry in view["element_values"]["Password"]})
        self.assert_no_secret(view)
        counts={item["name"]:item for item in view["elements"]}
        self.assertEqual(("choose",3),(counts["IPv4"]["state"],counts["IPv4"]["count"]))
        self.assertTrue(counts["Password"]["secret"])
        paged=call("profile_get",target_id=self.target_id,sections=["hosts","ports"],limit=1,offset=1)
        self.assertEqual(["hosts"],list(paged["records"]));self.assertEqual({},paged["fields"])
        self.assertEqual((1,True,False),(len(paged["records"]["hosts"]["items"]),paged["records"]["hosts"]["offset"]==1,paged["records"]["hosts"]["more"]))
        self.assertEqual(1,len(paged["ports"]["items"]))
        full=call("profile_get",target_id=self.target_id,include_provenance=True)
        self.assertEqual("ai",full["fields"]["network.ipv4_addresses"][0]["source"])
        self.assert_no_secret(full)
        self.assertIn("Unknown section",fails("profile_get",target_id=self.target_id,sections=["nope"]))
        self.assertIn("not in the active workspace",fails("profile_get",target_id="missing"))
        bad=call("profile_create",name="bad",fields={"network.ipv4_addresses":["999.1.1.1"]})
        self.assertFalse(bad["created"]);self.assertEqual("network.ipv4_addresses",bad["errors"][0]["path"])
        self.assertFalse(call("profile_create",name="WEB01")["created"])
        ai.set_permission_levels({"targets_add":"ask"})
        with mock.patch.object(ai,"request_approval",side_effect=AssertionError("asked")) as asked:
            invalid=call("profile_create",name="bad2",records={"hosts":[{"host_type":"Server"}]})
            empty=call("profile_create",name=" ",fields={"network.ipv4_addresses":["10.0.0.1"]})
        self.assertFalse(asked.called)
        self.assertEqual((False,"hosts.host_name"),(invalid["created"],invalid["errors"][0]["path"]))
        self.assertEqual("name",empty["errors"][0]["path"])
        self.assertEqual([],ai.pending_approvals())
    def test_values_records_ports_and_defaults(self):
        self.seed()
        added=call("profile_values_add",target_id=self.target_id,field="network.ipv4_addresses",values=["10.0.0.8","10.0.0.5","bad"])
        self.assertEqual((["10.0.0.8"],["10.0.0.5"]),(added["added"],added["duplicates"]));self.assertEqual("bad",added["invalid"][0]["value"])
        web02=self.record_id("web02")
        call("profile_values_add",target_id=self.target_id,field="hosts.hostnames",values=["web02.acme.example"],record_id=web02)
        secret=call("profile_values_add",target_id=self.target_id,field="element:Password",values=["Winter2024!","Autumn2024!"])
        self.assertEqual((1,1),(secret["added"],secret["duplicates"]))
        self.assert_no_secret(secret);self.assertNotIn("Autumn2024!",json.dumps(secret))
        upsert=call("profile_record_upsert",target_id=self.target_id,section="hosts",fields={"host_name":"web02","host_type":"Server"},match={"ipv4_addresses":"10.0.0.7"})
        self.assertEqual((False,web02,"Server"),(upsert["created"],upsert["record"]["id"],upsert["record"]["fields"]["host_type"]))
        self.assertIn("required",fails("profile_record_upsert",target_id=self.target_id,section="hosts",fields={"host_type":"Server"}))
        ports=call("profile_ports_set",target_id=self.target_id,ports=[{"port":8080,"service":"http"},{"port":22,"protocol":"tcp","status":"filtered"}],host_id=web02)
        self.assertEqual((2,0),(len(ports["added"]),len(ports["invalid"])))
        self.assertEqual([(8080,"tcp"),(22,"tcp")],[(item["port"],item["protocol"]) for item in ports["added"]])
        stored={item["id"] for item in call("profile_get",target_id=self.target_id,sections=["ports"])["ports"]["items"]}
        self.assertLessEqual({item["id"] for item in ports["added"]},stored)
        again=call("profile_ports_set",target_id=self.target_id,ports=[{"port":8080,"service":"http-alt"}],host_id=web02)
        self.assertEqual(([],[{"port":8080,"protocol":"tcp","id":ports["added"][0]["id"]}]),(again["added"],again["updated"]))
        self.assertIn("port status",fails("profile_ports_set",target_id=self.target_id,ports=[{"port":21,"status":"wide open"}]))
        pinned=call("profile_set_default",target_id=self.target_id,element="IPv4",value="10.0.0.6")
        self.assertEqual(("default",["10.0.0.6"]),(pinned["state"],[item["value"] for item in pinned["default"]]))
        password=call("profile_run_candidates",texts=["x {Password}"],target_id=self.target_id)["elements"][0]
        ref=next(item["ref"] for item in password["candidates"] if item["origin"]=="direct")
        chosen=call("profile_set_default",target_id=self.target_id,element="Password",ref=ref)
        self.assertEqual(("default",1,True),(chosen["state"],len(chosen["default"]),chosen["default"][0]["secret"]));self.assert_no_secret(chosen)
        self.assertIn("not on this profile",fails("profile_set_default",target_id=self.target_id,element="IPv4",value="10.9.9.9"))
        self.assertEqual("choose",call("profile_set_default",target_id=self.target_id,element="IPv4")["state"])
        self.assertIn("targets",app.ui_events)
    def test_ingest(self):
        self.seed()
        batch={"source":"osint","label":"crt.sh","fields":{"network.subdomains":["a.acme.example","b.acme.example","bad domain"]},"records":{"employees":[{"match":{"work_emails":"a@acme.example"},"fields":{"full_name":"A B","work_emails":["a@acme.example"],"job_title":"CFO"}}]},"ports":[{"host_match":{"ipv4_addresses":"10.0.0.7"},"port":3389,"protocol":"tcp","status":"open","service":"ms-wbt-server"}]}
        self.assertIn("authorization",fails("profile_ingest",target_id=self.target_id,batch=batch,preview_only=True))
        self.assertIn("authorization",fails("profile_ingest",target_id=self.target_id,batch=batch))
        from _osint_fixture import allow_osint
        allow_osint(self,self.target_id)
        plan=call("profile_ingest",target_id=self.target_id,batch=batch,preview_only=True)
        self.assertEqual((1,1),(plan["counts"]["records_new"],plan["counts"]["ports_new"]))
        self.assertNotIn("bad domain",json.dumps(call("profile_get",target_id=self.target_id)))
        self.assertGreaterEqual(plan["counts"]["values_new"],2)
        self.assertNotIn("plan_id",plan)
        self.assertNotIn("network.subdomains",call("profile_get",target_id=self.target_id)["fields"])
        done=call("profile_ingest",target_id=self.target_id,batch=batch)
        self.assertEqual("ai",done["source"])
        full=call("profile_get",target_id=self.target_id,include_provenance=True)
        self.assertEqual(["ai"],full["fields"]["network.subdomains"][0]["seen_by"])
        self.assertEqual("ai",full["imports"][-1]["by"])
        again=call("profile_ingest",target_id=self.target_id,batch=batch)
        self.assertEqual((0,0,0),(again["counts"]["values_new"],again["counts"]["records_new"],again["counts"]["ports_new"]))
        self.assertGreaterEqual(again["counts"]["values_dup"],2)
        self.assertIsNotNone(fails("profile_ingest",target_id=self.target_id,batch=[]))
    def test_import_detail_and_undo(self):
        self.seed()
        batch={"source":"osint","label":"crt.sh","fields":{"network.subdomains":["a.acme.example","b.acme.example"]}}
        call("profile_ingest",target_id=self.target_id,batch=batch)
        import_id=call("profile_get",target_id=self.target_id,include_provenance=True)["imports"][-1]["id"]
        detail=call("profile_import_detail",target_id=self.target_id,import_id=import_id)
        self.assertTrue(detail["can_undo"],detail)
        self.assertEqual({"a.acme.example","b.acme.example"},{row["value"] for row in detail["rows"]})
        self.assertEqual("crt.sh",detail["import"]["label"])
        self.assert_no_secret(detail)
        self.assertIn("not in the log",fails("profile_import_detail",target_id=self.target_id,import_id="nope"))
        ai.set_permission_levels({"targets_edit":"ask"})
        seen=[]
        def approve():
            end=time.time()+15
            while time.time()<end and not seen:
                rows=ai.pending_approvals()
                if rows:
                    seen.append(rows[0]);ai.resolve_approval(rows[0]["id"],"once")
                time.sleep(0.02)
        worker=threading.Thread(target=approve,daemon=True);worker.start()
        undone=call("profile_import_undo",target_id=self.target_id,import_id=import_id)
        worker.join(20)
        self.assertEqual(1,len(seen))
        self.assertIn("a.acme.example",json.dumps(seen[0]));self.assertIn("Removes",json.dumps(seen[0]))
        self.assertEqual(2,undone["undone"]["values"],undone)
        self.assertNotIn("network.subdomains",call("profile_get",target_id=self.target_id)["fields"])
        ai.set_permission_levels({"targets_edit":"allow"})
        self.assertIn("undone already",fails("profile_import_undo",target_id=self.target_id,import_id=import_id))
        ai.set_permission_levels({"targets_read":"deny"})
        self.assertIn("Deny",fails("profile_import_detail",target_id=self.target_id,import_id=import_id))
    def test_import_detail_masks_secret_values(self):
        self.seed()
        row={"id":"x"}
        from Cores.Services.profiles import import_log
        fake={"import":{"id":"i1","source":"Winter2024!","format":"","label":"Spring2024!","imported_at":"","by":"ai","counts":{},"undone_at":"","undone":{}},"remaining":{"values":2},"rows":[{"kind":"value","label":"{Password}","value":"Winter2024!","path":"element:Password","record_id":"","id":"v1"},{"kind":"value","label":"Network, Notes","value":"has Spring2024! inside","path":"network.ipv4_addresses","record_id":"","id":"v2"}],"rows_total":2,"can_undo":True,"undo_note":""}
        with mock.patch.object(import_log,"detail",return_value=fake):view=tools.import_detail_view(row,"i1",None,self.target_id)
        self.assert_no_secret(view)
        self.assert_no_secret(tools.import_undo_text(view))
        self.assertEqual(app.MASK,view["rows"][0]["value"])
    def test_removal_needs_targets_delete(self):
        self.seed()
        port_id=call("profile_get",target_id=self.target_id,sections=["ports"])["ports"]["items"][0]["id"]
        web02=self.record_id("web02")
        for name,arguments in (("profile_values_remove",{"field":"network.ipv4_addresses","values":["10.0.0.6"]}),("profile_record_remove",{"section":"hosts","record_id":web02}),("profile_ports_remove",{"port_ids":[port_id]})):
            self.assertIn("Deny",fails(name,target_id=self.target_id,**arguments),name)
        ai.set_permission_levels({"targets_delete":"allow"})
        value_id=call("profile_get",target_id=self.target_id,include_provenance=True)["fields"]["network.ipv4_addresses"][0]["id"]
        removed=call("profile_values_remove",target_id=self.target_id,field="network.ipv4_addresses",values=["10.0.0.6",value_id,"10.0.0.99"])
        self.assertEqual((2,["10.0.0.99"]),(removed["removed"],removed["not_found"]))
        hidden=call("profile_values_remove",target_id=self.target_id,field="element:Password",values=["Winter2024!","Nope-test"])
        self.assertEqual((1,[app.MASK]),(hidden["removed"],hidden["not_found"]))
        self.assertTrue(call("profile_record_remove",target_id=self.target_id,section="hosts",record_id=web02))
        self.assertIn("not in this profile",fails("profile_record_remove",target_id=self.target_id,section="hosts",record_id=web02))
        self.assertEqual({"removed":1},call("profile_ports_remove",target_id=self.target_id,port_ids=[port_id]))
        view=call("profile_get",target_id=self.target_id)
        self.assertNotIn("network.ipv4_addresses",view["fields"]);self.assertEqual(1,view["ports"]["total"])
    def test_element_config(self):
        call("parameter_add",key="Scanargs")
        self.assertIn("There is no element",fails("element_config_get",name="Nothing_here"))
        view=call("element_config_set",name="Scanargs",multi=True,multi_mode="join",separator=",",choices=["-sV","-sC"])
        self.assertEqual((True,"join",","),(view["multi"],view["multi_mode"],view["separator"]))
        self.assertEqual(["-sV","-sC"],[choice["value"] for choice in call("element_config_get",name="{Scanargs}")["choices"]])
        self.assertFalse(call("element_config_reset",name="Scanargs")["multi"])
        ports=call("element_config_set",name="Ports",port_statuses=["open","filtered"])
        self.assertEqual(["open","filtered"],ports["port_statuses"]);self.assertEqual("ports",ports["builtin_id"])
        self.assertEqual(["open"],call("element_config_reset",name="Ports")["port_statuses"])
        call("element_config_set",name="Password",choices=["Choice-secret-test"])
        self.assertNotIn("Choice-secret-test",json.dumps(call("element_config_get",name="Password")))
        self.assertNotIn("Choice-secret-test",json.dumps(security.list_audit_events(200)))
        self.assertIn("Nothing to change",fails("element_config_set",name="Scanargs"))
        ai.set_permission_levels({"parameter_edit":"deny"})
        self.assertIn("Deny",fails("element_config_set",name="Scanargs",multi=True))
    def test_run_candidates_show_secrets_only_by_ref(self):
        self.seed()
        found=call("profile_run_candidates",texts=["nmap {IPv4} -p {Ports}","smb -p {Password} {Domain}"])
        states={item["name"]:item for item in found["elements"]}
        self.assertEqual({"IPv4":"choose","Ports":"choose","Password":"choose","Domain":"single"},{name:item["state"] for name,item in states.items()})
        self.assertEqual(["IPv4","Ports","Password"],found["needs_values"])
        self.assertEqual([1],states["IPv4"]["steps"])
        refs=[item["ref"] for item in states["Password"]["candidates"]]
        self.assertIn(self.loot_ref,refs)
        self.assertTrue(all(item["secret"] and "value" not in item for item in states["Password"]["candidates"]))
        self.assertIn("alice",json.dumps(states["Password"]))
        self.assert_no_secret(found)
        self.assertEqual("db01",call("profile_run_candidates",texts=["{IPv4}"],target_id=self.other_id)["profile"]["name"])
        self.assertIn("not in the active workspace",fails("profile_run_candidates",texts=["{IPv4}"],target_id="missing"))
class RunValuesTest(Base):
    def setUp(self):
        super().setUp()
        self.seed()
        ai.set_permission_levels({"quickrun_read":"allow","quickrun_run":"ask","chains_read":"allow","chains_run":"allow","chain_diagrams_run":"allow"})
    def test_quickrun_list_shows_choices_and_quickrun_run_takes_values(self):
        command_id=self.command("nmap -sV {IPv4} -d {Domain}")
        row=next(item for item in call("quickrun_list",query="nmap") if item["id"]==command_id)
        self.assertEqual([],row["missing"]);self.assertEqual(["IPv4"],[item["element"] for item in row["choose"]])
        self.assertEqual({"10.0.0.5","10.0.0.6","10.0.0.7"},{item["value"] for item in row["choose"][0]["candidates"]})
        message=fails("quickrun_run",command_id=command_id)
        self.assertIn('Choose a value for {IPv4}: pass values={"IPv4": ...}. Candidates: 10.0.0.5, 10.0.0.6',message)
        self.assertEqual([],self.queued())
        out=call("quickrun_run",command_id=command_id,values={"IPv4":"10.0.0.6"})
        self.assertEqual(("pending","web01"),(out["state"],out["target"]));self.assertNotIn("new_values",out)
        self.assertEqual(["nmap -sV 10.0.0.6 -d acme.example"],self.queued())
        terminal.clear_ai_requests()
        out=call("quickrun_run",command_id=command_id,values={"{IPv4}":"10.0.0.99"})
        self.assertEqual([{"element":"IPv4","value":"10.0.0.99"}],out["new_values"])
        self.assertNotIn("10.0.0.99",json.dumps(call("profile_get",target_id=self.target_id)))
        self.assertIn("Check values",fails("quickrun_run",command_id=command_id,values={"IPv4":"not-an-address"}))
        self.assertIn("takes one value",fails("quickrun_run",command_id=command_id,values={"IPv4":["10.0.0.5","10.0.0.6"]}))
        self.assertIn("once per value",fails("quickrun_run",command_id=command_id,values={"IPv4":{"values":["10.0.0.5","10.0.0.6"],"mode":"each"}}))
        self.assertIsNotNone(fails("quickrun_run",command_id=command_id,values=["10.0.0.5"]))
        self.assertIn("must be text",fails("quickrun_run",command_id=command_id,values={"IPv4":None}))
        terminal.clear_ai_requests()
        self.assertIn("Fill these in on the profile first: {Domain}",fails("quickrun_run",command_id=command_id,target_id=self.other_id))
        other=call("quickrun_run",command_id=self.command("ping {IPv4}","ping other"),target_id=self.other_id)
        self.assertEqual("db01",other["target"]);self.assertEqual(["ping 10.0.0.20"],self.queued())
        self.assertEqual("web01",call("targets_live_get")["name"])
        self.assertIn("not in the active workspace",fails("quickrun_list",target_id="missing"))
    def test_multi_elements_join_and_secrets_go_by_ref(self):
        command_id=self.command("hydra -s {Ports} -p {Password} {Domain}","brute")
        message=fails("quickrun_run",command_id=command_id,values={"Ports":["22","443"]})
        self.assertIn("Choose a value for {Password}",message);self.assertIn(self.loot_ref+" (alice (password))",message);self.assertIn('{"ref": "<ref>"}',message)
        self.assert_no_secret(message)
        listed=next(item for item in call("quickrun_list",query="hydra") if item["id"]==command_id)
        self.assert_no_secret(listed)
        out=call("quickrun_run",command_id=command_id,values={"Ports":["22","443"],"Password":{"ref":self.loot_ref}})
        self.assert_no_secret(out)
        self.assertEqual(["hydra -s 22,443 -p LootSecret-test-1 acme.example"],self.queued())
        self.assert_no_secret(security.list_audit_events(500))
        ai.set_permission_levels({"terminal_read":"allow"})
        status=call("terminal_run_status",request_id=out["request_id"])
        self.assertIn("hydra -s 22,443",json.dumps(status));self.assert_no_secret(status)
        self.assertIn("unknown value reference",fails("quickrun_run",command_id=command_id,values={"Ports":"22","Password":{"ref":"loot:999999"}}))
    def test_chains_run_takes_values_and_a_target(self):
        from Cores.Bridge import api
        from Cores.Services import playbooks_service as playbooks
        command_id=api.CommandsAPI().create("ping","Recon","Profiles","ping {IPv4}","","")["id"]
        chain=playbooks.create_playbook("ping chain");playbooks.add_step(chain,command_id,"CommandsNotes")
        started=[]
        with mock.patch.object(terminal,"start_chain",side_effect=lambda shell,items,*rest:started.append([item["command"] for item in items]) or {"chain_id":"c"}):
            self.assertIn("Choose a value for {IPv4}",fails("chains_run",chain_id=chain))
            call("chains_run",chain_id=chain,values={"IPv4":"10.0.0.5"})
            call("chains_run",chain_id=chain,target_id=self.other_id)
            self.assertIn("once per value",fails("chains_run",chain_id=chain,values={"IPv4":{"value":"10.0.0.5","mode":"each"}}))
        self.assertEqual([["ping 10.0.0.5"],["ping 10.0.0.20"]],started)
    def test_chain_diagrams_take_values_and_a_target(self):
        from _flow_helpers import graph,cmd
        from Cores.Services import flow_service
        chain=flow_service.create("profile chain",graph([cmd("a","echo {IPv4} {Password}")],["start.out>a"]))["playbook_id"]
        message=fails("chain_dry_run",chain_id=chain)
        self.assertIn("Choose a value for {IPv4}",message);self.assert_no_secret(message)
        dry=call("chain_dry_run",chain_id=chain,values={"IPv4":"10.0.0.6","Password":{"ref":self.loot_ref}})
        self.assertIn("10.0.0.6",json.dumps(dry));self.assert_no_secret(dry)
        self.assertIn("Choose a value for {IPv4}",fails("chain_run",chain_id=chain,values={"Password":{"ref":self.loot_ref}}))
        captured={}
        def fake_run(playbook_id,fingerprint="",approved_first_run=False,operator_approved=False,selections=None,target_id=""):
            captured.update(selections=selections,target_id=target_id)
            return {"run_id":"run-test"}
        with mock.patch.object(flow_service,"ai_run",side_effect=fake_run):
            out=call("chain_run",chain_id=chain,values={"IPv4":"10.0.0.6","Password":{"ref":self.loot_ref}})
            self.assertEqual(("run-test","web01"),(out["run_id"],out["target"]))
            self.assertEqual({"IPv4":"10.0.0.6","Password":{"ref":self.loot_ref,"mode":"join"}},captured["selections"])
            call("profile_values_add",target_id=self.other_id,field="element:Password",values=["Other-test-pass"])
            self.assertEqual("db01",call("chain_run",chain_id=chain,target_id=self.other_id)["target"])
            self.assertEqual((self.other_id,None),(captured["target_id"],captured["selections"]))
            self.assertIn("once per value",fails("chain_run",chain_id=chain,values={"IPv4":{"values":["10.0.0.5"],"mode":"each"}}))
        self.assert_no_secret(json.dumps(ai.pending_approvals()))
class PolicyTest(Base):
    def test_read_tools_follow_targets_read(self):
        self.seed()
        ai.set_permission_levels({"targets_read":"deny"})
        for name,arguments in (("profile_get",{"target_id":self.target_id}),("profile_catalog",{}),("profile_run_candidates",{"texts":["{IPv4}"]})):
            self.assertIn("Deny",fails(name,**arguments),name)
    def test_lock_refuses_the_tools(self):
        self.seed()
        common_db.set_locked(True)
        for name,arguments in (("profile_get",{"target_id":self.target_id}),("profile_values_add",{"target_id":self.target_id,"field":"network.ipv4_addresses","values":["10.0.0.9"]}),("element_config_get",{"name":"IPv4"}),("profile_ingest",{"target_id":self.target_id,"batch":{}})):
            self.assertIn("locked",(fails(name,**arguments) or "").lower(),name)
    def test_ask_shows_the_profile_and_masks_secret_values(self):
        self.seed()
        ai.set_permission_levels({"targets_edit":"ask"})
        seen=[]
        def approve(count):
            end=time.time()+15
            while time.time()<end and len(seen)<count:
                rows=ai.pending_approvals()
                if rows:
                    seen.append(rows[0]);ai.resolve_approval(rows[0]["id"],"once")
                time.sleep(0.02)
        worker=threading.Thread(target=approve,args=(2,),daemon=True);worker.start()
        call("profile_values_add",target_id=self.target_id,field="network.ipv4_addresses",values=["10.0.0.9"])
        call("profile_values_add",target_id=self.target_id,field="element:Password",values=["Hidden-test-pass"])
        worker.join(20)
        self.assertEqual(2,len(seen))
        self.assertIn("web01",json.dumps(seen[0]));self.assertIn("network.ipv4_addresses",json.dumps(seen[0]));self.assertIn("10.0.0.9",json.dumps(seen[0]))
        self.assertNotIn("Hidden-test-pass",json.dumps(seen))
        self.assertNotIn("Hidden-test-pass",json.dumps(security.list_audit_events(300)))
    def test_targets_add_and_update_write_through_the_profile_model(self):
        listed=call("targets_add",name="legacy",values={"IPv4":"10.1.1.1","Password":"Winter2024!"},kind="network")
        row=next(item for item in listed if item["name"]=="legacy")
        self.assertEqual(("network","10.1.1.1"),(row["kind"],row["values"]["IPv4"]));self.assert_no_secret(listed)
        updated=call("targets_update",target_id=row["id"],name="legacy",values={"IPv4":"10.1.1.2"})
        self.assertEqual("10.1.1.2",next(item for item in updated if item["id"]==row["id"])["values"]["IPv4"])
        full=call("profile_get",target_id=row["id"],include_provenance=True)
        self.assertEqual(["10.1.1.1","10.1.1.2"],[entry["value"] for entry in full["fields"]["network.ipv4_addresses"]])
        self.assertEqual({"ai"},{entry["source"] for entry in full["fields"]["network.ipv4_addresses"]})
        self.assert_no_secret(full)
class TemplateTest(unittest.TestCase):
    def test_the_profiles_template_is_the_v2_format_with_a_field_guide(self):
        text=templates.ai_targets_template()
        self.assertEqual(text,templates._read_ai_template_file("targets"))
        self.assertTrue(text.startswith("# LOYA Profiles AI Template"))
        example=json.loads(text.split("```json\n",1)[1].split("\n```",1)[0])
        self.assertEqual(("loya-profiles",2),(example["format"],example["version"]))
        self.assertIn("- hosts (records, title host_name): host_name text",text)
        self.assertIn("No secrets anywhere",text);self.assertIn("Work contact data only",text)
        self.assertNotRegex(text,"[\\u2013\\u2014]")
    def test_the_example_imports_cleanly(self):
        from Cores.Services.profiles import transfer
        from Cores.Services import targets_service
        isolated=IsolatedData();isolated.start()
        try:
            parsed=transfer.parse_text(templates.ai_targets_template().split("```json\n",1)[1].split("\n```",1)[0])
            plan=transfer.preview_parsed(parsed,targets_service.Store())
            self.assertEqual([],plan["warnings"]);self.assertEqual(["ACME Corp"],[item["name"] for item in plan["new"]])
        finally:isolated.stop()
    def test_the_element_settings_template_and_the_archive(self):
        text=templates.ai_target_values_template()
        self.assertEqual(text,templates._read_ai_template_file("target_values"))
        for key in ("value_type","multi_mode","separator","choices","feeds"):self.assertIn(key,text)
        json.loads(text.split("```json\n",1)[1].split("\n```",1)[0])
        with zipfile.ZipFile(os.path.join(ROOT,"AI Template","LOYA_AI_Templates.zip")) as bundle:
            self.assertEqual(["Notes_AI_Template.md","Commands_AI_Template.md","Targets_AI_Template.md","TargetValues_AI_Template.md"],bundle.namelist())
            self.assertEqual(templates._read_ai_template_file("targets"),bundle.read("Targets_AI_Template.md").decode("utf-8"))
if __name__=="__main__":
    unittest.main()
