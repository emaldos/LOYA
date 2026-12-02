import asyncio,json,threading,time,unittest
from datetime import datetime,timezone
from unittest import mock
from _isolate import IsolatedData
from Cores import common_db
from Cores.Bridge import mcp_app_tools as app
from Cores.Bridge import mcp_profile_tools as tools
from Cores.Services import ai_service as ai
from Cores.Services import ai_chat_service as chat
from Cores.Services import commands_service as commands
from Cores.Services import mcp_local_service as local
from Cores.Services import terminal_service as terminal
from Cores.Services.profiles import resolve
SECRETS=("Winter2024!","Spring2024!","LootSecret-test-1","WifiPass-test","Key-value-one","Key-value-two")
def call(_tool,**arguments):
    ok,result=chat._call_tool(_tool,arguments)
    if not ok:raise AssertionError(f"{_tool} failed: {result}")
    return result
def fails(_tool,**arguments):
    ok,result=chat._call_tool(_tool,arguments)
    return None if ok else str(result)
class Base(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData();self.isolated.start()
        ai.revoke_session_grant()
        terminal.clear_ai_requests()
        local.forget_workspace_secrets()
    def tearDown(self):
        terminal.clear_ai_requests()
        common_db.set_locked(False)
        ai.revoke_session_grant()
        local.forget_workspace_secrets()
        self.isolated.stop()
    def seed(self):
        made=call("profile_create",name="web01",kind="host",fields={"network.ipv4_addresses":["10.0.0.5"],"online.domains":["acme.example"]})
        self.target_id=made["profile"]["id"]
        call("profile_values_add",target_id=self.target_id,field="element:Password",values=["Winter2024!","Spring2024!"])
        call("loot_add",secret="LootSecret-test-1",username="alice",kind="password",target_id=self.target_id)
        call("targets_set_live",target_id=self.target_id)
        self.other_id=call("profile_create",name="db01",fields={"network.ipv4_addresses":["10.0.0.20"]})["profile"]["id"]
        call("parameter_add",key="Wifi")
        call("element_config_set",name="Wifi",value_type="secret")
        call("profile_values_add",target_id=self.other_id,field="element:Wifi",values=["WifiPass-test"])
    def assert_no_secret(self,value):
        text=json.dumps(value,default=str)
        for secret in SECRETS:self.assertNotIn(secret,text)
    def add_run(self,command_id,text,snapshot,target_id):
        with common_db.connection(commands._db_path(),timeout=5) as connection:
            commands._ensure_schema(connection)
            commands._ensure_run_columns(connection,commands._db_path())
            connection.execute("INSERT INTO CommandRuns(command_id,src,text,target_snapshot,ran_at,target_id,profile) VALUES(?,?,?,?,?,?,?)",(command_id,"CommandsNotes",text,json.dumps(snapshot),datetime.now(timezone.utc).isoformat(),target_id,"db01"))
            connection.commit()
class CommandRunsTest(Base):
    def test_runs_hide_loot_secrets_and_secret_elements_of_any_profile(self):
        self.seed()
        command_id=call("commands_create",note_name="smb",category="Recon",sub_category="Runs",command="smbclient -U alice%{Password} //{IPv4}/c$")["id"]
        self.add_run(command_id,"smbclient -U alice%LootSecret-test-1 //10.0.0.20/c$ -k WifiPass-test -p Spring2024!",{"password":"Spring2024!","wifi":"WifiPass-test","ipv4":"10.0.0.20"},self.other_id)
        rows=commands.list_command_runs(command_id,"CommandsNotes")
        self.assertIn("LootSecret-test-1",rows[0]["text"])
        masked=app.mask_command_runs(rows)
        self.assert_no_secret(masked)
        self.assertEqual((app.MASK,"10.0.0.20"),(masked[0]["target_snapshot"]["wifi"],masked[0]["target_snapshot"]["ipv4"]))
        self.assertIn("//10.0.0.20/c$",masked[0]["text"])
        listed=call("command_runs",command_id=command_id,source="CommandsNotes")
        self.assert_no_secret(listed)
        self.assertEqual(1,listed["total"]);self.assertIn("smbclient -U alice%",listed["items"][0]["text"])
class GlobalMaskingTest(Base):
    def test_every_secret_of_the_workspace_is_collected(self):
        self.seed()
        call("loot_add",secret="ab",username="bob",kind="password")
        long_values,short_values=local.secret_value_sets()
        for secret in ("Winter2024!","Spring2024!","LootSecret-test-1","WifiPass-test"):self.assertIn(secret,long_values)
        self.assertIn("ab",short_values);self.assertNotIn("ab",long_values)
        self.assertNotIn(app.MASK,long_values)
        self.assertEqual(sorted(long_values,key=len,reverse=True),long_values)
    def test_tool_output_is_scrubbed_on_every_tool(self):
        self.seed()
        command_id=call("commands_create",note_name="wifi",category="Recon",sub_category="Mask",command="echo WifiPass-test LootSecret-test-1 {IPv4}")["id"]
        listed=call("commands_list")
        self.assert_no_secret(listed)
        self.assertIn("echo "+app.MASK,json.dumps(listed,ensure_ascii=False))
        self.assertTrue(command_id)
    def test_reveal_and_secret_values_stay_unmasked_when_allowed(self):
        self.seed()
        ai.set_permission_levels({"targets_secrets":"allow"})
        self.assertIn("LootSecret-test-1",json.dumps(call("loot_list",reveal=True)))
        self.assertIn("WifiPass-test",json.dumps(call("targets_secret_values",target_id=self.other_id)))
        self.assertNotIn("LootSecret-test-1",json.dumps(call("loot_list")))
    def test_short_secrets_are_masked_as_whole_values(self):
        masked=local.mask_live_secrets({"value":"ab","id":"ab","text":"cab x","items":["ab","abc"]},[],{"ab"})
        self.assertEqual({"value":app.MASK,"id":"ab","text":"cab x","items":[app.MASK,"abc"]},masked)
        text=local._masked_text(json.dumps({"value":"ab","ref":"ab"}),[],frozenset({"ab"}))
        self.assertEqual({"value":app.MASK,"ref":"ab"},json.loads(text))
        self.assertEqual("plain ab text",local._masked_text("plain ab text",[],frozenset({"ab"})))
        self.assertEqual(app.MASK,local._masked_text("ab",[],frozenset({"ab"})))
    def test_short_loot_secret_never_reaches_the_ai_as_a_field(self):
        self.seed()
        call("loot_add",secret="xy",username="carol",kind="password")
        call("profile_values_add",target_id=self.other_id,field="online.domains",values=["xy.example"])
        view=call("profile_get",target_id=self.other_id)
        self.assertIn("xy.example",json.dumps(view))
        self.assertEqual(app.MASK,local.mask_live_secrets({"value":"xy"})["value"])
    def test_the_collection_is_cached_by_the_store_signature_and_capped(self):
        self.seed()
        local.forget_workspace_secrets()
        with mock.patch.object(local,"_profile_secrets",wraps=local._profile_secrets) as spy:
            first=local.workspace_secret_values()
            self.assertEqual(first,local.workspace_secret_values())
            self.assertEqual(1,spy.call_count)
            call("loot_add",secret="Fresh-loot-test",username="dave",kind="password")
            self.assertIn("Fresh-loot-test",local.workspace_secret_values())
            self.assertEqual(2,spy.call_count)
        local.forget_workspace_secrets()
        with mock.patch.object(local,"SECRET_VALUES_MAX",2):self.assertEqual(2,len(local.workspace_secret_values()))
        local.forget_workspace_secrets()
class ElementTypeTest(Base):
    def test_a_secret_element_cannot_leave_secret_over_mcp(self):
        self.seed()
        message=fails("element_config_set",name="Wifi",value_type="text")
        self.assertIn("operator",message);self.assertIn("{Wifi}",message)
        self.assertIn("operator",fails("element_config_reset",name="Wifi"))
        self.assertEqual("secret",call("element_config_get",name="Wifi")["value_type"])
        self.assert_no_secret(call("profile_get",target_id=self.other_id))
        self.assert_no_secret(call("targets_list"))
        self.assert_no_secret(call("profile_run_candidates",texts=["{Wifi}"],target_id=self.other_id))
        self.assertTrue(call("element_config_set",name="Wifi",multi=True)["multi"])
        self.assertEqual("secret",call("element_config_reset",name="Password")["value_type"])
        call("parameter_add",key="Plainthing")
        self.assertEqual("secret",call("element_config_set",name="Plainthing",value_type="secret")["value_type"])
class ApprovalTextTest(Base):
    def approve_all(self,count,seen):
        def run():
            end=time.time()+20
            while time.time()<end and len(seen)<count:
                rows=ai.pending_approvals()
                if rows:
                    seen.append(rows[0]);ai.resolve_approval(rows[0]["id"],"once")
                time.sleep(0.02)
        worker=threading.Thread(target=run,daemon=True);worker.start()
        return worker
    def test_create_and_ingest_show_their_values(self):
        self.seed()
        ai.set_permission_levels({"targets_add":"ask","targets_edit":"ask"})
        seen=[]
        worker=self.approve_all(2,seen)
        call("profile_create",name="edge01",fields={"network.ipv4_addresses":["10.9.9.9"]},records={"hosts":[{"host_name":"edge-host","ipv4_addresses":["10.9.9.9"]}]},ports=[{"port":443,"protocol":"tcp","status":"open","service":"https"}])
        call("profile_ingest",target_id=self.target_id,batch={"label":"osint","fields":{"network.subdomains":["vpn.acme.example"],"element:Password":["Ingest-secret-test"]}})
        worker.join(25)
        self.assertEqual(2,len(seen))
        created=json.dumps(seen[0],ensure_ascii=False)
        for text in ("network.ipv4_addresses: 10.9.9.9","hosts[1].host_name: edge-host","ports: 443/tcp open https"):self.assertIn(text,created)
        ingested=json.dumps(seen[1],ensure_ascii=False)
        self.assertIn("network.subdomains: vpn.acme.example",ingested);self.assertIn("element:Password: "+app.MASK,ingested)
        self.assertNotIn("Ingest-secret-test",ingested)
        self.assert_no_secret(seen)
    def test_approval_rows_are_cut_and_capped(self):
        self.assertTrue(tools._approval_value("x"*500).startswith("x"*tools.APPROVAL_VALUE_MAX+"..."))
        text=tools.approval_text([("network.subdomains",f"h{index}.example") for index in range(tools.SHOWN_IN_APPROVAL+5)])
        self.assertIn("... and 5 more not shown",text)
        self.assertEqual(tools.SHOWN_IN_APPROVAL+1,len(text.split("\n")))
        self.assertIn("element:Password: "+app.MASK,tools.approval_text([("element:Password","Plain-test")]))
class ChooseMessageTest(Base):
    def test_choose_messages_pass_through_the_scrubber(self):
        self.seed()
        call("profile_values_add",target_id=self.target_id,field="element:ApiKey",values=["Key-value-one","Key-value-two"])
        state=next(item for item in resolve.run_candidates(["{ApiKey}"],self.target_id)["elements"] if item["name"]=="ApiKey")
        message=resolve._choose_message(state)
        self.assertIn("Choose a value for {ApiKey}",message)
        self.assert_no_secret(tools.hide_secrets(message))
        from mcp.server.mcpserver import exceptions
        if not hasattr(exceptions,"UnexpectedToolError"):self.skipTest("mcp < 2.2")
        class Server:
            async def call_tool(self,name,arguments,context=None):raise exceptions.UnexpectedToolError("x") from ValueError(message)
        with self.assertRaises(exceptions.ToolError) as caught:asyncio.run(local.passthrough_expected_errors(Server()).call_tool("quickrun_run",{}))
        self.assertIn("Choose a value for {ApiKey}",str(caught.exception));self.assert_no_secret(str(caught.exception))
        command_id=call("commands_create",note_name="api",category="Recon",sub_category="Choose",command="curl -H {ApiKey} https://{Domain}/")["id"]
        ai.set_permission_levels({"quickrun_run":"ask"})
        refused=fails("quickrun_run",command_id=command_id)
        self.assertIn("Choose a value for {ApiKey}",refused);self.assert_no_secret(refused)
if __name__=="__main__":
    unittest.main()
