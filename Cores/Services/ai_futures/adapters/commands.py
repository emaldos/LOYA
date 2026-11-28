import re
from Cores.Services.ai_futures.adapters import base as _base
COMMANDS_KEY="db:Commands"
LIBRARY_KEY="db:CommandsNotes"
COMMANDS_HISTORY_KEY="db:CommandsHistory"
LIBRARY_HISTORY_KEY="db:CommandsNotesHistory"
NOTES_KEY="db:Notes"
HISTORY_PARENTS={COMMANDS_HISTORY_KEY:COMMANDS_KEY,LIBRARY_HISTORY_KEY:LIBRARY_KEY}
PLACEHOLDER_PATTERN=re.compile(r"\{([A-Za-z][A-Za-z0-9_ .-]{0,60})\}")
def placeholders(command):return _base.unique_strings(PLACEHOLDER_PATTERN.findall(_base.text(command)))
def command_title(fields):
    first_line=next((line.strip() for line in _base.text(fields.get("command")).splitlines() if line.strip()),"")
    return _base.clip(fields.get("cmd_note_title"),300) or _base.clip(fields.get("description"),300) or _base.clip(first_line,200) or "Command"
def command_attributes(fields):
    attributes={"command":_base.text(fields.get("command"))}
    for name in ("command_type","noise_level","description","note_name"):
        value=_base.clip(fields.get(name),2000)
        if value:attributes[name]=value
    found=placeholders(fields.get("command"))
    if found:attributes["placeholders"]=found
    return attributes
class CommandsAdapter(_base.BaseAdapter):
    source_keys=(COMMANDS_KEY,)
    record_types=("command",)
    def records_for(self,key,context):
        for row in _base.read_table(context,key,skip=self.skip):
            context.check_cancelled()
            fields=self.project(key,row)
            if fields.get("id") is None:
                self.skip("missing_id");continue
            if not _base.text(fields.get("command")).strip():
                self.skip("empty_command");continue
            relationships=_base.Relationships()
            if fields.get("note_id") is not None and context.selected(NOTES_KEY):relationships.add("part_of",_base.record_key("note",NOTES_KEY,str(fields["note_id"])))
            yield self.emit("command",key,str(fields["id"]),fields,command_title(fields),_base.text(fields.get("command")),"text",category_path=_base.category_path(fields.get("category"),fields.get("sub_category")),tags=_base.split_tags(fields.get("tags")),relationships=relationships.items,attributes=command_attributes(fields),created_at=fields.get("created_at"),updated_at=fields.get("updated_at"))
class CommandLibraryAdapter(CommandsAdapter):
    source_keys=(LIBRARY_KEY,)
class CommandRevisionsAdapter(_base.BaseAdapter):
    source_keys=(COMMANDS_HISTORY_KEY,LIBRARY_HISTORY_KEY)
    record_types=("command_revision",)
    def records_for(self,key,context):
        parent=HISTORY_PARENTS[key]
        for row in _base.read_table(context,key,skip=self.skip):
            context.check_cancelled()
            fields=self.project(key,row)
            if fields.get("id") is None:
                self.skip("missing_id");continue
            relationships=_base.Relationships()
            if fields.get("cmd_id") is not None and context.selected(parent):relationships.add("revision_of",_base.record_key("command",parent,str(fields["cmd_id"])),action=_base.clip(fields.get("action"),40) or None)
            attributes=command_attributes(fields)
            if fields.get("action"):attributes["action"]=_base.clip(fields.get("action"),40)
            yield self.emit("command_revision",key,str(fields["id"]),fields,command_title(fields),_base.text(fields.get("command")),"text",category_path=_base.category_path(fields.get("category"),fields.get("sub_category")),tags=_base.split_tags(fields.get("tags")),relationships=relationships.items,attributes=attributes,updated_at=fields.get("action_at"))
