from Cores import common_db as _common_db
from Cores.Services import ai_service as _ai
from Cores.Services import ai_elements as _ai_elements
from Cores.Services import ai_element_rules as _element_rules
from Cores.Services import ai_element_store as _store
SHOWN_MAX=4000
PICK="Choose the { } with occurrences (a list of the index numbers command_elements returns), words (a list of words, every { } with that word) or all=true. "
def _allowed(tool_name):return _ai.tool_decision(tool_name)=="allow"
def _known():return _element_rules.current_element_names() if _allowed("parameter_list") else None
def _live():
    if not _allowed("targets_live_get"):return None
    from Cores.Services import search_service as _search
    return [key for key,value in (_search.LiveTargetContext().map or {}).items() if str(value or "").strip()]
def _row(check,command_id,source):
    row=_store.live_command(command_id,source)
    if row["src"]=="Commands":check("notes_get",{"command_id":command_id,"source":row["src"]})
    return row
def named(row):return {"title":_store.label(row),"source":row["src"],"kind":_store.place(row)}
def standalone(tool_name,check,arguments,command_id,source):
    if _common_db.db_locked():raise ValueError("LOYA NG is locked. Unlock the app before using its tools.")
    if _ai.tool_decision(tool_name)=="deny":check(tool_name,arguments)
    row=_store.standalone_command(command_id,source)
    check(tool_name,dict(named(row) if row else {"source":"CommandsNotes"},**{name:value for name,value in arguments.items() if name!="source"}))
    return row
def _described(row):return {"command_id":row["id"],"source":row["src"],"title":row["title"]}
def keep_for_command(command_id,command):
    row=_store.stored_command(command_id)
    if row is None:return command,[],[],{}
    text,kept,changed=_ai_elements.keep_marks(row["command"],command)
    if changed:_store.remember_changed(text)
    fields=_store.raw_fields(command_id)
    return text,kept,changed,{"command_type":fields["command_type"] or "other","noise_level":fields["noise_level"] or "normal"}
def keep_for_note(content,note):
    return _ai_elements.keep_marks_in_cards(content,note["content"],note["note_name"],_store.remember_changed)
def keep_for_graph(chain_id,graph):
    from Cores.Services import flow_service as _flows
    try:stored=_flows.get(chain_id).get("graph")
    except ValueError:return graph,[],[]
    return _ai_elements.keep_marks_in_graph(graph,stored)
def keep_for_node(chain_id,node_id,config):
    from Cores.Services import flow_service as _flows
    if not isinstance(config,dict):return config,[],[]
    try:stored=_flows.get(chain_id).get("graph")
    except ValueError:return config,[],[]
    node=next((item for item in (stored or {}).get("nodes") or [] if item.get("id")==node_id),None)
    if node is None:return config,[],[]
    graph,kept,changed=_ai_elements.keep_marks_in_graph({"nodes":[{"id":node_id,"type":node.get("type"),"title":node.get("title"),"config":config}]},{"nodes":[node]})
    return graph["nodes"][0]["config"],kept,changed
def keep_for_section(section_id,content):
    from Cores.Services import reports_service as _reports
    stored=""
    with _common_db.connection(_common_db.db_path(),timeout=5) as con:
        row=con.execute("SELECT content FROM ReportSections WHERE id=?",(int(section_id),)).fetchone()
        stored=(row[0] or "") if row else ""
    return _ai_elements.keep_marks_in_report(content,stored)
def keep_for_finding(finding_id,fields):
    from Cores.Services import reports_service as _reports
    texts=[name for name in _reports._RICH_FIELDS if isinstance(fields.get(name),str)]
    if not texts:return fields,[],[]
    stored=_reports.get_finding(finding_id)
    out=dict(fields);kept=[];changed=[]
    for name in texts:
        out[name],found_kept,found_changed=_ai_elements.keep_marks_in_report(fields[name],stored.get(name) or "")
        kept+=[dict(item,field=name) for item in found_kept];changed+=[dict(item,field=name) for item in found_changed]
    return out,kept,changed
def run_needs_review(command,resolved):
    if not _store.needs_review(command):return False
    from Cores.Services import terminal_service as _terminal
    if any(request.get("command")==resolved and request.get("state") in ("running","finished") and not request.get("auto") for request in _terminal.list_ai_requests()):
        _store.forget_changed(command)
        return False
    return True
