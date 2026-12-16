"""AI panel > Agents > "Claude Code (your CLI)" / "Codex CLI (your CLI)" / "Hermes Agent (your CLI)": open the operator's OWN official CLI, interactively,
in a LOYA NG terminal tab (the same thing VS Code's integrated terminal does).

Policy (Anthropic Agent SDK docs): third party products may not offer claude.ai login or rate limits. So LOYA NG never
pipes its chat panel into the CLI and never runs the CLI non-interactively for the operator (no `-p` / `--print` /
`exec`). It only types the CLI's bare name into a terminal the operator then uses themselves, on their own account. The
CLI reaches LOYA NG through the `loya-note` MCP server that Connections registered, so AI Roles decide each call.

The connection state (installed / signed in / connected) comes from ext_connections_service (its background jobs);
this module only maps it and builds the launch line. It never runs the CLI itself.
"""
import os,re,json,time,shlex,secrets,threading,subprocess
from Cores.Services import ext_connections_service as _conn
LAUNCH_ARGS={"claude_code":[],"codex_cli":[],"hermes_agent":[]}  # the bare interactive CLI: never -p / --print / exec
STATES=("not_installed","not_signed_in","not_connected","signin_unknown","ready")
LAUNCHABLE=("signin_unknown","ready")
_IS_WINDOWS=os.name=="nt"
class LaunchError(Exception):pass
SESSION_MODES=("ask","allow_all")
MODE_TOOLS=("claude_code","codex_cli")
MODE_LABELS={"ask":"Ask me for each command","allow_all":"Allow all commands for this session (runs inside the sandbox)"}
MODE_BADGES={"ask":"Asks for each command","allow_all":"Allow all (sandbox)"}
FORBIDDEN_ARGS=("danger-full-access","--dangerously-bypass-approvals-and-sandbox","--yolo","bypassPermissions","--dangerously-skip-permissions","--allow-dangerously-skip-permissions","--dangerously-bypass-hook-trust")
SESSION_MAX_SECONDS=12*3600
CLAUDE_SETTINGS_NAME="claude_code_allow_all.json"
CODEX_MCP_APPROVAL_KEY="mcp_servers."+_conn.SERVER_NAME+".default_tools_approval_mode"
CLAUDE_MCP_RULE="mcp__"+_conn.SERVER_NAME+"__*"
CLAUDE_AUTO_APPROVE_TOOLS=("Bash","Read","Write","Edit","MultiEdit","Glob","Grep","WebFetch","WebSearch","NotebookEdit","TodoWrite")
AUTO_APPROVE_MODE="allow_all"
_PLAIN_ARG=re.compile(r"[A-Za-z0-9_./:=@+,-]+\Z")
SESSION_ENV="LOYA_CLI_SESSION"
SESSION_KEY_PATTERN=re.compile(r"lcs_[0-9a-f]{32}\Z")
CODEX_SESSION_ENV_KEY="mcp_servers."+_conn.SERVER_NAME+".env."+SESSION_ENV
_sessions={}
_launches={}
_sessions_lock=threading.Lock()
def _tool(tool):
    tool=str(tool or "")
    if tool not in _conn.TOOLS:raise LaunchError(f"Unknown CLI: {tool}")
    return tool
def cli_state(st):
    """Map a Connections status() dict to one AI panel state. Same table as cliEntryState() in ext-cli-launch.js.
    A sign-in state LOYA NG could not read ("unknown") is its own state. It still allows Open in terminal: the CLI asks for its
    own sign-in when it starts."""
    st=st if isinstance(st,dict) else {}
    if not st.get("installed"):return "not_installed"
    if ((st.get("signin") or {}).get("state"))=="signed_out":return "not_signed_in"
    if not st.get("connected"):return "not_connected"
    if ((st.get("signin") or {}).get("state")) not in ("signed_in","self_managed"):return "signin_unknown"
    return "ready"
def _inside_git_repo(path):
    p=os.path.abspath(path)
    while True:
        if os.path.exists(os.path.join(p,".git")):return True
        parent=os.path.dirname(p)
        if parent==p:return False
        p=parent
