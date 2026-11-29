import unicodedata
from datetime import datetime,timezone
from Cores import common_db as _common_db
from Cores.Services import ai_element_review as _review
from Cores.Services import ai_elements as _elements_for_ai
from Cores.Services import commands_service as _commands
from Cores.Services import notes_service as _notes
SOURCES=("CommandsNotes","Commands")
CHANGED="The command changed meanwhile, so nothing was saved. Read it again."
NO_COMMAND="No such command. commands_list shows the id and the source of each one."
BLOCK_REFUSED="That is a command block in a note. Change it through the note (notes_update), its marks with command_elements_save; a block is deleted by editing the note."
TITLE_MAX=60
def _source(value):
    source=str(value or "").strip() or "CommandsNotes"
    if source not in SOURCES:raise ValueError("source is CommandsNotes (a standalone command) or Commands (a command block in a note), as commands_list returns it.")
    return source
def label(row):
    title="".join(char if unicodedata.category(char) not in ("Cc","Cf","Zl","Zp","Co","Cs") else " " for char in str(row.get("title") or row.get("cmd_note_title") or ""))
    title=" ".join(title.split()).replace('"',"'")
    return '"'+(title if len(title)<=TITLE_MAX else title[:TITLE_MAX-3]+"...")+'"'
def place(row):return "a standalone command" if row["src"]=="CommandsNotes" else "a command block in a note"
def pick(rows,command_id,source=""):
    wanted=str(command_id).strip()
    chosen=_source(source) if str(source or "").strip() else ""
    hits=[row for row in rows if str(row.get("id"))==wanted and row.get("src") in SOURCES and (not chosen or row["src"]==chosen)]
    if not hits:raise ValueError(NO_COMMAND)
    if len(hits)>1:raise ValueError(f"The id {wanted} belongs to {len(hits)} commands: "+" and ".join(f"{label(row)} ({place(row)}, source {row['src']})" for row in hits)+". Nothing was done. Pass source to say which one you mean.")
    return hits[0]
def live_command(command_id,source=""):
    _path,rows=_commands._load_cmds()
    row=pick(rows,command_id,source)
    return dict(row,command=_raw(row["src"],row["id"]))
def standalone_command(command_id,source=""):
    _path,rows=_commands._load_cmds(True)
    if str(source or "").strip() and _source(source)=="Commands":raise ValueError(BLOCK_REFUSED)
    live=[row for row in rows if not row.get("archived")]
    if str(source or "").strip():return next((row for row in rows if row["src"]=="CommandsNotes" and str(row["id"])==str(command_id).strip()),None)
    hits=[row for row in live if str(row["id"])==str(command_id).strip()]
    if hits and pick(live,command_id)["src"]=="Commands":raise ValueError(BLOCK_REFUSED)
    return hits[0] if hits else next((row for row in rows if row["src"]=="CommandsNotes" and str(row["id"])==str(command_id).strip()),None)
def stored_command(command_id):
    _path,rows=_commands._load_cmds(True)
    row=next((row for row in rows if row["src"]=="CommandsNotes" and str(row["id"])==str(command_id).strip()),None)
    return dict(row,command=_raw("CommandsNotes",row["id"])) if row else None
def _raw(source,command_id):
    with _common_db.connection(_commands._db_path(),timeout=5) as con:
        row=con.execute(f"SELECT command FROM {source} WHERE id=?",(int(command_id),)).fetchone()
    if row is None:raise ValueError(NO_COMMAND)
    return row[0] or ""
def raw_fields(command_id):
    with _common_db.connection(_commands._db_path(),timeout=5) as con:
        row=con.execute("SELECT note_name,category,sub_category,tags,description,command_type,noise_level FROM CommandsNotes WHERE id=?",(int(command_id),)).fetchone()
    if row is None:raise ValueError(NO_COMMAND)
    return dict(zip(("note_name","category","sub_category","tags","description","command_type","noise_level"),[value or "" for value in row]))
def save_standalone(commands_api,command_id,after):
    fields=raw_fields(command_id)
    return commands_api.update(command_id,fields["note_name"] or "Unlinked",fields["category"] or "Uncategorized",fields["sub_category"] or "General",after,fields["tags"],fields["description"],fields["command_type"] or "other",fields["noise_level"] or "normal")
