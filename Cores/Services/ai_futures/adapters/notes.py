import base64,html,json,re
from Cores.Services import attack_index as _attack_index
from Cores.Services import notes_service as _notes_service
from Cores.Services.ai_futures import registry as _registry
from Cores.Services.ai_futures.adapters import base as _base
NOTES_KEY="db:Notes"
NOTE_TARGETS_KEY="db:NoteTargets"
NOTES_HISTORY_KEY="db:NotesHistory"
TEMPLATES_KEY="doc:notes_templates.json"
TEMPLATES_FILE="notes_templates.json"
COMMANDS_KEY="db:Commands"
NOTE_LINK_PATTERN=re.compile(r"notelink:([A-Za-z0-9_-]+)")
WIKI_LINK_PATTERN=re.compile(r"\[\[([^\[\]|\r\n]{1,300})(?:\|[^\[\]\r\n]{0,300})?\]\]")
LEGACY_REFERENCE_PATTERN=re.compile(r"-Notename-([^\r\n<>-]+)-",re.I)
INDEX_BLOCK_PATTERN=re.compile(r'<div\b(?=[^>]*\bclass="(?:[^"]*\s)?note-index(?:\s[^"]*)?")[^>]*>.*?</div>',re.I|re.S)
INDEX_RULE_PATTERN=re.compile(r'\bdata-rule="([^"]*)"',re.I)
def folded(value):return " ".join(_base.text(value).split()).lower()
def decode_link(token):
    token=_base.text(token).strip()
    try:data=json.loads(base64.urlsafe_b64decode(token+"="*((4-len(token)%4)%4)).decode("utf-8"))
    except (ValueError,UnicodeDecodeError):return {}
    return data if isinstance(data,dict) else {}
def note_record_id(note_id):return _base.record_key("note",NOTES_KEY,str(note_id))
class NoteIndex:
    def __init__(self,notes):
        self.by_id={};self.by_name={}
        for note in notes:
            try:note_id=int(note.get("id"))
            except (TypeError,ValueError):continue
            self.by_id[note_id]=note
            self.by_name.setdefault(folded(note.get("note_name")),note_id)
    def resolve(self,note_id=None,note_name=""):
        try:
            if note_id is not None and int(note_id) in self.by_id:return int(note_id)
        except (TypeError,ValueError):pass
        return self.by_name.get(folded(note_name)) if folded(note_name) else None
    def linked(self,content):
        content=_base.text(content);found=[]
        for token in NOTE_LINK_PATTERN.findall(content):
            data=decode_link(token)
            found.append(self.resolve(data.get("note_id"),data.get("note_name") or data.get("note") or ""))
        plain=html.unescape(re.sub(r"<[^>]+>"," ",content))
        found+=[self.resolve(None,name) for name in WIKI_LINK_PATTERN.findall(plain)]
        found+=[self.resolve(None,name) for name in LEGACY_REFERENCE_PATTERN.findall(plain)]
        return [note_id for note_id in found if note_id is not None]
    def covered(self,rule,self_id,links_by_target):
        pool=[note_id for note_id in self.by_id if note_id!=self_id]
        if rule["kind"]=="notes":return [note_id for note_id in rule["ids"] if note_id in self.by_id and note_id!=self_id]
        if rule["kind"]=="group":
            wanted=folded(rule["value"])
            hits=[note_id for note_id in pool if folded(self.by_id[note_id].get("group_name"))==wanted or (wanted and folded(self.by_id[note_id].get("group_name")).startswith(wanted+"/"))]
        elif rule["kind"]=="tag":hits=[note_id for note_id in pool if folded(rule["value"]) in [tag.lower() for tag in _base.split_tags(self.by_id[note_id].get("tags"))]]
        else:hits=[note_id for note_id in links_by_target.get((rule["profile_id"],rule["target_id"]),[]) if note_id in self.by_id and note_id!=self_id]
        return sorted(set(hits),key=lambda note_id:(folded(self.by_id[note_id].get("note_name")),note_id))
def clean_content(content,context):
    rules=[]
    def replace(match):
        block=match.group(0)
        found=INDEX_RULE_PATTERN.search(block[:block.find(">")+1])
        rule=_notes_service.parse_index_rule(found.group(1)) if found else None
        if rule is None:return '<div class="note-index" data-rule=""></div>'
        if rule["kind"]=="target":
            pseudonym=_base.target_pseudonym(context,rule["profile_id"],rule["target_id"])
            rules.append(dict(rule,pseudonym=pseudonym))
            return '<div class="note-index" data-rule="'+html.escape("target:"+(pseudonym or ""))+'"></div>'
        rules.append(rule)
        return '<div class="note-index" data-rule="'+html.escape(_notes_service.index_rule_text(rule))+'"></div>'
    content=_base.text(content)
    if "note-index" not in content:return content,rules
    return INDEX_BLOCK_PATTERN.sub(replace,content),rules
def knowledge_links(relationships,references,content):
    plain=html.unescape(re.sub(r"<[^>]+>"," ",_base.text(content)))
    for cve in _base.cve_ids(plain):
        target=_base.entity("cve",cve)
        relationships.add("references_cve",target);references.add_kind("cve",cve,url="https://www.cve.org/CVERecord?id="+cve)
    known=_attack_index.load()["by_id"]
    for technique_id in _base.unique_strings(_base.ATTACK_PATTERN.findall(plain)):
        technique=known.get(technique_id)
        if not technique:continue
        relationships.add("maps_to_attack",_base.entity("attack",technique_id),tactics=list(technique.get("tactics") or []))
        references.add_kind("attack",technique_id,url=technique.get("url"),title=technique.get("name"))
