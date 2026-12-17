import ipaddress,platform,re,shutil,threading,time,uuid
from datetime import datetime,timezone
from Cores import common_db
from Cores import os_toast as _os_toast
_IS_WINDOWS=platform.system()=="Windows"
PORT_MIN=1
PORT_MAX=65535
_WATCH_SECONDS=0.3
_EVENTS_MAX=500
_CONNECTION_RX=re.compile(r"(?:connect(?:ion)?|received|accepting|incoming)[^\n]*?(\d{1,3}(?:\.\d{1,3}){3}|[0-9a-fA-F:]{2,}:[0-9a-fA-F:.]+)(?::|\s|\])?\s*(\d{1,5})?",re.IGNORECASE)
_PORT_RX=re.compile(r"(?::|\s)(\d{1,5})\b")
def _now():return datetime.now(timezone.utc).isoformat()
def clean_port(value):
    try:port=int(str(value).strip())
    except (TypeError,ValueError):raise ValueError("A listener port must be a number between "+str(PORT_MIN)+" and "+str(PORT_MAX)+".") from None
    if port<PORT_MIN or port>PORT_MAX:raise ValueError("A listener port must be between "+str(PORT_MIN)+" and "+str(PORT_MAX)+".")
    return port
def _tool_specs():
    windows_tools=({"id":"ncat","binaries":("ncat",),"label":"Ncat","detail":"Nmap's netcat (ncat)"},)
    linux_tools=(
        {"id":"nc","binaries":("nc","netcat"),"label":"netcat","detail":"nc / netcat listener"},
        {"id":"ncat","binaries":("ncat",),"label":"Ncat","detail":"Nmap's netcat (ncat)"},
        {"id":"socat","binaries":("socat",),"label":"socat","detail":"socat TCP listener"},
        {"id":"pwncat","binaries":("pwncat-cs","pwncat"),"label":"pwncat","detail":"pwncat reverse shell handler"},
    )
    return windows_tools if _IS_WINDOWS else linux_tools
def _resolve_binary(spec):
    for name in spec["binaries"]:
        found=shutil.which(name)
        if found:return name,found
    return "",""
def listener_tools():
    tools=[]
    for spec in _tool_specs():
        name,path=_resolve_binary(spec)
        tools.append({"id":spec["id"],"label":spec["label"],"detail":spec["detail"],"binary":name,"path":path,"available":bool(path)})
    available=[tool for tool in tools if tool["available"]]
    message=""
    if not available:
        message=("No listener tool was found. Install Ncat (part of Nmap) to start a listener on Windows." if _IS_WINDOWS else "No listener tool was found. Install netcat, socat or pwncat to start a listener.")
    return {"platform":"windows" if _IS_WINDOWS else "linux","tools":tools,"available":bool(available),"default":(available[0]["id"] if available else ""),"message":message}
def _pick_tool(tool_id):
    tools=listener_tools()
    if not tools["available"]:raise ValueError(tools["message"])
    wanted=str(tool_id or "").strip().lower()
    for tool in tools["tools"]:
        if tool["available"] and (not wanted or tool["id"]==wanted):return tool
    raise ValueError("That listener tool is not installed on this computer.")
def listener_command(tool_id,port):
    tool=_pick_tool(tool_id)
    port=clean_port(port)
    binary=tool["binary"]
    if tool["id"]=="socat":return tool,[binary,"-d","-d","TCP-LISTEN:"+str(port)+",reuseaddr","-"]
    if tool["id"]=="pwncat":return tool,[binary,"-l","-p",str(port)]
    if tool["id"]=="ncat":return tool,[binary,"-lvnp",str(port)]
    return tool,[binary,"-lvnp",str(port)]
_listeners={}
_events=[]
_event_seq=0
_lock=threading.Lock()
def _terminal():
    from Cores.Services import terminal_service as _terminal_service
    return _terminal_service
def _scope_status(ip,project_uid):
    try:
        from Cores.Services.scope import gate as _scope_gate
        result=_scope_gate.check_values([{"kind":"ipv4" if "." in ip and ":" not in ip else "ipv6","value":ip}],{"project_uid":project_uid})
        return str(result.get("status") or "no_scope")
    except Exception:return "no_scope"
def _project_id(project_uid):
    if not project_uid:return None
    try:
        from Cores.Services.projects import store as _project_store
        view=_project_store.by_uid(project_uid)
        return int(view["id"]) if view and view.get("id") else None
    except Exception:return None
def _log_timeline(project_uid,ip,listen_port,status):
    project_id=_project_id(project_uid)
    if project_id is None:return
    try:
        from Cores.Services.projects import store as _project_store
        note="Out of the project scope. " if status=="out_of_scope" else ""
        _project_store.add_event(project_id,"entry","Listener connection from "+ip,note+"Connection on port "+str(listen_port)+".","session","","system")
    except Exception:pass
def _log_audit(ip,src_port,listen_port,status):
    try:
        from Cores.Services import security_service as _security
        detail=ip+(":"+str(src_port) if src_port else "")+" to listener on port "+str(listen_port)+" ("+status+")"
        _security.log_audit_event("terminal_listener_connection",detail,status!="out_of_scope")
    except Exception:pass
