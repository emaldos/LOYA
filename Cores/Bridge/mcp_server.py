import logging
from mcp.server.mcpserver import MCPServer
from Cores import elements as _elements
from Cores.Bridge import api as _api
from Cores.Services import templates_service as _templates_svc
from Cores.Services import ai_service as _ai_svc
from Cores.Services import terminal_service as _terminal_svc
from Cores.Services import reports_service as _reports_svc
from Cores.Services import report_ai as _report_ai_svc
from Cores.Services import ai_element_rules as _element_rules
from Cores.Services import ai_data_framing as _framing
from Cores.Services import ai_workspace_rules as _workspace_rules
from Cores.Services import ai_placement as _placement
from Cores.Services import ai_note_links as _note_links
from Cores.Services import ai_note_detail as _note_detail
from Cores.Bridge import mcp_scope_tools as _scope_tools
def _lock_check():
    if _api._common_db.db_locked():raise ValueError("LOYA NG is locked. Unlock the app before using its tools.")
def _check(name,args=None,defer_ask=False,force_ask=False,shown=()):
    _lock_check()
    return _ai_svc.authorize(name,args,defer_ask=defer_ask,force_ask=force_ask,shown=shown)
MARKS_REMOVED="The element marks were taken out: {!word} is sent as {word} and {=Name} as {Name}. To send the text {!word} itself, write {!!word}; for {=word}, write {!=word}."
def _with_lookalikes(out,found):return dict(out,looks_like_elements=_elements.lookalike_text(found)) if found and isinstance(out,dict) else out
def _live_resolver():
    from Cores.Services import search_service as _search_svc
    return _search_svc.CommandReplacer(_search_svc.LiveTargetContext())
def _element_keys():return _element_rules.current_element_names()
PROJECT_UID_HELP=" project_uid (a project uid like pj_0123456789abcdef from projects_list or app_context) runs it for that project of the active workspace: the job is stamped with the project, its scope applies and, when no target_id is given, its default target fills the values. Scope: hosts out of the project's or profile's scope, or a run outside its test window, always go to the operator for approval, and a scope that blocks such runs makes the tool fail; the AI can never override a scope warning."
def _run_project(project_uid):
    uid=str(project_uid or "").strip()
    if not uid:return None
    from Cores.Services.projects import model as _project_model
    if not _project_model.is_uid(uid):raise ValueError("project_uid is a project uid like pj_0123456789abcdef from projects_list or app_context.")
    from Cores.Services.scope import gate as _scope_gate
    project=_scope_gate.project_for_run(uid)
    try:
        from Cores.Services.projects import store as _project_store
        view=_project_store.by_uid(uid) or {}
    except Exception:view={}
    return dict(project,color=str(view.get("color") or "blue"),default_target_id=str(view.get("default_target_id") or ""))
def _project_target(project,target_id):
    target=str(target_id or "").strip()
    if target or not project:return target
    return project.get("default_target_id") if project.get("default_target_id") in project.get("target_ids",[]) else ""
def _run_context(texts,values,target_id,project):return _profile_tools_module().run_context(texts,values,target_id,project_uid=project["uid"] if project else "")
def _profile_tools_module():
    from Cores.Bridge import mcp_profile_tools as _profile_tools
    return _profile_tools
def _scope(commands,project,context=None):
    from Cores.Services.scope import gate as _scope_gate
    found=dict(context or {})
    found["project_uid"]=project["uid"] if project else ""
    found["path"]="mcp"
    evaluation=_scope_gate.evaluate(commands,found)
    if evaluation["status"]=="blocked":raise ValueError("Scope: "+_scope_gate.summary(evaluation)+" The operator changes the scope in the project or profile.")
    return evaluation
def _scope_args(evaluation,project):
    from Cores.Services.scope import gate as _scope_gate
    out={}
    if project:out["project"]=project["name"]
    if _scope_gate.needs_override(evaluation):out["scope_warning"]=_scope_gate.summary(evaluation)
    return out
def _needs_scope_ask(evaluation):
    from Cores.Services.scope import gate as _scope_gate
    return _scope_gate.needs_override(evaluation)
def _scope_approved(evaluation,project):
    from Cores.Services.scope import gate as _scope_gate
    return _scope_gate.operator_override(evaluation,"mcp","Approved in the AI approval prompt",{"project_uid":project["uid"] if project else ""})
def _project_chip(project):return {"uid":project["uid"],"name":project["name"],"color":project.get("color") or "blue"} if project else None
def _with_elements(result,commands,keys_before):
    if not isinstance(result,dict):return result
    try:return dict(result,elements=_element_rules.elements_report(commands,keys_before,_element_keys()))
    except Exception:return result
REPORT_TARGETS_MAX=200
def report_create_payload(title,template_id="blank",profile_id="",client="",meta=None,project_id=0,target_ids=None,fill_from=""):
    m=dict(meta) if isinstance(meta,dict) else {}
    if client:m["client"]=client
    payload={"title":title,"template_id":template_id or "blank","profile_id":profile_id or "","meta":m}
    if project_id not in (None,"",0,"0"):
        from Cores.Bridge import mcp_project_tools as _project_tools
        payload["project_id"]=int(_project_tools.active_project(project_id)["id"])
    ids=[str(item).strip() for item in (target_ids if isinstance(target_ids,(list,tuple)) else [target_ids] if target_ids else []) if str(item if item is not None else "").strip()][:REPORT_TARGETS_MAX]
    if ids:
        from Cores import target_profiles as _workspaces
        payload["target_ids"]=ids
        if not payload["profile_id"] and "project_id" not in payload:payload["profile_id"]=str(_workspaces.active_profile_id() or "")
    chosen=str(fill_from or "").strip()
    if chosen:
        if chosen not in ids:raise ValueError("fill_from must be one of target_ids.")
        payload["fill_from"]=chosen
    return payload
def _norm_tags(v):
    if isinstance(v,list):return ", ".join(str(t).strip() for t in v if str(t).strip())
    return v or ""
SDK_LOG_LEVEL="WARNING"
def _restore_root_logging(handlers,level):
    root=logging.getLogger()
    for handler in list(root.handlers):
        if handler not in handlers:root.removeHandler(handler)
    root.setLevel(level)
