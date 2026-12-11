import re
from datetime import datetime,timezone
from Cores import secret_keys as _secret_keys
from Cores import target_profiles as _target_profiles
from Cores.Services import flow_schema as _schema
STEPS_MAX=60
NAME_MAX=120
HISTORY_PAGE_MAX=500
HISTORY_PAGE_DEFAULT=200
VALUE_MAX=300
QUERY_MAX=200
QUERY_WORDS_MAX=8
KINDS=("chain","diagram")
REDACTION="[redacted]"
FALLBACK_SECRET_NAME="Secret"
SECRET_SUBSTRING_MIN=3
LIBRARY_CATEGORY="Action Chains"
LIBRARY_DESCRIPTION="Made from terminal history for the chain "
_INSENSITIVE_TYPES=frozenset(("domain","hostname","ipv6","email","ip","mac"))
_SKIP_RX=re.compile(r"\$?\{[^{}\r\n]{1,80}\}|\[redacted\]")
_PLACEHOLDER_RX=re.compile(r"(?<!\$)\{([^{}\r\n]{1,80})\}")
_IPV6_RX=re.compile(r"[0-9A-Fa-f:.]*:[0-9A-Fa-f:.]*:[0-9A-Fa-f:.]*\Z")
_HEX="0123456789abcdefABCDEF"
_JOINERS="._-"
_KIND_NAMES={"password":"Password","password flag":"Password","user:password":"Password","user%password":"Password","connection string":"Password","ntlm hashes":"NT_Hash","password hash":"Hash","authorization header":"Token","private key":"Private_Key","aws secret":"AWS_Secret_Key"}
_HISTORY_COLUMNS="job_key,session_id,command,source,state,exit_code,started_at,ended_at,chain_name,target_id,profile,project_uid"
def _terminal():
    from Cores.Services import terminal_service
    return terminal_service
def _text(value):return "" if value is None or isinstance(value,(dict,list,tuple,set)) else str(value).replace("\x00","").strip()
def _word(char):return bool(char) and char.isalnum()
def _braced(name):return "{"+name+"}"
def _zones(text):return [match.span() for match in _SKIP_RX.finditer(text)]
def _overlaps(spans,start,end):return any(start<stop and begin<end for begin,stop in spans)
def _usable(value):
    if len(value)<2:return False
    if len(value)==2:return value.isdigit()
    return True
def _edge(text,start,end,value):
    before=text[start-1] if start>0 else ""
    after=text[end] if end<len(text) else ""
    if _word(before) or _word(after):return "inside"
    far_before=text[start-2] if start>1 else ""
    far_after=text[end+1] if end+1<len(text) else ""
    if _IPV6_RX.match(value):
        if before==":" and (far_before==":" or far_before in _HEX and far_before!=""):return "inside"
        if after==":" and (far_after==":" or far_after in _HEX and far_after!=""):return "inside"
    joined=(before!="" and before in _JOINERS and _word(far_before)) or (after!="" and after in _JOINERS and _word(far_after))
    if not joined:return ""
    return "inside" if value.isdigit() else "joined"
def _grouped_values(values):
    grouped={}
    for position,entry in enumerate(values or ()):
        value=_text(entry.get("value"))
        name=_text(entry.get("name"))
        if not name or not _usable(value) or len(value)>VALUE_MAX:continue
        insensitive=bool(entry.get("insensitive"))
        order=entry.get("order",position)
        group=grouped.setdefault((value.lower() if insensitive else value,insensitive),{"value":value,"insensitive":insensitive,"names":[],"order":order})
        if name not in group["names"]:group["names"].append(name)
        group["order"]=min(group["order"],order)
    return sorted(grouped.values(),key=lambda group:(-len(group["value"]),group["order"],group["value"]))
