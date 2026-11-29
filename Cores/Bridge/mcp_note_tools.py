import html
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
def block_tags(tags):
    names=[name.strip() for name in str(tags or "").replace(";",",").split(",") if name.strip()]
    if len(names)>_rules.BLOCK_TAGS_MAX:raise ValueError(f"A command block takes at most {_rules.BLOCK_TAGS_MAX} tags, this one has {len(names)}. Keep the most useful ones.")
    return tags
def with_links(result,resolver,note_id=None,name=""):
    report=resolver.report()
    if note_id is not None and name:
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
    return server
