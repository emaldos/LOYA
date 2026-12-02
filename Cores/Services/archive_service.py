import os
from datetime import datetime,timezone,timedelta
from Cores import common_db as _common_db
from Cores import doc_store as _doc_store
from Cores import settings_lock as _settings_lock
from Cores import target_profiles as _profiles
AREAS=("notes","commands","reports","chains","targets","profiles","projects")
AREA_LABELS={"notes":"Note","commands":"Command","reports":"Report","chains":"Chain","targets":"Target","profiles":"Profile","projects":"Project"}
SQL_AREAS={"notes":("Notes",),"reports":("Reports",),"chains":("Playbooks","ChainGraphs"),"projects":("Projects",)}
COMMAND_TABLES=("Commands","CommandsNotes")
REASONS=("manual","suggested")
SUGGEST_DAYS_DEFAULT=90
SUGGEST_DAYS_MIN=7
SUGGEST_DAYS_MAX=3650
SUGGEST_LIMIT=50
DISMISSED_MAX=500
TOUCH_INTERVAL_SECONDS=60
ACTIVE_SQL="(archived_at IS NULL OR archived_at='')"
ACTIVE_LINKED_SQL="(archived_at IS NULL OR archived_at='') AND (note_id IS NULL OR note_id NOT IN (SELECT id FROM Notes WHERE archived_at IS NOT NULL AND archived_at<>''))"
def _now():return datetime.now(timezone.utc).isoformat()
def _norm(value):return str(value if value is not None else "").strip()
def _area(area):
    value=_norm(area).lower()
    if value not in AREAS:raise ValueError("Unknown archive area. Use notes, commands, reports, chains, targets, profiles or projects.")
    return value
def _reason(reason):
    value=_norm(reason).lower()
    return value if value in REASONS else "manual"
def _int_id(value):
    if isinstance(value,bool):raise ValueError("Invalid item id.")
    try:return int(value)
    except (TypeError,ValueError):raise ValueError("Invalid item id.")
def _items(items):
    if items is None:return []
    if isinstance(items,(list,tuple,set)):return list(items)
    return [items]
def command_ref(item):
    if isinstance(item,dict):
        source=_norm(item.get("src")) or "CommandsNotes"
        identifier=item.get("id")
    else:
        text=_norm(item)
        source,_,rest=text.partition(":")
        if rest:identifier=rest
        else:source,identifier="CommandsNotes",text
    if source not in COMMAND_TABLES:raise ValueError("Unknown command source.")
    return source,_int_id(identifier)
def _profile_id(profile_id=None):return _norm(profile_id) or _profiles.active_profile_id()
def _parse(text):
    value=_norm(text)
    if not value:return None
    try:
        moment=datetime.fromisoformat(value.replace("Z","+00:00"))
        return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)
    except Exception:return None
def _connection():return _common_db.connection(_common_db.db_path(),timeout=5)
def _ensure(con):_common_db.ensure_schema(con)
def is_archived_row(row):return bool(_norm((row or {}).get("archived_at")))
def archived_ids(area):
    area=_area(area)
    with _connection() as con:
        _ensure(con)
        if area=="commands":return {(table,int(row[0])) for table in COMMAND_TABLES for row in con.execute(f"SELECT id FROM {table} WHERE archived_at IS NOT NULL AND archived_at<>''").fetchall()}
        if area in SQL_AREAS:return {int(row[0]) for row in con.execute(f"SELECT id FROM {SQL_AREAS[area][0]} WHERE archived_at IS NOT NULL AND archived_at<>''").fetchall()}
    if area=="targets":return {target["id"] for target in _read_targets(_profile_id()) if is_archived_row(target)}
    return {profile["id"] for profile in _profiles.list_profiles() if is_archived_row(profile)}
def archived_note_ids():
    with _connection() as con:
        _ensure(con)
        return {int(row[0]) for row in con.execute("SELECT id FROM Notes WHERE archived_at IS NOT NULL AND archived_at<>''").fetchall()}
