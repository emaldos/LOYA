import json,os,unittest
from unittest import mock
from _osint_fixture import OsintCase
from Cores.Bridge import mcp_osint_tools as tools
from Cores.Services import ai_service as ai
from Cores.Services import osint_ai,security_service
from Cores.Services.osint import held,links,model
from Cores.Services.profiles import ingest
FIXTURES=os.path.join(os.path.dirname(os.path.abspath(__file__)),"fixtures","importers","osint")
PERSONAL=("Jane Example","jane@example.com","jane.example","+1 555 0100","someone@gmail.com")
class Server:
    def __init__(self):self.tools={}
    def tool(self,description=""):
        def wrap(function):
            self.tools[function.__name__]=function
            return function
        return wrap
class Check:
    def __init__(self,deny=()):
        self.calls=[];self.deny=set(deny)
    def __call__(self,name,arguments=None,defer_ask=False,force_ask=False,shown=()):
        self.calls.append({"name":name,"arguments":dict(arguments or {}),"force_ask":force_ask,"shown":list(shown)})
        if name in self.deny:raise ai.AIPermissionError("denied")
        return "allow"
def settings(mode):return mock.patch.object(model,"settings",lambda:dict(model.SETTINGS_DEFAULTS,ai_personal=mode))
class PermissionTests(unittest.TestCase):
    def test_permissions_are_registered_once(self):
        tools.register_permissions();tools.register_permissions()
        self.assertEqual(list(tools.READ_TOOLS),ai.PERMISSION_TOOL_MAP["osint_read"])
        self.assertEqual(list(tools.WRITE_TOOLS),ai.PERMISSION_TOOL_MAP["osint_write"])
        self.assertEqual(("OSINT","Read"),ai.PERMISSION_LABELS["osint_read"])
        self.assertIn("osint_read",ai._SENSITIVE_PERMISSION_KEYS)
        self.assertEqual(("deny","ask"),(ai._DEFAULT_LEVELS["osint_read"],ai._DEFAULT_LEVELS["osint_write"]))
        self.assertEqual("deny",ai.preset_levels("assistant")["osint_read"])
        self.assertEqual("targets_read",ai.permission_key("osint_summary"))
        for name in tools.all_tool_names():self.assertEqual(1,sum(name in listed for listed in ai.PERMISSION_TOOL_MAP.values()),name)
    def test_register_adds_every_tool(self):
        server=Server()
        tools.register(server,Check())
        self.assertEqual(sorted(tools.all_tool_names()),sorted(server.tools))
class Base(OsintCase):
    def setUp(self):
        super().setUp()
        provider=osint_ai._PROVIDER.set(None);self.addCleanup(osint_ai.reset_provider,provider)
        client=ai.set_client(None);self.addCleanup(ai.reset_client,client)
        self.server=Server();self.check=Check()
        tools.register(self.server,self.check)
        self.notify=mock.patch.object(tools._app_tools,"notify_ui",lambda kind:True);self.notify.start()
        self.audit=mock.patch.object(security_service,"log_audit_event",return_value={});self.logged=self.audit.start()
        ingest.commit(self.store(),self.target_id,{"source":"manual","fields":{"online.domains":["example.com"]}})
        ingest.commit(self.store(),self.target_id,{"source":"theharvester","format":"theharvester","label":"theHarvester example.com","fields":{"company.business_emails":["info@example.com","someone@gmail.com"]},"records":{"employees":[{"match":{"work_emails":"jane@example.com"},"fields":{"full_name":"Jane Example","work_emails":["jane@example.com"],"work_phones":["+1 555 0100"],"work_account_names":["jane.example"],"job_title":"IT Manager"}}]}})
    def tearDown(self):
        self.audit.stop();self.notify.stop()
        super().tearDown()
    def call(self,name,**arguments):return self.server.tools[name](**arguments)
    def ref(self,type_name):
        with settings("local_only"),mock.patch.object(osint_ai,"current_provider",lambda:{"provider":"ollama","local":True}):
            return next(entity["ref"] for entity in self.call("osint_entities",target_id=self.target_id)["entities"] if entity["type"]==type_name)
    def assert_clean(self,result):
        text=json.dumps(result,ensure_ascii=False)
        for value in PERSONAL:self.assertNotIn(value,text)
        return text