def _workspace_root():
    """Where the CLI working folders live: a per-user folder OUTSIDE the LOYA NG checkout. The CLIs offer to "trust" their
    working folder, and Codex extends that trust to the enclosing git repository, so a folder under Data/ (inside the
    app's own repo) would hand the CLI the whole LOYA NG source tree.
    Windows: %LOCALAPPDATA%\\LOYA NG\\cli_workspace. Linux: $XDG_DATA_HOME/loya-ng/cli_workspace (default ~/.local/share)."""
    if _IS_WINDOWS:
        base=os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"),"AppData","Local")
        root=os.path.join(base,"LOYA NG","cli_workspace")
    else:
        base=os.environ.get("XDG_DATA_HOME") or os.path.join(os.path.expanduser("~"),".local","share")
        root=os.path.join(base,"loya-ng","cli_workspace")
    if _inside_git_repo(root):  # unusual setups (a home folder under git): fall back to the temp folder
        import tempfile
        root=os.path.join(tempfile.gettempdir(),"loya-ng-cli_workspace")
    return root
def workspace(tool):
    """A stable per-tool working folder for the CLI's terminal tab, outside any git repository (see _workspace_root)."""
    d=os.path.normpath(os.path.join(_workspace_root(),_tool(tool)))
    os.makedirs(d,exist_ok=True)
    return d
def launch_line(cli,shell_id,args=None,session=""):
    """The line typed into a LOYA terminal of that shell (the same quoting as the Sign in button), or "" for a WSL shell
    on Windows (the Windows CLI is not on its PATH)."""
    argv=[str(a) for a in (args or [])]
    sid=str(shell_id or "")
    key=session if SESSION_KEY_PATTERN.match(str(session or "")) else ""
    if sid.startswith("wsl:"):return ""
    if sid in ("pwsh","powershell"):
        line=" ".join(["&",_conn._ps_quote(cli)]+[_shell_arg(a,"powershell") for a in argv])
        return "try{$env:"+SESSION_ENV+"='"+key+"';"+line+"}finally{Remove-Item Env:"+SESSION_ENV+" -ErrorAction SilentlyContinue}" if key else line
    if sid=="cmd":
        line=" ".join(['"'+cli+'"']+[_shell_arg(a,"cmd") for a in argv])
        return 'set "'+SESSION_ENV+"="+key+'"&'+line+'&set "'+SESSION_ENV+'="' if key else line
    line=" ".join(shlex.quote(x) for x in [cli]+argv)
    return SESSION_ENV+"="+key+" "+line if key else line
def _session_args(tool,key):return ["-c",CODEX_SESSION_ENV_KEY+"="+key] if tool=="codex_cli" and key else []
def new_session_key():return "lcs_"+secrets.token_hex(16)
def session_client(tool,key=""):
    client=_conn.client_for(_tool(tool))
    return dict(client,session_id=key) if SESSION_KEY_PATTERN.match(str(key or "")) else client
def scope_client(client,presented):
    if not isinstance(client,dict) or not str(client.get("id") or "").startswith("cli:"):return client
    key=str(presented or "")
    if not SESSION_KEY_PATTERN.match(key):return client
    with _sessions_lock:launch=_launches.get(key)
    if not launch or "cli:"+launch["tool"]!=client.get("id"):return client
    return dict(client,session_id=key)
def _register_scoper():
    try:
        from Cores.Services import mcp_local_service as _mcp
        _mcp.add_client_scoper(scope_client)
    except Exception:pass
def _shell_arg(arg,family):
    if _PLAIN_ARG.match(arg):return arg
    if family=="powershell":return _conn._ps_quote(arg)
    if any(char in arg for char in '"%\r\n'):raise LaunchError("The launch settings path holds a character the Windows command prompt cannot take. Open it from a PowerShell tab instead.")
    return '"'+arg+'"'
def claude_settings_path():return os.path.join(_workspace_root(),CLAUDE_SETTINGS_NAME)
def auto_approve_on():
    try:return bool(_ai().auto_approve_enabled())
    except Exception:return False