def find_replacements(text,values):
    text=str(text or "")
    spans=_zones(text)
    found=[]
    for group in _grouped_values(values):
        for match in re.finditer(re.escape(group["value"]),text,re.IGNORECASE if group["insensitive"] else 0):
            start,end=match.span()
            if _overlaps(spans,start,end):continue
            edge=_edge(text,start,end,group["value"])
            if edge=="inside":continue
            spans.append((start,end))
            found.append({"start":start,"end":end,"text":match.group(0),"placeholder":group["names"][0],"options":list(group["names"]),"suggested":edge==""})
    found.sort(key=lambda item:item["start"])
    for index,item in enumerate(found):item["index"]=index
    return found
def _picked_indexes(replacements,accepted):
    if accepted is None:return {item["index"] for item in replacements if item["suggested"]}
    wanted=set()
    for value in accepted if isinstance(accepted,(list,tuple,set)) else ():
        try:wanted.add(int(value))
        except (TypeError,ValueError):raise ValueError("A picked replacement is not valid.")
    known={item["index"] for item in replacements}
    if not wanted<=known:raise ValueError("A picked replacement does not exist. Open the preview again.")
    return wanted
def apply_replacements(text,replacements,accepted=None,choices=None):
    out=str(text or "")
    picked=_picked_indexes(replacements,accepted)
    choices=choices if isinstance(choices,dict) else {}
    for item in sorted(replacements,key=lambda entry:entry["start"],reverse=True):
        if item["index"] not in picked:continue
        chosen=_text(choices.get(item["index"],choices.get(str(item["index"]))))
        if chosen and chosen not in item["options"]:raise ValueError("That placeholder does not hold this value.")
        out=out[:item["start"]]+_braced(chosen or item["placeholder"])+out[item["end"]:]
    return out
def _replace_outside(text,value,replacement,bounded=False):
    out=text
    start=0
    while True:
        at=out.find(value,start)
        if at<0:return out
        end=at+len(value)
        blocked=_overlaps(_zones(out),at,end) or (bounded and (_word(out[at-1] if at>0 else "") or _word(out[end] if end<len(out) else "")))
        if blocked:
            start=at+1
            continue
        out=out[:at]+replacement+out[end:]
        start=at+len(replacement)
def _credential_name(prefix):return "Password" if re.search(r"pass|pwd",prefix,re.IGNORECASE) else "Token"
def _named_redactions(text):
    out=text
    for pattern,label in _terminal()._SECRET_PATTERNS:
        def replace(match,label=label):
            if label=="private key":
                return match.group(1)+_braced(_KIND_NAMES[label])+match.group(2) if REDACTION in match.group(0) else match.group(0)
            if REDACTION not in match.group(2):return match.group(0)
            name=_credential_name(match.group(1)) if label=="credential" else _KIND_NAMES.get(label,FALLBACK_SECRET_NAME)
            return match.group(1)+_braced(name)+(match.group(3) if label=="connection string" else "")
        out=pattern.sub(replace,out)
    return out.replace(REDACTION,_braced(FALLBACK_SECRET_NAME))
def scrubber():
    terminal=_terminal()
    pairs=terminal.secret_placeholders()
    known=list(terminal.known_secret_values())
    def scrub(text):
        return terminal.scrub_known_secrets(terminal.redact_secrets(terminal.placeholder_text(str(text or ""),pairs),keep_placeholders=True)[0],known)
    return scrub
def hide_secrets(text,secret_entries=(),scrub=None):
    out=(scrub or scrubber())(text)
    for entry in sorted(secret_entries or (),key=lambda item:(-len(item["value"]),item["value"])):
        value=entry["value"]
        if value:out=_replace_outside(out,value,_braced(entry["name"]),bounded=len(value)<SECRET_SUBSTRING_MIN)
    return _named_redactions(out)
def holds_secret(text,secrets):
    bare=_SKIP_RX.sub(" ",str(text or ""))
    return any(secret and secret in bare for secret in secrets or ())
