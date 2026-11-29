import copy,hashlib,json
from Cores import common_db as _common_db
from Cores.Bridge import mcp_approval as _approval
from Cores.Bridge import mcp_note_tools as _note_tools
from Cores.Services import ai_service as _ai
from Cores.Services import ai_elements as _ai_elements
from Cores.Services import ai_element_review as _review
from Cores.Services import ai_element_rules as _element_rules
from Cores.Services import ai_element_store as _store
from Cores.Services import commands_service as _commands
from Cores.Services import notes_service as _notes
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
    _approval.locked()
    if _ai.tool_decision(tool_name)=="deny":check(tool_name,arguments)
    row=_store.standalone_command(command_id,source)
    check(tool_name,dict(named(row) if row else {"source":"CommandsNotes"},**{name:value for name,value in arguments.items() if name!="source"}))
    return row
def _described(row):return {"command_id":row["id"],"source":row["src"],"title":row["title"]}
def keep_for_command(stored,command):
    shown=_commands._clean_cmd(stored);sent=_commands._clean_shown(command)
    if sent==shown:return stored,[],[]
    text,kept,changed=_ai_elements.keep_marks(shown,sent)
    return (stored if text==shown else text if text!=sent else command),kept,changed
def command_plan(command_id,source,note_name,category,sub_category,command,tags,description,place):
    row=_store.standalone_command(command_id,source)
    if row is None:raise ValueError("Command not found.")
    stored=_store._raw("CommandsNotes",row["id"])
    fields=_store.raw_fields(row["id"])
    placement=place(category,sub_category)
    text,kept,changed=keep_for_command(stored,command)
    final={"note_name":note_name,"category":placement["category"],"sub_category":placement["sub_category"],"command":text,"tags":tags,"description":description,"command_type":fields["command_type"] or "other","noise_level":fields["noise_level"] or "normal"}
    others=[name for name in ("note_name","category","sub_category","tags","description") if (fields[name] or "")!=final[name]]
    shown=_approval.before_after(stored,text)
    if others:shown+=[("Other fields before","\n".join(f"{name}: {fields[name]}" for name in others)),("Other fields after","\n".join(f"{name}: {final[name]}" for name in others))]
    return {"named":named(row),"final":(stored,fields,final),"shown":shown,"save":final,"row":row,"placement":placement,"kept":kept,"changed":changed}
def save_command(commands_api,plan):
    key=_review.standalone_key(plan["row"]["id"])
    if plan["changed"] or _review.flagged_among({key:_store._raw("CommandsNotes",plan["row"]["id"])}):_review.remember([(key,plan["save"]["command"])])
    return commands_api.update(plan["row"]["id"],**plan["save"])
def _stored_content(note):
    return _notes.ensure_db_cards(_notes.upgrade_legacy_content(note["content"],note["note_name"]),_notes._load_note_commands(_notes._db_path(),note_id=note["id"],note_name=note["note_name"]))
def _prepared(content,name,folds_of=""):
    text=_notes.prepare_note_html(_notes.finalize_editor_content(_notes.sanitize_note_html(content),[]),name)
    return _notes.merge_folds(folds_of,text)
def note_plan(note_id,name,tags,resolver,placement,final_content):
    stored=_note_tools.stored_note(note_id)
    content=final_content(stored)
    before=_stored_content(stored)
    wanted=_prepared(content,name,stored["content"])
    text,kept,changed,touched=_ai_elements.keep_marks_in_cards(wanted,before,stored["note_name"])
    final=_prepared(text,name,stored["content"])
    again=_ai_elements.marks_of_cards(final)
    if again!=_ai_elements.marks_of_cards(text):raise ValueError("The note cannot be saved as it would be shown for approval, so nothing was saved.")
    return {"named":{"note":_store.label({"title":stored["note_name"]})},"final":(stored["note_name"],stored["group_name"],stored["tags"],stored["content"],name,placement["group"],tags,final),"shown":_approval.before_after(_approval.note_text(stored["note_name"],stored["group_name"],stored["tags"],before),_approval.note_text(name,placement["group"],tags,final)),"content":final,"stored":stored,"placement":placement,"resolver":resolver,"kept":kept,"changed":changed,"touched":touched,"before":before}
