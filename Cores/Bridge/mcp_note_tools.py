import html,unicodedata
from Cores import common_db as _common_db
from Cores import note_order as _note_order
from Cores.Services import ai_service as _ai
from Cores.Services import ai_note_links as _links
from Cores.Services import ai_placement as _placement
from Cores.Services import ai_workspace_rules as _rules
from Cores.Services import notes_service as _notes
NOTES_MAX=500
NAMES_MAX=100
INDEX_SOURCES="Give at least one of list_category (a note category, its sub categories included), list_tag, list_target (name or id of a target of the active profile, needs Targets > Read) and list_notes (note names or ids, in your order). "
def can_read(tool_name):return _ai.tool_decision(tool_name)!="deny"
def place_note(group="",category="",sub_category=""):
    return _placement.place_note(group,category,sub_category,can_read("notes_list"))
def place_command(category,sub_category):
    return _placement.place_command(category,sub_category,can_read("commands_list"),can_read("notes_list"))
def new_resolver():return _links.LinkResolver(_ai.tool_decision("notes_list")=="allow")
def with_links(result,resolver,note_id=None,name=""):
    report=resolver.report()
    if note_id is not None and name and _ai.get_permission_levels().get("notes_edit")=="allow":
        settled=_links.settle_pending(note_id,name)
        if settled:report["now_working_in"]=settled
    return dict(result,links=report) if report else result
def masked_note(note):
    live_ids={int(entry["id"]) for entry in _notes._load_notes(_notes._db_path())}
    return dict(note,content_html=_links.mask_archived(note.get("content_html"),live_ids))
def stored_note(note_id):
    note=_notes.note_by_id(note_id)
    if not note:raise ValueError("No such note.")
    return note
def live_note(note_id):
    note=_notes.note_by_id(note_id)
    if not note or note.get("archived"):raise ValueError("No such note.")
    return note
def move_note(notes_api,note_id,group,category,sub_category):
    placement=place_note(group,category,sub_category)
    result=notes_api.move_note(note_id,placement["group"])
    return {"ok":True,"result":result,"group":placement["group"],"placement":_placement.moved("note",int(note_id),placement)}
def create_group(notes_api,name,parent):
    parts=_placement.split_path(name);above=_placement.split_path(parent)
    if not parts:raise ValueError("Group name is required.")
    groups=_placement.note_groups() if can_read("notes_list") else []
    if above:above=_placement.match_path(above,groups)
    depth=len(above)
    siblings=[]
    for group in groups:
        path=_placement.split_path(group)
        if len(path)>depth and [part.casefold() for part in path[:depth]]==[part.casefold() for part in above] and path[depth] not in siblings:siblings.append(path[depth])
    similar=_placement.match_name(parts[0],siblings)
    wanted="/".join(above+parts) if above else name
    saved=notes_api.create_group(wanted)
    out={"ok":True,"group":saved if isinstance(saved,str) else wanted}
    if similar and similar.casefold()!=parts[0].casefold():out["similar"]="/".join(above+[similar])
    return out