def claude_settings():
    settings={"permissions":{"allow":(list(CLAUDE_AUTO_APPROVE_TOOLS) if auto_approve_on() else [])+[CLAUDE_MCP_RULE]}}
    if not _IS_WINDOWS:settings["sandbox"]={"enabled":True,"autoAllowBashIfSandboxed":True,"failIfUnavailable":True}
    return settings
def _write_claude_settings():
    path=claude_settings_path()
    os.makedirs(os.path.dirname(path),exist_ok=True)
    with open(path,"w",encoding="utf-8",newline="\n") as handle:json.dump(claude_settings(),handle,indent=1)
    return path
def refresh_claude_settings():
    if not os.path.isfile(claude_settings_path()):return False
    _write_claude_settings()
    return True
def mode_args(tool,mode):
    tool=_tool(tool)
    mode=str(mode or "")
    if not mode or tool not in MODE_TOOLS:return list(LAUNCH_ARGS[tool])
    if mode not in SESSION_MODES:raise LaunchError(f"Unknown session mode: {mode[:40]}")
    if tool=="codex_cli":args=["-a","on-request"] if mode=="ask" else ["-a","never","-s","workspace-write","-c",CODEX_MCP_APPROVAL_KEY+"=approve"]
    else:args=["--permission-mode","default"] if mode=="ask" else ["--permission-mode","acceptEdits","--settings",claude_settings_path()]
    joined=" ".join(args)
    if any(bad in joined for bad in FORBIDDEN_ARGS):raise LaunchError("This launch would turn the sandbox off, so it was refused.")
    return LAUNCH_ARGS[tool]+args
def mode_notes(tool,mode):
    if tool not in MODE_TOOLS or mode not in SESSION_MODES:return []
    auto=mode=="allow_all" and auto_approve_on()
    if mode=="ask":
        if tool=="codex_cli":return ["Codex asks before a command that needs approval, and before each LOYA NG tool unless you told Codex to always allow it.","LOYA NG asks in the app for every tool that AI Roles set to Ask."]
        return ["Claude Code asks before each edit, each shell command and each LOYA NG tool.","LOYA NG asks in the app for every tool that AI Roles set to Ask."]
    shared=["Auto approve AI actions is on (Settings > AI > Roles): LOYA NG tools that AI Roles set to Ask run without a prompt, and so do runs and the terminal. Deletes (unless their own switch is on), secrets, destructive commands and every scope warning still ask in the app. A permission set to Deny stays denied."] if auto else ["LOYA NG tools that AI Roles set to Ask run without a prompt for this session. Deletes, runs, the terminal and secrets still ask in the app, and so does every scope warning. A permission set to Deny stays denied."]
    if tool=="codex_cli":return ["Codex runs its commands without asking, inside its workspace-write sandbox: it writes only in its working folder and has no network there.","Codex does not ask before a LOYA NG tool."]+shared
    if auto:return ["Claude Code accepts edits and runs its own tools (shell commands, web fetch and search included) and LOYA NG tools without asking."+("" if _IS_WINDOWS else " Shell commands run inside its sandbox."),"Claude Code has no sandbox on Windows, so its shell commands run on this machine as you." if _IS_WINDOWS else "When its sandbox is missing (bubblewrap and socat on Linux) Claude Code does not start in this mode."]+shared
    if _IS_WINDOWS:return ["Claude Code accepts edits in its working folder and LOYA NG tools without asking.","Claude Code has no sandbox on Windows, so its shell commands still ask."]+shared
    return ["Claude Code accepts edits in its working folder and LOYA NG tools without asking, and runs shell commands inside its sandbox without asking.","When its sandbox is missing (bubblewrap and socat on Linux) Claude Code does not start in this mode."]+shared
def _mode_store(data):
    _extensions,store=_conn._ext()._store(data)
    saved=store.get("cli_session_modes") if isinstance(store.get("cli_session_modes"),dict) else {}
    return {tool:saved[tool] for tool in MODE_TOOLS if saved.get(tool) in SESSION_MODES}