def _saved_report(before_names,after):return _element_rules.elements_report([after],before_names,_element_rules.current_element_names())
def register(server,check):
    from Cores.Bridge import api as _api
    commands_api=_api.CommandsAPI()
    @server.tool(description="How LOYA reads a command. Give command (a text) or command_id with source (CommandsNotes for a standalone command, Commands for a command block in a note, as commands_list returns them; needed when both have that id). Returns every { } with its index, text, position, occurrence, kind (element: filled from the live target; forced: {=Name}, filled too; ignored: {!word}, sent as {word}; plain: not an element, with the reason), whether that element exists and whether the live target has a value for it (never the value), and sent: the text that goes out, with names in place of values. Nothing is changed. Call it when you are not sure. Needs Commands > Read, for a command block in a note also Notes > Read.")
    def command_elements(command: str="",command_id: int=0,source: str="") -> dict:
        check("command_elements",{"command_id":command_id,"source":source,"length":len(command or "")})
        if command_id and str(command or "").strip():raise ValueError("Give command or command_id, not both.")
        if not command_id and not str(command or "").strip():raise ValueError("Give command (a text) or command_id.")
        row=_row(check,command_id,source) if command_id else None
        out=_ai_elements.inspect(row["command"] if row else command,_known(),_live())
        return dict(_described(row),**out) if row else out
    @server.tool(description="Make { } of a command text an element or not an element, without saving anything: the new text comes back in after. make is element or not_element. "+PICK+"LOYA writes the marks: {!word} where a word would be an element, {=Name} where an element would stay plain, and none where the plain form is right. Returns before, after, sent, changed and refused with the reason. Needs Commands > Read.")
    def command_elements_mark(command: str,make: str,occurrences: list|None=None,words: list|None=None,all: bool=False) -> dict:
        check("command_elements_mark",{"make":make,"occurrences":occurrences,"words":words,"all":all})
        return _ai_elements.mark(command,make,occurrences,words,all)
    @server.tool(description="Make { } of a stored command an element or not an element and save it, like an edit by the operator: links, tags, versions and folds stay, and a command block changes in every note that holds the same block. This is also the way to change a mark the operator set, so do that only when the operator asked for it. command_id and source as commands_list returns them (source is needed when a standalone command and a command block have that id), make is element or not_element. "+PICK+"Returns before, after, sent, changed, refused with the reason, and elements. Needs Commands > Edit, for a command block in a note also Notes > Edit.")
    def command_elements_save(command_id: int,make: str,source: str="",occurrences: list|None=None,words: list|None=None,all: bool=False) -> dict:
        if _common_db.db_locked():raise ValueError("LOYA NG is locked. Unlock the app before using its tools.")
        asked={"command_id":command_id,"source":source,"make":make,"occurrences":occurrences,"words":words,"all":all}
        if _ai.tool_decision("command_elements_save")=="deny":check("command_elements_save",asked)
        row=_store.live_command(command_id,source)
        source=row["src"];block=source=="Commands"
        if block and _ai.tool_decision("notes_update")=="deny":check("notes_update",asked)
        if block and _ai.tool_decision("notes_get")=="deny":check("notes_get",asked)
        made=_ai_elements.mark(row["command"],make,occurrences,words,all)
        check("command_elements_save",dict(named(row),**dict(asked,source=source),before=made["before"][:SHOWN_MAX],after=made["after"][:SHOWN_MAX]))
        if block:check("notes_update",{"title":_store.label(row),"command_id":command_id,"after":made["after"][:SHOWN_MAX]})
        if _common_db.db_locked():raise ValueError("LOYA NG was locked meanwhile, so nothing was saved.")
        if made["after"]==made["before"]:return dict(_described(row),saved=False,**made)
        if _store.live_command(command_id,source)["command"]!=row["command"]:raise ValueError("The command changed meanwhile, so nothing was saved. Read it again.")
        names=_element_rules.current_element_names()
        out=dict(_described(row),saved=True,**made)
        if block:
            touched=_store.save_block(row,made["after"])
            out["notes_changed"]=touched
        else:_store.save_standalone(commands_api,row["id"],made["after"])
        _store.remember_changed(made["after"])
        if block:
            from Cores.Bridge import mcp_app_tools as _app_tools
            _app_tools.notify_ui("notes")
        return dict(out,elements=_saved_report(names,made["after"]))
    return server