class ReadTests(Base):
    def test_summary_has_counts_only(self):
        found=self.call("osint_summary",target_id=self.target_id)
        self.assert_clean(found)
        self.assertNotIn("entities",found)
        self.assertEqual(1,found["counts"]["person"])
        self.assertEqual("never",found["personal"]["mode"])
        workspace=self.call("osint_summary")
        self.assertEqual([self.target_id],[item["target_id"] for item in workspace["profiles"]])
    def test_entities_are_masked_by_default(self):
        found=self.call("osint_entities",target_id=self.target_id)
        text=self.assert_clean(found)
        self.assertIn("J. E.",text)
        self.assertIn("j***@example.com",text)
        self.assertIn("IT Manager",text)
        self.assertIn("example.com",[entity["label"] for entity in found["entities"] if entity["type"]=="domain"])
        self.assertEqual("never",found["personal"]["mode"])
        for entity in found["entities"]:self.assertNotIn("key",entity)
    def test_query_never_matches_hidden_values(self):
        self.assertEqual([],self.call("osint_entities",target_id=self.target_id,query="Jane Example")["entities"])
        self.assertTrue(self.call("osint_entities",target_id=self.target_id,query="it manager")["entities"])
        self.assertEqual("[set]",self.check.calls[-1]["arguments"]["query"])
    def test_pseudonyms_are_stable_and_hide_the_values(self):
        with settings("pseudonymized"):
            first=self.call("osint_entities",target_id=self.target_id)
            second=self.call("osint_entities",target_id=self.target_id)
        text=self.assert_clean(first)
        self.assertIn("person-",text)
        self.assertRegex(text,r"user-[0-9a-f]{12}@example\.com")
        self.assertEqual(first["entities"],second["entities"])
        self.assertEqual("pseudonymized",first["personal"]["mode"])
    def test_local_only_gives_real_values_only_to_a_local_provider(self):
        with settings("local_only"):
            self.assert_clean(self.call("osint_entities",target_id=self.target_id))
            token=osint_ai.use_provider("api",{"provider_kind":"anthropic","host":"api.anthropic.com"})
            try:self.assert_clean(self.call("osint_entities",target_id=self.target_id))
            finally:osint_ai.reset_provider(token)
            token=osint_ai.use_provider("ollama",{"host":"10.0.0.8","port":11434})
            try:self.assert_clean(self.call("osint_entities",target_id=self.target_id))
            finally:osint_ai.reset_provider(token)
            token=osint_ai.use_provider("ollama",{"host":"127.0.0.1","port":11434,"model":"llama3"})
            try:
                found=self.call("osint_entities",target_id=self.target_id)
                client=ai.set_client({"id":"c1","provider":"claude"})
                try:self.assert_clean(self.call("osint_entities",target_id=self.target_id))
                finally:ai.reset_client(client)
            finally:osint_ai.reset_provider(token)
        self.assertIn("Jane Example",json.dumps(found))
        self.assertEqual("local_only",found["personal"]["mode"])
    def test_cloud_models_are_not_local(self):
        self.assertFalse(osint_ai.provider_state("ollama",{"host":"localhost","model":"gpt-oss:120b-cloud"})["local"])
        self.assertTrue(osint_ai.provider_state("lmstudio",{"host":"[::1]"})["local"])
        self.assertFalse(osint_ai.provider_state("api",{"host":"127.0.0.1"})["local"])
    def test_entity_timeline_graph_paths_are_masked(self):
        person=self.ref("person")
        detail=self.call("osint_entity",target_id=self.target_id,ref=person)
        self.assert_clean(detail)
        self.assertTrue(detail["history"])
        self.assert_clean(self.call("osint_timeline",target_id=self.target_id))
        graph=self.call("osint_graph",target_id=self.target_id)
        self.assert_clean(graph);self.assertTrue(graph["nodes"])
        paths=self.call("osint_paths",target_id=self.target_id,start_ref=person,end_ref="tgt:"+self.target_id)
        self.assert_clean(paths);self.assertEqual("found",paths["status"])
    def test_graph_and_paths_cover_loot_and_hosts_without_secrets(self):
        from Cores.Services import loot_checks,loot_service
        loot_id=loot_service.add({"kind":"password","username":"alice.loot","secret":"Corp-Pass-2026","target_id":self.target_id,"source":"secretsdump"})["item"]["id"]
        loot_checks.add_check({"loot_id":loot_id,"host":"198.51.100.7","service":"ssh","port":22,"result":"admin"})
        graph=self.call("osint_graph",target_id=self.target_id)
        text=self.assert_clean(graph)
        self.assertNotIn("Corp-Pass-2026",text);self.assertNotIn("alice.loot",text)
        credential=next(node for node in graph["nodes"] if node["type"]=="credential")
        self.assertEqual("loot:%d"%loot_id,credential["id"]);self.assertEqual("Password",credential["detail"]["loot_kind"])
        host=next(node for node in graph["nodes"] if node["id"].startswith("hg:h:"))
        self.assertIn(("works_on","host"),{(edge["relation"],edge["origin"]) for edge in graph["edges"] if edge["from"]==credential["id"] and edge["to"]==host["id"]})
        near=self.call("osint_graph",target_id=self.target_id,focus=credential["id"],depth=1)
        self.assertEqual({credential["id"],host["id"]},{node["id"] for node in near["nodes"]})
        only=self.call("osint_graph",target_id=self.target_id,types=["credential"])
        self.assertEqual({"credential"},{node["type"] for node in only["nodes"] if node["id"]!=only["root"]})
        self.assertLessEqual(len(self.call("osint_graph",target_id=self.target_id,max_nodes=2)["nodes"]),2)
        paths=self.call("osint_paths",target_id=self.target_id,start_ref=credential["id"],end_ref=host["id"],max_hops=2,relations=["works_on"])
        self.assert_clean(paths);self.assertEqual(("found",1),(paths["status"],paths["hops"]))
        self.assertNotIn("alice.loot",json.dumps(paths))
        self.assertEqual("no_match",self.call("osint_paths",target_id=self.target_id,start_ref=credential["id"],end_ref=host["id"],relations=["has_email"])["status"])
        for bad in ({"start_ref":"../x","end_ref":host["id"]},{"start_ref":credential["id"],"end_ref":"hg:h:000000000000"},{"start_ref":credential["id"],"end_ref":host["id"],"max_hops":9},{"start_ref":credential["id"],"end_ref":host["id"],"relations":["knows"]}):
            with self.assertRaises(ValueError):self.call("osint_paths",target_id=self.target_id,**bad)
        with self.assertRaises(ValueError):self.call("osint_graph",target_id=self.target_id,focus="hg:h:../../etc")
    def test_held_items_are_masked(self):
        found=self.call("osint_held_list",target_id=self.target_id)
        text=self.assert_clean(found)
        self.assertEqual(1,found["total"])
        self.assertIn("s***@gmail.com",text)
        self.assertNotIn("batch",found["items"][0])
    def test_reads_are_audited_with_counts_only(self):
        self.call("osint_entities",target_id=self.target_id)
        events=[call.args for call in self.logged.call_args_list if call.args and call.args[0]=="osint_ai_read"]
        self.assertTrue(events)
        detail=events[-1][1]
        self.assertIn("profile="+self.target_id,detail)
        self.assertIn("mode=never",detail)
        self.assertIn("person:1",detail)
        for value in PERSONAL+("Example Corp",):self.assertNotIn(value,detail)
    def test_unknown_profile_and_bad_refs_fail(self):
        with self.assertRaises(ValueError):self.call("osint_entities",target_id="0123456789abcdef")
        with self.assertRaises(ValueError):self.call("osint_entity",target_id=self.target_id,ref="rec:employees:r_000000000000")
        with self.assertRaises(ValueError):self.call("osint_entities",target_id="../x")
