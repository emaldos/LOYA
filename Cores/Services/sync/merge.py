import copy,json
from Cores.Services.sync import crypto as _crypto
APPLY="apply"
SAME="same"
CONFLICT="conflict"
KEEP="keep"
FORCE_EXPORT="!"
MASK="******"
FLAT_KINDS=("project","task","event","time","element","loot","link")
SECRET_FIELDS={"loot":("secret",)}
def record_hash(kind,data):return "" if data is None else _crypto.digest({"kind":kind,"data":data})
def decide(state,current_hash,op,own_device,remote_device):
    state=state or {}
    base=state.get("base_hash","")
    if current_hash==op["hash"]:return SAME
    seen=op.get("seen") or []
    descends=op["base_hash"]==base or bool(base and base in seen)
    changed=current_hash!=state.get("local_hash","")
    remote_hash=state.get("remote_hash","")
    if not changed and remote_hash and remote_hash==op["hash"] and base and base in seen:return APPLY if str(remote_device)<str(own_device) else KEEP
    if not changed and descends:return APPLY
    return CONFLICT
def export_op(record,state,current_hash):
    state=state or {}
    if state.get("local_hash")!=FORCE_EXPORT and current_hash==state.get("local_hash",""):return None
    seen=[state["remote_hash"]] if state.get("remote_hash") else []
    return {"kind":record["kind"],"uid":record["uid"],"op":"upsert","hash":current_hash,"base_hash":state.get("base_hash",""),"seen":seen,"data":record["data"]}
def delete_op(kind,uid,state):return {"kind":kind,"uid":uid,"op":"delete","hash":"","base_hash":(state or {}).get("base_hash",""),"seen":[],"data":None}
def _plain(value):
    if value is None:return ""
    if isinstance(value,bool):return "yes" if value else "no"
    if isinstance(value,(dict,list)):text=json.dumps(value,ensure_ascii=False,sort_keys=True)
    else:text=str(value)
    return text if len(text)<=400 else text[:397]+"..."
def _secret_field(kind,field,data):
    if field in SECRET_FIELDS.get(kind,()):return True
    return kind=="element" and field=="value" and bool((data or {}).get("secret"))
def field_diff(kind,local,remote):
    local=local if isinstance(local,dict) else {}
    remote=remote if isinstance(remote,dict) else {}
    rows=[]
    for field in sorted(set(local)|set(remote)):
        if local.get(field)==remote.get(field):continue
        secret=_secret_field(kind,field,local) or _secret_field(kind,field,remote)
        rows.append({"field":field,"local":MASK if secret and local.get(field) else _plain(local.get(field)),"remote":MASK if secret and remote.get(field) else _plain(remote.get(field)),"secret":secret})
    return rows
def pick_fields(local,remote,picks):
    local=local if isinstance(local,dict) else {}
    remote=remote if isinstance(remote,dict) else {}
    picks=picks if isinstance(picks,dict) else {}
    out=copy.deepcopy(local)
    for field in set(local)|set(remote):
        if str(picks.get(field) or "").lower() in ("theirs","remote"):
            if field in remote:out[field]=copy.deepcopy(remote[field])
            else:out.pop(field,None)
    return out
def _entries(stored):
    if isinstance(stored,list):return [item for item in stored if isinstance(item,dict)]
    if isinstance(stored,dict):return [stored]
    return []
def _values(stored):return sorted({_plain(entry.get("value")) for entry in _entries(stored) if not entry.get("masked")})
def _record_title(record,section):
    fields=(record or {}).get("fields") or {}
    for key in [section.get("title_field")]+list(section.get("match_fields") or []):
        if key and _values(fields.get(key)):return ", ".join(_values(fields.get(key)))
    return str((record or {}).get("id") or "record")
def profile_preview(local,remote,is_secret=None,catalog=None):
    local=(local or {}).get("profile") or {}
    remote=(remote or {}).get("profile") or {}
    is_secret=is_secret or (lambda name:False)
    rows=[]
    def add(area,label,mine,theirs,secret=False):
        mine_set=set(mine);theirs_set=set(theirs)
        if mine_set==theirs_set:return
        merged=sorted(mine_set|theirs_set)
        if secret:rows.append({"area":area,"label":label,"local":[MASK]*len(mine),"remote":[MASK]*len(theirs),"merged":[MASK]*len(merged),"secret":True})
        else:rows.append({"area":area,"label":label,"local":sorted(mine_set),"remote":sorted(theirs_set),"merged":merged,"secret":False})
    field_label=(lambda path:((catalog.field(path) or {}).get("label") or path)) if catalog else (lambda path:path)
    for path in sorted(set(local.get("fields") or {})|set(remote.get("fields") or {})):add("Fields",field_label(path),_values((local.get("fields") or {}).get(path)),_values((remote.get("fields") or {}).get(path)))
    for section_id in sorted(set(local.get("records") or {})|set(remote.get("records") or {})):
        section=(catalog.section(section_id) if catalog else None) or {}
        label=section.get("title") or section_id
        add("Records",label,[_record_title(record,section) for record in (local.get("records") or {}).get(section_id) or [] if isinstance(record,dict)],[_record_title(record,section) for record in (remote.get("records") or {}).get(section_id) or [] if isinstance(record,dict)])
    port=lambda entry:"%s/%s %s"%(entry.get("port"),entry.get("protocol") or "tcp",entry.get("service") or "")
    add("Ports","Ports",[port(entry).strip() for entry in local.get("ports") or [] if isinstance(entry,dict)],[port(entry).strip() for entry in remote.get("ports") or [] if isinstance(entry,dict)])
    for name in sorted(set(local.get("element_values") or {})|set(remote.get("element_values") or {}),key=str.lower):add("Elements",name,_values((local.get("element_values") or {}).get(name)),_values((remote.get("element_values") or {}).get(name)),bool(is_secret(name)))
    return rows
def profile_header_diff(local,remote):
    local=local or {};remote=remote or {}
    return [{"field":key,"local":_plain(local.get(key)),"remote":_plain(remote.get(key)),"secret":False} for key in ("name","kind","engagement_status") if local.get(key)!=remote.get(key)]
def summary(kind,data):
    data=data if isinstance(data,dict) else {}
    if not data:return "Deleted"
    if kind in ("project","profile","note"):return _plain(data.get("name"))
    if kind=="report":return _plain(data.get("title"))
    if kind=="task":return _plain(data.get("title"))
    if kind=="event":return _plain(data.get("title"))
    if kind=="link":return _plain(data.get("label") or data.get("ref_uid"))
    if kind=="time":return "%s to %s"%(_plain(data.get("started_at"))[:16],_plain(data.get("ended_at"))[:16])
    if kind=="element":return _plain(data.get("element_name"))
    if kind=="loot":return _plain(data.get("username")) or _plain(data.get("kind"))
    return kind