class IndexRequest:
    def __init__(self,check,resolver):
        self.check=check
        self.resolver=resolver
        self.rules=[]
        self.pending=[]
        self.notes=resolver.notes
    def category(self,value):
        stored=_placement.existing_note_category(value)
        if not stored:raise ValueError("There is no note category named "+repr(str(value)[:120])+". notes_groups lists them.")
        self.rules.append({"kind":"group","value":stored})
    def tag(self,value):
        wanted=" ".join(str(value).split()).lstrip("#").lower()
        known=next((tag for note in self.notes for tag in _notes._split_tags(note.get("tags","")) if tag.lower()==wanted),None)
        if not known:raise ValueError("No note has the tag "+repr(str(value)[:120])+". tags_list lists them.")
        self.rules.append({"kind":"tag","value":known})
    def target(self,value):
        self.check("targets_list",{"list_target":value})
        wanted=" ".join(str(value).split()).lower()
        rows=[row for row in _notes.profile_target_rows() if not row.get("archived_at")]
        hit=next((row for row in rows if str(row.get("id"))==str(value).strip()),None) or next((row for row in rows if str(row.get("name") or "").strip().lower()==wanted),None)
        if not hit:raise ValueError("That target is not in the active target profile. targets_list lists them.")
        self.rules.append(_notes.index_rule_for("target",str(hit["id"])))
    def picked(self,values):
        ids=[]
        for value in list(values)[:NOTES_MAX]:
            if isinstance(value,dict):value=value.get("id") if value.get("id") is not None else value.get("name")
            text=str(value if value is not None else "").strip()
            if text.startswith("[[") and text.endswith("]]"):text=text[2:-2].strip()
            if text.lower().startswith("id:"):text=text[3:].strip()
            if not text:continue
            number=int(text) if text.isdigit() and len(text)<13 else None
            state,hit=self.resolver.find(None,text) if number is None or isinstance(value,str) else ("unresolved",None)
            if state=="unresolved" and number is not None:
                state,hit=self.resolver.take(number)
            else:state,hit=self.resolver.take(None,text)
            if state=="linked" and int(hit["id"]) not in ids:ids.append(int(hit["id"]))
            elif state=="unresolved" and number is None and len(text)<=_links.NAME_MAX and text not in self.pending:self.pending.append(text)
        if ids:self.rules.append({"kind":"notes","ids":ids})
        elif not self.rules:
            report=self.resolver.report()
            problems=[name for name in report.get("unresolved",[])]+[row["name"] for row in report.get("ambiguous",[])]
            raise ValueError("None of these names is exactly one note, so no index was made: "+", ".join(problems[:20])+". Use notes_list for the names and ids, and ids for names that match several notes.")
    def read(self,list_category,list_tag,list_target,list_notes):
        if list_category:self.category(list_category)
        if list_tag:self.tag(list_tag)
        if list_target:self.target(list_target)
        if list_notes:self.picked(list_notes if isinstance(list_notes,(list,tuple)) else [list_notes])
        if not self.rules:raise ValueError("Say what the index lists: list_category, list_tag, list_target or list_notes.")
    def blocks(self):
        out="".join(f'<div class="note-index" data-rule="{html.escape(_notes.index_rule_text(rule))}"></div>' for rule in self.rules)
        if self.pending:out+="<p>Not written yet: "+" ".join(self.resolver.anchor(None,name,html.escape(name,quote=False)) for name in self.pending)+"</p>"
        return out
    def listed(self,note_id,name):
        found={}
        for rule in self.rules:
            for note in _notes.index_rule_notes(rule,self.notes,note_id,name):found[int(note["id"])]=note["note_name"]
        return {"listed":len(found),"notes":[{"id":key,"name":value} for key,value in list(found.items())[:NAMES_MAX]],"rules":[_notes.index_rule_text(rule) for rule in self.rules]}
    def place(self,category,sub_category):
        if category or sub_category:return place_note("",category,sub_category)
        first=self.rules[0]
        if first["kind"]=="group":return place_note(first["value"])
        tops=[]
        for rule in self.rules:
            for note in _notes.index_rule_notes(rule,self.notes):
                path=_placement.split_path(note["group_name"])
                top=path[0] if path else ""
                if top.casefold() not in [known.casefold() for known in tops]:tops.append(top)
        return place_note(tops[0] if len(tops)==1 else "")
    def name(self,wanted):
        chosen=" ".join(str(wanted or "").split())
        if chosen:return chosen[:200]
        rule=self.rules[0]
        if rule["kind"]=="notes":value=[rule["ids"][0]]
        elif rule["kind"]=="target":value=rule["target_id"]
        else:value=rule["value"]
        return _notes.index_note_draft(rule["kind"],value)["note_name"]