def _set_sql(cur,table,key_column,identifier,archived_at,reason):
    if archived_at:cur.execute(f"UPDATE {table} SET archived_at=?,archived_reason=? WHERE {key_column}=? AND (archived_at IS NULL OR archived_at='')",(archived_at,reason,identifier))
    else:cur.execute(f"UPDATE {table} SET archived_at=NULL,archived_reason=NULL WHERE {key_column}=? AND archived_at IS NOT NULL",(identifier,))
    return cur.rowcount>0
def _semantic(area,keys,archived):
    try:
        from Cores.Services import semantic_search_service as _semantic_svc
        from Cores.Services import notes_service as _notes_svc
        for key in keys:
            if area=="notes":
                if archived:_semantic_svc.remove_note(key)
                else:
                    note=_notes_svc.note_by_id(key)
                    if note:_semantic_svc.index_note(key,note["note_name"],_notes_svc._strip_html(note["content"]))
            elif area=="commands" and key[0]=="CommandsNotes":
                if archived:_semantic_svc.remove_command(key[1])
                else:
                    with _connection() as con:row=con.execute("SELECT note_name,category,sub_category,command,description,tags FROM CommandsNotes WHERE id=?",(key[1],)).fetchone()
                    if row:_semantic_svc.index_command(key[1],row[0] or "",f"{row[1] or ''} / {row[2] or ''}: {row[3] or ''}\n{row[4] or ''}\ntags: {row[5] or ''}")
    except Exception:
        pass
    try:
        from Cores.Services import ai_index_service as _ai_index
        _ai_index.invalidate()
    except Exception:
        pass
def _sql_change(area,items,archived_at,reason):
    changed=[]
    with _connection() as con:
        _ensure(con)
        cur=con.cursor()
        for item in _items(items):
            if area=="commands":
                table,identifier=command_ref(item)
                if _set_sql(cur,table,"id",identifier,archived_at,reason):changed.append((table,identifier))
                continue
            identifier=_int_id(item)
            tables=SQL_AREAS[area]
            if _set_sql(cur,tables[0],"id",identifier,archived_at,reason):changed.append(identifier)
            if len(tables)>1:_set_sql(cur,tables[1],"playbook_id",identifier,archived_at,reason)
    return changed
def _targets_path(profile_id):return _profiles.profile_targets_json_path(profile_id)
def _read_targets(profile_id):
    data=_doc_store.read_json(_targets_path(profile_id),[])
    return [target for target in data if isinstance(target,dict) and _norm(target.get("id"))] if isinstance(data,list) else []
def _change_targets(profile_id,items,archived_at,reason):
    from Cores.Services import targets_service as _targets_svc
    wanted={_norm(item) for item in _items(items) if _norm(item)}
    if not wanted:return []
    store=_targets_svc.Store(profile_id)
    changed=[]
    for target in store.targets:
        if target.get("id") not in wanted:continue
        if archived_at and not is_archived_row(target):
            target["archived"]=True;target["archived_at"]=archived_at;target["archived_reason"]=reason;target["status"]="not_used";changed.append(target["id"])
        elif not archived_at and is_archived_row(target):
            for key in ("archived","archived_at","archived_reason"):target.pop(key,None)
            changed.append(target["id"])
    if changed and not store.save_targets():raise ValueError("Could not save the targets.")
    return changed
def _change_profiles(items,archived_at,reason):
    wanted={_norm(item) for item in _items(items) if _norm(item)}
    profiles=_profiles.list_profiles()
    changed=[]
    for profile in profiles:
        if profile.get("id") not in wanted:continue
        if archived_at:
            if profile.get("id")==_profiles.DEFAULT_PROFILE_ID:raise ValueError("The Default profile cannot be archived.")
            if profile.get("active"):raise ValueError("Switch to another profile before you archive this one.")
            if is_archived_row(profile):continue
            profile["archived"]=True;profile["archived_at"]=archived_at;profile["archived_reason"]=reason;changed.append(profile["id"])
        elif is_archived_row(profile):
            for key in ("archived","archived_at","archived_reason"):profile.pop(key,None)
            changed.append(profile["id"])
    if changed and not _profiles._write_json(_profiles._profiles_index_path(),profiles):raise ValueError("Could not save the profiles.")
    return changed