def remembered_mode(tool):
    tool=_tool(tool)
    try:return _mode_store(_conn._ext()._read_settings()).get(tool,"")
    except Exception:return ""
def set_remembered_mode(tool,mode):
    tool=_tool(tool)
    mode=str(mode or "")
    if tool not in MODE_TOOLS:raise LaunchError(f"{_conn.TOOL_INFO[tool]['label']} has no session mode.")
    if mode and mode not in SESSION_MODES:raise LaunchError(f"Unknown session mode: {mode[:40]}")
    ext_agents=_conn._ext()
    with ext_agents._settings_lock:
        data=ext_agents._load_settings()
        extensions,store=ext_agents._store(data)
        saved=_mode_store(data)
        if mode:saved[tool]=mode
        else:saved.pop(tool,None)
        store["cli_session_modes"]=saved
        extensions["external_agents"]=store
        data["extensions"]=extensions
        ext_agents._write_settings(data)
    _conn._audit("ext_cli_session",f"{_conn.TOOL_INFO[tool]['label']}: remembered session mode set to "+(MODE_BADGES[mode] if mode else "ask at every start"),True)
    return session_modes()
def _resolve_mode(tool,mode):
    mode=str(mode or "")
    if tool not in MODE_TOOLS:return ""
    if mode and mode not in SESSION_MODES:raise LaunchError(f"Unknown session mode: {mode[:40]}")
    return mode or (AUTO_APPROVE_MODE if auto_approve_on() else remembered_mode(tool))
def _ai():
    from Cores.Services import ai_service
    return ai_service
def _revoke_grants(tool,key=""):
    try:_ai().revoke_client_grants(session_client(tool,key))
    except Exception:pass
def _close_launch(key,reason):
    with _sessions_lock:
        launch=_launches.pop(key,None)
        if launch and _sessions.get(launch["tool"]) is launch:_sessions.pop(launch["tool"],None)
    if not launch:return False
    if launch.get("timer"):launch["timer"].cancel()
    _revoke_grants(launch["tool"],key)
    if launch["mode"]=="allow_all":_conn._audit("ext_cli_session",f"{_conn.TOOL_INFO[launch['tool']]['label']}: Allow all session {reason}",True)
    return True
def end_session(tool,reason="ended by the operator"):
    tool=_tool(tool)
    with _sessions_lock:keys=[key for key,launch in _launches.items() if launch["tool"]==tool]
    for key in keys:_close_launch(key,reason)
    with _sessions_lock:_sessions.pop(tool,None)
    _revoke_grants(tool)
    return session_modes()
def end_launch(key,reason="ended by the operator"):return _close_launch(str(key or ""),reason)
def _expire_session(key):_close_launch(str(key or ""),"ended after its time limit")
def bind_terminal(key,terminal_session_id):
    key=str(key or "");terminal=str(terminal_session_id or "")
    with _sessions_lock:
        launch=_launches.get(key)
        if not launch or not terminal:return False
        launch["terminal"]=terminal
    return True
def terminal_closed(terminal_session_id):
    terminal=str(terminal_session_id or "")
    if not terminal:return 0
    with _sessions_lock:keys=[key for key,launch in _launches.items() if launch.get("terminal")==terminal]
    for key in keys:_close_launch(key,"ended: its terminal tab was closed")
    return len(keys)
def _begin_session(tool,mode,where,key):
    if not mode:return
    granted=[]
    if mode=="allow_all":
        ai_service=_ai()
        granted=ai_service.grant_session_keys(ai_service.session_grant_keys(),session_client(tool,key))
    session={"tool":tool,"key":key,"mode":mode,"started":time.time(),"where":where,"granted":len(granted),"timer":None,"terminal":""}
    if mode=="allow_all":
        timer=threading.Timer(SESSION_MAX_SECONDS,_expire_session,(key,))
        timer.daemon=True
        session["timer"]=timer
        timer.start()
    with _sessions_lock:
        _sessions[tool]=session
        _launches[key]=session
    detail=f"{_conn.TOOL_INFO[tool]['label']}: session started in {where}, mode {MODE_BADGES[mode]}"
    if mode=="allow_all":detail+=f", {len(granted)} LOYA NG permissions allowed for this session"
    if mode=="allow_all" and auto_approve_on():detail+=", started by Auto approve AI actions"+(" with Claude Code's own tools allowed" if tool=="claude_code" else "")
    _conn._audit("ext_cli_session",detail,True)