PROMPT_NAME_MAX=40
PROMPT_NAMES_MAX=3
MANUAL_HELP="The order is saved. It shows when the Notes sidebar is in Manual order (sort menu of the sidebar), which only the operator switches on."
MANUAL_ON="The order is saved and the Notes sidebar is in Manual order, so it shows at once."
def prompt_name(name):
    plain="".join(" " if unicodedata.category(char) in ("Cc","Cf","Zl","Zp","Co","Cs") else char for char in str(name or ""))
    plain=" ".join(plain.split()).replace('"',"'")
    return '"'+(plain if len(plain)<=PROMPT_NAME_MAX else plain[:PROMPT_NAME_MAX-3]+"...")+'"'
def _counted(count,word):return f"{count} {word}{'' if count==1 else 's'}"
def _requested(category,sub_category):
    parts=_placement.split_path(category)
    subs=_placement.split_path(sub_category)
    if subs and not parts:raise ValueError("sub_category needs a category above it.")
    return parts+subs
def _no_category(category,sub_category):return ValueError("There is no note category named "+repr("/".join(_requested(category,sub_category))[:200])+". notes_groups lists them.")
def exact_category(category,sub_category=""):
    groups=_placement.note_groups()
    raw=_placement.clean(category)
    if raw and not _placement.split_path(sub_category):
        same=next((name for name in groups if name.casefold()==raw.casefold()),None)
        if same:return same
    parts=_requested(category,sub_category)
    folded=[part.casefold() for part in parts]
    if folded:
        for group in groups:
            if [part.casefold() for part in _placement.split_path(group)]==folded:return group
        if _placement._nested():
            for group in groups:
                path=_placement.split_path(group)
                if len(path)>len(folded) and [part.casefold() for part in path[:len(folded)]]==folded:return "/".join(path[:len(folded)])
    raise _no_category(category,sub_category)
def _manual_result(out):
    manual=bool(_notes.sidebar_prefs().get("manual"))
    return dict(out,manual_order=manual,note=MANUAL_ON if manual else MANUAL_HELP)
def reorder_groups(notes_api,parent,names):
    nested=_placement._nested()
    above=exact_category(parent) if _placement.clean(parent) else ""
    if above and not nested:raise ValueError("Sub categories are switched off in the Notes sidebar, so leave parent empty.")
    groups=_placement.note_groups()
    siblings=_note_order.siblings_of(_note_order.tree_nodes(groups,nested),_note_order.path_key(above) if nested else "")
    by_key={node["key"]:node for node in siblings}
    chosen=[]
    for name in names if isinstance(names,(list,tuple)) else []:
        try:key=_note_order.resolve_group(siblings,name)
        except ValueError:raise ValueError("There is no category named "+repr(str(name)[:200])+(" under "+repr(above) if above else " at the top level")+". notes_groups lists them.")
        if key not in chosen:chosen.append(key)
    if not chosen:raise ValueError("Pass the category names in the order you want.")
    positions=notes_api.reorder_groups(above,[by_key[key]["name"] for key in chosen],nested)
    return _manual_result({"ok":True,"parent":above,"order":[by_key[key]["label"] for key in _note_order.order_group_keys(siblings,positions)]})
def reorder_notes(notes_api,note_ids,category,sub_category):
    group=exact_category(category,sub_category) if _requested(category,sub_category) or _placement.clean(category) else ""
    key=_note_order.name_key(group)
    live={int(note["id"]):note["note_name"] for note in _notes._load_notes(_notes._db_path()) if _note_order.name_key(note["group_name"])==key}
    wanted=[]
    for value in note_ids if isinstance(note_ids,(list,tuple)) else []:
        text=str(value).strip()
        note_id=int(text) if text.isdigit() and len(text)<13 and not isinstance(value,bool) else None
        if note_id not in live:raise ValueError(f"Note {str(value)[:40]} is not in the category {group or 'Ungrouped'}. notes_groups lists the notes of each category.")
        if note_id not in wanted:wanted.append(note_id)
    if not wanted:raise ValueError("Pass the note ids in the order you want.")
    notes_api.reorder_notes(group,wanted)
    with _common_db.connection(_notes._db_path(),timeout=5) as con:
        rows=_note_order.order_note_rows(_note_order.note_rows(con.cursor(),group))
    return _manual_result({"ok":True,"category":group,"order":[{"id":row[0],"name":live[row[0]]} for row in rows if row[0] in live][:NAMES_MAX]})
