import hashlib,hmac,json,os,secrets,threading,types
from Cores import common_db as _common_db
from Cores import doc_store as _doc_store
from Cores import settings_lock as _settings_lock
from Cores.Services import ai_elements as _ai_elements
from Cores.Services import commands_service as _commands
from Cores.Services import notes_service as _notes
DOC="ai_command_review.json"
OLD_KEY="ai_changed_marks"
WAITING_MAX=500
NOT_RECORDED="LOYA could not record that the operator has to review this command (Data/"+DOC+"), so nothing was saved. Try again, and tell the operator when it keeps happening."
_lock=threading.RLock()
_cleaned=set()
_waiting={}
def standalone_key(command_id):return f"c:{int(command_id)}"
def block_key(note_id,cid):return f"n:{int(note_id)}:{cid}"
def _path():return os.path.join(_common_db.data_dir(),DOC)
def _forget_old_key():
    path=os.path.join(_common_db.data_dir(),"settings.json")
    if path in _cleaned:return
    data=_settings_lock.read_json(path,{})
    if isinstance(data,dict) and OLD_KEY in data and not _settings_lock.update_json(path,lambda found:found.pop(OLD_KEY,None)):return
    _cleaned.add(path)
def _stored_text():
    path=_path()
    if _doc_store.active(path):
        row=_doc_store.get_raw(DOC)
        return row[0] if row else ""
    try:
        with open(path,encoding="utf-8") as handle:return handle.read()
    except FileNotFoundError:return ""
def _read():
    _forget_old_key()
    text=_stored_text()
    data=json.loads(text) if text else {"salt":secrets.token_hex(16),"rows":{},"ok":{}}
    if not isinstance(data,dict) or not isinstance(data.get("salt"),str) or len(data["salt"])<32 or not all(isinstance(data.get(name),dict) for name in ("rows","ok")) or not all(isinstance(value,list) for value in data["rows"].values()):raise ValueError(DOC+" cannot be read.")
    return data
def _change(work):
    with _lock:
        data=_read()
        before=json.dumps(data,sort_keys=True)
        work(data)
        if json.dumps(data,sort_keys=True)!=before and not _settings_lock.write_json(_path(),data):raise OSError(DOC+" was not written.")
def _clean(command):return _commands._clean_cmd(command).strip()
def _print(data,command):return hmac.new(data["salt"].encode("ascii"),_clean(command).encode("utf-8","surrogatepass"),hashlib.sha256).hexdigest()
def _cid(key):return key.split(":",2)[2] if key.startswith("n:") else ""
def _same_cid(first,second):return _cid(first)!="" and _cid(first)==_cid(second)
def remember(items):
    items=[(key,command) for key,command in items if key]
    if not items:return
    def put(data):
        for key,command in items:
            mark=_print(data,command)
            data["rows"][key]=[value for value in data["rows"].get(key,[]) if value!=mark]+[mark]
            for other in [other for other,value in data["ok"].items() if value==mark or other==key or _same_cid(other,key)]:data["ok"].pop(other)
    try:_change(put)
    except Exception:raise ValueError(NOT_RECORDED)
def flagged_keys():
    try:
        with _lock:return set(_read()["rows"])
    except Exception:raise ValueError(NOT_RECORDED)
def _current_texts(keys):
    out={}
    with _common_db.connection(_commands._db_path(),timeout=5) as con:
        for key in keys:
            if not key.startswith("c:"):continue
            row=con.execute("SELECT command FROM CommandsNotes WHERE id=?",(int(key[2:]),)).fetchone()
            if row:out[key]=_clean(row[0])
    for note_id in {int(key.split(":",2)[1]) for key in keys if key.startswith("n:")}:out.update({block_key(note_id,_ai_elements.cid_of(unit)):_clean(_ai_elements.command_of(unit)) for unit in note_units(note_id) if block_key(note_id,_ai_elements.cid_of(unit)) in keys})
    return out
def note_units(note_id):
    note=_notes.note_by_id(note_id)
    if not note:return []
    content=_notes.ensure_db_cards(_notes.upgrade_legacy_content(note["content"],note["note_name"]),_notes._load_note_commands(_notes._db_path(),note_id=note_id,note_name=note["note_name"]))
    return _ai_elements.stored_blocks(content)