class WriteTests(Base):
    def last(self,name):return [call for call in self.check.calls if call["name"]==name][-1]
    def test_quick_add_always_asks_and_lands_unchecked_as_ai(self):
        line='person "John Sample" has_email email "john@example.com"'
        preview=self.call("osint_quick_add",target_id=self.target_id,line=line,preview_only=True)
        self.assertFalse(preview["saved"])
        self.assertFalse(self.last("osint_quick_add")["force_ask"])
        saved=self.call("osint_quick_add",target_id=self.target_id,line=line)
        self.assertTrue(saved["saved"])
        call=self.last("osint_quick_add")
        self.assertTrue(call["force_ask"])
        self.assertIn("John Sample",call["shown"][0][1])
        self.assertNotIn("John",json.dumps(call["arguments"]))
        record=next(item for item in self.records("employees") if item["fields"]["full_name"]["value"]=="John Sample")
        self.assertTrue(record.get("unchecked"))
        self.assertEqual("ai",self.profile()["imports"][-1]["by"])
    def test_a_refused_write_changes_nothing(self):
        server=Server();tools.register(server,Check(deny=("osint_quick_add","osint_link_add","osint_ingest","osint_review_decide")))
        before=json.dumps(self.profile(),sort_keys=True)
        with self.assertRaises(ai.AIPermissionError):server.tools["osint_quick_add"](target_id=self.target_id,line='person "John Sample"')
        with self.assertRaises(ai.AIPermissionError):server.tools["osint_ingest"](target_id=self.target_id,batch={"fields":{"online.domains":["b.example.com"]}})
        self.assertEqual(before,json.dumps(self.profile(),sort_keys=True))
    def test_link_add_asks_and_is_stored_as_ai(self):
        person=self.ref("person")
        link=self.call("osint_link_add",target_id=self.target_id,from_ref=person,to_ref="tgt:"+self.target_id,relation="member_of",confidence="high",note="seen on the website")
        call=self.last("osint_link_add")
        self.assertTrue(call["force_ask"])
        self.assertIn("Jane Example",call["shown"][0][1])
        stored=links.list_for(self.workspace_id,self.target_id)
        self.assertEqual(("ai","ai","member_of"),(stored[0]["source"],stored[0]["created_by"],stored[0]["relation"]))
        self.assertEqual("member_of",link["relation"])
        with self.assertRaises(ValueError):self.call("osint_link_add",target_id=self.target_id,from_ref=person,to_ref=person,relation="knows")
    def test_review_decide_needs_a_reason_for_personal_data_and_asks(self):
        held_id=held.list_for(self.workspace_id,self.target_id)[0]["id"]
        with self.assertRaises(ValueError):self.call("osint_review_decide",target_id=self.target_id,ids=[held_id],action="keep")
        result=self.call("osint_review_decide",target_id=self.target_id,ids=[held_id],action="skip")
        self.assertEqual(1,result["skipped"])
        call=self.last("osint_review_decide")
        self.assertTrue(call["force_ask"])
        self.assertIn("someone@gmail.com",call["shown"][0][1])
        self.assertNotIn("gmail",json.dumps(call["arguments"]))
    def test_ingest_tool_output_goes_through_the_policy(self):
        with open(os.path.join(FIXTURES,"theharvester.txt"),encoding="utf-8") as handle:output=handle.read()
        preview=self.call("osint_ingest",target_id=self.target_id,output=output,preview_only=True)
        self.assertIn("counts",preview)
        self.assertFalse(self.last("osint_ingest")["force_ask"])
        self.assert_clean(preview)
        before=len(self.profile()["imports"])
        saved=self.call("osint_ingest",target_id=self.target_id,output=output)
        self.assertTrue(self.last("osint_ingest")["force_ask"])
        self.assertTrue(saved["import_id"])
        self.assertTrue(saved["osint"]["unchecked"])
        self.assertEqual(before+1,len(self.profile()["imports"]))
        self.assertEqual("ai",self.profile()["imports"][-1]["by"])
    def test_ingest_validates_its_input(self):
        with self.assertRaises(ValueError):self.call("osint_ingest",target_id=self.target_id)
        with self.assertRaises(ValueError):self.call("osint_ingest",target_id=self.target_id,output="x",batch={"fields":{}})
        with self.assertRaises(ValueError):self.call("osint_ingest",target_id=self.target_id,output="Nmap scan report for 10.0.0.1\nHost is up.\n22/tcp open ssh\n",fmt="nmap")
    def test_ingest_batch_lands_as_ai_and_holds_personal_mail(self):
        saved=self.call("osint_ingest",target_id=self.target_id,batch={"fields":{"company.business_emails":["press@example.com","private@yahoo.com"]}})
        self.assertEqual("ai",saved["source"])
        self.assertEqual(1,saved["osint"]["held"])
        self.assertNotIn("private@yahoo.com",json.dumps(self.profile()))
