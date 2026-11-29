import os,threading,unittest
from unittest import mock
from _isolate import IsolatedData
from Cores import common_db
from Cores.Services import terminal_service as terminal
SHELLS=[{"id":"powershell","label":"PowerShell"},{"id":"pwsh","label":"PowerShell 7"},{"id":"cmd","label":"CMD"},{"id":"wsl:kali-linux","label":"Kali Linux"},{"id":"wsl:Ubuntu-22.04","label":"Ubuntu"},{"id":"wsl:archlinux","label":"Archlinux"},{"id":"bash","label":"Bash"},{"id":"zsh","label":"Zsh"}]
class NameCase(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData()
        self.isolated.start()
        common_db.set_locked(False)
        self.patches=[mock.patch.object(terminal,"list_shells",lambda:[dict(s) for s in SHELLS]),mock.patch.object(terminal.TerminalSession,"_start",lambda *a,**k:None),mock.patch.object(terminal.TerminalSession,"close",lambda *a,**k:None),mock.patch.dict(terminal._sessions,{},clear=True)]
        for patch in self.patches:patch.start()
    def tearDown(self):
        for patch in reversed(self.patches):patch.stop()
        self.isolated.stop()
    def label(self,session_id):return terminal._sessions[session_id].label
    def open(self,shell,**options):return self.label(terminal.create_session(shell,**options))
class AutomaticNameTests(NameCase):
    def test_each_shell_has_a_short_prefix_and_a_number(self):
        self.assertEqual(["PS1","PS2","CMD1","KALI1","UBUNTU1","WSL1","BASH1","ZSH1"],[self.open(s["id"]) for s in SHELLS])
    def test_the_login_shell_is_named_after_its_program(self):
        with mock.patch.dict(os.environ,{"SHELL":"/usr/bin/fish"}):self.assertEqual("FISH",terminal.session_prefix("shell"))
        with mock.patch.dict(os.environ,{"SHELL":"/usr/bin/pwsh"}):self.assertEqual("PS",terminal.session_prefix("shell"))
    def test_the_lowest_free_number_is_reused(self):
        ids=[terminal.create_session("cmd") for _ in range(3)]
        terminal._sessions.pop(ids[1])
        self.assertEqual("CMD2",self.open("cmd"))
        self.assertEqual("CMD4",self.open("cmd"))
    def test_many_opened_at_once_never_share_a_name(self):
        barrier=threading.Barrier(16)
        ids=[]
        def start():
            barrier.wait()
            ids.append(terminal.create_session("powershell"))
        threads=[threading.Thread(target=start) for _ in range(16)]
        for thread in threads:thread.start()
        for thread in threads:thread.join()
        self.assertEqual({"PS%d"%n for n in range(1,17)},{self.label(sid) for sid in ids})
    def test_a_name_the_user_took_is_skipped(self):
        sid=terminal.create_session("cmd")
        self.assertTrue(terminal.set_session_label(sid,"ps1"))
        self.assertEqual("PS2",self.open("powershell"))
    def test_a_user_name_is_kept_and_marked_as_the_users(self):
        sid=terminal.create_session("cmd",label="recon")
        self.assertEqual({"label":"recon","auto":False},terminal.session_name(sid))
        other=terminal.create_session("cmd")
        self.assertEqual({"label":"CMD1","auto":True},terminal.session_name(other))
        terminal.set_session_label(other,"loot")
        self.assertEqual({"label":"loot","auto":False},terminal.session_name(other))
        self.assertEqual({"label":"loot","auto":False},terminal.session_name(other,"Claude Code"))
    def test_renaming_to_the_same_text_is_not_a_user_name(self):
        sid=terminal.create_session("cmd")
        terminal.set_session_label(sid,"CMD1")
        self.assertTrue(terminal.session_name(sid)["auto"])
    def test_a_program_hint_renames_an_automatic_session(self):
        first=terminal.create_session("powershell")
        self.assertEqual("CLAUDE1",terminal.session_name(first,"Claude Code")["label"])
        self.assertEqual("CODEX1",terminal.session_name(terminal.create_session("powershell"),"Codex CLI")["label"])
        self.assertEqual("PS1",self.open("powershell"))
    def test_a_profile_keeps_its_own_name(self):
        profile=terminal.save_profile({"name":"Lab box","shell_id":"cmd"})[0]
        self.assertEqual(["Lab box 1","Lab box 2"],[self.open(None,profile_id=profile["id"]) for _ in range(2)])
    def test_task_sessions_never_repeat_a_name(self):
        spec={"shell_id":"cmd","argv":["x"],"label":"Install PowerShell"}
        with mock.patch.object(terminal,"_task_command",return_value=spec):
            self.assertEqual(["Install PowerShell","Install PowerShell 2"],[terminal.create_task_session("x")["label"] for _ in range(2)])
    def test_elevated_sessions_have_their_own_prefix(self):
        with mock.patch.object(terminal,"_IS_WINDOWS",True),mock.patch.object(terminal.ElevatedSession,"_start"):
            ids=[terminal.launch_elevated("cmd")[1]["session_id"] for _ in range(2)]
        self.assertEqual(["ADMIN1","ADMIN2"],[self.label(sid) for sid in ids])
    def test_an_unknown_session_has_no_name(self):
        self.assertEqual({"label":"","auto":False},terminal.session_name("nope"))
class StoredNameTests(NameCase):
    def pane(self,**values):return terminal.clean_workspace({"panes":[values]})["panes"][0]["auto"]
    def test_the_automatic_flag_survives_a_restart(self):
        terminal.set_workspace({"layout":"cols2","panes":[{"name":"PS1","shell_id":"powershell","auto":True},{"name":"PS2","shell_id":"powershell","auto":False}]})
        self.assertEqual([True,False],[p["auto"] for p in terminal.sessions_state()["workspace"]["panes"]])
    def test_old_automatic_names_are_recognised(self):
        self.assertTrue(self.pane(name="Windows PowerShell 3",shell_id="powershell"))
        self.assertTrue(self.pane(name="PowerShell 7 1",shell_id="pwsh"))
        self.assertTrue(self.pane(name="Command Prompt 12",shell_id="cmd"))
        self.assertTrue(self.pane(name="WSL: Ubuntu 2",shell_id="wsl:Ubuntu"))
        self.assertTrue(self.pane(name="Kali Linux (WSL) 1",shell_id="wsl:kali-linux"))
    def test_everything_else_is_treated_as_the_users(self):
        for name,shell in (("recon","cmd"),("Windows PowerShell","powershell"),("Windows PowerShell 1","cmd"),("Command Prompt 1 ","powershell"),("web 1","powershell"),("PS1","powershell"),("bash 2","bash"),("zsh 1","shell"),("Claude Code","pwsh"),("Command Prompt 0","cmd"),("","cmd")):
            self.assertFalse(self.pane(name=name,shell_id=shell),name)
    def test_recently_closed_sessions_carry_the_flag(self):
        closed=lambda **values:terminal.remember_closed_session(None,values)["closed"][0]["auto"]
        self.assertTrue(closed(name="CMD1",shell_id="cmd",auto=True))
        self.assertFalse(closed(name="CMD1",shell_id="cmd",auto=False))
        self.assertFalse(closed(name="CMD1",shell_id="cmd"))
        self.assertTrue(closed(name="Command Prompt 2",shell_id="cmd"))
    def test_saved_names_are_never_touched(self):
        saved=terminal.save_saved_session({"name":"Command Prompt 1","shell_id":"cmd"})["saved"][0]
        self.assertEqual("Command Prompt 1",saved["name"])
        self.assertNotIn("auto",saved)
class ShellLabelTests(unittest.TestCase):
    def shells(self,windows,present,distros=(),kali=False,login="/bin/zsh"):
        which=lambda name:"/bin/"+name if name in present else None
        with mock.patch.object(terminal,"_IS_WINDOWS",windows),mock.patch.object(terminal.shutil,"which",side_effect=which),mock.patch.object(terminal,"list_wsl_distros",return_value=list(distros)),mock.patch.object(terminal,"_kali_wsl_ready",return_value=kali),mock.patch.dict(os.environ,{"SHELL":login}):
            return terminal._available_shells()
    def labels(self,*values,**options):return [s["label"] for s in self.shells(*values,**options)]
    def test_windows_names_are_plain(self):
        self.assertEqual(["CMD","PowerShell","PowerShell 7","Kali Linux","Ubuntu","Docker Desktop"],self.labels(True,{"powershell.exe","pwsh.exe"},["kali-linux","Ubuntu-22.04","docker-desktop"]))
    def test_one_powershell_needs_no_version(self):
        self.assertEqual(["CMD","PowerShell"],self.labels(True,{"pwsh.exe"}))
        self.assertEqual(["CMD","PowerShell"],self.labels(True,{"powershell.exe"}))
    def test_two_versions_of_one_distribution_are_told_apart(self):
        self.assertEqual(["CMD","Ubuntu 22.04","Ubuntu 24.04"],self.labels(True,set(),["Ubuntu-22.04","Ubuntu-24.04"]))
    def test_linux_names(self):
        self.assertEqual(["Zsh","Bash","PowerShell"],self.labels(False,{"bash","zsh","pwsh"}))
        self.assertEqual(["PowerShell (login)","PowerShell"],self.labels(False,{"pwsh"},login="/usr/bin/pwsh"))
    def test_paths_and_versions_go_to_the_detail(self):
        details={s["id"]:s["detail"] for s in self.shells(True,{"powershell.exe","pwsh.exe","cmd.exe"},["kali-linux"],kali=True)}
        self.assertEqual("Windows PowerShell, /bin/powershell.exe",details["powershell"])
        self.assertEqual("PowerShell 7, /bin/pwsh.exe",details["pwsh"])
        self.assertEqual("Command Prompt, /bin/cmd.exe",details["cmd"])
        self.assertIn("kali-linux",details["wsl:kali-linux"])
class BridgeTests(NameCase):
    def test_the_bridge_gives_the_name_and_is_refused_while_locked(self):
        from Cores.Bridge import api
        sid=terminal.create_session("cmd")
        self.assertEqual({"label":"CMD1","auto":True},api.TerminalAPI.session_name(None,sid))
        self.assertNotIn("session_name",api._LOCK_OPEN["terminal"])
if __name__=="__main__":unittest.main()