def flagged_among(texts):
    try:
        with _lock:
            data=_read()
            if not data["rows"] or not texts:return set()
            marks={mark for value in data["rows"].values() for mark in value};current=set(_current_texts(data["rows"]).values())
            out=set()
            for key,command in texts.items():
                mark=_print(data,command)
                if key in data["rows"] or (data["ok"].get(key)!=mark and (mark in marks or _clean(command) in current or any(_same_cid(key,other) for other in data["rows"]))):out.add(key)
            return out
    except Exception:raise ValueError(NOT_RECORDED)
def keys_of(row):
    if row.get("src")=="CommandsNotes":return [standalone_key(row["id"])]
    if row.get("note_id") is None:return []
    wanted=_clean(row.get("command"))
    return list(dict.fromkeys(block_key(row["note_id"],_ai_elements.cid_of(unit)) for unit in note_units(int(row["note_id"])) if _clean(_ai_elements.command_of(unit))==wanted))
def needs_review(row):
    try:
        with _lock:
            data=_read()
            if not data["rows"]:return False
            keys=keys_of(row) if row.get("src") else []
            if any(key in data["rows"] for key in keys):return True
            mark=_print(data,row.get("command"))
            if any(data["ok"].get(key)==mark for key in keys):return False
            if any(mark in value for value in data["rows"].values()) or any(_same_cid(key,other) for key in keys for other in data["rows"]):return True
            return _clean(row.get("command")) in _current_texts(data["rows"]).values()
    except Exception:return True
def approved(keys,command):
    def drop(data):
        mark=_print(data,command);texts=_current_texts(data["rows"])
        for other in [other for other,value in data["rows"].items() if other in keys or mark in value or texts.get(other)==_clean(command)]:data["rows"].pop(other)
        for key in keys:
            data["ok"].pop(key,None)
            if any(_same_cid(key,other) for other in data["rows"]):data["ok"][key]=mark
    try:_change(drop)
    except Exception:pass
def waiting(request_id,row):
    with _lock:
        _waiting[request_id]=(keys_of(row),row.get("command"))
        while len(_waiting)>WAITING_MAX:_waiting.pop(next(iter(_waiting)))
def settle(requests):
    states={request.get("request_id"):request for request in requests}
    with _lock:
        for request_id,(keys,command) in list(_waiting.items()):
            request=states.get(request_id) or {}
            if request.get("state") in ("running","finished") and not request.get("auto"):approved(keys,command)
            if request.get("state") not in ("pending","approved"):_waiting.pop(request_id)
def _safe(work):
    try:return work()
    except Exception:return None
def _flagged_texts(note_ids):
    keys=_safe(flagged_keys) or set()
    out={}
    for note_id in {int(key.split(":",2)[1]) for key in keys if key.startswith("n:")} if note_ids is None else {int(note_id) for note_id in note_ids if str(note_id).isdigit()}:
        for unit in note_units(note_id):
            key=block_key(note_id,_ai_elements.cid_of(unit))
            if key in keys:out[key]=_ai_elements.command_of(unit)
    return out
def _after_update(call,command_id,*arguments,**fields):
    out=call(command_id,*arguments,**fields)
    key=standalone_key(command_id)
    if key in (_safe(flagged_keys) or ()):
        command=arguments[3] if len(arguments)>3 else fields.get("command","")
        approved([key],command)
    return out
def _after_notes(call,note_ids,*arguments,**fields):
    before=_safe(lambda:_flagged_texts(note_ids)) or {}
    out=call(*arguments,**fields)
    if before:
        after=_safe(lambda:_flagged_texts(note_ids)) or {}
        for key,command in after.items():
            if key in before and before[key]!=command:approved([key],command)
    return out
def watch_operator(bridge):
    def wrap(target,name,work):
        real=getattr(target,name)
        setattr(target,name,types.MethodType(lambda _self,*arguments,**fields:work(real,*arguments,**fields),target))
        getattr(target,name).__func__.__name__=name
    wrap(bridge.commands,"update",_after_update)
    wrap(bridge.commands,"update_linked",lambda real,*arguments,**fields:_after_notes(real,None,*arguments,**fields))
    wrap(bridge.notes,"save",lambda real,note_id=None,*arguments,**fields:_after_notes(real,[note_id],note_id,*arguments,**fields))
