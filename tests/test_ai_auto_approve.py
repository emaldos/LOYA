import json,os,types,unittest
from unittest import mock
from _isolate import IsolatedData
from Cores.Services import ai_service as ai
from Cores.Services import ext_agents_service as ext
from Cores.Services import ext_cli_launch as cli
from Cores.Services import ext_connections_service as conn
from Cores.Services import security_service as security
from Cores.Services import terminal_service as terminal
from Cores.Services import work_export
from Cores.Bridge import api as bridge_api
FORBIDDEN=("danger-full-access","--dangerously-bypass-approvals-and-sandbox","--yolo","bypassPermissions","--dangerously-skip-permissions","--allow-dangerously-skip-permissions","--dangerously-bypass-hook-trust")
WIDE_TOOLS=["Bash","Read","Write","Edit","MultiEdit","Glob","Grep","WebFetch","WebSearch","NotebookEdit","TodoWrite"]
SENSITIVE_KEY="zz_auto_approve_sensitive"
SENSITIVE_TOOL="zz_auto_approve_sensitive_read"
def forget_permission(key):
    entity,action=ai.PERMISSION_LABELS.pop(key,("",""))
    ai.PERMISSION_TOOL_MAP.pop(key,None)
    ai._DEFAULT_LEVELS.pop(key,None)
    ai._SENSITIVE_PERMISSION_KEYS.discard(key)
    ai._DELETE_PERMISSION_KEYS.discard(key)
    ai._SHELL_PERMISSION_KEYS.discard(key)
    ai._ENTITY_ACTIONS.pop(entity,None)