def append_plan(note_id,content,resolver):
    stored=_note_tools.stored_note(note_id)
    before=_stored_content(stored)
    addition=content(stored)
    final=_notes.prepare_note_html(_notes.sanitize_note_html(before+addition.strip()),stored["note_name"])
    changed,touched=_ai_elements.card_difference(before,final)
    return {"named":{"note":_store.label({"title":stored["note_name"]})},"final":(stored["content"],addition,final),"shown":_approval.before_after(_approval.note_text(stored["note_name"],stored["group_name"],stored["tags"],before),_approval.note_text(stored["note_name"],stored["group_name"],stored["tags"],final)),"addition":addition,"content":final,"stored":stored,"resolver":resolver,"kept":[],"changed":changed,"touched":touched,"before":before}
def remember_blocks(note_id,plan):
    units=_ai_elements.stored_blocks(plan["content"])
    here={_review.block_key(note_id,_ai_elements.cid_of(unit)):_ai_elements.command_of(unit) for unit in units}
    known={_review.block_key(note_id,_ai_elements.cid_of(unit)):_ai_elements.command_of(unit) for unit in _ai_elements.stored_blocks(plan["before"])}
    flagged=_review.flagged_among(known)
    keys={_review.block_key(note_id,cid) for cid in plan["touched"]}|{key for key in flagged if key in here}
    if any(key not in here for key in flagged):keys|={key for key in here if key not in known}
    _review.remember([(key,here[key]) for key in keys if key in here])
def _graph_text(graph):return json.dumps(graph,ensure_ascii=False,indent=1)
def _stored_graph(chain_id):
    from Cores.Services import flow_service as _flows
    loaded=_flows.get(chain_id)
    return loaded["name"],loaded["graph"]
def graph_plan(chain_id,change):
    from Cores.Services import flow_service as _flows
    name,stored=_stored_graph(chain_id)
    checked=_flows.validate(change(copy.deepcopy(stored)),chain_id)
    if not checked["ok"]:raise ValueError("The diagram is not valid: "+_flows._issue_text(checked["errors"]))
    graph,kept,changed=_ai_elements.keep_marks_in_graph(checked["graph"],stored)
    final=_flows.validate(graph,chain_id)["graph"]
    if _ai_elements.marks_of_graph(final)!=_ai_elements.marks_of_graph(graph):raise ValueError("The diagram cannot be saved as it would be shown for approval, so nothing was saved.")
    return {"named":{"chain":_store.label({"title":name})},"final":(name,stored,final),"shown":_approval.before_after(_graph_text(stored),_graph_text(final)),"graph":final,"kept":kept,"changed":changed}
def with_node(node_id,config,title,x,y):
    from Cores.Services import flow_service as _flows
    def change(graph):
        node=_flows._ai_node(graph,node_id)
        if isinstance(config,dict):node["config"]=dict(node.get("config") or {},**config)
        if str(title or "").strip():node["title"]=str(title).strip()
        node["x"]=_flows._place(x,node["x"]);node["y"]=_flows._place(y,node["y"])
        return graph
    return change
class _Images:
    def __init__(self):self.sources={}
    def __call__(self,src,attributes=None):
        from Cores.Services import reports_service as _reports
        if not src[:11].lower().startswith("data:image/"):return ""
        try:
            raw=_reports._b64_bytes(src)
            if not _reports._sniff_image(raw) or len(raw)>_reports.ASSET_MAX:return ""
        except Exception:return ""
        mark="pending"+hashlib.sha256(src.encode("utf-8","surrogatepass")).hexdigest()[:40]
        self.sources[mark]=(src,dict(attributes or {}))
        return mark
    def stored(self,text):
        from Cores.Services import reports_service as _reports
        for mark,(src,attributes) in self.sources.items():
            if mark in text:
                uid=_reports._data_image_resolver(src,attributes)
                if uid:text=text.replace("rptasset:"+mark,"rptasset:"+uid)
        return text
def _rich_kept(content,stored,images):
    from Cores.Services import reports_service as _reports
    return _ai_elements.keep_marks_in_report(_reports._sanitize(content,img_resolver=images),stored,_reports.sanitize_html)