def _live_linked(dbp,row):
    item={"cmd_note_title":row["cmd_note_title"],"category":_empty(row["category"],"Uncategorized"),"sub_category":_empty(row["sub"],"General"),"description":row["description"],"tags":row["tags"],"command":row["command"],"id":row["id"]}
    with _common_db.connection(dbp,timeout=5) as con:
        stored=con.execute("SELECT cmd_note_title,category,sub_category,description,tags,command FROM Commands WHERE id=?",(int(row["id"]),)).fetchone()
        hidden={int(found[0]) for found in con.execute("SELECT id FROM Commands WHERE archived_at IS NOT NULL AND archived_at<>''").fetchall()}
        hidden_notes={int(found[0]) for found in con.execute("SELECT id FROM Notes WHERE archived_at IS NOT NULL AND archived_at<>''").fetchall()}
    if stored:item.update(zip(("cmd_note_title","category","sub_category","description","tags","command"),[value or "" for value in stored]))
    rows=[found for found in _commands._linked_command_rows(dbp,item) if int(found["id"]) not in hidden and found.get("note_id") not in hidden_notes]
    return item,rows
def _empty(value,default):return "" if value==default else value
def block_change(row,after):
    dbp=_commands._db_path()
    old,linked=_live_linked(dbp,row)
    if not linked:raise ValueError(NO_COMMAND)
    new=dict(_commands._cmd_norm_data(old),command=after.rstrip())
    notes=[]
    for note_id in sorted({int(found["note_id"]) for found in linked if found.get("note_id") is not None}):
        note=_notes.note_by_id(note_id,dbp)
        if not note or note.get("archived"):raise ValueError("The note of this command block was not found, so nothing was saved.")
        content=_notes.ensure_db_cards(_notes.upgrade_legacy_content(note["content"],note["note_name"]),_notes._load_note_commands(dbp,note_id=note_id,note_name=note["note_name"]))
        changed=_commands._rewrite_card_tokens(content,old,new)
        if changed==content:raise ValueError(f"The note {label({'title':note['note_name']})} holds this command, but the block was not found in its text, so nothing was saved. Change it through the note (notes_update).")
        notes.append({"id":note_id,"name":note["note_name"],"group":note["group_name"],"before":note["content"],"after":changed})
    if not notes:raise ValueError("The note of this command block was not found, so nothing was saved.")
    return {"old":old,"new":new,"ids":sorted(int(found["id"]) for found in linked),"command":row["command"],"notes":notes}
def block_keys(change):
    wanted=_commands._clean_cmd(change["new"]["command"])
    keys=[_review.block_key(note["id"],_elements_for_ai.cid_of(unit)) for note in change["notes"] for unit in _elements_for_ai.stored_blocks(note["after"]) if _commands._clean_cmd(_elements_for_ai.command_of(unit))==wanted]
    if {int(key.split(":")[1]) for key in keys}!={note["id"] for note in change["notes"]}:raise ValueError(_review.NOT_RECORDED)
    return keys
def save_block(change):
    dbp=_commands._db_path()
    new=change["new"]
    _review.remember([(key,new["command"]) for key in block_keys(change)])
    now=datetime.now(timezone.utc).isoformat()
    with _common_db.connection(dbp,timeout=5) as con:
        _commands._ensure_schema(con)
        con.commit();con.execute("BEGIN IMMEDIATE")
        cur=con.cursor()
        ids=change["ids"]
        marks=",".join("?" for _id in ids)
        found_rows=cur.execute(f"SELECT id,note_id,note_name,cmd_note_title,category,sub_category,description,tags,command FROM Commands WHERE id IN ({marks}) ORDER BY id",ids).fetchall()
        if [int(found[0]) for found in found_rows]!=ids or any(_commands._clean_cmd(found[8])!=_commands._clean_cmd(change["command"]) for found in found_rows):raise ValueError(CHANGED)
        for found in found_rows:_commands._insert_cmd_history(cur,*found,"update",now)
        cur.execute(f"UPDATE Commands SET command=?,updated_at=? WHERE id IN ({marks})",(new["command"],now,*ids))
        for note in change["notes"]:
            stored=cur.execute("SELECT note_name,group_name,content FROM Notes WHERE id=? AND (archived_at IS NULL OR archived_at='')",(note["id"],)).fetchone()
            if not stored or (stored[2] or "")!=note["before"]:raise ValueError(CHANGED)
            last=cur.execute("SELECT content FROM NotesHistory WHERE note_id=? ORDER BY id DESC LIMIT 1",(note["id"],)).fetchone()
            if not last or (last[0] or "")!=note["before"]:_notes._insert_note_history(cur,note["id"],stored[0],stored[1],note["before"],"update",now)
            cur.execute("UPDATE Notes SET content=?,updated_at=? WHERE id=?",(note["after"],now,note["id"]))
            _notes._insert_note_history(cur,note["id"],stored[0],stored[1],note["after"],"update",now)
            _notes._prune_note_history(cur,note["id"])
    from Cores.Services import targets_service as _targets
    _targets.auto_add_target_values()
    return [{"id":note["id"],"name":note["name"]} for note in change["notes"]]
def note_of(row):
    note=_notes.note_by_id(row["note_id"]) if row.get("note_id") is not None else None
    return None if note and note.get("archived") else note