def _secret_names():
    names={name.lower() for name in _KIND_NAMES.values()}|{FALLBACK_SECRET_NAME.lower()}
    try:
        from Cores.Services.profiles import element_config as _element_config
        names|={lower for lower,definition in (_element_config.load().get("elements") or {}).items() if definition.get("secret") or definition.get("value_type")=="secret"}
    except Exception:pass
    return names
def has_secret_placeholder(text,names=None):
    names=_secret_names() if names is None else names
    return any(match.group(1).strip().lower() in names or _secret_keys.is_secret_key(match.group(1)) for match in _PLACEHOLDER_RX.finditer(str(text or "")))
def target_values(target_id="",project_uid=""):
    from Cores.Services.profiles import element_config as _element_config
    from Cores.Services.profiles import resolve as _resolve
    wanted=_text(target_id)
    workspace=_target_profiles.active_profile_id()
    config=_element_config.load()
    rows=_resolve.workspace_rows(workspace,config)
    row=_resolve._pick_row(rows,wanted)
    if wanted and row is None:raise ValueError("That target is not in the active workspace.")
    entries=_resolve.project_values(_terminal().clean_project_uid(project_uid))
    names=_resolve._all_names(row,config,list(_resolve.registry_names(workspace))+[entry["name"] for entry in entries.values()])
    loot=_resolve.loot_rows(workspace,row.get("id")) if row else []
    plain=[];secrets=[]
    for order,state in enumerate(_resolve.candidates(row,names,config,loot,entries).values()):
        hidden=bool(state.get("secret")) or state.get("value_type")=="secret" or _secret_keys.is_secret_key(state["lower"])
        for candidate in state.get("candidates") or []:
            value=candidate.get("value")
            if candidate.get("origin")=="choice" or isinstance(value,(dict,list)):continue
            text=str(value if value is not None else "").strip()
            if not text or "\n" in text:continue
            entry={"value":text,"name":state["name"],"order":order,"insensitive":state.get("value_type") in _INSENSITIVE_TYPES}
            if hidden or candidate.get("secret"):secrets.append(entry)
            elif len(text)<=VALUE_MAX:plain.append(entry)
    target={"target_id":_text(row.get("id")),"name":_text(row.get("name")),"live":_text(row.get("status")).lower()=="live"} if row else {"target_id":"","name":"","live":False}
    return {"target":target,"values":plain,"secrets":secrets}
def options():
    from Cores.Services.profiles import resolve as _resolve
    targets=[{"target_id":_text(row.get("id")),"name":_text(row.get("name")),"live":_text(row.get("status")).lower()=="live"} for row in _resolve.workspace_rows(_target_profiles.active_profile_id()) if not row.get("archived_at")]
    targets.sort(key=lambda item:(not item["live"],item["name"].lower()))
    try:
        from Cores.Services.projects import store as _projects
        projects=[{"uid":item["uid"],"name":item["name"]} for item in _projects.list_projects()]
    except Exception:projects=[]
    return {"targets":targets,"projects":projects,"limits":{"steps":STEPS_MAX,"name":NAME_MAX,"page":HISTORY_PAGE_MAX},"kinds":list(KINDS)}
def _when(value):
    text=_text(value)
    if not text:return ""
    try:parsed=datetime.fromisoformat(text.replace("Z","+00:00"))
    except ValueError:raise ValueError("Use an ISO date such as 2026-11-01 or 2026-11-01T09:00:00Z.")
    if parsed.tzinfo is None:parsed=parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).isoformat()
def _whole_number(value,default,low,high):
    try:number=int(value)
    except (TypeError,ValueError):number=default
    return max(low,min(high,number))
def _history_item(row,scrub,secret_names):
    item=dict(zip(_HISTORY_COLUMNS.split(","),row))
    command=scrub(item["command"] or "")
    return {"job_key":item["job_key"],"session_id":item["session_id"] or "","command":command,"source":item["source"] or "terminal","state":item["state"],"exit_code":item["exit_code"],"started_at":item["started_at"] or "","ended_at":item["ended_at"] or "","chain_name":item["chain_name"] or "","target_id":item["target_id"] or "","target_name":item["profile"] or "","project_uid":item["project_uid"] or "","needs_secret":REDACTION in command or has_secret_placeholder(command,secret_names)}