def section_plan(section_id,title,content):
    if title is None and content is None:raise ValueError("Nothing to change: pass a title or content.")
    with _common_db.connection(_common_db.db_path(),timeout=5) as con:row=con.execute("SELECT title,content FROM ReportSections WHERE id=?",(int(section_id),)).fetchone()
    if row is None:raise ValueError("No such report section.")
    stored=row[1] or "";images=_Images();patch={};kept=[];changed=[]
    if title is not None:patch["title"]=title
    if content is not None:patch["content"],kept,changed=_rich_kept(content,stored,images)
    shown=_approval.before_after(f"Title: {row[0]}\n\n{stored if content is not None else ''}",f"Title: {title if title is not None else row[0]}\n\n{patch.get('content','')}")
    return {"named":{"section":_store.label({"title":row[0]})},"final":(row[0],stored,patch),"shown":shown,"patch":patch,"images":images,"kept":kept,"changed":changed}
def finding_plan(finding_id,fields):
    if not isinstance(fields,dict) or not fields:raise ValueError("Nothing to change: pass at least one field.")
    from Cores.Services import reports_service as _reports
    stored=_reports.get_finding(finding_id)
    patch={name:value for name,value in fields.items() if name not in ("evidence","source")};images=_Images();kept=[];changed=[]
    for name in [name for name in _reports._RICH_FIELDS if isinstance(patch.get(name),str)]:
        patch[name],found_kept,found_changed=_rich_kept(patch[name],stored.get(name) or "",images)
        kept+=[dict(item,field=name) for item in found_kept];changed+=[dict(item,field=name) for item in found_changed]
    lines=lambda source:"\n\n".join(f"{name}:\n{source.get(name) if isinstance(source.get(name),str) else json.dumps(source.get(name),ensure_ascii=False,default=str)}" for name in patch)
    return {"named":{"finding":_store.label({"title":stored.get("title")})},"final":(stored,patch),"shown":_approval.before_after(lines(stored),lines(patch)),"patch":patch,"images":images,"kept":kept,"changed":changed}
def stored_patch(plan):return {name:plan["images"].stored(value) if isinstance(value,str) else value for name,value in plan["patch"].items()}
def run_needs_review(row):
    from Cores.Services import terminal_service as _terminal
    _review.settle(_terminal.list_ai_requests())
    return _review.needs_review(row)
def mark_plan(command_id,source,make,occurrences,words,every):
    row=_store.live_command(command_id,source)
    block=row["src"]=="Commands"
    made=_ai_elements.mark(row["command"],make,occurrences,words,every)
    plan={"row":row,"block":block,"made":made,"change":None,"shown":_approval.before_after(made["before"],made["after"]),"named":named(row)}
    if block and made["after"]!=made["before"]:
        plan["change"]=_store.block_change(row,made["after"])
        notes=plan["change"]["notes"]
        plan["shown"].append((f"Notes that change ({len(notes)})","\n".join(_store.label({"title":note["name"]})+f" (id {note['id']})" for note in notes)))
        plan["named"]=dict(plan["named"],notes=len(notes))
    plan["final"]=(row["src"],row["id"],made["before"],made["after"],plan["change"])
    return plan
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
        row=_store.live_command(command_id,source) if _ai.tool_decision("command_elements_save")!="deny" and not _common_db.db_locked() else None
        block=bool(row) and row["src"]=="Commands"
        plan=_approval.confirmed(check,["command_elements_save"]+(["notes_update"] if block else []),{"command_id":command_id,"make":make,"all":all,"words":words,"occurrences":occurrences},lambda:mark_plan(command_id,source,make,occurrences,words,all),["notes_get"] if block else [])
        row=plan["row"];made=plan["made"]
        if made["after"]==made["before"]:return dict(_described(row),saved=False,**made)
        names=_element_rules.current_element_names()
        out=dict(_described(row),saved=True,**made)
        if plan["block"]:out["notes_changed"]=_store.save_block(plan["change"])
        else:
            _review.remember([(_review.standalone_key(row["id"]),made["after"])])
            _store.save_standalone(commands_api,row["id"],made["after"])
        if plan["block"]:
            from Cores.Bridge import mcp_app_tools as _app_tools
            _app_tools.notify_ui("notes")
        return dict(out,elements=_saved_report(names,made["after"]))
    return server