def build_server():
    root_handlers=list(logging.getLogger().handlers);root_level=logging.getLogger().level
    server=MCPServer("LOYA NG",log_level=SDK_LOG_LEVEL,instructions="Tools for LOYA NG, a penetration tester's workspace: notes and index notes, commands, profiles (targets) with their records and ports, workspaces, projects (one per client engagement), scan import, loot, reports with findings and evidence, CVE data, Action Chains and the archive. Call app_context first when a request says this note, this report, this project, this profile, this tab or the target. Terminal tools may also be available; they are off unless the operator has granted them, and terminal_run only queues a command for human approval rather than executing it. An AI Roles denial is final: do not look for another tool that does the same, name the permission to the operator.\n\n"+_framing.DATA_RULE+"\n\n"+_element_rules.element_rule_text()+"\n\n"+_workspace_rules.all_rules_text())
    _restore_root_logging(root_handlers,root_level)
    notes_api=_api.NotesAPI()
    commands_api=_api.CommandsAPI()
    from Cores.Bridge import mcp_note_tools as _note_tools
    from Cores.Bridge import mcp_element_tools as _element_tools
    from Cores.Bridge import mcp_approval as _approval
    from Cores.Services import ai_elements as _ai_elements
    from Cores.Bridge import mcp_profile_tools as _profile_tools
    targets_api=_api.TargetsAPI()
    @server.tool(description="List all notes with id, name, group, tags, and a content preview. Archived notes are left out unless include_archived is true.")
    def notes_list(include_archived: bool=False) -> list:
        _check("notes_list",locals())
        return notes_api.list(include_archived)
    @server.tool(description="Get full content and metadata for one note by id.")
    def notes_get(note_id: int) -> dict:
        _check("notes_get",locals())
        note=notes_api.get(note_id)
        if note.get("archived"):raise ValueError("That note is archived. The operator can unarchive it in LOYA.")
        return _note_tools.masked_note(note)
    @server.tool(description="Create a new note. content is HTML or Markdown (content_format auto, html or markdown; auto takes text without any HTML tag but with Markdown headings, lists, quotes or fences as Markdown). category and sub_category say where it goes (sub_category is optional; group=\"Category/Sub category\" does the same in one string); a category that already exists under the same meaning is reused. tags is a comma-separated string, e.g. \"recon, web\" (a list of strings is also accepted). To include a runnable command block in content, call notes_command_block_html first and paste its returned snippet in - do not hand-write command block HTML. The result has elements: what LOYA understood in the commands (used, new, ignored, forced, plain), warnings, and any hard-coded value to replace; placement: where the note went; and links: what the [[...]] links point to. For an index of notes use notes_index_create. "+_workspace_rules.ORGANIZE_SHORT+" "+_workspace_rules.LINK_SHORT+" "+_element_rules.ELEMENT_RULE_SHORT+" "+_workspace_rules.SIZE_SHORT)
    def notes_create(name: str,content: str,group: str="",tags: str|list="",category: str="",sub_category: str="",content_format: str="auto",detail: str="",areas: int|str|list="") -> dict:
        _check("notes_create",locals())
        _note_detail.size_report(detail,areas,"")
        keys_before=_element_keys()
        placement=_note_tools.place_note(group,category,sub_category)
        resolver=_note_tools.new_resolver()
        content=resolver.resolve(_note_links.note_html(content,content_format))
        saved=notes_api.save(None,name,placement["group"],content,[],_norm_tags(tags))
        result=_note_detail.with_size(dict(saved,placement=_placement.record("note",int(saved["id"]),name,placement)),detail,areas,content)
        return _with_elements(_note_tools.with_links(result,resolver,saved["id"],name),_element_rules.commands_in_note_html(content),keys_before)
    @server.tool(description="REPLACE an existing note's entire name/content/group/tags with the values given - anything not repeated here is lost. To add new material to a note without erasing what's already there, use notes_append instead. Start from content_html of notes_get: its link buttons, index lists and command blocks can be sent back unchanged. content_format as in notes_create; what you send back unchanged stays as it is, and Markdown added before or after it is converted on its own. group (or category and sub_category) is where the note stays, so repeat its group_name. tags is a comma-separated string (a list of strings is also accepted). Element marks ({!word}, {=Name}) the operator set in command blocks stay when the block is the same one (sent back unchanged, or with the same title and text) and the text around the mark did not change: marks_kept lists them, marks_changed lists every other mark that went or came. The result has elements, placement and links, as for notes_create. "+_workspace_rules.LINK_SHORT+" "+_element_rules.ELEMENT_RULE_SHORT+" "+_workspace_rules.SIZE_SHORT)
    def notes_update(note_id: int,name: str,content: str,group: str="",tags: str|list="",category: str="",sub_category: str="",content_format: str="auto",detail: str="",areas: int|str|list="") -> dict:
        def build():
            _note_detail.size_report(detail,areas,"")
            note=notes_api.get(note_id)
            resolver=_note_tools.new_resolver()
            def final_content(stored):
                text,kept=_note_links.restore_rendered(_note_links.update_html(content,content_format,_note_tools.masked_note(note)["content_html"]),stored)
                return kept.show(resolver.resolve(text,_note_links.Protected(stored)))
            return _element_tools.note_plan(note["id"],name,_norm_tags(tags),resolver,_note_tools.place_note(group,category,sub_category),final_content)
        plan=_approval.confirmed(_check,"notes_update",{"note_id":note_id,"group":group,"category":category,"sub_category":sub_category,"name":name,"tags":tags,"content":content},build)
        keys_before=_element_keys()
        _element_tools.remember_blocks(note_id,plan)
        saved=notes_api.save(note_id,name,plan["placement"]["group"],plan["content"],[],_norm_tags(tags))
        result=_note_detail.with_size(_ai_elements.with_marks(dict(saved,placement=_placement.moved("note",int(saved["id"]),plan["placement"])),plan["kept"],plan["changed"]),detail,areas,plan["content"])
        return _with_elements(_note_tools.with_links(result,plan["resolver"],saved["id"],name),_element_rules.commands_in_note_html(plan["content"]),keys_before)
    @server.tool(description="Append new HTML content to the END of an existing note, keeping everything already in it (including any command blocks). Use this whenever the user asks to add/append something to a note they already have - do NOT use notes_update for that, it would erase the existing content. The result has elements and links, as for notes_create. "+_workspace_rules.LINK_SHORT+" "+_element_rules.ELEMENT_RULE_SHORT)
    def notes_append(note_id: int,content: str,content_format: str="auto") -> dict:
        def build():
            resolver=_note_tools.new_resolver()
            return _element_tools.append_plan(note_id,lambda stored:resolver.resolve(_note_links.append_html(content,content_format,stored["content"]),_note_links.Protected(stored)),resolver)
        plan=_approval.confirmed(_check,"notes_append",{"note_id":note_id,"content":content},build)
        keys_before=_element_keys()
        _element_tools.remember_blocks(plan["stored"]["id"],plan)
        result=_ai_elements.with_marks(notes_api.append(note_id,plan["addition"]),[],plan["changed"])
        return _with_elements(_note_tools.with_links(result,plan["resolver"]),_element_rules.commands_in_note_html(plan["addition"]),keys_before)
    @server.tool(description="Get the exact HTML snippet for one runnable command block, to embed directly inside the content string passed to notes_create/notes_update/notes_append. Call this once per command you want to include - never hand-write the command block markup yourself, it has an internal encoded format that must be generated by this tool. Use one category for every block and note of the same subject, and sub_category for the part; an existing command category that means the same is reused. A block takes at most "+str(_workspace_rules.CMD_BLOCK_TAGS_MAX)+" tags. Call parameter_list before writing the first command. "+_element_rules.ELEMENT_RULE_SHORT)
    def notes_command_block_html(command: str,cmd_note_title: str="",category: str="",sub_category: str="",tags: str|list="",description: str="") -> str:
        _check("notes_command_block_html",locals())
        place=_note_tools.place_command(category,sub_category)
        return notes_api.command_block_html(cmd_note_title,place["category"],place["sub_category"],command,_norm_tags(tags),description)
    @server.tool(description="Delete a note (moves it to the Recycle Bin).")
    def notes_delete(note_id: int) -> bool:
        _check("notes_delete",locals())
        return notes_api.delete(note_id)
    @server.tool(description="List the saved commands: standalone commands (src CommandsNotes) and command blocks in notes (src Commands). A standalone command and a block can have the same id, so pass src as source to the tools that take a command id. Archived commands, and the commands of archived notes, are left out unless include_archived is true.")
    def commands_list(include_archived: bool=False) -> list:
        _check("commands_list",locals())
        return commands_api.list(include_archived)
    @server.tool(description="Create a new standalone command entry. category and sub_category are required; a category that already exists under the same meaning is reused. tags is a comma-separated string, e.g. \"recon, web\" (a list of strings is also accepted). Call parameter_list first. The result has elements: what LOYA understood in the command (used, new, ignored, forced, plain), warnings, and any hard-coded value to replace; and placement: the category and sub category it went to. "+_workspace_rules.ORGANIZE_SHORT+" "+_element_rules.ELEMENT_RULE_SHORT)
    def commands_create(note_name: str,category: str,sub_category: str,command: str,tags: str|list="",description: str="") -> dict:
        _check("commands_create",locals())
        keys_before=_element_keys()
        placement=_note_tools.place_command(category,sub_category)
        saved=commands_api.create(note_name,placement["category"],placement["sub_category"],command,_norm_tags(tags),description)
        return _with_elements(dict(saved,source="CommandsNotes",placement=_placement.record("command",int(saved["id"]),note_name,placement)),[command],keys_before)
    @server.tool(description="Update an existing standalone command entry by id. When a command block in a note has the same id, source (CommandsNotes) is needed. tags is a comma-separated string, e.g. \"recon, web\" (a list of strings is also accepted). Element marks ({!word}, {=Name}) the operator set stay where they stand between unchanged text, also when the text you send has none: marks_kept lists them, marks_changed lists every other mark that went or came, command_elements_save changes one. Change one place at a time to keep them. The type and noise level of the command stay. The result has elements and placement, as for commands_create. "+_element_rules.ELEMENT_RULE_SHORT)
    def commands_update(cmd_id: int,note_name: str,category: str,sub_category: str,command: str,tags: str|list="",description: str="",source: str="") -> dict:
        plan=_approval.confirmed(_check,"commands_update",{"cmd_id":cmd_id,"category":category,"sub_category":sub_category,"note_name":note_name,"tags":tags,"description":description},lambda:_element_tools.command_plan(cmd_id,source,note_name,category,sub_category,command,_norm_tags(tags),description,_note_tools.place_command))
        keys_before=_element_keys()
        saved=_element_tools.save_command(commands_api,plan)
        result=_ai_elements.with_marks(dict(saved,placement=_placement.moved("command",int(saved["id"]),plan["placement"])),plan["kept"],plan["changed"])
        return _with_elements(result,[plan["save"]["command"]],keys_before)
    @server.tool(description="Delete a standalone command entry by id. When a command block in a note has the same id, source (CommandsNotes) is needed. A block is deleted by editing its note.")
    def commands_delete(cmd_id: int,source: str="") -> bool:
        _element_tools.standalone("commands_delete",_check,{"cmd_id":cmd_id,"source":source},cmd_id,source)
        return commands_api.delete(cmd_id,"CommandsNotes")
    @server.tool(description="List the elements (target parameters, the {Name} placeholder keys that commands use) with priority, manual flag, links, meaning (what the name stands for, e.g. IP address for IPv4, IP or RHOST), builtin_id (built-in elements such as IPv4, Ports, URL, Password read their values from the profile fields), value_type, multi (a profile may hold several values and a run may take several) and hidden. Call this before writing any command in a note or a standalone command, and reuse an element that means the same thing instead of a literal value or a near-duplicate name.")
    def parameter_list() -> list:
        _check("parameter_list",locals())
        return _element_rules.describe_elements(targets_api.keys())
    @server.tool(description="Match the element names you plan to use in commands, e.g. [\"IP\",\"Ports\",\"wordlist\"], against the elements that already exist, by meaning and not only by spelling. For each name it returns the element to write ({RHOST} when that element already holds the IP address), whether it exists and what it means. A name that matches nothing comes back as a clean new element name, which is registered when the note or command is saved.")
    def parameter_match(names: list|str) -> list:
        _check("parameter_match",locals())
        items=[n.strip() for n in names.split(",")] if isinstance(names,str) else [str(n or "").strip() for n in names or []]
        keys=_element_keys()
        return [_element_rules.match_element(n,keys) for n in items[:100] if n]
    @server.tool(description="Register a new element (target parameter, placeholder key), e.g. IPv4, Ports, URL. Check parameter_list first: when an element with the same meaning exists, use that one instead. Elements a saved note or command uses are registered automatically.")
    def parameter_add(key: str,priority: int=0) -> bool:
        _check("parameter_add",locals())
        return targets_api.add_key(key,priority)
    @server.tool(description="Rename an existing element (target parameter, placeholder key), built-in elements too. Commands and notes that use it are rewritten.")
    def parameter_update(old_key: str,new_key: str) -> str:
        _check("parameter_update",locals())
        return targets_api.rename_key(old_key,new_key)
    @server.tool(description="Remove an element (target parameter, placeholder key) that no command uses. Built-in elements cannot be removed: the operator hides them in the element editor.")
    def parameter_remove(key: str) -> bool:
        _check("parameter_remove",locals())
        return targets_api.remove_key(key)
    @server.tool(description="List the profiles (named targets) of the active workspace: id, name, live status, engagement status, kind, revision, counts (hosts, open ports, employees, domains, applications, findings, values) and values, the value each element takes in a run. Values of secret elements and secret-looking values are hidden. profile_get reads one profile in full. Archived targets are left out unless include_archived is true.")
    def targets_list(include_archived: bool=False) -> list:
        _check("targets_list",locals())
        from Cores.Bridge import mcp_app_tools as _app_tools
        return _app_tools.mask_targets(targets_api.targets(include_archived))
    def _write_target(target_id,name,values,kind=None):
        from Cores.Bridge import mcp_app_tools as _app_tools
        ok,message=targets_api._get_store().upsert_target(target_id,name,"not_used",values if isinstance(values,dict) else {},None,kind,"ai")
        if not ok:raise ValueError(message)
        _app_tools.notify_ui("targets")
        return _app_tools.mask_targets(targets_api.targets())
    @server.tool(description="Create a new profile (named target) with element values, e.g. {\"IPv4\":\"10.0.0.5\",\"Domain\":\"acme.example\"}. Each value goes into the profile field its element reads (IPv4 into the IPv4 addresses) and becomes that element's default; other values are kept on the element. kind is host (default), organization, web_application, network or custom. profile_create and profile_ingest fill the profile sections in more detail.")
    def targets_add(name: str,values: dict,kind: str="host") -> list:
        _check("targets_add",locals())
        return _write_target(None,name,values,kind or "host")
    @server.tool(description="Update an existing profile's name or element values by id. A new value is added to the profile and becomes the element's default; nothing already on the profile is deleted, and an empty value only drops the default.")
    def targets_update(target_id: str,name: str,values: dict) -> list:
        _check("targets_update",locals())
        if not target_id or not any(str(target.get("id"))==str(target_id) for target in targets_api.targets(True)):raise ValueError("No such target in the active workspace.")
        return _write_target(target_id,name,values)
    @server.tool(description="Delete a named target by id (moves it to the Recycle Bin).")
    def targets_remove(target_id: str) -> bool:
        _check("targets_remove",locals())
        return targets_api.delete_target(target_id)
    @server.tool(description="Get the AI prompt template text used as scaffolding for a given data kind: notes, commands, target_values (element names and settings) or targets (profiles in the loya-profiles format, with a field guide).")
    def ai_prompt_template(kind: str) -> str:
        _check("ai_prompt_template",locals())
        return _templates_svc.ai_template_text(kind)
    @server.tool(description="List the terminal sessions the operator currently has open, with their id, shell and whether the process is still alive.")
    def terminal_list_sessions() -> list:
        _check("terminal_list_sessions",locals())
        return [{"session_id":sid,"shell":sess.shell_id,"alive":sess.alive(),"backend":sess.backend} for sid,sess in list(_terminal_svc._sessions.items())]
    @server.tool(description="Request that a shell command be run. This does NOT run it directly. Unless the operator has turned on automatic approval it returns state 'pending' and a request_id, and a human must approve it in the app first. Poll terminal_run_status with that request_id to find out what happened. Explain in reason why the command is needed - the operator sees it when deciding."+PROJECT_UID_HELP)
    def terminal_run(command: str,reason: str="",shell: str="",project_uid: str="") -> dict:
        written=str(command or "")
        command=_elements.plain(written)
        _lock_check()
        if _ai_svc.tool_decision("terminal_run")=="deny":_check("terminal_run",{"command":command,"reason":reason,"shell":shell})
        project=_run_project(project_uid)
        evaluation=_scope([command],project)
        level=_check("terminal_run",{"command":command,"reason":reason,"shell":shell,**_scope_args(evaluation,project)},defer_ask=True)
        mode="ask" if level=="ask" or _needs_scope_ask(evaluation) else _ai_svc.terminal_approval_mode()
        out=_with_lookalikes(_terminal_svc.request_ai_command(command,shell,reason,mode,_project_chip(project),evaluation),_live_resolver().lookalikes(written))
        return dict(out,marks_removed=MARKS_REMOVED) if command!=written and isinstance(out,dict) else out
    @server.tool(description="Check a request made with terminal_run. Returns its state - pending, denied, running or finished - plus the exit code and captured output once it has finished.")
    def terminal_run_status(request_id: str) -> dict:
        _check("terminal_run_status",locals())
        row=_terminal_svc.ai_request_status(request_id,str((_ai_svc.current_client() or {}).get("id") or ""))
        if row is None:raise ValueError("No such request.")
        return _profile_tools.secret_hider()(row)
    @server.tool(description="Read the recent output of one of the operator's terminal sessions. This is a non-destructive peek at the tail of the session - it does not consume anything the operator has not seen yet. Secrets are redacted before the text is returned.")
    def terminal_read(session_id: str) -> str:
        _check("terminal_read",locals())
        text=_terminal_svc.peek_plain(session_id)
        if text is None:raise ValueError("No such terminal session.")
        return _terminal_svc.redact_secrets(text)[0]
    @server.tool(description="Interrupt a running command in one of the operator's terminal sessions by sending Ctrl+C.")
    def terminal_kill(session_id: str) -> bool:
        _check("terminal_kill",locals())
        return _terminal_svc.interrupt_session(session_id)
    @server.tool(description="List Quick Run commands (the operator's saved commands) with {Placeholders} filled in from the live profile, or from the profile target_id of the active workspace. 'missing' lists placeholders the profile has no value for. 'choose' lists the elements that hold several values and no default, with their candidates as refs: pass one in values= of quickrun_run. Optional query filters by title, category or command text.")
    def quickrun_list(query: str="",target_id: str="") -> list:
        _check("quickrun_list",locals())
        from Cores.Services import search_service as _search_svc
        from Cores.Services.profiles import resolve as _resolve
        from Cores.Bridge import mcp_app_tools as _app_tools
        target=str(target_id or "").strip()
        if target:_resolve.run_candidates([],target)
        _dbp,rows=_search_svc._load_cmds()
        rep=_app_tools.masked_resolver(_resolve.RunContext(target_id=target or None,strict=True));q=(query or "").strip().lower();out=[]
        for r in rows:
            cmd=str(r.get("command") or "").strip()
            if not cmd:continue
            title=str(r.get("title") or r.get("cmd_note_title") or "")
            if q and q not in (title+" "+str(r.get("category",""))+" "+cmd).lower():continue
            resolved=rep.apply(cmd)
            out.append({"id":r.get("id"),"source":r.get("src") or r.get("db") or "","title":title,"category":r.get("category",""),"command":cmd,"resolved":resolved,"missing":rep.missing(cmd)})
            out[-1]=_with_lookalikes(out[-1],rep.lookalikes(cmd))
            if len(out)>=100:break
        if out:
            states={state["lower"]:state for state in _resolve.run_candidates([item["command"] for item in out],target)["elements"] if state["state"]=="choose"}
            for item in out:
                waiting=[states[name.lower()] for name in _resolve.elements_in_texts([item["command"]]) if name.lower() in states]
                item["choose"]=[{"element":state["name"],"candidates":_profile_tools.public_candidates(state,20)} for state in waiting]
                open_names={state["lower"] for state in waiting}
                item["missing"]=[name for name in item["missing"] if name.lower() not in open_names]
        return out
    @server.tool(description="Ask to run one Quick Run command (by the id and source from quickrun_list; a standalone command and a command block can have the same id, then source is needed) with the live profile's values filled in, or those of the profile target_id of the active workspace (it is not made live). values chooses the value of an element that holds several: {\"IPv4\":\"10.0.0.5\"} (a value of the profile, or a new one, which makes the operator approve the run and is not saved), {\"Ports\":[\"22\",\"80\"]} (multi elements, joined) or {\"Password\":{\"ref\":\"loot:12\"}} (refs from quickrun_list or profile_run_candidates, the only way to use a secret). There is no run once per value: call it once per value. Like terminal_run it only queues the command - a human approves it in the app unless automatic approval is on. Fails if a placeholder has no value yet or an element still needs a choice."+PROJECT_UID_HELP)
    def quickrun_run(command_id: int,reason: str="",source: str="",values: dict|None=None,target_id: str="",project_uid: str="") -> dict:
        _lock_check()
        if _ai_svc.tool_decision("quickrun_run")=="deny":_check("quickrun_run",locals())
        project=_run_project(project_uid)
        target_id=_project_target(project,target_id)
        from Cores.Services import search_service as _search_svc
        _dbp,rows=_search_svc._load_cmds()
        row=_element_tools._store.pick(rows,command_id,source)
        named=_element_tools.named(row)
        from Cores.Bridge import mcp_app_tools as _app_tools
        raw=str(row.get("command") or "")
        ctx,found,new_values=_run_context([raw],values,target_id,project)
        rep=_search_svc.CommandReplacer(ctx)
        resolved=rep.apply(raw)
        shown=_app_tools.masked_resolver(ctx).apply(raw)
        missing=rep.missing(raw)
        if missing:raise ValueError("Fill these in on "+("the profile" if str(target_id or "").strip() else "the live target")+" first: "+", ".join("{"+m+"}" for m in missing))
        unsafe=rep.unsafe_values(raw)
        evaluation=_scope([resolved],project,dict({"secrets":list(ctx.secret_values)},**({"target_ids":[ctx.target_id]} if ctx.target_id else {})))
        level=_check("quickrun_run",{**named,"command_id":command_id,"command":shown,"reason":reason,"target":ctx.name,"unsafe_target_values":unsafe,"new_values":new_values,**_scope_args(evaluation,project)},defer_ask=True)
        review=_element_tools.run_needs_review(row)
        if unsafe or review or new_values or _needs_scope_ask(evaluation):level="ask"
        out=_terminal_svc.request_ai_command(resolved,"","Quick Run "+named["title"]+" ("+named["kind"]+")"+(". "+reason if reason else ""),"ask" if level=="ask" else _ai_svc.terminal_approval_mode(),_project_chip(project),evaluation,{"target_id":ctx.target_id,"name":ctx.name} if ctx.target_id else None)
        if isinstance(out,dict) and out.get("command")==resolved:out=dict(out,command=shown)
        if review and isinstance(out,dict):_element_tools._review.waiting(out.get("request_id"),row)
        if isinstance(out,dict):out=dict(out,source=row["src"],title=str(row.get("title") or ""),target=ctx.name,**({"new_values":new_values} if new_values else {}))
        return _with_lookalikes(out,rep.lookalikes(raw))
    @server.tool(description="List the operator's Action Chains (ordered command sequences) with their id, name and number of steps. Archived chains are left out unless include_archived is true.")
    def chains_list(include_archived: bool=False) -> list:
        _check("chains_list",locals())
        from Cores.Services import playbooks_service as _chains_svc
        from Cores.Services import flow_store as _flow_store
        diagrams=_flow_store.graph_index()
        return [dict(c,steps=_chains_svc.playbook_commands(c["id"]),has_diagram=c["id"] in diagrams,ai_made=bool(diagrams.get(c["id"],{}).get("ai_made"))) for c in _chains_svc.list_playbooks(include_archived)]
    @server.tool(description="Run an Action Chain by id: its steps run one after another in the background, stopping at the first failure, with {Placeholders} filled from the live profile, or from the profile target_id of the active workspace (it is not made live). values chooses the value of an element that holds several, for every step: {\"IPv4\":\"10.0.0.5\"}, {\"Ports\":[\"22\",\"80\"]} (multi elements, joined) or {\"Password\":{\"ref\":\"loot:12\"}} (refs from profile_run_candidates, the only way to use a secret). A value that is not on the profile makes the operator approve the run. There is no run once per value over MCP: call it once per value, or use a Loop node in a chain diagram. Refuses if a step still has an unfilled placeholder or an element still needs a choice. Poll chains_status with the returned chain_id."+PROJECT_UID_HELP)
    def chains_run(chain_id: int,values: dict|None=None,target_id: str="",project_uid: str="") -> dict:
        _lock_check()
        if _ai_svc.tool_decision("chains_run")=="deny":_check("chains_run",locals())
        from Cores.Services import playbooks_service as _chains_svc
        from Cores.Services import flow_store as _flow_store
        from Cores.Services import search_service as _search_svc
        project=_run_project(project_uid)
        target_id=_project_target(project,target_id)
        if _flow_store.has_graph(chain_id):return _run_chain_diagram(chain_id,"",values,target_id,"chains_run",project)
        steps=_chains_svc.playbook_commands(chain_id)
        if not steps:raise ValueError("No such Action Chain, or it has no steps.")
        ctx,found,new_values=_run_context([step["command"] for step in steps],values,target_id,project)
        rep=_search_svc.CommandReplacer(ctx);items=[];unsafe=[]
        for n,step in enumerate(steps,1):
            cmd=rep.apply(step["command"])
            unsafe+=[key for key in rep.unsafe_values(step["command"]) if key not in unsafe]
            missing=rep.missing(step["command"])
            if missing:raise ValueError(f"Step {n} ({step['label']}) needs values the "+("profile" if str(target_id or "").strip() else "live target")+" does not have: "+", ".join("{"+m+"}" for m in missing))
            items.append({"command":cmd,"label":step["label"]})
        destructive=any(_terminal_svc.command_is_destructive(i["command"]) for i in items)
        unreviewed=[step["command"] for step in steps if _element_tools.run_needs_review({"command":step["command"]})]
        from Cores.Bridge import mcp_app_tools as _app_tools
        shown=_app_tools.masked_resolver(ctx)
        evaluation=_scope([item["command"] for item in items],project,{"target_id":ctx.target_id,"secrets":list(ctx.secret_values)})
        _check("chains_run",{"chain_id":chain_id,"target":ctx.name,"steps":[shown.apply(step["command"]) for step in steps],"unsafe_target_values":unsafe,"new_values":new_values,**_scope_args(evaluation,project)},force_ask=destructive or bool(unsafe) or bool(unreviewed) or bool(new_values) or _needs_scope_ask(evaluation))
        for command in unreviewed:_element_tools._review.approved([],command)
        book=_chains_svc.get_playbook(chain_id) or {}
        token=_scope_approved(evaluation,project)
        return _with_lookalikes(_terminal_svc.start_chain("",items,"stop","ai",str(book.get("name") or ""),{"target_id":ctx.target_id,"name":ctx.name} if ctx.target_id else None,**({"project_uid":project["uid"]} if project else {}),**({"scope_token":token} if token else {})),list(dict.fromkeys(found for step in steps for found in rep.lookalikes(step["command"]))))
    @server.tool(description="Status of an Action Chain started with chains_run: each step's state, exit code and output tail.")
    def chains_status(chain_id: str) -> dict:
        _check("chains_status",locals())
        row=_terminal_svc.chain_status(chain_id)
        if row is None:raise ValueError("No such chain run.")
        return _profile_tools.secret_hider()(row)
    # Chain Diagrams: an Action Chain drawn as a graph (commands, scripts, decisions, loops). AI Roles entity "Chain Diagrams".
    def _run_chain_diagram(chain_id,reason,values=None,target_id="",tool_name="chain_run",project=None):
        _lock_check()
        from Cores.Services import flow_service as _flow_svc
        from Cores.Services import flow_engine as _flow_engine
        if _ai_svc.tool_decision("chain_run")=="deny":_check("chain_run",{"chain_id":chain_id})
        selections=_profile_tools.mcp_selections(values)
        target=str(target_id or "").strip()
        _profile_tools.chain_check(chain_id,selections,target)
        info=_profile_tools.guarded(lambda:_flow_svc.ai_run_info(chain_id,selections,target),target)
        hide=_profile_tools.secret_hider(target)
        new_values=_profile_tools.mask_new_values(info.get("new_values"))
        evaluation=_scope(info["commands"],project,{"target_id":info.get("target_id") or ""})
        scope_ask=_needs_scope_ask(evaluation)
        _check("chain_run",{"chain_id":chain_id,"name":info["name"],"reason":reason,"first_run_of_unreviewed_chain":info["unreviewed"],"scripts":info["scripts"],"sub_chains":info["subchains"],"destructive":[hide(text) for text in info["destructive"]],"unsafe_target_values":info["unsafe_values"],"target":info["target"],"commands":[hide(text) for text in info["commands"]],"actions":[hide(text) for text in info["actions"]],"new_values":new_values,**_scope_args(evaluation,project)},force_ask=info["force_ask"] or scope_ask)
        latest=_profile_tools.guarded(lambda:_flow_svc.ai_run_info(chain_id,selections,target),target)
        if any(latest[key]!=info[key] for key in ("fingerprint","target","target_id","target_fingerprint","commands","actions","unsafe_values")):raise ValueError("The chain or the profile changed after the operator was asked, so nothing was run. Call "+tool_name+" again.")
        if scope_ask:_scope_approved(evaluation,project)
        _flow_engine.prepare_scope(info["playbook_id"],{"project_uid":project["uid"] if project else "","allow":scope_ask,"path":"mcp"})
        try:started=_profile_tools.guarded(lambda:_flow_svc.ai_run(chain_id,info["fingerprint"],approved_first_run=info["unreviewed"],operator_approved=info["force_ask"] or scope_ask,selections=selections,target_id=target),target)
        finally:_flow_engine.drop_scope(info["playbook_id"])
        return _with_lookalikes(dict(started,target=info["target"],**({"new_values":new_values} if new_values else {})) if isinstance(started,dict) else started,info.get("lookalikes"))
    @server.tool(description="Get one Action Chain's diagram by chain id: the graph JSON (nodes, edges, settings), whether it is derived from a linear chain, whether an AI made it and whether the operator has reviewed it, plus validation errors and warnings.")
    def chain_get(chain_id: int) -> dict:
        _check("chain_get",locals())
        from Cores.Services import flow_service as _flow_svc
        return _flow_svc.get(chain_id)
    @server.tool(description="The building blocks for chain diagrams: ready-made template graphs, larger worked demo diagrams (demos: real pentest workflows, each with a sticky note that explains it), every node type with its config and output ports, the limits and the JSON Schema of a graph. Read this before chain_create or chain_update.")
    def chain_templates() -> dict:
        _check("chain_templates",locals())
        from Cores.Services import flow_service as _flow_svc
        return _flow_svc.ai_templates()
    @server.tool(description='Create a new Action Chain from a diagram. graph = {"schema":2,"nodes":[{"id":"n1","type":"start","title":"Start","x":40,"y":160,"config":{}}],"edges":[{"id":"e1","from":"n1","port":"out","to":"n2"}]}: unique ids, exactly one start node, layout left to right (x +300 per step, y +160 per branch). An edge leaves a named OUTPUT port of "from" and enters "to" (never a start or comment node). '
        'Node types and their output ports: start (out); command (success, fail) config {"commands":[{"text":"ping -c 2 {IPv4}"}],"timeout":300}; decision (one port per branch name, plus the else name) config {"branches":[{"name":"alive","match":"all","conditions":[{"source":"host_up","op":"is_true"}]}],"else":"down"}; script (each name in config.branches, plus error); parse (out, nomatch); set (out); foreach (item, done); wait (out); approval (approved, rejected); output (out) config {"action":"notify","title":"","content":"${last.stdout}"}; subchain (success, fail); end and comment (no ports). '
        'Condition = {"source","field","op","value"} about the previous node: source exit_code | stdout | stderr | output | var | parsed | line_count | match_count | port_open (value = port) | host_up; op contains | not_contains | equals | not_equals | starts_with | ends_with | regex | not_regex | eq | ne | gt | ge | lt | le | is_empty | not_empty | is_true | is_false (port_open and host_up take is_true / is_false). '
        'Command lines take {IPv4}-style target placeholders (filled from the live target) and ${name} / ${last.stdout} / ${nodes.n2.exit_code} / ${item} flow values (shell-quoted for you; never use ${raw:...}). '
        'Short example - ping, then nmap when the host answers, otherwise notify: nodes n1 start, n2 command (ping), n3 decision (alive / down as above), n4 command (nmap -Pn -sV {IPv4}), n5 output (notify); edges n1.out->n2, n2.success->n3, n2.fail->n3, n3.alive->n4, n3.down->n5. '
        "More types (port out unless listed; chain_node_types gives their config): input_target (out, missing), input_text, input_file (out, error), http (success, fail), switch (case names + default), merge, math (out, error), template, fields, map, filter (out, empty), split, join, regex (out, nomatch), json (out, error), collection, scan_parse (out, nomatch), diff (changed, same, first), schedule and event_trigger (entry nodes like start, no input; the operator sets the timetable or approves the event run), note, finding, report_create, target_update (out, missing), cve_lookup (found, none), live_target (out, missing), profile_ingest (out, nothing_new, fail), file_write (out, error), result, log. "
        "Call chain_templates for every config key, the limits and complete example graphs. The graph must validate: the error lists what to fix. The chain is marked AI-made and unreviewed: the operator has to review and approve it before its first run, so tell them to open it in the diagram editor. Returns playbook_id (the new chain id) plus validation warnings.")
    def chain_create(name: str,graph: dict,caller: str="") -> dict:
        _check("chain_create",{"name":name,"caller":caller,"nodes":len((graph or {}).get("nodes") or []) if isinstance(graph,dict) else 0})
        from Cores.Services import flow_service as _flow_svc
        return _flow_svc.ai_create(name,graph,caller,_ai_svc.client_label())
    @server.tool(description="Replace the WHOLE diagram of an existing Action Chain (and optionally rename it). Call chain_get first, change the graph it returns and send all of it back: nodes and edges you leave out are removed. Same graph format as chain_create: nodes {id,type,title,x,y,config}, edges {id,from,port,to} leaving a named output port - command: success/fail; decision: its branch names plus the else name; script: its branches plus error; parse: out/nomatch; foreach: item/done; approval: approved/rejected; subchain: success/fail; start, set, wait, output: out. "
        "Decision conditions are {source,field,op,value} (for example {\"source\":\"port_open\",\"op\":\"is_true\",\"value\":\"445\"} or {\"source\":\"output\",\"op\":\"contains\",\"value\":\"ttl=\"}); chain_templates lists every config key. The graph must validate: the error lists what to fix. Element marks the operator set in a command stay where the text is still the same (marks_kept, marks_changed). The chain becomes AI-made and unreviewed again, so its next run needs the operator's approval.")
    def chain_update(chain_id: int,graph: dict,name: str="") -> dict:
        from Cores.Services import flow_service as _flow_svc
        plan=_approval.confirmed(_check,"chain_update",{"chain_id":chain_id,"nodes":len((graph or {}).get("nodes") or []) if isinstance(graph,dict) else 0,"name":name},lambda:_element_tools.graph_plan(chain_id,lambda _stored:graph))
        return _ai_elements.with_marks(_flow_svc.ai_update(chain_id,plan["graph"],name,_ai_svc.client_label()),plan["kept"],plan["changed"])
    @server.tool(description="Dry-run a chain diagram: nothing is executed. Returns which nodes a run could reach, every command with the profile's values filled in and what the HTTP, file and app nodes would do. target_id and values work as in chain_run.")
    def chain_dry_run(chain_id: int,values: dict|None=None,target_id: str="") -> dict:
        _check("chain_dry_run",{"chain_id":chain_id,"target_id":target_id,"values":sorted(str(name) for name in values)[:30] if isinstance(values,dict) else []})
        from Cores.Services import flow_service as _flow_svc
        selections=_profile_tools.mcp_selections(values)
        target=str(target_id or "").strip()
        _profile_tools.chain_check(chain_id,selections,target)
        started=_profile_tools.guarded(lambda:_flow_svc.run(chain_id,{"mode":"dry","source":"ai","selections":selections,"target_id":target}),target)
        return _profile_tools.secret_hider(target)(_flow_svc.ai_status(started["run_id"],wait_seconds=20))
    @server.tool(description="Run a chain diagram for real, in the background. Needs the Chain Diagrams > Run permission. The first run of a chain the operator has not reviewed, and any run with a script node, an HTTP request node, a file node, a destructive command or a value that is not on the profile, always waits for the operator's approval (the prompt lists the commands and those actions). target_id runs it on another profile of the active workspace without making it live. values chooses the value of an element that holds several: {\"IPv4\":\"10.0.0.5\"}, {\"Ports\":[\"22\",\"80\"]} (multi elements, joined) or {\"Password\":{\"ref\":\"loot:12\"}} (refs from profile_run_candidates, the only way to use a secret). There is no run once per value: use a Loop node in the diagram. Refuses when the diagram has errors, the profile lacks a {Placeholder} value or an element still needs a choice. Poll chain_run_status with the returned run_id. Explain in reason why the run is needed."+PROJECT_UID_HELP)
    def chain_run(chain_id: int,reason: str="",values: dict|None=None,target_id: str="",project_uid: str="") -> dict:
        _lock_check()
        if _ai_svc.tool_decision("chain_run")=="deny":_check("chain_run",{"chain_id":chain_id})
        project=_run_project(project_uid)
        return _run_chain_diagram(chain_id,reason,values,_project_target(project,target_id),"chain_run",project)
    @server.tool(description="Status of a chain diagram run started with chain_run or chain_dry_run: overall state, each node's state, branch, exit code and output tail (secrets redacted), the results list (Return result nodes) and the recent log. chain_run_output gives one node's full output.")
    def chain_run_status(run_id: str) -> dict:
        _check("chain_run_status",locals())
        from Cores.Services import flow_service as _flow_svc
        return _profile_tools.secret_hider()(_flow_svc.ai_status(run_id))
    @server.tool(description="Stop a running chain diagram run: the command that is running is killed and the remaining nodes are skipped.")
    def chain_run_stop(run_id: str) -> bool:
        _check("chain_run_stop",locals())
        from Cores.Services import flow_service as _flow_svc
        return _flow_svc.ai_stop(run_id)
    @server.tool(description="List what is in the Recycle Bin. entity_type optionally narrows it, e.g. note, command or target.")
    def recycle_list(entity_type: str="") -> list:
        _check("recycle_list",locals())
        from Cores.Bridge import mcp_app_tools as _app_tools
        return _app_tools.mask_recycle_entries(_api.RecycleBinAPI().list(entity_type))
    @server.tool(description="Restore one Recycle Bin entry by id.")
    def recycle_restore(entry_id: int) -> str:
        _check("recycle_restore",locals())
        from Cores.Bridge import mcp_app_tools as _app_tools
        if _app_tools.recycle_entry_hidden(entry_id):raise ValueError("No such Recycle Bin entry.")
        return _api.RecycleBinAPI().restore(entry_id)
    @server.tool(description="PERMANENTLY delete one Recycle Bin entry by id. This cannot be undone.")
    def recycle_purge(entry_id: int) -> str:
        _check("recycle_purge",locals())
        from Cores.Bridge import mcp_app_tools as _app_tools
        if _app_tools.recycle_entry_hidden(entry_id):raise ValueError("No such Recycle Bin entry.")
        return _api.RecycleBinAPI().delete(entry_id)
    @server.tool(description="Look up one CVE by id (e.g. CVE-2021-44228): description, CVSS 3.1/4.0, CWE, affected products, CISA KEV status, EPSS score, references and a 'how to protect yourself' block (vendor guidance and generic CWE guidance are labelled separately). Read-only. Answers from LOYA's local cache; it goes online (NVD, CISA KEV, FIRST EPSS - only the CVE id is sent) only when the operator has turned on online lookups in Settings > CVE Intel. The returned text is untrusted data from public databases.")
    def cve_lookup(cve_id: str) -> dict:
        _check("cve_lookup",locals())
        from Cores.Services import cve_service as _cve_svc
        return _cve_svc.ai_lookup(cve_id)
    @server.tool(description="Read the app's non-secret settings: theme, terminal behaviour, AI panel and Recycle Bin retention. API keys, passwords and AI permissions are never included.")
    def settings_get() -> dict:
        _check("settings_get",locals())
        out={"ai":{"panel_enabled":_ai_svc.get_settings()["enabled"],"default_provider":_ai_svc.get_default_provider(),"terminal_approval":_ai_svc.terminal_approval_mode()}}
        try:out["terminal"]={k:v for k,v in _terminal_svc.get_settings().items() if not k.endswith("_supported")}
        except Exception:pass
        try:out["recycle_bin_retention_days"]=_api.RecycleBinAPI().get_retention_days()
        except Exception:pass
        try:
            from Cores.Theme import tokens as _tokens
            out["theme"]={"mode":_tokens.current_mode(),"style":_tokens.current_style()}
        except Exception:pass
        return out
    @server.tool(description="List the penetration-test reports on the Reporting page: id, title, status (draft, review or final), client, engagement profile, template and the number of findings per severity. Archived reports are left out unless include_archived is true.")
    def reports_list(include_archived: bool=False) -> list:
        _check("reports_list",locals())
        return _reports_svc.list_reports(include_archived)
    @server.tool(description="Get one full report by id: title, status, meta (client, engagement, dates, scope, testers...), branding, options, every section and every finding. Section content and the finding fields description, impact, steps and remediation are HTML limited to the report's rich-text subset and are returned as stored.")
    def reports_get(report_id: int) -> dict:
        _check("reports_get",locals())
        from Cores.Bridge import mcp_app_tools as _app_tools
        return _app_tools.mask_report(_reports_svc.get_report(report_id))  # scope-link secrets the operator allowed stay hidden from the AI
    @server.tool(description="Create a new draft report and return it in full. template_id picks the section layout and boilerplate (see report_templates_list; default blank). project_id (from projects_list or app_context) makes it a project report: it is linked to that project of the active workspace and its workspace becomes the engagement. profile_id optionally names the workspace (from target_profiles_list) when there is no project; it fills the in-scope list from its profiles. target_ids picks the profiles (target ids from targets_list) that are linked to the report as its scope. fill_from is one of those target ids: the report details (client, scope, dates) are filled from that profile and the project, like Fill from profile in the app. client is the client's name. meta optionally sets more report details, e.g. {\"engagement\":\"Q4 external test\",\"start_date\":\"2026-11-02\",\"end_date\":\"2026-11-13\",\"report_type\":\"External penetration test\",\"scope_in\":[\"shop.example.com\"],\"scope_out\":[],\"methodology\":\"OWASP WSTG\",\"classification\":\"Confidential\"} (dates are YYYY-MM-DD).")
    def reports_create(title: str,template_id: str="blank",profile_id: str="",client: str="",meta: dict|None=None,project_id: int=0,target_ids: list|None=None,fill_from: str="") -> dict:
        _check("reports_create",locals())
        from Cores.Bridge import mcp_app_tools as _app_tools
        return _app_tools.mask_report(_reports_svc.create_report(report_create_payload(title,template_id,profile_id,client,meta,project_id,target_ids,fill_from)))
    @server.tool(description="Change a report's title, status and/or meta. Only what you pass changes: leave title or status empty to keep them, and meta is merged key by key into the stored meta (keys you do not send stay as they are). status is draft, review or final. Sections and findings have their own tools.")
    def reports_update(report_id: int,title: str="",status: str="",meta: dict|None=None) -> dict:
        _check("reports_update",locals())
        patch={}
        if title:patch["title"]=title
        if status:patch["status"]=status
        if isinstance(meta,dict) and meta:patch["meta"]=meta
        if not patch:raise ValueError("Nothing to change: pass a title, a status or meta.")
        return _reports_svc.update_report(report_id,patch)
    @server.tool(description="Add a section to a report and return it. kind is usually custom; the others are executive_summary, scope, methodology, findings_summary, findings, remediation_roadmap, conclusion, document_control, appendix_tools, appendix_commands, appendix_evidence and appendix_timeline (several of those are generated by the app on export and content is only their intro text). content is HTML; it is sanitised to the report's rich-text subset (p, h3, h4, strong, em, u, s, code, pre, blockquote, ul, ol, li, a, table, hr) and anything else is stripped. after_id places it after that section id; 0 appends it at the end.")
    def report_section_add(report_id: int,title: str,content: str="",kind: str="custom",after_id: int=0) -> dict:
        _check("report_section_add",locals())
        return _reports_svc.add_section(report_id,{"kind":kind or "custom","title":title,"content":content,"after_id":after_id if after_id and after_id>0 else None})
    @server.tool(description="REPLACE the title and/or the content of one report section, by the section id from reports_get. A field you leave out is not changed, but content you pass replaces the section's whole text - read the section first if you mean to extend it. content is HTML and is sanitised to the report's rich-text subset. Element marks the operator set in its command blocks stay where the command is still the same (marks_kept, marks_changed).")
    def report_section_update(section_id: int,title: str|None=None,content: str|None=None) -> dict:
        plan=_approval.confirmed(_check,"report_section_update",{"section_id":section_id,"title":title},lambda:_element_tools.section_plan(section_id,title,content))
        return _ai_elements.with_marks(_reports_svc.update_section(section_id,_element_tools.stored_patch(plan)),plan["kept"],plan["changed"])
    @server.tool(description="List the findings of one report, in report order, with every field: id, title, severity (critical, high, medium, low or info), cvss_vector and cvss_score, status (open, retest, fixed or accepted), cwe, owasp, references, affected assets, and the HTML fields description, impact, steps (steps to reproduce) and remediation.")
    def findings_list(report_id: int) -> list:
        _check("findings_list",locals())
        return _reports_svc.get_report(report_id)["findings"]
    @server.tool(description="Add a finding to a report and return it. severity is critical, high, medium, low or info; leave it empty to take it from the CVSS score. cvss_vector is a CVSS 3.1 base vector such as CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H or a CVSS 4.0 vector such as CVSS:4.0/AV:N/AC:L/AT:N/PR:N/UI:N/VC:H/VI:H/VA:H/SC:N/SI:N/SA:N - the app computes the score from it. attack is a list of ATT&CK technique ids, e.g. [\"T1110.003\"]. description, impact, steps (steps to reproduce) and remediation are HTML, sanitised to the report's rich-text subset. status is open, retest, fixed or accepted. cwe looks like CWE-79 and owasp like A03:2021 Injection. likelihood is low, medium or high. affected is a list of asset names or of {\"name\":\"web01\",\"value\":\"10.0.0.5\"} objects. tags is a comma-separated string (a list of strings is also accepted). Only report what the operator's notes and evidence support - do not invent findings.")
    def findings_add(report_id: int,title: str,severity: str="",cvss_vector: str="",description: str="",impact: str="",steps: str="",remediation: str="",status: str="open",cwe: str="",owasp: str="",likelihood: str="",references: list|None=None,affected: list|None=None,tags: str|list="",attack: list|None=None) -> dict:
        _check("findings_add",locals())
        fields={"title":title,"description":description,"impact":impact,"steps":steps,"remediation":remediation,"cwe":cwe,"owasp":owasp,"likelihood":likelihood,"source":{"kind":"ai","ref":""}}
        if severity:fields["severity"]=severity
        if cvss_vector:fields["cvss_vector"]=cvss_vector
        if status:fields["status"]=status
        if references:fields["references"]=references
        if affected:fields["affected"]=affected
        if attack:fields["attack"]=attack
        if tags:fields["tags"]=tags
        return _reports_svc.add_finding(report_id,fields)
    @server.tool(description="Change fields of one finding by id and return the finding. fields is a merge patch: only the keys you send change. Keys: title, severity, cvss_vector (the score is recomputed), status, cwe, owasp, likelihood, references (list), affected (list), attack (list of ATT&CK technique ids), tags, retest_notes, and the HTML fields description, impact, steps and remediation - each of those is replaced as a whole and sanitised to the report's rich-text subset. Element marks the operator set in their command blocks stay where the command is still the same (marks_kept, marks_changed).")
    def findings_update(finding_id: int,fields: dict) -> dict:
        plan=_approval.confirmed(_check,"findings_update",{"finding_id":finding_id,"fields":sorted(str(name) for name in fields)[:30] if isinstance(fields,dict) else []},lambda:_element_tools.finding_plan(finding_id,fields))
        return _ai_elements.with_marks(_reports_svc.update_finding(finding_id,_element_tools.stored_patch(plan)),plan["kept"],plan["changed"])
    @server.tool(description="Delete one finding by id (moves it to the Recycle Bin, where the operator can restore it).")
    def findings_delete(finding_id: int) -> bool:
        _check("findings_delete",locals())
        return _reports_svc.delete_finding(finding_id)
    @server.tool(description="Delete a whole report by id, with its sections, findings and saved versions (moves it to the Recycle Bin, where the operator can restore it).")
    def reports_delete(report_id: int) -> bool:
        _check("reports_delete",locals())
        return _reports_svc.delete_report(report_id)
    @server.tool(description="List the report templates (built-in and the operator's own) with id, name, description and number of sections. Pass an id to reports_create as template_id.")
    def report_templates_list() -> list:
        _check("report_templates_list",locals())
        return _reports_svc.templates()
    @server.tool(description="Search the Findings Library - reusable finding write-ups (SQL injection, cross-site scripting, weak TLS, Kerberoasting...) with description, impact, remediation, CWE, OWASP and a CVSS vector. Every word of query must match the title, category, severity, CWE, OWASP or tags; an empty query returns the first entries. Use a match as the starting text for findings_add and adapt it to what was actually observed.")
    def findings_library_search(query: str="",limit: int=20) -> list:
        _check("findings_library_search",locals())
        return _report_ai_svc.library_search(query,limit)
    @server.tool(description="List captured evidence (saved terminal commands with their output, session recordings, text and screenshots): id, uid, kind (command, recording, text or image), title, command, target, timestamps, size and a short preview. query filters by title, command, target or content; kind narrows to one kind. Secrets are redacted in the preview.")
    def evidence_list(query: str="",kind: str="",limit: int=50) -> list:
        _check("evidence_list",locals())
        return _report_ai_svc.evidence_list_for_ai(query,kind,limit)
    @server.tool(description="Get one evidence item by id or uid with its full text content (command output or the session transcript). Raw OSINT tool output is withheld unless personal data may be shown to a local AI. Secrets are redacted before the text is returned and very long output is shortened in the middle. Screenshots return their details only, not the image.")
    def evidence_get(evidence_id: str) -> dict:
        _check("evidence_get",locals())
        return _report_ai_svc.evidence_for_ai(evidence_id)
    @server.tool(description="Render a report and return it as TEXT in content - nothing is written to disk. fmt is markdown (the whole report), html (the whole report as one page, images left out), json (the report's data), csv (the findings table) or sarif (the findings as SARIF 2.1.0). Embedded evidence output is passed through the secret redactor. The binary formats pdf, docx and xlsx are refused: the operator exports those from the app (Reporting > open the report > Export).")
    def report_export(report_id: int,fmt: str="markdown") -> dict:
        _check("report_export",locals())
        return _report_ai_svc.export_text(report_id,fmt)
    # App-wide tools, resources and prompts (search, context, note history/groups/attachments, profiles, report versions/
    # schedule/evidence, CVE -> finding, ...): Cores/Bridge/mcp_app_tools.py, each behind its own AI Roles permission.
    from Cores.Bridge import mcp_app_tools as _app_tools
    _app_tools.register(server,_check)
    # Chain Run History and chain/run bundles (list, read, log, export, import, delete): Cores/Bridge/mcp_chain_history_tools.py.
    from Cores.Bridge import mcp_chain_history_tools as _chain_history_tools
    _chain_history_tools.register(server,_check)
    # Chain diagram building blocks: the node catalog, validate without saving, node-by-node edits, a run's node output: Cores/Bridge/mcp_flow_tools.py.
    from Cores.Bridge import mcp_flow_tools as _flow_tools
    _flow_tools.register(server,_check)
    _note_tools.register(server,_check)
    _element_tools.register(server,_check)
    from Cores.Bridge import mcp_archive_tools as _archive_tools
    _archive_tools.register(server,_check)
    _profile_tools.register(server,_check)
    from Cores.Bridge import mcp_project_tools as _project_tools
    _project_tools.register(server,_check)
    _scope_tools.register(server,_check)
    from Cores.Bridge import mcp_graph_tools as _graph_tools
    _graph_tools.register(server,_check)
    from Cores.Bridge import mcp_tag_tools as _tag_tools
    _tag_tools.register(server,_check)
    from Cores.Bridge import mcp_loot_reuse_tools as _loot_reuse_tools
    _loot_reuse_tools.register(server,_check)
    from Cores.Bridge import mcp_schedule_tools as _schedule_tools
    _schedule_tools.register(server,_check)
    from Cores.Bridge import mcp_teamchat_tools as _teamchat_tools
    _teamchat_tools.register(server,_check)
    from Cores.Bridge import mcp_health_tools as _health_tools
    _health_tools.register(server,_check)
    from Cores.Bridge import mcp_osint_tools as _osint_tools
    _osint_tools.register(server,_check)
    from Cores.Bridge import mcp_closeout_tools as _closeout_tools
    _closeout_tools.register(server,_check)
    from Cores.Bridge import mcp_monitor_tools as _monitor_tools
    _monitor_tools.register(server,_check)
    from Cores.Bridge import mcp_manifest_tools as _manifest_tools
    _manifest_tools.register(server,_check)
    from Cores.Bridge import mcp_history_chain_tools as _history_chain_tools
    _history_chain_tools.register(server,_check)
    from Cores.Bridge import mcp_knowledge_tools as _knowledge_tools
    _knowledge_tools.register(server,_check)
    from Cores.Bridge import mcp_physical_tools as _physical_tools
    _physical_tools.register(server,_check)
    from Cores.Bridge import mcp_plugin_tools as _plugin_tools
    _plugin_tools.register(server,_check)
    from Cores.Bridge import mcp_team_tasks_tools as _team_tasks_tools
    _team_tasks_tools.register(server,_check)
    from Cores.Bridge import mcp_resources as _mcp_resources
    _mcp_resources.register(server,_check)
    from Cores.Bridge import mcp_prompts as _mcp_prompts
    _mcp_prompts.register(server,_check)
    # mcp>=2.2 hides non-ToolError messages; keep AI Roles denials, the lock message and validation errors visible.
    from Cores.Services import mcp_local_service as _mcp_local
    return _mcp_local.passthrough_expected_errors(server)
def main():
    import sys
    if "--http" in sys.argv:
        port=8765
        if "--port" in sys.argv:
            i=sys.argv.index("--port")
            if i+1<len(sys.argv):port=int(sys.argv[i+1])
        # Same bearer-token / localhost-Host guard as the in-app server (Cores/Services/mcp_local_service.py).
        from Cores.Services import mcp_local_service as _mcp_local
        _mcp_local.serve_forever(port)
    else:
        build_server().run("stdio")
if __name__=="__main__":
    main()
