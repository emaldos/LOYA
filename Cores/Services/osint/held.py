import json,re
from Cores.Services.osint import model as _model
REASONS=("personal","out_of_scope","low_confidence","conflict")
REASON_TEXT={"personal":"Personal data: not stored unless you keep it","out_of_scope":"Outside the profile's domains: not stored unless you keep it","low_confidence":"Weak result: not stored unless you keep it","conflict":"Would replace a value the profile already holds"}
HELD_MAX=5000
PAYLOAD_MAX=64*1024
LABEL_MAX=300
COLUMNS=("id","import_id","source","reason","kind","payload","created_at","expires_at")
_KIND_RX=re.compile(r"^[a-z_]{1,30}$")
def clean_item(item):
    if not isinstance(item,dict):return None
    reason=_model.text(item.get("reason"),40).lower()
    kind=_model.text(item.get("kind"),30).lower() or "value"
    if reason not in REASONS or not _KIND_RX.match(kind):return None
    batch=item.get("batch") if isinstance(item.get("batch"),dict) else {}
    payload={"label":_model.text(item.get("label"),LABEL_MAX),"type":_model.text(item.get("type"),30).lower(),"batch":{key:batch[key] for key in ("fields","records") if isinstance(batch.get(key),dict) and batch[key]}}
    if item.get("detail"):payload["detail"]=_model.text(item.get("detail"),LABEL_MAX)
    text=json.dumps(payload,ensure_ascii=False,separators=(",",":"))
    if len(text.encode("utf-8"))>PAYLOAD_MAX or not payload["label"]:return None
    return {"reason":reason,"kind":kind,"payload":text}
def _view(row,with_batch=False):
    item=dict(zip(COLUMNS,row))
    try:payload=json.loads(item["payload"])
    except (TypeError,ValueError):payload={}
    payload=payload if isinstance(payload,dict) else {}
    out={"id":int(item["id"]),"reason":item["reason"],"reason_text":REASON_TEXT.get(item["reason"],""),"kind":item["kind"],"type":payload.get("type",""),"label":payload.get("label",""),"detail":payload.get("detail",""),"source":item["source"],"import_id":item["import_id"],"created_at":item["created_at"],"expires_at":item["expires_at"],"keepable":bool(payload.get("batch"))}
    if with_batch:out["batch"]=payload.get("batch") if isinstance(payload.get("batch"),dict) else {}
    return out
def add_many(workspace_id,target_id,items,source="",import_id="",con=None):
    if con is None:
        with _model.connection() as own:return add_many(workspace_id,target_id,items,source,import_id,own)
    clean=[found for found in (clean_item(item) for item in items or []) if found is not None]
    room=HELD_MAX-int(con.execute("SELECT COUNT(*) FROM OsintHeld WHERE workspace_id=? AND target_id=?",(workspace_id,target_id)).fetchone()[0])
    kept=clean[:max(0,room)]
    stamp=_model.now();expires=_model.later(_model.settings()["held_days"])
    con.executemany("INSERT INTO OsintHeld(workspace_id,target_id,import_id,source,reason,kind,payload,created_at,expires_at) VALUES(?,?,?,?,?,?,?,?,?)",[(workspace_id,target_id,_model.text(import_id,40),_model.text(source,40),item["reason"],item["kind"],item["payload"],stamp,expires) for item in kept])
    return {"held":len(kept),"dropped":len(items or [])-len(kept)}
def list_for(workspace_id,target_id,con=None,with_batch=False):
    if con is None:
        if not _model.tables_ready():return []
        with _model.connection() as own:return list_for(workspace_id,target_id,own,with_batch)
    rows=con.execute("SELECT "+",".join(COLUMNS)+" FROM OsintHeld WHERE workspace_id=? AND target_id=? AND expires_at>? ORDER BY id",(workspace_id,target_id,_model.now())).fetchall()
    return [_view(row,with_batch) for row in rows]
def counts(workspace_id,target_id,con=None):
    if con is None:
        if not _model.tables_ready():return {"total":0,"by_reason":{}}
        with _model.connection() as own:return counts(workspace_id,target_id,own)
    by_reason={reason:int(number) for reason,number in con.execute("SELECT reason,COUNT(*) FROM OsintHeld WHERE workspace_id=? AND target_id=? AND expires_at>? GROUP BY reason",(workspace_id,target_id,_model.now())).fetchall()}
    return {"total":sum(by_reason.values()),"by_reason":by_reason}
def take(workspace_id,target_id,ids,con):
    found=[]
    for held_id in ids:
        row=con.execute("SELECT "+",".join(COLUMNS)+" FROM OsintHeld WHERE workspace_id=? AND target_id=? AND id=? AND expires_at>?",(workspace_id,target_id,int(held_id),_model.now())).fetchone()
        if row:found.append(_view(row,True))
    return found
def retype(workspace_id,target_id,held_id,type_name,batch,con):
    row=con.execute("SELECT payload FROM OsintHeld WHERE workspace_id=? AND target_id=? AND id=? AND expires_at>?",(workspace_id,target_id,int(held_id),_model.now())).fetchone()
    if not row:return False
    try:payload=json.loads(row[0])
    except (TypeError,ValueError):payload={}
    payload=payload if isinstance(payload,dict) else {}
    payload["type"]=_model.text(type_name,30).lower()
    payload["batch"]={key:batch[key] for key in ("fields","records") if isinstance(batch.get(key),dict) and batch[key]}
    text=json.dumps(payload,ensure_ascii=False,separators=(",",":"))
    if len(text.encode("utf-8"))>PAYLOAD_MAX or not payload["batch"]:raise ValueError("That item cannot change its type.")
    return con.execute("UPDATE OsintHeld SET payload=? WHERE workspace_id=? AND target_id=? AND id=?",(text,workspace_id,target_id,int(held_id))).rowcount>0
def drop(workspace_id,target_id,ids,con):
    removed=0
    for held_id in ids:removed+=con.execute("DELETE FROM OsintHeld WHERE workspace_id=? AND target_id=? AND id=?",(workspace_id,target_id,int(held_id))).rowcount
    return removed
def purge_expired(con=None):
    if con is None:
        if not _model.tables_ready():return 0
        with _model.connection() as own:return purge_expired(own)
    return con.execute("DELETE FROM OsintHeld WHERE expires_at<=?",(_model.now(),)).rowcount
def delete_target(workspace_id,target_id,con):return con.execute("DELETE FROM OsintHeld WHERE workspace_id=? AND target_id=?",(workspace_id,target_id)).rowcount