def list_history(filters=None):
    filters=filters if isinstance(filters,dict) else {}
    terminal=_terminal()
    clauses=["state NOT IN ('running','pending','skipped')","command IS NOT NULL","TRIM(command)<>''"]
    params=[]
    session_id=_text(filters.get("session_id"))[:200]
    if session_id:
        clauses.append("session_id=?");params.append(session_id)
    project_text=_text(filters.get("project_uid"))
    if project_text:
        project_uid=terminal.clean_project_uid(project_text)
        if not project_uid:raise ValueError("That project is not valid.")
        clauses.append("project_uid=?");params.append(project_uid)
    target_id=_text(filters.get("target_id"))[:200]
    if target_id:
        clauses.append("target_id=?");params.append(target_id)
    if filters.get("success_only") is not False:clauses.append("state='done' AND exit_code=0")
    date_from,date_to=_when(filters.get("date_from")),_when(filters.get("date_to"))
    if date_from and date_to and date_from>date_to:raise ValueError("The start of the time range is after its end.")
    if date_from:
        clauses.append("started_at>=?");params.append(date_from)
    if date_to:
        clauses.append("started_at<=?");params.append(date_to)
    for word in _text(filters.get("query"))[:QUERY_MAX].lower().split()[:QUERY_WORDS_MAX]:
        clauses.append("LOWER(command) LIKE ? ESCAPE '\\'")
        params.append("%"+word.replace("\\","\\\\").replace("%","\\%").replace("_","\\_")+"%")
    limit=_whole_number(filters.get("limit"),HISTORY_PAGE_DEFAULT,1,HISTORY_PAGE_MAX)
    offset=_whole_number(filters.get("offset"),0,0,10**9)
    where=" WHERE "+" AND ".join("("+clause+")" for clause in clauses)
    terminal._scrub_jobs_once()
    con=terminal._job_con()
    try:
        total=int(con.execute("SELECT COUNT(*) FROM TerminalJobs"+where,params).fetchone()[0])
        rows=con.execute("SELECT "+_HISTORY_COLUMNS+" FROM TerminalJobs"+where+" ORDER BY id DESC LIMIT ? OFFSET ?",params+[limit,offset]).fetchall()
    finally:
        con.close()
    scrub,secret_names=scrubber(),_secret_names()
    return {"items":[_history_item(row,scrub,secret_names) for row in rows],"total":total,"offset":offset,"limit":limit}
def _job_keys(value):
    if not isinstance(value,(list,tuple)) or not value:raise ValueError("Pick at least one command.")
    if len(value)>STEPS_MAX:raise ValueError(f"Pick at most {STEPS_MAX} commands.")
    keys=[]
    for item in value:
        key=_text(item)
        if not key or len(key)>200 or not isinstance(item,str):raise ValueError("A picked command is not valid.")
        if key in keys:raise ValueError("A command is picked twice.")
        keys.append(key)
    return keys
def _jobs(keys):
    terminal=_terminal()
    terminal._scrub_jobs_once()
    con=terminal._job_con()
    try:
        rows=con.execute("SELECT job_key,command,state,exit_code,started_at FROM TerminalJobs WHERE job_key IN ("+",".join("?"*len(keys))+")",keys).fetchall()
    finally:
        con.close()
    found={row[0]:{"command":str(row[1] or ""),"state":row[2],"exit_code":row[3],"started_at":row[4] or ""} for row in rows}
    missing=[key for key in keys if key not in found or not found[key]["command"].strip()]
    if missing:raise ValueError(f"{len(missing)} of the picked commands are no longer in the history. Refresh the list.")
    running=[key for key in keys if found[key]["state"] in ("running","pending")]
    if running:raise ValueError("A picked command is still running.")
    return found