def _delete_summary(plan,reason):
    live=[note["note_name"] for note in (_notes.note_by_id(note_id) for note_id in plan["note_ids"][:200]) if note and not note.get("archived")]
    out={"deletes":"nothing but the empty category" if plan["empty"] else f"{_counted(plan['notes'],'note')} ({plan['archived']} archived, {plan['pinned']} pinned) and {_counted(len(plan['subgroups']),'sub category').replace('categorys','categories')}, to the Recycle Bin","category":prompt_name(plan["group"])}
    for number,name in enumerate(live[:PROMPT_NAMES_MAX],1):out[f"note_{number}"]=prompt_name(name)
    if reason:out["reason"]=prompt_name(reason)
    return out
def delete_group(check,notes_api,category,sub_category,reason):
    if _ai.tool_decision("notes_group_delete")=="deny":check("notes_group_delete",{"category":prompt_name(category)})
    if _common_db.db_locked():raise ValueError("LOYA NG is locked. Unlock the app before using its tools.")
    group=exact_category(category,sub_category)
    try:plan=notes_api.delete_group_plan(group)
    except ValueError:raise _no_category(category,sub_category)
    visible=sum(1 for note_id in plan["note_ids"] for note in [_notes.note_by_id(note_id)] if note and not note.get("archived"))
    check("notes_group_delete",_delete_summary(plan,reason),force_ask=not plan["empty"])
    if _common_db.db_locked():raise ValueError("LOYA NG was locked while it waited, so nothing was deleted.")
    if _ai.tool_decision("notes_group_delete")=="deny":check("notes_group_delete",{"category":prompt_name(group)})
    notes_api.delete_group(group,"" if plan["empty"] else _notes.DELETE_GROUP_WORD,plan["token"])
    return {"ok":True,"category":group,"notes_in_recycle_bin":visible,"note":"The category was empty and is gone." if plan["empty"] else "The notes are in the Recycle Bin, where the operator can restore them with their category."}
def _text_html(text,resolver):
    lines=[line.strip() for line in str(text or "")[:20000].splitlines() if line.strip()]
    return "".join("<p>"+resolver.wiki_text(html.escape(line,quote=False))+"</p>" for line in lines)