def target_ties(target_id,profile_id=None):
    profile_id=_profile_id(profile_id);target_id=_norm(target_id)
    with _connection() as con:
        _ensure(con)
        notes=[{"id":int(row[0]),"title":row[1] or "","archived":bool(_norm(row[2]))} for row in con.execute("SELECT n.id,n.note_name,n.archived_at FROM NoteTargets t JOIN Notes n ON n.id=t.note_id WHERE t.profile_id=? AND t.target_id=? ORDER BY n.note_name COLLATE NOCASE",(profile_id,target_id)).fetchall()]
        reports=[{"id":int(row[0]),"title":row[1] or "","archived":bool(_norm(row[2]))} for row in con.execute("SELECT DISTINCT r.id,r.title,r.archived_at FROM ReportTargets t JOIN Reports r ON r.id=t.report_id WHERE t.target_id=? AND (t.profile_id=? OR t.profile_id IS NULL OR t.profile_id='') ORDER BY r.title COLLATE NOCASE",(target_id,profile_id)).fetchall()]
    return {"notes":notes,"reports":reports}
def _cascade(targets,profile_id,archived_at,reason):
    note_ids=[];report_ids=[]
    for target_id in targets:
        ties=target_ties(target_id,profile_id)
        note_ids+=[note["id"] for note in ties["notes"] if note["archived"]!=bool(archived_at)]
        report_ids+=[report["id"] for report in ties["reports"] if report["archived"]!=bool(archived_at)]
    notes=_sql_change("notes",sorted(set(note_ids)),archived_at,reason)
    reports=_sql_change("reports",sorted(set(report_ids)),archived_at,reason)
    _semantic("notes",notes,bool(archived_at))
    return {"notes":len(notes),"reports":len(reports)}
def _change(area,items,archived,reason="manual",cascade=False,profile_id=None):
    area=_area(area)
    reason=_reason(reason)
    archived_at=_now() if archived else None
    result={"area":area,"archived":bool(archived),"count":0,"cascade":{"notes":0,"reports":0}}
    if area=="targets":
        profile_id=_profile_id(profile_id)
        changed=_change_targets(profile_id,items,archived_at,reason)
        if cascade and changed:result["cascade"]=_cascade(changed,profile_id,archived_at,reason)
    elif area=="profiles":changed=_change_profiles(items,archived_at,reason)
    else:
        changed=_sql_change(area,items,archived_at,reason)
        _semantic(area,changed,bool(archived))
    result["count"]=len(changed)
    result["items"]=[{"src":key[0],"id":key[1]} if isinstance(key,tuple) else key for key in changed]
    return result
def archive(area,items,reason="manual",cascade=False,profile_id=None):return _change(area,items,True,reason,cascade,profile_id)
def unarchive(area,items,cascade=False,profile_id=None):return _change(area,items,False,"manual",cascade,profile_id)
def is_archived(area,item,profile_id=None):
    area=_area(area)
    if area=="commands":return command_ref(item) in archived_ids("commands")
    if area in SQL_AREAS:return _int_id(item) in archived_ids(area)
    if area=="targets":return any(target.get("id")==_norm(item) and is_archived_row(target) for target in _read_targets(_profile_id(profile_id)))
    return any(profile.get("id")==_norm(item) and is_archived_row(profile) for profile in _profiles.list_profiles())
def touch(area,item,profile_id=None):
    area=_area(area)
    now=datetime.now(timezone.utc)
    stamp=now.isoformat();stale=(now-timedelta(seconds=TOUCH_INTERVAL_SECONDS)).isoformat()
    if area in ("targets","profiles"):return False
    try:
        with _connection() as con:
            _ensure(con)
            if area=="commands":
                table,identifier=command_ref(item)
                return con.execute(f"UPDATE {table} SET last_used_at=? WHERE id=? AND (last_used_at IS NULL OR last_used_at<?)",(stamp,identifier,stale)).rowcount>0
            tables=SQL_AREAS[area];identifier=_int_id(item)
            changed=con.execute(f"UPDATE {tables[0]} SET last_used_at=? WHERE id=? AND (last_used_at IS NULL OR last_used_at<?)",(stamp,identifier,stale)).rowcount>0
            if len(tables)>1:con.execute(f"UPDATE {tables[1]} SET last_used_at=? WHERE playbook_id=? AND (last_used_at IS NULL OR last_used_at<?)",(stamp,identifier,stale))
            return changed
    except ValueError:
        raise
    except Exception:
        return False