class AutoApproveCase(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData();self.directory=self.isolated.start()
        self.environment=mock.patch.dict(os.environ,{"XDG_DATA_HOME":os.path.join(self.directory,"xdg data home"),"LOCALAPPDATA":os.path.join(self.directory,"local app data")})
        self.environment.start()
        ai.revoke_session_grant()
        terminal.clear_ai_requests()
        for tool in cli.MODE_TOOLS:cli.end_session(tool)
    def tearDown(self):
        for tool in cli.MODE_TOOLS:cli.end_session(tool)
        terminal.clear_ai_requests()
        ai.revoke_session_grant()
        self.environment.stop()
        self.isolated.stop()
    def no_card(self):return mock.patch.object(ai,"request_approval",side_effect=AssertionError("the approval card was shown"))
    def card(self,outcome="denied"):return mock.patch.object(ai,"request_approval",return_value=outcome)
    def audit(self,event):return [row.get("detail","") for row in security.list_audit_events(300) if row.get("event")==event]
class SwitchTests(AutoApproveCase):
    def test_it_is_off_by_default(self):
        self.assertEqual({"enabled":False,"deletes":False},ai.auto_approve_state())
        self.assertFalse(ai.auto_approve_enabled())
        self.assertFalse(ai.auto_approves("notes_edit"))
        self.assertEqual("ask",ai.terminal_approval_mode())
    def test_the_switches_take_only_true_or_false(self):
        for bad in ("true",1,"on",{"enabled":True}):
            with self.assertRaises(ValueError):ai.set_auto_approve(bad)
            with self.assertRaises(ValueError):ai.set_auto_approve(True,bad)
        self.assertFalse(ai.auto_approve_enabled())
    def test_a_stored_value_that_is_not_true_is_off(self):
        for stored in ("true",1,"on",[True]):
            data=ai._load_settings();extensions=ai._extensions(data);extensions["ai_auto_approve"]=stored;extensions["ai_auto_approve_deletes"]=stored;data["extensions"]=extensions;ai._write_settings(data)
            self.assertEqual({"enabled":False,"deletes":False},ai.auto_approve_state(),stored)
    def test_deletes_need_the_main_switch_and_go_off_with_it(self):
        with self.assertRaises(ValueError):ai.set_auto_approve(None,True)
        self.assertEqual({"enabled":False,"deletes":False},ai.auto_approve_state())
        ai.set_auto_approve(True)
        self.assertEqual({"enabled":True,"deletes":False},ai.auto_approve_state())
        ai.set_auto_approve(None,True)
        self.assertEqual({"enabled":True,"deletes":True},ai.auto_approve_state())
        ai.set_auto_approve(False)
        self.assertEqual({"enabled":False,"deletes":False},ai.auto_approve_state())
        ai.set_auto_approve(True)
        self.assertEqual({"enabled":True,"deletes":False},ai.auto_approve_state())
    def test_every_toggle_is_in_the_audit_log(self):
        ai.set_auto_approve(True);ai.set_auto_approve(None,True);ai.set_auto_approve(False)
        details=" | ".join(self.audit("ai_auto_approve"))
        for text in ("turned on","deletes are approved without asking too","turned off","deletes ask again"):self.assertIn(text,details)
        before=len(self.audit("ai_auto_approve"))
        ai.set_auto_approve(False)
        self.assertEqual(before,len(self.audit("ai_auto_approve")))
    def test_the_roles_state_and_the_bridge_carry_it(self):
        bridge=bridge_api.AIAPI()
        self.assertFalse(bridge.roles_state()["auto_approve"]["enabled"])
        state=bridge.set_auto_approve(True)
        self.assertTrue(state["auto_approve"]["enabled"]);self.assertFalse(state["auto_approve"]["deletes"])
        self.assertTrue(state["auto_approve"]["changes"]);self.assertTrue(state["auto_approve"]["still_asks"])
        self.assertEqual(("allow","ask"),(state["terminal_approval"],state["terminal_approval_saved"]))
        self.assertTrue(bridge.auto_approve()["enabled"])
        for line in state["auto_approve"]["changes"]+state["auto_approve"]["still_asks"]:self.assertNotRegex(line,"[\u2013\u2014…]")
    def test_it_fails_closed_when_the_settings_cannot_be_read(self):
        ai.set_auto_approve(True)
        with mock.patch.object(ai,"_known_settings",side_effect=ai._settings_file.SettingsUnreadable("x")):
            self.assertEqual({"enabled":False,"deletes":False},ai.auto_approve_state())
            self.assertFalse(ai.auto_approves("notes_edit"))
    def test_the_work_export_never_carries_the_auto_approve_switches(self):
        portable=work_export.PORTABLE_SETTINGS["extensions"]
        for key in ("ai_permissions","ai_terminal_approval"):self.assertIn(key,portable)
        for key in (ai.AUTO_APPROVE_SETTING,ai.AUTO_APPROVE_DELETES_SETTING):self.assertNotIn(key,portable)
class AuthorizeTests(AutoApproveCase):
    def setUp(self):
        super().setUp()
        ai.register_permission(SENSITIVE_KEY,"Zz auto approve","Read",[SENSITIVE_TOOL],sensitive=True)
        ai.set_permission_levels({"notes_edit":"ask","notes_delete":"ask","commands_delete":"deny",SENSITIVE_KEY:"ask"})
    def tearDown(self):
        forget_permission(SENSITIVE_KEY)
        super().tearDown()
    def test_ask_shows_the_card_while_the_switch_is_off(self):
        with self.card("denied") as asked:
            with self.assertRaises(ai.AIPermissionError):ai.authorize("notes_update",{"note_id":1})
        self.assertEqual(1,asked.call_count)
    def test_ask_passes_without_the_card_and_is_audited_as_auto_approved(self):
        ai.set_auto_approve(True)
        with self.no_card():self.assertEqual("allow",ai.authorize("notes_update",{"note_id":7}))
        rows=[row for row in ai.activity(20) if "notes_update" in row.get("detail","")]
        self.assertTrue(rows)
        self.assertIn("auto approved",rows[0]["detail"]);self.assertIn("note_id=7",rows[0]["detail"]);self.assertTrue(rows[0]["success"])
    def test_deny_stays_denied(self):
        ai.set_auto_approve(True);ai.set_auto_approve(None,True)
        with self.no_card():
            with self.assertRaises(ai.AIPermissionError):ai.authorize("commands_delete",{"command_id":1})
            with self.assertRaises(ai.AIPermissionError):ai.authorize("zz_not_a_tool",{})
        self.assertFalse(ai.auto_approves("zz_not_a_key"))
    def test_deletes_still_ask_until_their_own_switch_is_on(self):
        ai.set_auto_approve(True)
        with self.card("denied") as asked:
            with self.assertRaises(ai.AIPermissionError):ai.authorize("notes_delete",{"note_id":1})
        self.assertEqual(1,asked.call_count)
        ai.set_auto_approve(None,True)
        with self.no_card():self.assertEqual("allow",ai.authorize("notes_delete",{"note_id":1}))
        self.assertIn("auto approved",ai.activity(5)[0]["detail"])
    def test_sensitive_keys_always_ask(self):
        ai.set_auto_approve(True);ai.set_auto_approve(None,True)
        self.assertFalse(ai.auto_approves(SENSITIVE_KEY))
        with self.card("denied") as asked:
            with self.assertRaises(ai.AIPermissionError):ai.authorize(SENSITIVE_TOOL,{})
        self.assertEqual(1,asked.call_count)
    def test_the_real_sensitive_keys_are_never_auto_approved(self):
        from Cores.Bridge import mcp_server
        ai.set_auto_approve(True);ai.set_auto_approve(None,True)
        self.assertTrue(ai._SENSITIVE_PERMISSION_KEYS-{SENSITIVE_KEY})
        for key in ai._SENSITIVE_PERMISSION_KEYS:self.assertFalse(ai.auto_approves(key),key)
        self.assertTrue(mcp_server)
    def test_a_forced_question_is_still_asked(self):
        ai.set_auto_approve(True);ai.set_auto_approve(None,True)
        for tool in ("notes_update","notes_delete","notes_list"):
            with self.card("denied") as asked:
                with self.assertRaises(ai.AIPermissionError):ai.authorize(tool,{},force_ask=True)
            self.assertEqual(1,asked.call_count,tool)
    def test_allow_is_not_relabelled(self):
        ai.set_auto_approve(True)
        with self.no_card():self.assertEqual("allow",ai.authorize("notes_list",{}))
        self.assertNotIn("auto approved",ai.activity(5)[0]["detail"])
    def test_turning_it_off_brings_the_card_back(self):
        ai.set_auto_approve(True);ai.set_auto_approve(False)
        with self.card("denied") as asked:
            with self.assertRaises(ai.AIPermissionError):ai.authorize("notes_update",{"note_id":1})
        self.assertEqual(1,asked.call_count)
class TerminalTests(AutoApproveCase):
    def setUp(self):
        super().setUp()
        ai.set_permission_levels({"terminal_read":"allow","terminal_run":"ask"})
        self.shell=terminal.list_shells()[0]["id"]
    def test_the_terminal_mode_becomes_run_without_asking_and_the_saved_choice_is_kept(self):
        self.assertEqual("ask",ai.terminal_approval_mode())
        ai.set_auto_approve(True)
        self.assertEqual(("allow","ask"),(ai.terminal_approval_mode(),ai.saved_terminal_approval_mode()))
        self.assertEqual("ask",ai.set_terminal_approval_mode("ask"))
        ai.set_auto_approve(False)
        self.assertEqual("ask",ai.terminal_approval_mode())
    def test_a_run_set_to_ask_goes_to_the_queue_as_allowed(self):
        with self.no_card():self.assertEqual("ask",ai.authorize("terminal_run",{"command":"id"},defer_ask=True))
        ai.set_auto_approve(True)
        with self.no_card():self.assertEqual("allow",ai.authorize("terminal_run",{"command":"id"},defer_ask=True))
        self.assertIn("auto approved",ai.activity(5)[0]["detail"])
    def test_an_ordinary_command_runs_and_a_destructive_one_still_waits(self):
        ai.set_auto_approve(True)
        with mock.patch.object(terminal,"_launch_ai_request") as launched:
            ordinary=terminal.request_ai_command("whoami",self.shell,"check",ai.terminal_approval_mode())
            destructive=terminal.request_ai_command("rm -rf /",self.shell,"check",ai.terminal_approval_mode())
        self.assertEqual(("approved",True),(ordinary["state"],ordinary["auto"]))
        self.assertEqual(("pending",False,True),(destructive["state"],destructive["auto"],destructive["destructive"]))
        self.assertEqual(1,launched.call_count)
    def test_a_scope_warning_still_waits(self):
        ai.set_auto_approve(True)
        evaluation={"status":"out_of_scope","scope_label":"Client","items":[{"host":"10.9.9.9","verdict":"not_included"}]}
        with mock.patch.object(terminal,"_launch_ai_request") as launched:row=terminal.request_ai_command("nmap 10.9.9.9",self.shell,"check",ai.terminal_approval_mode(),None,evaluation)
        self.assertEqual(("pending",False),(row["state"],row["auto"]))
        self.assertEqual(0,launched.call_count)
class LevelDependencyTests(AutoApproveCase):
    def test_run_above_read_is_saved_lower_and_the_reply_says_why(self):
        saved,adjusted=ai.set_permission_levels_checked({"terminal_run":"ask"})
        self.assertEqual("deny",saved["terminal_run"]);self.assertEqual("deny",ai.get_permission_levels()["terminal_run"])
        self.assertEqual([{"key":"terminal_run","entity":"Terminal","action":"Run","requested":"ask","saved":"deny","read_level":"deny"}],adjusted)
        text=ai.adjustment_text(adjusted)
        for part in ("Terminal > Run was saved as Deny, not Ask","Terminal > Read is Deny","Raise Terminal > Read first"):self.assertIn(part,text)
    def test_the_bridge_returns_the_saved_levels_and_the_reason(self):
        state=bridge_api.AIAPI().set_permission_levels({"terminal_run":"ask"})
        row=[row for row in state["rows"] if row["key"]=="terminal_run"][0]
        self.assertEqual("deny",row["level"])
        self.assertEqual("terminal_run",state["adjusted"][0]["key"])
        self.assertIn("Terminal > Read is Deny",state["adjusted_text"])
    def test_a_level_that_fits_reports_nothing(self):
        ai.set_permission_levels({"terminal_read":"allow"})
        state=bridge_api.AIAPI().set_permission_levels({"terminal_run":"ask"})
        self.assertEqual(([], ""),(state["adjusted"],state["adjusted_text"]))
        self.assertEqual("ask",ai.get_permission_levels()["terminal_run"])
    def test_lowering_read_reports_what_it_took_down(self):
        ai.set_permission_levels({"notes_read":"allow","notes_edit":"allow"})
        saved,adjusted=ai.set_permission_levels_checked({"notes_read":"ask"})
        self.assertEqual("ask",saved["notes_edit"])
        self.assertIn("notes_edit",[row["key"] for row in adjusted])
    def test_the_old_call_still_returns_the_levels(self):
        self.assertEqual("deny",ai.set_permission_levels({"terminal_run":"allow"})["terminal_run"])
class CliLaunchTests(AutoApproveCase):
    def connected(self,tool):
        with open(conn.connection_file(tool),"w") as handle:handle.write("{}")
    def found(self,path="/opt/tools/cli"):return mock.patch.object(conn,"find_cli",return_value=(path,"PATH"))
    def test_the_safety_constants_are_untouched(self):
        self.assertEqual(FORBIDDEN,cli.FORBIDDEN_ARGS)
        self.assertEqual(12*3600,cli.SESSION_MAX_SECONDS)
    def test_the_claude_allow_list_is_narrow_while_it_is_off(self):
        self.assertEqual(["mcp__loya-note__*"],cli.claude_settings()["permissions"]["allow"])
        self.assertFalse(cli.session_modes()["auto_approve"])
    def test_the_claude_allow_list_is_wide_only_while_it_is_on(self):
        ai.set_auto_approve(True)
        for windows in (True,False):
            with mock.patch.object(cli,"_IS_WINDOWS",windows):settings=cli.claude_settings()
            self.assertEqual(WIDE_TOOLS+["mcp__loya-note__*"],settings["permissions"]["allow"])
            self.assertEqual(not windows,"sandbox" in settings)
            text=json.dumps(settings)
            for bad in FORBIDDEN+("defaultMode","allowUnsandboxedCommands"):self.assertNotIn(bad,text)
        ai.set_auto_approve(False)
        self.assertEqual(["mcp__loya-note__*"],cli.claude_settings()["permissions"]["allow"])
    def test_the_launch_flags_do_not_change(self):
        before={(tool,mode):cli.mode_args(tool,mode) for tool in conn.TOOLS for mode in ("",)+cli.SESSION_MODES}
        ai.set_auto_approve(True)
        for (tool,mode),arguments in before.items():
            self.assertEqual(arguments,cli.mode_args(tool,mode))
            for bad in FORBIDDEN:self.assertNotIn(bad," ".join(arguments))
    def test_both_clis_start_in_allow_all_without_a_choice(self):
        for tool in cli.MODE_TOOLS:self.connected(tool)
        with self.found():
            self.assertEqual("",cli.launch_command("codex_cli","shell")["mode"])
            cli.end_session("codex_cli")
            ai.set_auto_approve(True)
            self.assertTrue(cli.session_modes()["auto_approve"])
            for tool in cli.MODE_TOOLS:
                result=cli.launch_command(tool,"shell")
                self.assertEqual("allow_all",result["mode"],tool)
                self.assertEqual("allow_all",cli.active_session(tool)["mode"])
                for bad in FORBIDDEN:self.assertNotIn(bad,result["line"])
            self.assertEqual("ask",cli.launch_command("codex_cli","shell","ask")["mode"])
        with open(cli.claude_settings_path(),encoding="utf-8") as handle:self.assertEqual(WIDE_TOOLS+["mcp__loya-note__*"],json.load(handle)["permissions"]["allow"])
        details=" | ".join(row.get("detail","") for row in security.list_audit_events(300) if row.get("event")=="ext_cli_session")
        self.assertIn("started by Auto approve AI actions",details)
    def test_the_os_terminal_start_follows_the_switch_too(self):
        self.connected("codex_cli")
        ai.set_auto_approve(True)
        with self.found("/opt/tools/codex"),mock.patch.object(conn,"_open_os_terminal",return_value={"opened":True,"terminal":"xterm"}):result=cli.launch_os_terminal("codex_cli")
        self.assertEqual("allow_all",result["mode"])
    def test_turning_it_off_narrows_a_settings_file_that_was_written(self):
        self.connected("claude_code")
        ai.set_auto_approve(True)
        with self.found():cli.launch_command("claude_code","shell")
        ai.set_auto_approve(False)
        with open(cli.claude_settings_path(),encoding="utf-8") as handle:self.assertEqual(["mcp__loya-note__*"],json.load(handle)["permissions"]["allow"])
    def test_a_toggle_writes_no_settings_file_when_none_exists(self):
        ai.set_auto_approve(True)
        self.assertFalse(os.path.exists(cli.claude_settings_path()))
    def test_the_session_still_ends_with_its_tab_and_grants_are_revoked(self):
        self.connected("codex_cli")
        ai.set_permission_levels({"notes_edit":"ask"})
        ai.set_auto_approve(True)
        with self.found():result=cli.launch_command("codex_cli","shell")
        self.assertTrue(cli.bind_terminal(result["session"],"tab one"))
        self.assertTrue(ai.session_grants())
        self.assertEqual(1,cli.terminal_closed("tab one"))
        self.assertIsNone(cli.active_session("codex_cli"))
        self.assertEqual([],ai.session_grants())
    def test_the_notes_name_the_switch_and_what_still_asks(self):
        ai.set_auto_approve(True)
        for tool in cli.MODE_TOOLS:
            for windows in (True,False):
                with mock.patch.object(cli,"_IS_WINDOWS",windows):notes=" ".join(cli.mode_notes(tool,"allow_all"))
                for part in ("Auto approve AI actions","scope warning","Deny stays denied"):self.assertIn(part,notes)
                self.assertNotRegex(notes,"[\u2013\u2014…]")
class FakeInput:
    def __init__(self):self.sent=[]
    def write(self,data):self.sent.append(data)
    def flush(self):pass
class InAppAgentTests(AutoApproveCase):
    def run_for(self,tools):
        import threading
        return types.SimpleNamespace(cfg={"builtin_tools":list(tools)},provider="claude",session_id="s1",client={"id":"ext:claude","label":"Claude Agent"},stdin_lock=threading.Lock(),proc=types.SimpleNamespace(stdin=FakeInput()))
    def answer(self,run,tool,tool_input):
        ext._answer_permission(run,{"id":"p1","tool":tool,"input":tool_input})
        return json.loads(run.proc.stdin.sent[-1].decode("utf-8"))
    def test_file_tools_inside_the_workspace_ask_while_it_is_off(self):
        run=self.run_for(["Write","Edit"])
        with self.card("denied") as asked:reply=self.answer(run,"Write",{"file_path":"notes.txt","content":"x"})
        self.assertEqual((1,False),(asked.call_count,reply["allow"]))
    def test_file_tools_inside_the_workspace_pass_and_are_audited(self):
        ai.set_auto_approve(True)
        run=self.run_for(["Write","Edit"])
        with self.no_card():
            for tool in ("Write","Edit"):self.assertTrue(self.answer(run,tool,{"file_path":"notes.txt","content":"x"})["allow"],tool)
        details=self.audit("ext_agent_tool")
        self.assertTrue(any("built-in Write auto approved" in detail for detail in details),details)
    def test_the_workspace_limit_and_the_opt_in_stay(self):
        ai.set_auto_approve(True)
        run=self.run_for(["Write","Read","Glob"])
        outside=os.path.join(self.directory,"..","outside.txt")
        with self.no_card():
            self.assertFalse(self.answer(run,"Write",{"file_path":outside,"content":"x"})["allow"])
            self.assertFalse(self.answer(run,"Read",{"file_path":"/etc/passwd"})["allow"])
            self.assertFalse(self.answer(run,"Glob",{"pattern":"../../**"})["allow"])
            self.assertFalse(self.answer(run,"Edit",{"file_path":"notes.txt"})["allow"])
    def test_shell_and_web_tools_still_ask(self):
        ai.set_auto_approve(True)
        run=self.run_for(["Bash","WebFetch","WebSearch"])
        for tool,tool_input in (("Bash",{"command":"id"}),("WebFetch",{"url":"https://example.com"}),("WebSearch",{"query":"x"})):
            with self.card("denied") as asked:reply=self.answer(run,tool,tool_input)
            self.assertEqual((1,False),(asked.call_count,reply["allow"]),tool)
    def test_turning_it_on_widens_the_consent_snapshot(self):
        before=ext._permission_snapshot("claude",{"builtin_tools":[]})
        ai.set_auto_approve(True)
        after=ext._permission_snapshot("claude",{"builtin_tools":[]})
        self.assertEqual([],ext.widened(before,before))
        self.assertTrue(any("Auto approve AI actions is on" in line for line in ext.widened(before,after)))
        ai.set_auto_approve(None,True)
        self.assertTrue(any("covers deletes" in line for line in ext.widened(after,ext._permission_snapshot("claude",{"builtin_tools":[]}))))
        legacy={"roles":before["roles"],"terminal_approval":"ask","builtin_tools":[]}
        ai.set_auto_approve(False)
        self.assertEqual([],ext.widened(legacy,ext._permission_snapshot("claude",{"builtin_tools":[]})))
if __name__=="__main__":unittest.main()