def _record_connection(listener,ip,src_port):
    global _event_seq
    listen_port=listener["port"]
    project_uid=listener["project_uid"]
    status=_scope_status(ip,project_uid)
    out_of_scope=status=="out_of_scope"
    message=("Out of scope connection from " if out_of_scope else "Connection from ")+ip+" on listener port "+str(listen_port)
    _log_audit(ip,src_port,listen_port,status)
    _log_timeline(project_uid,ip,listen_port,status)
    try:_os_toast.send_async("LOYA NG",message)
    except Exception:pass
    with _lock:
        _event_seq+=1
        event={"id":_event_seq,"listener_id":listener["id"],"session_id":listener["session_id"],"ip":ip,"src_port":src_port,"listen_port":listen_port,"tool":listener["tool"],"scope":status,"out_of_scope":out_of_scope,"project_uid":project_uid,"message":message,"at":_now()}
        _events.append(event)
        if len(_events)>_EVENTS_MAX:del _events[:len(_events)-_EVENTS_MAX]
        listener["connections"].append({"ip":ip,"src_port":src_port,"scope":status,"at":event["at"]})
    return event
def parse_connections(text):
    found=[]
    for match in _CONNECTION_RX.finditer(text or ""):
        ip=match.group(1)
        try:ipaddress.ip_address(ip)
        except ValueError:continue
        port=match.group(2)
        if not port:
            tail=_PORT_RX.search(text,match.end())
            port=tail.group(1) if tail else ""
        try:src=int(port) if port and 0<int(port)<=PORT_MAX else 0
        except ValueError:src=0
        found.append((ip,src))
    return found
def _watch(listener):
    terminal=_terminal()
    session_id=listener["session_id"]
    emitted=0
    while True:
        with _lock:
            if listener.get("stopped"):return
        try:alive=terminal.session_alive(session_id)
        except Exception:alive=False
        try:text=terminal.peek_plain(session_id) or ""
        except Exception:text=""
        matches=parse_connections(text)
        if len(matches)>emitted:
            for ip,src_port in matches[emitted:]:_record_connection(listener,ip,src_port)
            emitted=len(matches)
        if not alive:
            with _lock:listener["ended"]=True
            return
        time.sleep(_WATCH_SECONDS)
def start_listener(port,tool="",project_uid="",target_id="",shell_id="proc"):
    terminal=_terminal()
    tool_spec,command=listener_command(tool,port)
    port=clean_port(port)
    uid=terminal.clean_project_uid(project_uid)
    label=tool_spec["label"]+" :"+str(port)
    session_id=terminal.create_process_session(command,label=label,shell_id=shell_id or "proc")
    if uid:
        try:terminal.bind_session(session_id,uid,str(target_id or ""))
        except Exception:pass
    listener={"id":"ln"+uuid.uuid4().hex[:10],"session_id":session_id,"port":port,"tool":tool_spec["id"],"tool_label":tool_spec["label"],"project_uid":uid,"target_id":str(target_id or ""),"command":command,"connections":[],"created":_now(),"stopped":False,"ended":False}
    with _lock:_listeners[session_id]=listener
    try:
        from Cores.Services import security_service as _security
        _security.log_audit_event("terminal_listener_start",tool_spec["label"]+" listener on port "+str(port)+(" for project "+uid if uid else ""),True)
    except Exception:pass
    threading.Thread(target=_watch,args=(listener,),name="loya-listener",daemon=True).start()
    return {"session_id":session_id,"listener_id":listener["id"],"port":port,"tool":tool_spec["id"],"tool_label":tool_spec["label"],"label":label,"command":command,"project_uid":uid}
def _public(listener):
    return {"listener_id":listener["id"],"session_id":listener["session_id"],"port":listener["port"],"tool":listener["tool"],"tool_label":listener["tool_label"],"project_uid":listener["project_uid"],"created":listener["created"],"connections":list(listener["connections"]),"ended":bool(listener.get("ended"))}
def list_listeners():
    with _lock:items=list(_listeners.values())
    return [_public(listener) for listener in items]
def listener_for(session_id):
    with _lock:listener=_listeners.get(str(session_id or ""))
    return _public(listener) if listener else None
def poll_connections(cursor=0):
    try:cursor=int(cursor or 0)
    except (TypeError,ValueError):cursor=0
    with _lock:
        events=[dict(event) for event in _events if event["id"]>cursor]
        top=_events[-1]["id"] if _events else cursor
    return {"events":events,"cursor":max(cursor,top)}
def stop_listener(session_id):
    sid=str(session_id or "")
    with _lock:listener=_listeners.pop(sid,None)
    if listener is None:return False
    with _lock:listener["stopped"]=True
    try:_terminal().close_session(sid)
    except Exception:pass
    return True
def forget_listener(session_id):
    with _lock:
        listener=_listeners.get(str(session_id or ""))
        if listener is not None:listener["stopped"]=True
        return bool(_listeners.pop(str(session_id or ""),None))
SHELL_UPGRADE_TERM="xterm-256color"
def shell_upgrade_steps(rows=0,cols=0,term=SHELL_UPGRADE_TERM):
    try:rows=int(rows or 0)
    except (TypeError,ValueError):rows=0
    try:cols=int(cols or 0)
    except (TypeError,ValueError):cols=0
    term=re.sub(r"[^A-Za-z0-9._-]","",str(term or SHELL_UPGRADE_TERM))[:40] or SHELL_UPGRADE_TERM
    size="stty rows "+str(rows)+" columns "+str(cols) if rows>0 and cols>0 else "stty rows 50 columns 120"
    return [
        {"on":"remote","text":"python3 -c 'import pty; pty.spawn(\"/bin/bash\")'","note":"Spawn a PTY on the remote host."},
        {"on":"remote","text":"export TERM="+term,"note":"Set the terminal type on the remote host."},
        {"on":"local","text":"","key":"suspend","note":"Press Ctrl+Z to background the shell."},
        {"on":"local","text":"stty raw -echo; fg","note":"Give the local terminal a raw TTY and resume the shell."},
        {"on":"remote","text":size,"note":"Match the remote terminal size to this pane."},
    ]
def reset():
    global _event_seq
    with _lock:
        _listeners.clear()
        _events.clear()
        _event_seq=0