def _per_job(value,key):
    return value.get(key) if isinstance(value,dict) else None
def _plan(request):
    keys=_job_keys(request.get("job_keys"))
    values=target_values(request.get("target_id"),request.get("project_uid"))
    jobs=_jobs(keys)
    secret_names=_secret_names()
    scrub=scrubber()
    steps=[]
    for position,key in enumerate(keys):
        original=jobs[key]["command"]
        hidden=hide_secrets(original,values["secrets"],scrub)
        if len(hidden.encode("utf-8"))>_schema.LIMITS["command_bytes"]:raise ValueError(f"Command {position+1} is too long for a chain step.")
        steps.append({"job_key":key,"text":hidden,"replacements":find_replacements(hidden,values["values"]),"flagged":hidden!=original or REDACTION in original or has_secret_placeholder(hidden,secret_names),"state":jobs[key]["state"],"exit_code":jobs[key]["exit_code"],"started_at":jobs[key]["started_at"]})
    return values,steps
def preview(request):
    request=request if isinstance(request,dict) else {}
    values,steps=_plan(request)
    return {"target":values["target"],"value_count":len(values["values"]),"steps":steps}
def _final_steps(request):
    values,steps=_plan(request)
    secrets=[entry["value"] for entry in values["secrets"] if len(entry["value"])>=SECRET_SUBSTRING_MIN]+list(_terminal().known_secret_values())
    out=[]
    for position,step in enumerate(steps):
        text=apply_replacements(step["text"],step["replacements"],_per_job(request.get("accepted"),step["job_key"]),_per_job(request.get("choices"),step["job_key"])).strip()
        if not text:raise ValueError(f"Command {position+1} is empty.")
        if len(text.encode("utf-8"))>_schema.LIMITS["command_bytes"]:raise ValueError(f"Command {position+1} is too long for a chain step.")
        if REDACTION in text or holds_secret(text,secrets):raise ValueError(f"Command {position+1} still holds a secret. It was not saved.")
        out.append({"text":text,"label":_terminal()._job_label(text),"flagged":step["flagged"]})
    return values,out
def _project(project_uid):
    uid=_text(project_uid)
    if not uid:return None
    from Cores.Services.projects import store as _projects
    project=_projects.by_uid(uid)
    if not project:raise ValueError("That project was not found.")
    return project
def linear_graph(name,steps,stop_on_fail=True):
    graph=_schema.linear_to_graph(name,[{"command":step["text"],"label":step["label"]} for step in steps])
    if stop_on_fail:return graph
    commands=[node["id"] for node in graph["nodes"] if node["type"]=="command"]
    for source,destination in zip(commands,commands[1:]):
        graph["edges"].append({"id":"e%d"%(len(graph["edges"])+1),"from":source,"port":"fail","to":destination})
    return graph
def _library_command(text,label,name,tags,existing):
    from Cores.Services import commands_service as _commands
    for command in existing:
        if not command.get("archived") and _commands._same_text(command.get("command"),text):return command["id"],command["src"],False
    title,category,sub_category,tag_text=_commands.normalize_command_fields(label[:60],LIBRARY_CATEGORY,name[:60],",".join(tags))
    valid,error=_commands.validate_command_fields(title,category,sub_category,text)
    if not valid:raise ValueError(error)
    command_id=_commands._insert_cmd(_commands._db_path(),title,category,sub_category,text,tag_text,LIBRARY_DESCRIPTION+name)
    if command_id is None:raise ValueError("The command could not be saved to the library.")
    try:
        from Cores.Services import semantic_search_service as _semantic
        _semantic.index_command(command_id,title,f"{category} / {sub_category}: {text}\n{LIBRARY_DESCRIPTION}{name}\ntags: {tag_text}")
    except Exception:pass
    return command_id,"CommandsNotes",True