def register(server,check):
    from Cores.Bridge import api as _api
    notes_api=_api.NotesAPI()
    @server.tool(description="Create an index note: a note with buttons that open other notes. "+INDEX_SOURCES+"The list is rebuilt from its rule every time the note opens, so new, renamed and deleted notes stay right. name is the name of the index note (left empty, LOYA picks Index: ...), intro is plain text above the list and may hold [[Note name]] links. category and sub_category say where the index goes: left empty, it goes into the listed category, or the one category all the listed notes share. Returns id, name, index (listed, notes, rules), placement and links: names in list_notes that match no note or several notes are listed there, never dropped. Needs Notes > Add and Notes > Read. "+_rules.ORGANIZE_SHORT)
    def notes_index_create(name: str="",list_category: str="",list_tag: str="",list_target: str="",list_notes: list|None=None,intro: str="",category: str="",sub_category: str="",tags: str|list="") -> dict:
        check("notes_index_create",{"name":name,"list_category":list_category,"list_tag":list_tag,"list_target":list_target,"list_notes":list_notes,"category":category,"sub_category":sub_category,"intro":intro})
        check("notes_list",{"index":name})
        resolver=new_resolver()
        request=IndexRequest(check,resolver)
        request.read(list_category,list_tag,list_target,list_notes)
        chosen=request.name(name)
        placement=request.place(category,sub_category)
        tag_text=", ".join(str(tag).strip() for tag in tags if str(tag).strip()) if isinstance(tags,list) else tags or ""
        saved=notes_api.save(None,chosen,placement["group"],_text_html(intro,resolver)+request.blocks(),[],tag_text)
        out={"id":saved["id"],"name":chosen,"action":saved["action"],"index":request.listed(saved["id"],chosen),"placement":_placement.record("note",int(saved["id"]),chosen,placement)}
        return with_links(out,resolver,saved["id"],chosen)
    @server.tool(description="Put an index (buttons that open other notes) at the END of an existing note, keeping everything in it. "+INDEX_SOURCES+"heading is an optional heading above the list. Returns index (listed, notes, rules) and links, as notes_index_create does. Needs Notes > Edit and Notes > Read.")
    def notes_index_add(note_id: int,list_category: str="",list_tag: str="",list_target: str="",list_notes: list|None=None,heading: str="") -> dict:
        check("notes_index_add",{"note_id":note_id,"list_category":list_category,"list_tag":list_tag,"list_target":list_target,"list_notes":list_notes,"heading":heading})
        check("notes_list",{"index":note_id})
        note=live_note(note_id)
        resolver=new_resolver()
        request=IndexRequest(check,resolver)
        request.read(list_category,list_tag,list_target,list_notes)
        title=" ".join(str(heading or "").split())[:200]
        saved=notes_api.append(note_id,("<h2>"+html.escape(title,quote=False)+"</h2>" if title else "")+request.blocks())
        return with_links({"id":saved["id"],"action":saved["action"],"index":request.listed(note["id"],note["note_name"])},resolver)
    @server.tool(description="Put note categories in an order. names lists categories of one level in the order you want, the ones you leave out follow after them. parent is the category above them (empty for the top level). Returns the new order. It is saved at once and shows when the Notes sidebar is in Manual order: manual_order and note in the result say whether it is, only the operator switches it on. Needs Notes > Edit and Notes > Read.")
    def notes_groups_reorder(names: list,parent: str="") -> dict:
        check("notes_groups_reorder",{"parent":parent,"names":names})
        check("notes_list",{"order_of":parent})
        return reorder_groups(notes_api,parent,names)
    @server.tool(description="Put the notes of one category in an order. note_ids lists notes of that category (category and sub_category, all empty for notes without a category) in the order you want, the ones you leave out follow after them. Returns the new order. It is saved at once and shows when the Notes sidebar is in Manual order: manual_order and note in the result say whether it is, only the operator switches it on. Needs Notes > Edit and Notes > Read.")
    def notes_reorder(note_ids: list,category: str="",sub_category: str="") -> dict:
        check("notes_reorder",{"category":category,"sub_category":sub_category,"note_ids":note_ids})
        check("notes_list",{"order_of":category})
        return reorder_notes(notes_api,note_ids,category,sub_category)
    @server.tool(description="Delete a whole note category (group) with every note and sub category in it. Only when the operator asked for exactly that, never to tidy up. category must be the exact name (any upper or lower case), sub_category narrows it to one sub category. An empty category is removed. A category that is not empty always waits for the approval of the operator, who sees the number of notes and the first names, even when Notes > Delete is set to Allow or was granted for the session; if the category changes while it waits, nothing is deleted. The notes go to the Recycle Bin. With sub categories switched off in the sidebar only the exact group goes. Explain in reason why. Needs Notes > Delete.")
    def notes_group_delete(category: str,sub_category: str="",reason: str="") -> dict:
        return delete_group(check,notes_api,category,sub_category,reason)
    return server