def _row(area,identifier,title,detail,archived_at,reason,last_used,updated,source="",profile_id="",profile_name=""):
    out={"area":area,"label":AREA_LABELS[area],"id":identifier,"title":_norm(title) or "Untitled","detail":_norm(detail),"archived_at":archived_at or "","archived_reason":reason or "","last_used_at":last_used or "","updated_at":updated or ""}
    if source:out["src"]=source;out["key"]=f"{source}:{identifier}"
    else:out["key"]=str(identifier)
    if profile_id:out["profile_id"]=profile_id;out["profile_name"]=profile_name;out["key"]=f"{profile_id}:{identifier}"
    return out
def _sql_rows(con,area,archived):
    where="archived_at IS NOT NULL AND archived_at<>''" if archived else "(archived_at IS NULL OR archived_at='')"
    if area=="notes":
        return [_row(area,int(r[0]),r[1],r[2],r[3],r[4],r[5],r[6] or r[7]) for r in con.execute(f"SELECT id,note_name,group_name,archived_at,archived_reason,last_used_at,updated_at,created_at FROM Notes WHERE {where}").fetchall()]
    if area=="reports":
        return [_row(area,int(r[0]),r[1],r[2],r[3],r[4],r[5],r[6] or r[7]) for r in con.execute(f"SELECT id,title,status,archived_at,archived_reason,last_used_at,updated_at,created_at FROM Reports WHERE {where}").fetchall()]
    if area=="chains":
        return [_row(area,int(r[0]),r[1],("/"+r[2]) if r[2] else "",r[3],r[4],r[5],r[6] or r[7]) for r in con.execute(f"SELECT id,name,caller,archived_at,archived_reason,last_used_at,updated_at,created_at FROM Playbooks WHERE {where}").fetchall()]
    if area=="projects":
        return [_row(area,int(r[0]),r[1],r[2],r[3],r[4],r[5],r[6] or r[7]) for r in con.execute(f"SELECT id,name,client,archived_at,archived_reason,last_used_at,updated_at,created_at FROM Projects WHERE {where}").fetchall()]
    rows=[]
    for table in COMMAND_TABLES:
        title_column="COALESCE(NULLIF(cmd_note_title,''),note_name)" if table=="Commands" else "note_name"
        rows+=[_row(area,int(r[0]),r[1] or r[2],r[2],r[3],r[4],r[5],r[6] or r[7],table) for r in con.execute(f"SELECT id,{title_column},command,archived_at,archived_reason,last_used_at,updated_at,created_at FROM {table} WHERE {where}").fetchall()]
    for row in rows:row["detail"]=row["detail"].splitlines()[0][:160] if row["detail"] else ""
    return rows
def _target_rows(archived):
    rows=[]
    for profile in _profiles.list_profiles():
        for target in _read_targets(profile["id"]):
            if is_archived_row(target)!=archived:continue
            rows.append(_row("targets",target["id"],target.get("name"),target.get("engagement_status") or "",target.get("archived_at"),target.get("archived_reason"),target.get("last_used_at"),target.get("updated") or target.get("created"),"",profile["id"],profile.get("name") or ""))
    return rows
def _profile_rows(archived):
    return [_row("profiles",profile["id"],profile.get("name"),"",profile.get("archived_at"),profile.get("archived_reason"),"",profile.get("created_at")) for profile in _profiles.list_profiles() if is_archived_row(profile)==archived]
def _rows(areas,archived):
    rows=[]
    sql=[area for area in areas if area in ("notes","commands","reports","chains","projects")]
    if sql:
        with _connection() as con:
            _ensure(con)
            for area in sql:rows+=_sql_rows(con,area,archived)
    if "targets" in areas:rows+=_target_rows(archived)
    if "profiles" in areas and archived:rows+=_profile_rows(archived)
    return rows
def _areas(area):
    if area in (None,"","all"):return list(AREAS)
    if isinstance(area,(list,tuple)):return [_area(item) for item in area]
    return [_area(area)]
def list_archived(area=None):
    rows=_rows(_areas(area),True)
    rows.sort(key=lambda row:row["archived_at"],reverse=True)
    return rows