def active_session(tool):
    with _sessions_lock:session=_sessions.get(_tool(tool))
    return {"mode":session["mode"],"badge":MODE_BADGES[session["mode"]],"started":session["started"],"where":session["where"],"granted":session["granted"]} if session else None
def session_modes():
    return {"auto_approve":auto_approve_on(),"modes":[{"id":mode,"label":MODE_LABELS[mode],"badge":MODE_BADGES[mode]} for mode in SESSION_MODES],
            "tools":{tool:{"remembered":remembered_mode(tool),"active":active_session(tool),"notes":{mode:mode_notes(tool,mode) for mode in SESSION_MODES}} for tool in MODE_TOOLS}}
def _ready_cli(tool):
    """The CLI path, or a clear error when it is missing or not connected. Cheap: no CLI is run here."""
    info=_conn.TOOL_INFO[tool]
    cli,_how=_conn.find_cli(tool)
    if not cli:raise LaunchError(f"{info['label']} was not found. Install it in Settings > AI > Agents > Connections.")
    if not os.path.isfile(_conn.connection_file(tool)):
        raise LaunchError(f"{info['label']} is not connected to LOYA NG yet. Connect it in Settings > AI > Agents > Connections.")
    return cli
def _prepared_args(tool,mode):
    args=mode_args(tool,mode)
    if tool=="claude_code" and mode=="allow_all":_write_claude_settings()
    return args
def launch_command(tool,shell_id="",mode=""):
    """{"line","cwd","name","mode","badge"} for a new LOYA terminal tab running the CLI interactively."""
    tool=_tool(tool)
    cli=_ready_cli(tool)
    info=_conn.TOOL_INFO[tool]
    mode=_resolve_mode(tool,mode)
    key=new_session_key() if tool in MODE_TOOLS and mode else ""
    line=launch_line(cli,shell_id,_prepared_args(tool,mode)+_session_args(tool,key) if not str(shell_id or "").startswith("wsl:") else [],key)
    if line:
        _conn._audit("ext_connection",f"{info['label']}: opened in a LOYA NG terminal tab (interactive, the operator's own account)",True)
        _begin_session(tool,mode,"a LOYA NG terminal tab",key)
    return {"line":line,"cwd":workspace(tool),"name":info["client_label"],"mode":mode if line else "","badge":MODE_BADGES.get(mode,"") if line else "","session":key if line and mode else ""}
def launch_os_terminal(tool,mode=""):
    """The OS terminal running the CLI interactively in its workspace folder (Terminal extension off, or only WSL shells)."""
    tool=_tool(tool)
    cli=_ready_cli(tool)
    info=_conn.TOOL_INFO[tool]
    cwd=workspace(tool)
    mode=_resolve_mode(tool,mode)
    key=new_session_key() if tool in MODE_TOOLS and mode else ""
    args=_prepared_args(tool,mode)+_session_args(tool,key)
    posix="cd "+shlex.quote(cwd)+" && "+launch_line(cli,"shell",args,key)
    cmd_line='cd /d "'+cwd+'" && '+launch_line(cli,"cmd",args,key)
    r=_conn._open_os_terminal(posix,cmd_line)
    _conn._audit("ext_connection",f"{info['label']}: opened in {r['terminal']} (interactive, the operator's own account)",True)
    _begin_session(tool,mode,str(r.get("terminal") or "the system terminal"),key)
    return dict(r,cwd=cwd,mode=mode,badge=MODE_BADGES.get(mode,""),session=key if mode else "")
_register_scoper()