class UnauthorizedTests(Base):
    authorized=False
    def setUp(self):
        OsintCase.setUp(self)
        provider=osint_ai._PROVIDER.set(None);self.addCleanup(osint_ai.reset_provider,provider)
        self.server=Server();self.check=Check()
        tools.register(self.server,self.check)
        self.notify=mock.patch.object(tools._app_tools,"notify_ui",lambda kind:True);self.notify.start()
        self.audit=mock.patch.object(security_service,"log_audit_event",return_value={});self.logged=self.audit.start()
    def test_writes_need_an_authorization(self):
        with self.assertRaises(ValueError) as error:self.call("osint_quick_add",target_id=self.target_id,line='domain "a.example.com"')
        self.assertIn("authorization",str(error.exception).lower())
class ProfileViewTests(Base):
    def test_profile_view_helper_masks_personal_sections(self):
        from Cores.Bridge import mcp_profile_tools
        from Cores.Services.profiles import element_config
        row=self.row()
        view=mcp_profile_tools.profile_view(row,element_config.load())
        self.assertIn("Jane Example",json.dumps(view))
        masked=osint_ai.mask_profile_view(view,row)
        text=self.assert_clean(masked)
        self.assertIn("IT Manager",text)
        self.assertEqual("never",masked["osint_personal"]["mode"])
        with settings("local_only"),mock.patch.object(osint_ai,"current_provider",lambda:{"provider":"ollama","local":True}):self.assertIs(view,osint_ai.mask_profile_view(view,row))
if __name__=="__main__":unittest.main()