def _create_classic(name,steps,tags):
    from Cores.Services import commands_service as _commands
    from Cores.Services import playbooks_service as _chains
    database,existing=_commands._load_cmds(True)
    playbook_id=_chains.create_playbook(name)
    added=[]
    try:
        for step in steps:
            command_id,source,created=_library_command(step["text"],step["label"],name,tags,existing)
            if created:
                added.append(command_id)
                existing.append({"id":command_id,"src":source,"command":step["text"],"archived":False})
            _chains.add_step(playbook_id,command_id,source)
    except Exception:
        _chains.delete_playbook(playbook_id)
        for command_id in added:
            try:_commands._delete_cmd({"db":database,"id":command_id,"src":"CommandsNotes"})
            except Exception:pass
        raise
    return playbook_id
def _create_diagram(name,steps,stop_on_fail,ai_client):
    from Cores.Services import flow_service as _flows
    graph=linear_graph(name,steps,stop_on_fail)
    checked=_flows.validate(graph)
    if not checked.get("ok"):raise ValueError("The diagram is not valid: "+_flows._issue_text(checked.get("errors") or []))
    return _flows.create(name,graph,ai_client=ai_client)
def build(request,ai_client=None):
    request=request if isinstance(request,dict) else {}
    name=_text(request.get("name"))
    if not name:raise ValueError("Give the chain a name.")
    if len(name)>NAME_MAX:raise ValueError(f"The chain name can hold up to {NAME_MAX} characters.")
    kind=_text(request.get("kind")) or "diagram"
    if kind not in KINDS:raise ValueError("Choose an Action Chain or a Chain Diagram.")
    if ai_client is not None and kind!="diagram":raise ValueError("An AI can only propose a Chain Diagram, so the operator can review it.")
    from Cores.Services import tags_service as _tags
    raw_tags=request.get("tags")
    if isinstance(raw_tags,(list,tuple)) and len(raw_tags)>_tags.TAGS_PER_ITEM:raise ValueError(f"A chain holds at most {_tags.TAGS_PER_ITEM} tags.")
    tags=_tags.clean_list(raw_tags)
    project=_project(request.get("project_uid")) if request.get("link_project") is not False else None
    values,steps=_final_steps(request)
    stop_on_fail=request.get("stop_on_fail") is not False
    warnings=[]
    if kind=="diagram":
        created=_create_diagram(name,steps,stop_on_fail,ai_client)
        playbook_id=created["playbook_id"]
        warnings=list(created.get("warnings") or [])
    else:
        playbook_id=_create_classic(name,steps,tags)
    notes=[]
    if tags:
        try:_tags.set_tags("chain",str(playbook_id),tags)
        except Exception as error:notes.append("The tags were not saved: "+str(error)[:200])
    if project is not None:
        try:
            from Cores.Services.projects import store as _projects
            _projects.link(project["id"],[{"kind":"chain","ref":str(playbook_id)}],"ai" if ai_client is not None else "user")
        except Exception as error:notes.append("The chain was not linked to the project: "+str(error)[:200])
    flagged=[position+1 for position,step in enumerate(steps) if step["flagged"]]
    try:
        from Cores.Services import flow_service as _flows
        _flows._audit("chain_from_history",f"chain {playbook_id} '{name}' kind={kind} steps={len(steps)} secret_steps={len(flagged)} target={values['target']['name'][:80]}"+(f" by AI ({ai_client}), AI-made and not reviewed" if ai_client is not None else " by the operator"))
    except Exception:pass
    return {"playbook_id":playbook_id,"name":name,"kind":kind,"steps":[{"text":step["text"],"flagged":step["flagged"]} for step in steps],"step_count":len(steps),"flagged":flagged,"stop_on_fail":stop_on_fail if kind=="diagram" else None,"tags":tags,"project_uid":project["uid"] if project is not None else "","ai_made":ai_client is not None,"reviewed":ai_client is None,"target":values["target"],"warnings":warnings,"notes":notes}