class NotesAdapter(_base.BaseAdapter):
    source_keys=(NOTES_KEY,NOTE_TARGETS_KEY)
    record_types=("note",)
    def records_for(self,key,context):
        notes=[]
        for row in _base.read_table(context,key,skip=self.skip):
            fields=self.project(key,row)
            if fields.get("id") is not None:notes.append(fields)
        index=NoteIndex(notes)
        targets_by_note={};notes_by_target={}
        if context.selected(NOTE_TARGETS_KEY):
            for row in _base.read_table(context,NOTE_TARGETS_KEY):
                link=self.project(NOTE_TARGETS_KEY,row);inputs=self.pseudonym_inputs(NOTE_TARGETS_KEY,row)
                try:note_id=int(link.get("note_id"))
                except (TypeError,ValueError):continue
                pair=(_base.text(inputs.get("profile_id")).strip(),_base.text(inputs.get("target_id")).strip())
                targets_by_note.setdefault(note_id,[]).append(pair);notes_by_target.setdefault(pair,[]).append(note_id)
        commands_by_note={}
        if context.selected(COMMANDS_KEY) and _registry.is_readable(COMMANDS_KEY,context.include_review):
            for row in _base.read_table(context,COMMANDS_KEY):
                fields=self.project(COMMANDS_KEY,row)
                try:commands_by_note.setdefault(int(fields.get("note_id")),[]).append(fields.get("id"))
                except (TypeError,ValueError):continue
        for fields in notes:
            context.check_cancelled()
            yield self.note_record(key,fields,index,targets_by_note,notes_by_target,commands_by_note,context)
    def note_record(self,key,fields,index,targets_by_note,notes_by_target,commands_by_note,context):
        note_id=int(fields["id"])
        content,rules=clean_content(fields.get("content"),context)
        relationships=_base.Relationships();references=_base.References()
        for linked in index.linked(fields.get("content")):
            if linked!=note_id:relationships.add("links_to",note_record_id(linked))
        for rule in rules:
            attributes={"rule":rule["kind"]}
            if rule["kind"] in ("group","tag"):attributes["value"]=rule["value"]
            if rule["kind"]=="target":attributes["target_entity"]=rule.get("pseudonym")
            for covered in index.covered(rule,note_id,notes_by_target):relationships.add("indexes",note_record_id(covered),**attributes)
        for profile_id,target_id in targets_by_note.get(note_id,[]):relationships.add("tied_to_target",_base.target_pseudonym(context,profile_id,target_id))
        for position,command_id in enumerate(commands_by_note.get(note_id,[])):relationships.add("uses_command",_base.record_key("command",COMMANDS_KEY,str(command_id)),position=position)
        knowledge_links(relationships,references,content)
        attributes={"index_note":True} if rules else {}
        return self.emit("note",key,str(note_id),fields,fields.get("note_name"),content,"html",category_path=_base.category_path(fields.get("group_name")),tags=_base.split_tags(fields.get("tags")),references=references.items,relationships=relationships.items,attributes=attributes,created_at=fields.get("created_at"),updated_at=fields.get("updated_at"))
class NoteRevisionsAdapter(_base.BaseAdapter):
    source_keys=(NOTES_HISTORY_KEY,)
    record_types=("note_revision",)
    def records_for(self,key,context):
        for row in _base.read_table(context,key,skip=self.skip):
            context.check_cancelled()
            fields=self.project(key,row)
            if fields.get("id") is None:
                self.skip("missing_id");continue
            content,_rules=clean_content(fields.get("content"),context)
            relationships=_base.Relationships()
            if fields.get("note_id") is not None and context.selected(NOTES_KEY):relationships.add("revision_of",note_record_id(fields["note_id"]),action=_base.clip(fields.get("action"),40) or None)
            yield self.emit("note_revision",key,str(fields["id"]),fields,fields.get("note_name"),content,"html",category_path=_base.category_path(fields.get("group_name")),relationships=relationships.items,attributes={"action":_base.clip(fields.get("action"),40)} if fields.get("action") else {},updated_at=fields.get("action_at"))
class NoteTemplatesAdapter(_base.BaseAdapter):
    source_keys=(TEMPLATES_KEY,)
    record_types=("note_template",)
    def count_records(self,context):
        self.check_access(context)
        items=_base.read_doc(context,TEMPLATES_KEY,TEMPLATES_FILE) if context.selected(TEMPLATES_KEY) else []
        return len(items) if isinstance(items,list) else 0
    def records_for(self,key,context):
        items=_base.read_doc(context,key,TEMPLATES_FILE)
        for position,item in enumerate(items if isinstance(items,list) else []):
            context.check_cancelled()
            fields=self.project(key,item)
            if not fields:
                self.skip("malformed_row");continue
            content,_rules=clean_content(fields.get("content_html"),context)
            yield self.emit("note_template",key,_base.text(fields.get("id")).strip() or "position:"+str(position),fields,fields.get("name") or "Note template",content,"html")
