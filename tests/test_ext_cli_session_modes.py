import json,os,shlex,unittest
from unittest import mock
from _isolate import IsolatedData,ROOT
from Cores.Services import ai_service as ai
from Cores.Services import ext_agents_service as ext
from Cores.Services import ext_cli_launch as cli
from Cores.Services import ext_connections_service as conn
from Cores.Services import security_service as security
from Cores.Bridge import ext_agents_api
DANGEROUS=("danger-full-access","--dangerously-bypass-approvals-and-sandbox","--yolo","bypassPermissions","--dangerously-skip-permissions","--allow-dangerously-skip-permissions","--full-auto","--dangerously-bypass-hook-trust","-p","--print","exec")
class SessionModeCase(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData();self.directory=self.isolated.start()
        self.environment=mock.patch.dict(os.environ,{"XDG_DATA_HOME":os.path.join(self.directory,"xdg data home"),"LOCALAPPDATA":os.path.join(self.directory,"local app data")})
        self.environment.start()
        ai.revoke_session_grant()
        for tool in cli.MODE_TOOLS:cli.end_session(tool)
    def tearDown(self):
        for tool in cli.MODE_TOOLS:cli.end_session(tool)
        ai.revoke_session_grant()
        self.environment.stop()
        self.isolated.stop()
    def connected(self,tool):
        with open(conn.connection_file(tool),"w") as handle:handle.write("{}")
    def found(self,path="/opt/tools/cli"):return mock.patch.object(conn,"find_cli",return_value=(path,"PATH"))
    def audit_details(self):return [row.get("detail","") for row in security.list_audit_events(200) if row.get("event")=="ext_cli_session"]
class ModeArgumentTests(SessionModeCase):
    def test_codex_flags_per_mode(self):
        self.assertEqual(["-a","on-request"],cli.mode_args("codex_cli","ask"))
        self.assertEqual(["-a","never","-s","workspace-write","-c","mcp_servers.loya-note.default_tools_approval_mode=approve"],cli.mode_args("codex_cli","allow_all"))
        self.assertEqual([],cli.mode_args("codex_cli",""))
    def test_claude_flags_per_mode(self):
        self.assertEqual(["--permission-mode","default"],cli.mode_args("claude_code","ask"))
        self.assertEqual(["--permission-mode","acceptEdits","--settings",cli.claude_settings_path()],cli.mode_args("claude_code","allow_all"))
        self.assertEqual([],cli.mode_args("claude_code",""))
    def test_no_mode_ever_turns_the_sandbox_off(self):
        for tool in conn.TOOLS:
            for mode in ("",)+cli.SESSION_MODES:
                arguments=cli.mode_args(tool,mode)
                for bad in DANGEROUS:self.assertNotIn(bad,arguments,(tool,mode))
                for bad in cli.FORBIDDEN_ARGS:self.assertNotIn(bad," ".join(arguments),(tool,mode))
        self.assertEqual("workspace-write",cli.mode_args("codex_cli","allow_all")[3])
    def test_hermes_agent_and_unknown_modes(self):
        self.assertEqual([],cli.mode_args("hermes_agent","allow_all"))
        for bad in ("yolo","ALLOW_ALL","allow_all --yolo","danger-full-access",{"mode":"ask"},7):
            with self.assertRaises(cli.LaunchError):cli.mode_args("codex_cli",bad)
        with self.assertRaises(cli.LaunchError):cli.mode_args("bogus","ask")
    def test_claude_settings_keep_a_sandbox_and_allow_only_the_loya_server(self):
        with mock.patch.object(cli,"_IS_WINDOWS",False):linux=cli.claude_settings()
        with mock.patch.object(cli,"_IS_WINDOWS",True):windows=cli.claude_settings()
        self.assertEqual({"allow":["mcp__loya-note__*"]},linux["permissions"])
        self.assertEqual({"enabled":True,"autoAllowBashIfSandboxed":True,"failIfUnavailable":True},linux["sandbox"])
        self.assertEqual({"permissions":{"allow":["mcp__loya-note__*"]}},windows)
        for settings in (linux,windows):
            text=json.dumps(settings)
            for bad in ("bypassPermissions","Bash(","\"Bash\"","defaultMode","dangerously","allowUnsandboxedCommands"):self.assertNotIn(bad,text)
    def test_the_settings_file_is_outside_the_working_folder_and_no_user_config(self):
        path=cli.claude_settings_path()
        workspace=cli.workspace("claude_code")
        self.assertEqual(os.path.dirname(workspace),os.path.dirname(path))
        self.assertFalse(os.path.abspath(path).startswith(os.path.abspath(workspace)+os.sep))
        for part in (".claude",".codex","config.toml"):self.assertNotIn(part,path)
    def test_notes_say_what_each_mode_does(self):
        for tool in cli.MODE_TOOLS:
            for mode in cli.SESSION_MODES:
                notes=cli.mode_notes(tool,mode)
                self.assertTrue(notes,(tool,mode))
                for note in notes:self.assertNotRegex(note,"[\u2013\u2014\u2026]")
        self.assertIn("scope warning"," ".join(cli.mode_notes("codex_cli","allow_all")))
        with mock.patch.object(cli,"_IS_WINDOWS",True):self.assertIn("no sandbox on Windows"," ".join(cli.mode_notes("claude_code","allow_all")))
        self.assertEqual([],cli.mode_notes("hermes_agent","allow_all"))
class LaunchLineTests(SessionModeCase):
    def test_lines_per_shell(self):
        self.connected("codex_cli")
        with self.found("/opt/tools/codex"):
            result=cli.launch_command("codex_cli","shell","allow_all");key=result["session"]
            self.assertRegex(key,r"^lcs_[0-9a-f]{32}$")
            self.assertEqual("LOYA_CLI_SESSION="+key+" /opt/tools/codex -a never -s workspace-write -c mcp_servers.loya-note.default_tools_approval_mode=approve -c mcp_servers.loya-note.env.LOYA_CLI_SESSION="+key,result["line"])
            result=cli.launch_command("codex_cli","shell","ask");key=result["session"]
            self.assertEqual("LOYA_CLI_SESSION="+key+" /opt/tools/codex -a on-request -c mcp_servers.loya-note.env.LOYA_CLI_SESSION="+key,result["line"])
            result=cli.launch_command("codex_cli","shell")
            self.assertEqual(("/opt/tools/codex",""),(result["line"],result["session"]))
        with self.found("C:\\tools\\codex.cmd"):
            result=cli.launch_command("codex_cli","pwsh","allow_all");key=result["session"]
            self.assertEqual("try{$env:LOYA_CLI_SESSION='"+key+"';& 'C:\\tools\\codex.cmd' -a never -s workspace-write -c mcp_servers.loya-note.default_tools_approval_mode=approve -c mcp_servers.loya-note.env.LOYA_CLI_SESSION="+key+"}finally{Remove-Item Env:LOYA_CLI_SESSION -ErrorAction SilentlyContinue}",result["line"])
            result=cli.launch_command("codex_cli","cmd","ask");key=result["session"]
            self.assertEqual('set "LOYA_CLI_SESSION='+key+'"&"C:\\tools\\codex.cmd" -a on-request -c mcp_servers.loya-note.env.LOYA_CLI_SESSION='+key+'&set "LOYA_CLI_SESSION="',result["line"])
            cli.end_session("codex_cli")
            result=cli.launch_command("codex_cli","wsl:Ubuntu","allow_all")
            self.assertEqual(("","",""),(result["line"],result["mode"],result["badge"]))
            self.assertIsNone(cli.active_session("codex_cli"))
    def test_the_claude_settings_path_is_one_word_in_every_shell(self):
        self.connected("claude_code")
        path=cli.claude_settings_path()
        self.assertIn(" ",path)
        with self.found("/opt/tools/claude"):
            result=cli.launch_command("claude_code","shell","allow_all")
            self.assertEqual(["LOYA_CLI_SESSION="+result["session"],"/opt/tools/claude","--permission-mode","acceptEdits","--settings",path],shlex.split(result["line"]))
            self.assertIn("--settings '"+path.replace("'","''")+"'}finally{",cli.launch_command("claude_code","pwsh","allow_all")["line"])
            self.assertTrue(cli.launch_command("claude_code","cmd","allow_all")["line"].endswith('--settings "'+path+'"&set "LOYA_CLI_SESSION="'))
        with open(path,encoding="utf-8") as handle:self.assertEqual(cli.claude_settings(),json.load(handle))
    def test_cmd_refuses_a_path_it_cannot_quote(self):
        for bad in ('C:\\a"b\\x.json',"C:\\%TEMP%\\x.json","C:\\a\nb"):
            with self.assertRaises(cli.LaunchError):cli._shell_arg(bad,"cmd")
        self.assertEqual("'C:\\it''s here\\x.json'",cli._shell_arg("C:\\it's here\\x.json","powershell"))
        self.assertEqual("-a",cli._shell_arg("-a","powershell"))
    def test_os_terminal_gets_the_same_flags(self):
        self.connected("codex_cli")
        seen={}
        def opened(posix,cmd_line):
            seen.update(posix=posix,cmd=cmd_line)
            return {"opened":True,"terminal":"xterm"}
        with self.found("/opt/tools/codex"),mock.patch.object(conn,"_open_os_terminal",side_effect=opened):result=cli.launch_os_terminal("codex_cli","allow_all")
        key=result["session"]
        self.assertTrue(seen["posix"].endswith("&& LOYA_CLI_SESSION="+key+" /opt/tools/codex -a never -s workspace-write -c mcp_servers.loya-note.default_tools_approval_mode=approve -c mcp_servers.loya-note.env.LOYA_CLI_SESSION="+key),seen["posix"])
        self.assertTrue(seen["cmd"].endswith('&& set "LOYA_CLI_SESSION='+key+'"&"/opt/tools/codex" -a never -s workspace-write -c mcp_servers.loya-note.default_tools_approval_mode=approve -c mcp_servers.loya-note.env.LOYA_CLI_SESSION='+key+'&set "LOYA_CLI_SESSION="'),seen["cmd"])
        self.assertEqual(("allow_all","Allow all (sandbox)"),(result["mode"],result["badge"]))
        self.assertEqual("xterm",cli.active_session("codex_cli")["where"])
    def test_an_unknown_mode_starts_nothing(self):
        self.connected("codex_cli")
        with self.found():
            with self.assertRaises(cli.LaunchError):cli.launch_command("codex_cli","shell","everything")
            with self.assertRaises(cli.LaunchError):cli.launch_os_terminal("codex_cli","--yolo")
        self.assertIsNone(cli.active_session("codex_cli"))
class RememberedModeTests(SessionModeCase):
    def test_the_setting_is_kept_changed_and_cleared(self):
        self.assertEqual("",cli.remembered_mode("codex_cli"))
        state=cli.set_remembered_mode("codex_cli","allow_all")
        self.assertEqual("allow_all",state["tools"]["codex_cli"]["remembered"])
        self.assertEqual("",state["tools"]["claude_code"]["remembered"])
        self.assertEqual("allow_all",ext._store(ext._read_settings())[1]["cli_session_modes"]["codex_cli"])
        cli.set_remembered_mode("codex_cli","ask")
        self.assertEqual("ask",cli.remembered_mode("codex_cli"))
        cli.set_remembered_mode("codex_cli","")
        self.assertEqual("",cli.remembered_mode("codex_cli"))
    def test_the_setting_is_validated(self):
        for bad in ("yolo","allow_all ","danger-full-access"):
            with self.assertRaises(cli.LaunchError):cli.set_remembered_mode("codex_cli",bad)
        with self.assertRaises(cli.LaunchError):cli.set_remembered_mode("hermes_agent","ask")
        with self.assertRaises(cli.LaunchError):cli.set_remembered_mode("bogus","ask")
    def test_a_damaged_stored_value_is_ignored(self):
        with ext._settings_lock:
            data=ext._load_settings()
            extensions,store=ext._store(data)
            store["cli_session_modes"]={"codex_cli":"--yolo","claude_code":["allow_all"],"other":"ask"}
            extensions["external_agents"]=store
            data["extensions"]=extensions
            ext._write_settings(data)
        self.assertEqual("",cli.remembered_mode("codex_cli"))
        self.assertEqual("",cli.remembered_mode("claude_code"))
    def test_a_start_without_a_mode_uses_the_remembered_one(self):
        self.connected("codex_cli")
        cli.set_remembered_mode("codex_cli","allow_all")
        with self.found("/opt/tools/codex"):result=cli.launch_command("codex_cli","shell")
        self.assertEqual("allow_all",result["mode"])
        self.assertIn("-a never -s workspace-write",result["line"])
    def test_state_lists_both_modes_and_tools(self):
        state=cli.session_modes()
        self.assertEqual(["ask","allow_all"],[mode["id"] for mode in state["modes"]])
        self.assertEqual({"claude_code","codex_cli"},set(state["tools"]))
        self.assertEqual("Allow all commands for this session (runs inside the sandbox)",state["modes"][1]["label"])
        self.assertEqual("Ask me for each command",state["modes"][0]["label"])
class LoyaGrantTests(SessionModeCase):
    def levels(self,**changed):
        levels=ai.get_permission_levels()
        levels.update(changed)
        ai.set_permission_levels(levels)
    def decision(self,tool,name,session=None):
        client=cli.session_client(tool,self.session if session is None else session)
        token=ai.set_client(client)
        try:return ai.tool_decision(name)
        finally:ai.reset_client(token)
    def start(self,tool,mode):
        self.connected(tool)
        with self.found():result=cli.launch_command(tool,"shell",mode)
        self.session=result["session"]
        return result
    def test_allow_all_covers_ask_tools_but_never_deletes_runs_or_secrets(self):
        self.levels(notes_edit="ask",notes_add="ask",notes_delete="ask",terminal_run="ask",quickrun_run="ask")
        sensitive=sorted(ai._SENSITIVE_PERMISSION_KEYS)[0]
        self.levels(**{sensitive:"ask"})
        self.start("codex_cli","allow_all")
        self.assertEqual("allow",self.decision("codex_cli","notes_update"))
        self.assertEqual("allow",self.decision("codex_cli","notes_create"))
        self.assertEqual("ask",self.decision("codex_cli","notes_delete"))
        self.assertNotEqual("allow",self.decision("codex_cli","terminal_run"))
        self.assertEqual("ask",self.decision("codex_cli","quickrun_run"))
        self.assertEqual("ask",self.decision("codex_cli",ai.PERMISSION_TOOL_MAP[sensitive][0]))
        self.assertEqual("ask",self.decision("claude_code","notes_update",""))
        self.assertEqual("ask",ai.tool_decision("notes_update"))
        self.assertGreater(cli.active_session("codex_cli")["granted"],0)
    def test_deny_stays_denied(self):
        self.levels(notes_edit="deny")
        self.start("codex_cli","allow_all")
        self.assertEqual("deny",self.decision("codex_cli","notes_update"))
        self.levels(notes_edit="ask")
        self.assertEqual("ask",self.decision("codex_cli","notes_update"))
    def test_a_forced_ask_still_reaches_the_operator(self):
        self.levels(notes_edit="ask")
        self.start("codex_cli","allow_all")
        token=ai.set_client(cli.session_client("codex_cli",self.session))
        try:
            with mock.patch.object(ai,"request_approval",return_value="denied") as asked:
                with self.assertRaises(ai.AIPermissionError):ai.authorize("notes_update",{"note_id":1},force_ask=True)
            asked.assert_called_once()
            with mock.patch.object(ai,"request_approval",return_value="denied") as asked:
                self.assertEqual("allow",ai.authorize("notes_update",{"note_id":1}))
            asked.assert_not_called()
        finally:ai.reset_client(token)
    def test_grants_belong_to_the_launched_session_only(self):
        self.levels(notes_edit="ask")
        self.start("codex_cli","allow_all");first=self.session
        self.assertEqual("allow",self.decision("codex_cli","notes_update"))
        self.assertEqual("ask",self.decision("codex_cli","notes_update",""))
        self.assertEqual("ask",self.decision("codex_cli","notes_update","lcs_"+"0"*32))
        self.start("codex_cli","ask");second=self.session
        self.assertNotEqual(first,second)
        self.assertEqual("ask",self.decision("codex_cli","notes_update",second))
        self.assertEqual("allow",self.decision("codex_cli","notes_update",first))
        self.assertEqual("ask",cli.active_session("codex_cli")["mode"])
        self.assertEqual("ask",self.decision("claude_code","notes_update",first))
    def test_closing_the_terminal_tab_of_a_session_takes_its_grants_back(self):
        self.levels(notes_edit="ask")
        self.start("codex_cli","allow_all");first=self.session
        self.start("codex_cli","allow_all");second=self.session
        self.assertTrue(cli.bind_terminal(first,"tab-1"))
        self.assertFalse(cli.bind_terminal("lcs_"+"1"*32,"tab-2"))
        from Cores.Services import terminal_service
        terminal_service._terminal_closed_hooks("tab-1")
        self.assertEqual("ask",self.decision("codex_cli","notes_update",first))
        self.assertEqual("allow",self.decision("codex_cli","notes_update",second))
        self.assertTrue(any("Allow all session ended" in detail and "terminal tab was closed" in detail for detail in self.audit_details()))
    def test_the_server_scopes_a_request_to_a_known_session_only(self):
        from Cores.Services import mcp_local_service as local
        self.start("codex_cli","allow_all")
        plain=conn.client_for("codex_cli")
        self.assertEqual(self.session,local.scoped_client(dict(plain),{"x-loya-cli-session":self.session})["session_id"])
        for bad in ("","lcs_"+"2"*32,self.session+"x","../"+self.session):
            with self.subTest(bad=bad):self.assertEqual("",local.scoped_client(dict(plain),{"x-loya-cli-session":bad})["session_id"])
        self.assertEqual("",local.scoped_client(conn.client_for("claude_code"),{"x-loya-cli-session":self.session})["session_id"])
        external=dict(local.EXTERNAL_CLIENT)
        self.assertEqual(external,local.scoped_client(dict(external),{"x-loya-cli-session":self.session}))
        cli.end_session("codex_cli")
        self.assertEqual("",local.scoped_client(dict(plain),{"x-loya-cli-session":self.session})["session_id"])
    def test_the_stdio_bridge_forwards_the_session_from_its_environment(self):
        from Cores.Bridge import mcp_cli_bridge as bridge
        key="lcs_"+"a"*32
        with mock.patch.dict(os.environ,{"LOYA_CLI_SESSION":key}):self.assertEqual({"X-Loya-Cli-Session":key},bridge.session_headers())
        for bad in ("","lcs_short","x"*40,"lcs_"+"a"*32+"\r\nX-Evil: 1"):
            with mock.patch.dict(os.environ,{"LOYA_CLI_SESSION":bad}):self.assertEqual({},bridge.session_headers())
    def test_ending_the_session_takes_the_grants_back(self):
        self.levels(notes_edit="ask")
        self.start("claude_code","allow_all")
        self.assertEqual("allow",self.decision("claude_code","notes_update"))
        state=cli.end_session("claude_code")
        self.assertIsNone(state["tools"]["claude_code"]["active"])
        self.assertEqual("ask",self.decision("claude_code","notes_update"))
        self.assertTrue(any("Allow all session ended by the operator" in detail for detail in self.audit_details()))
    def test_the_time_limit_ends_the_session(self):
        self.levels(notes_edit="ask")
        self.start("codex_cli","allow_all")
        session=cli.active_session("codex_cli")
        cli._expire_session(self.session+"x")
        self.assertIsNotNone(cli.active_session("codex_cli"))
        cli._expire_session(self.session)
        self.assertIsNone(cli.active_session("codex_cli"))
        self.assertEqual("ask",self.decision("codex_cli","notes_update"))
    def test_revoking_in_ai_roles_takes_the_grants_back(self):
        self.levels(notes_edit="ask")
        self.start("codex_cli","allow_all")
        ai.revoke_session_grant()
        self.assertEqual("ask",self.decision("codex_cli","notes_update"))
    def test_the_choice_is_audited_without_paths_or_tokens(self):
        self.levels(notes_edit="ask")
        self.start("codex_cli","allow_all")
        cli.set_remembered_mode("claude_code","ask")
        details=self.audit_details()
        self.assertTrue(any("Codex CLI: session started in a LOYA NG terminal tab, mode Allow all (sandbox)" in detail and "LOYA NG permissions allowed for this session" in detail for detail in details),details)
        self.assertTrue(any("Claude Code: remembered session mode set to Asks for each command" in detail for detail in details),details)
        for detail in details:
            self.assertNotIn(self.directory,detail)
            self.assertNotIn("token",detail.lower())
    def test_grant_helpers_refuse_what_is_not_theirs(self):
        self.levels(notes_edit="ask",notes_delete="ask",terminal_run="ask")
        self.assertEqual(["notes_edit"],ai.grant_session_keys(["notes_edit","notes_delete","terminal_run","bogus"],conn.client_for("codex_cli")))
        with self.assertRaises(ValueError):ai.grant_session_keys(["notes_edit"],{})
        self.assertNotIn("notes_delete",ai.session_grant_keys())
        ai.revoke_client_grants(conn.client_for("codex_cli"))
        self.assertEqual("ask",self.decision("codex_cli","notes_update",""))
class BridgeTests(SessionModeCase):
    def test_bridge_methods(self):
        api=ext_agents_api.ExternalAgentsAPI()
        self.connected("codex_cli")
        self.assertEqual("ask",api.cli_session_remember("codex_cli","ask")["tools"]["codex_cli"]["remembered"])
        with self.found("/opt/tools/codex"):
            self.assertTrue(api.cli_launch_command("codex_cli","shell")["line"].split(" ",1)[1].startswith("/opt/tools/codex -a on-request"))
            self.assertIn("-a never",api.cli_launch_command("codex_cli","shell","allow_all")["line"])
        self.assertEqual("allow_all",api.cli_session_modes()["tools"]["codex_cli"]["active"]["mode"])
        with self.found("/opt/tools/codex"):key=api.cli_launch_command("codex_cli","shell","allow_all")["session"]
        self.assertEqual({"bound":True},api.cli_session_tab(key,"tab-9"))
        self.assertEqual({"bound":False},api.cli_session_tab(None,"tab-9"))
        self.assertEqual({"bound":False},api.cli_session_tab(key,""))
        self.assertIsNone(api.cli_session_end("codex_cli")["tools"]["codex_cli"]["active"])
        with self.assertRaises(cli.LaunchError):api.cli_session_remember("codex_cli","yolo")
    def test_the_embedded_codex_runner_is_unchanged(self):
        with mock.patch.object(ext,"codex_path",return_value="codex-test"):arguments=ext.codex_argv({},"C:/fake-test/ws","http://127.0.0.1:8765/mcp",None)
        self.assertIn('approval_policy="never"',arguments)
        self.assertEqual("read-only",arguments[arguments.index("-s")+1])
        for bad in ("danger-full-access","--dangerously-bypass-approvals-and-sandbox","--yolo"):self.assertNotIn(bad,arguments)
    def test_no_user_config_file_is_written(self):
        with open(os.path.join(ROOT,"Cores","Services","ext_cli_launch.py"),encoding="utf-8") as handle:source=handle.read()
        for bad in ("config.toml",".claude.json","settings.local.json","expanduser(\"~\"),\".codex\"","expanduser(\"~\"),\".claude\""):self.assertNotIn(bad,source)
if __name__=="__main__":unittest.main()
