import base64,os
from Cores.Services.physical import kinds as _kinds
from Cores.Services.physical import model as _model
from Cores.Services.physical import store as _store
def _images():
    from Cores.Services.osint import images as _osint_images
    return _osint_images
def _keep_gps():
    try:
        from Cores.Services.osint import model as _osint_model
        return bool(_osint_model.settings()["keep_gps"])
    except Exception:return False
def _prepare(raw):return _images().prepare(raw,_keep_gps())
def _save_evidence(ready,name,title,project_uid):
    from Cores.Services import evidence_service as _evidence
    saved=_evidence.save_image(_images().clean_name(name),base64.b64encode(ready["stored"]).decode("ascii"),title,project_uid or "")
    return str(saved.get("uid") or "")
def photo_ref(uid):return "phys:"+uid
def _personal(item):
    data=item.get("data") or {}
    return _kinds.is_person(item["kind"],data.get("type","")) or bool(data.get("person_ref"))
def _write(con,item,owner,ready,evidence_uid):
    from Cores import db_driver as _db_driver
    ref=photo_ref(item["uid"])
    con.execute("INSERT INTO PhysicalThumbs(workspace_id,ref,map_uid,item_uid,mime,data,evidence_uid,created_at) VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(workspace_id,ref) DO UPDATE SET map_uid=excluded.map_uid,item_uid=excluded.item_uid,mime=excluded.mime,data=excluded.data,evidence_uid=excluded.evidence_uid,created_at=excluded.created_at",(_model.workspace(),ref,owner["uid"],item["uid"],ready["thumb_mime"],_db_driver.Binary(ready["thumb"]),evidence_uid,_model.now()))
    data=dict(item["data"]);data["photo"]=ref
    if evidence_uid:
        refs=[uid for uid in data.get("evidence_refs") or [] if uid!=evidence_uid]
        data["evidence_refs"]=(refs+[evidence_uid])[-_model.EVIDENCE_REFS_MAX:]
    con.execute("UPDATE PhysicalItems SET data_json=?,updated_at=? WHERE uid=?",(_model.dumps(data),_model.now(),item["uid"]))
    con.execute("UPDATE PhysicalMaps SET updated_at=? WHERE uid=?",(_model.now(),owner["uid"]))
    return ref
def attach(uid,raw,name="photo",by="operator",audit=True):
    _model.require_unlocked()
    item,_floor,owner=_store.item(uid)
    if _personal(item):
        gate=_store.Gate(owner)
        gate.authorize(owner["target_id"])
        if (item["data"].get("person_ref") or {}).get("target_id"):gate.authorize(item["data"]["person_ref"]["target_id"])
    ready=_prepare(raw)
    title="Physical map photo: "+_model.text(owner["name"],80)+" / "+_kinds.label(item["kind"],item["data"].get("type",""))
    evidence_uid=_save_evidence(ready,name,title,owner["project_uid"])
    with _model.connection() as con:
        current,_floor,owner=_store.item_row(con,uid)
        ref=_write(con,current,owner,ready,evidence_uid)
    if audit:_store.audit("physical_photo_attach",map=owner["uid"],item=item["uid"],kind=item["kind"],evidence=evidence_uid,personal="yes" if _personal(item) else "no",by=by)
    meta=ready["meta"]
    return {"ok":True,"thumbnail":_images().data_uri(ready["thumb_mime"],ready["thumb"]),"photo":ref,"evidence_uid":evidence_uid,"gps":{"found":bool(meta["has_gps"]),"kept":bool(meta["has_gps"]) and not ready["gps_removed"]}}
def remove(uid):
    _model.require_unlocked()
    with _model.connection() as con:
        item,_floor,owner=_store.item_row(con,uid)
        con.execute("DELETE FROM PhysicalThumbs WHERE workspace_id=? AND ref=?",(_model.workspace(),photo_ref(item["uid"])))
        data=dict(item["data"]);data.pop("photo",None)
        con.execute("UPDATE PhysicalItems SET data_json=?,updated_at=? WHERE uid=?",(_model.dumps(data),_model.now(),item["uid"]))
    return {"ok":True}
def thumbnail(ref,target_id=""):
    _model.require_unlocked()
    ref=str(ref if ref is not None else "").strip()
    if _model.PHOTO_RX.match(ref):
        with _model.connection() as con:row=con.execute("SELECT mime,data FROM PhysicalThumbs WHERE workspace_id=? AND ref=?",(_model.workspace(),ref)).fetchone()
        if not row or not row[1] or row[0] not in ("image/png","image/jpeg"):return {"data_uri":""}
        return {"data_uri":_images().data_uri(row[0],bytes(row[1]))}
    from Cores.Services.osint import model as _osint_model
    return _images().thumbnail(_model.workspace(),ref,_osint_model.clean_target_id(target_id) if target_id else "")
def read_staged(path):
    if os.path.getsize(path)>_images().IMAGE_MAX_BYTES:raise ValueError("The image is larger than 10 MB.")
    with open(path,"rb") as handle:return handle.read()
def background_set(uid,raw,name="floor plan"):
    _model.require_unlocked()
    with _model.connection() as con:floor,owner=_store.floor_row(con,uid)
    ready=_prepare(raw)
    evidence_uid=_save_evidence(ready,name,"Physical map floor plan: "+_model.text(owner["name"],80)+" / "+_model.text(floor["name"],60),owner["project_uid"])
    with _model.connection() as con:
        con.execute("UPDATE PhysicalFloors SET background_evidence=? WHERE uid=?",(evidence_uid,floor["uid"]))
        con.execute("UPDATE PhysicalMaps SET updated_at=? WHERE uid=?",(_model.now(),owner["uid"]))
    _store.audit("physical_photo_attach",map=owner["uid"],floor=floor["uid"],kind="floor_plan",evidence=evidence_uid)
    return {"ok":True,"data_uri":_images().data_uri(ready["mime"],ready["stored"])}
def background_clear(uid):
    _model.require_unlocked()
    with _model.connection() as con:
        floor,_owner=_store.floor_row(con,uid)
        con.execute("UPDATE PhysicalFloors SET background_evidence='' WHERE uid=?",(floor["uid"],))
    return {"ok":True,"data_uri":""}
def background_uri(evidence_uid):
    if not evidence_uid:return ""
    try:
        from Cores.Services import evidence_service as _evidence
        return _evidence.asset_data_url(evidence_uid) or ""
    except Exception:return ""
def background_get(uid):
    _model.require_unlocked()
    with _model.connection() as con:floor,_owner=_store.floor_row(con,uid)
    return {"data_uri":background_uri(floor["background_evidence"])}