def counts():
    rows=list_archived()
    out={area:0 for area in AREAS}
    for row in rows:out[row["area"]]+=1
    out["total"]=len(rows)
    return out
def _settings_path():return os.path.join(_common_db.data_dir(),"settings.json")
def _clamp_days(value):
    try:days=int(value)
    except (TypeError,ValueError):raise ValueError("Enter the number of days as a whole number.")
    if days<SUGGEST_DAYS_MIN or days>SUGGEST_DAYS_MAX:raise ValueError(f"Use between {SUGGEST_DAYS_MIN} and {SUGGEST_DAYS_MAX} days.")
    return days
def _section(data):
    section=data.get("archive") if isinstance(data,dict) else None
    return section if isinstance(section,dict) else {}
def get_settings():
    section=_section(_settings_lock.read_json(_settings_path(),{}))
    try:days=_clamp_days(section.get("suggest_days",SUGGEST_DAYS_DEFAULT))
    except ValueError:days=SUGGEST_DAYS_DEFAULT
    dismissed=section.get("dismissed") if isinstance(section.get("dismissed"),list) else []
    return {"suggest_enabled":section.get("suggest_enabled") is True,"suggest_days":days,"dismissed":len(dismissed),"days_min":SUGGEST_DAYS_MIN,"days_max":SUGGEST_DAYS_MAX}
def set_settings(suggest_enabled=None,suggest_days=None):
    days=_clamp_days(suggest_days) if suggest_days is not None else None
    def mutate(data):
        section=_section(data)
        if suggest_enabled is not None:section["suggest_enabled"]=bool(suggest_enabled)
        if days is not None:section["suggest_days"]=days
        data["archive"]=section
    if not _settings_lock.update_json(_settings_path(),mutate):raise ValueError("Could not save the archive settings.")
    return get_settings()
def _dismissed():
    section=_section(_settings_lock.read_json(_settings_path(),{}))
    return {str(key) for key in section.get("dismissed",[]) if isinstance(key,str)} if isinstance(section.get("dismissed"),list) else set()
def dismiss(keys):
    wanted=[str(key) for key in _items(keys) if _norm(key)]
    def mutate(data):
        section=_section(data)
        old=[str(key) for key in section.get("dismissed",[]) if isinstance(key,str)] if isinstance(section.get("dismissed"),list) else []
        section["dismissed"]=list(dict.fromkeys(old+wanted))[-DISMISSED_MAX:]
        data["archive"]=section
    if not _settings_lock.update_json(_settings_path(),mutate):raise ValueError("Could not save the archive settings.")
    return get_settings()
def suggestion_key(row):return row["area"]+":"+row["key"]
def candidates(days=None,areas=None,limit=SUGGEST_LIMIT,now=None):
    days=_clamp_days(days if days is not None else get_settings()["suggest_days"])
    moment=now or datetime.now(timezone.utc)
    cutoff=moment-timedelta(days=days)
    wanted=[area for area in _areas(areas) if area!="profiles"]
    out=[]
    for row in _rows(wanted,False):
        if row["area"]=="commands" and row.get("src")!="CommandsNotes":continue
        if row["area"]=="targets" and row.get("profile_id")!=_profiles.active_profile_id():continue
        stamps=[stamp for stamp in (_parse(row["last_used_at"]),_parse(row["updated_at"])) if stamp]
        latest=max(stamps) if stamps else None
        if latest is None or latest>=cutoff:continue
        row["idle_days"]=int((moment-latest).total_seconds()//86400)
        out.append(row)
    out.sort(key=lambda row:-row["idle_days"])
    try:limit=max(1,min(500,int(limit)))
    except (TypeError,ValueError):limit=SUGGEST_LIMIT
    return out[:limit]
def suggestions(limit=SUGGEST_LIMIT):
    settings=get_settings()
    if not settings["suggest_enabled"]:return {"enabled":False,"days":settings["suggest_days"],"items":[],"total":0}
    dismissed=_dismissed()
    rows=[row for row in candidates(settings["suggest_days"],None,500) if suggestion_key(row) not in dismissed]
    return {"enabled":True,"days":settings["suggest_days"],"items":rows[:max(1,int(limit or SUGGEST_LIMIT))],"total":len(rows)}
