from datetime import datetime,timedelta,timezone
from Cores.Services.projects import activity as _activity
from Cores.Services.projects import model as _model
from Cores.Services.projects import store as _store
SOURCES=("timer","manual","suggested","import")
NOTE_MAX=1000
ENTRY_SECONDS_MAX=24*3600
ENTRIES_MAX=5000
SESSION_GAP_SECONDS=30*60
SESSION_MIN_SECONDS=5*60
SUGGEST_DAYS_MAX=366
DEFAULT_OPERATOR="Operator"
NOT_FOUND="Time entry not found."
COLUMNS=("id","project_id","started_at","ended_at","seconds","source","operator","note","created_at")
def _text(value):return _model.text(value)
def operator_name():
    try:
        from Cores.Services import settings_service as _settings
        getter=getattr(_settings,"get_operator_name",None)
        name=_text(getter()) if callable(getter) else ""
        return name[:120] or DEFAULT_OPERATOR
    except Exception:return DEFAULT_OPERATOR
def _parse(value,message="Use a date and time like 2026-12-01T09:30."):
    text=_text(value)
    if not text:raise ValueError(message)
    try:moment=datetime.fromisoformat(text.replace("Z","+00:00"))
    except ValueError:raise ValueError(message) from None
    if moment.tzinfo is None:moment=moment.astimezone()
    return moment.astimezone(timezone.utc)
def _now():return datetime.now(timezone.utc)
def _view(row):
    entry=dict(zip(COLUMNS,row))
    entry["running"]=not _text(entry["ended_at"])
    if entry["running"]:
        try:entry["seconds"]=max(0,int((_now()-_parse(entry["started_at"])).total_seconds()))
        except ValueError:entry["seconds"]=0
    entry["label"]=_activity.duration_label(entry["seconds"])
    return entry
def _entry(cur,entry_id):
    try:entry_id=int(entry_id)
    except (TypeError,ValueError):raise ValueError(NOT_FOUND) from None
    row=cur.execute("SELECT "+",".join(COLUMNS)+" FROM ProjectTime WHERE id=?",(entry_id,)).fetchone()
    if not row:raise ValueError(NOT_FOUND)
    return row
def _stop_rows(cur,stamp):
    stopped=[]
    for entry_id,project_id,started_at in cur.execute("SELECT id,project_id,started_at FROM ProjectTime WHERE ended_at=''").fetchall():
        try:seconds=max(0,int((stamp-_parse(started_at)).total_seconds()))
        except ValueError:seconds=0
        cur.execute("UPDATE ProjectTime SET ended_at=?,seconds=? WHERE id=?",(stamp.isoformat(),seconds,entry_id))
        _store._event(cur,project_id,"time",f"Timer stopped after {_activity.duration_label(seconds)}","","time",str(entry_id),"system")
        stopped.append({"id":int(entry_id),"project_id":int(project_id),"seconds":seconds})
    return stopped
def running():
    with _store.connection() as con:
        row=con.execute("SELECT t.id,t.project_id,t.started_at,p.name,p.uid,p.color FROM ProjectTime t JOIN Projects p ON p.id=t.project_id WHERE t.ended_at='' ORDER BY t.started_at DESC LIMIT 1").fetchone()
    if not row:return None
    try:seconds=max(0,int((_now()-_parse(row[2])).total_seconds()))
    except ValueError:seconds=0
    return {"id":int(row[0]),"project_id":int(row[1]),"started_at":row[2],"project_name":row[3],"project_uid":row[4],"color":row[5],"seconds":seconds}
def timer_start(project_id,note=""):
    stamp=_now()
    with _store._LOCK,_store.connection() as con:
        cur=con.cursor()
        project=_store._writable(_store._row(cur,project_id))
        stopped=_stop_rows(cur,stamp)
        cur.execute("INSERT INTO ProjectTime(project_id,started_at,ended_at,seconds,source,operator,note,created_at) VALUES(?,?,'',0,'timer',?,?,?)",(project["id"],stamp.isoformat(),operator_name(),_model.multiline(note)[:NOTE_MAX],stamp.isoformat()))
    return {"running":running(),"stopped":stopped}
def timer_stop(project_id=None):
    stamp=_now()
    with _store._LOCK,_store.connection() as con:
        cur=con.cursor()
        if project_id not in (None,""):
            project=_store._row(cur,project_id)
            if not cur.execute("SELECT 1 FROM ProjectTime WHERE ended_at='' AND project_id=?",(project["id"],)).fetchone():return {"running":running(),"stopped":[]}
        stopped=_stop_rows(cur,stamp)
    return {"running":running(),"stopped":stopped}
def _span(payload):
    started=_parse(payload.get("started_at"),"Give the start date and time.")
    if _text(payload.get("ended_at")):
        ended=_parse(payload.get("ended_at"),"Give the end date and time.")
        seconds=int((ended-started).total_seconds())
    else:
        try:seconds=int(float(payload.get("seconds") if payload.get("seconds") not in (None,"") else float(payload.get("minutes") or 0)*60))
        except (TypeError,ValueError):raise ValueError("Give an end time or a duration.") from None
        ended=started+timedelta(seconds=seconds)
    if seconds<=0:raise ValueError("The end is not after the start.")
    if seconds>ENTRY_SECONDS_MAX:raise ValueError("One entry can be at most 24 hours.")
    return started,ended,seconds
def time_add(project_id,payload,source="manual"):
    payload=payload if isinstance(payload,dict) else {}
    started,ended,seconds=_span(payload)
    source=source if source in SOURCES else "manual"
    note=_model.multiline(payload.get("note"))[:NOTE_MAX]
    with _store._LOCK,_store.connection() as con:
        cur=con.cursor()
        project=_store._writable(_store._row(cur,project_id))
        if int(cur.execute("SELECT COUNT(*) FROM ProjectTime WHERE project_id=?",(project["id"],)).fetchone()[0])>=ENTRIES_MAX:raise ValueError(f"A project can hold up to {ENTRIES_MAX} time entries.")
        cur.execute("INSERT INTO ProjectTime(project_id,started_at,ended_at,seconds,source,operator,note,created_at) VALUES(?,?,?,?,?,?,?,?)",(project["id"],started.isoformat(),ended.isoformat(),seconds,source,_text(payload.get("operator"))[:120] or operator_name(),note,_store.now()))
        entry_id=cur.lastrowid
        _store._event(cur,project["id"],"time",f"Logged {_activity.duration_label(seconds)}"[:_model.EVENT_TITLE_MAX],note[:_model.EVENT_DETAIL_MAX],"time",str(entry_id),"system")
        row=_entry(cur,entry_id)
    return _view(row)
def time_update(entry_id,patch):
    patch=patch if isinstance(patch,dict) else {}
    with _store._LOCK,_store.connection() as con:
        cur=con.cursor()
        current=_view(_entry(cur,entry_id))
        _store._writable(_store._row(cur,current["project_id"]))
        sets=[];values=[]
        if any(key in patch for key in ("started_at","ended_at","seconds","minutes")):
            if current["running"] and "ended_at" not in patch and "seconds" not in patch and "minutes" not in patch:
                started=_parse(patch.get("started_at"));sets.append("started_at=?");values.append(started.isoformat())
            else:
                merged={"started_at":patch.get("started_at",current["started_at"])}
                if "ended_at" in patch or ("seconds" not in patch and "minutes" not in patch):merged["ended_at"]=patch.get("ended_at",current["ended_at"])
                else:merged["seconds"]=patch.get("seconds");merged["minutes"]=patch.get("minutes")
                started,ended,seconds=_span(merged)
                sets+=["started_at=?","ended_at=?","seconds=?"];values+=[started.isoformat(),ended.isoformat(),seconds]
        if "note" in patch:sets.append("note=?");values.append(_model.multiline(patch["note"])[:NOTE_MAX])
        if "operator" in patch:sets.append("operator=?");values.append(_text(patch["operator"])[:120] or operator_name())
        if sets:cur.execute("UPDATE ProjectTime SET "+",".join(sets)+" WHERE id=?",values+[current["id"]])
        row=_entry(cur,current["id"])
    return _view(row)
def time_delete(entry_id):
    with _store._LOCK,_store.connection() as con:
        cur=con.cursor()
        current=_view(_entry(cur,entry_id))
        _store._writable(_store._row(cur,current["project_id"]))
        cur.execute("DELETE FROM ProjectTime WHERE id=?",(current["id"],))
    return True
def local_offset():
    offset=datetime.now().astimezone().utcoffset()
    return -int(offset.total_seconds()//60) if offset else 0
def _local(moment,tz_offset):return moment-timedelta(minutes=tz_offset)
def split_days(started,ended,tz_offset=0):
    out={}
    cursor=started
    while cursor<ended:
        local=_local(cursor,tz_offset)
        next_midnight=datetime(local.year,local.month,local.day,tzinfo=timezone.utc)+timedelta(days=1)+timedelta(minutes=tz_offset)
        piece_end=min(ended,next_midnight)
        key=local.date().isoformat()
        out[key]=out.get(key,0)+int((piece_end-cursor).total_seconds())
        cursor=piece_end
    return out
def _week_key(day):
    year,week,_weekday=datetime.fromisoformat(day).isocalendar()
    return f"{year}-W{week:02d}"
def totals(entries,tz_offset=0):
    days={}
    for entry in entries:
        try:started=_parse(entry["started_at"])
        except ValueError:continue
        ended=started+timedelta(seconds=max(0,int(entry.get("seconds") or 0)))
        for day,seconds in split_days(started,ended,tz_offset).items():days[day]=days.get(day,0)+seconds
    weeks={}
    for day,seconds in days.items():weeks[_week_key(day)]=weeks.get(_week_key(day),0)+seconds
    return {"total_seconds":sum(days.values()),"total_label":_activity.duration_label(sum(days.values())),"days":[{"day":day,"seconds":days[day],"label":_activity.duration_label(days[day])} for day in sorted(days,reverse=True)],"weeks":[{"week":week,"seconds":weeks[week],"label":_activity.duration_label(weeks[week])} for week in sorted(weeks,reverse=True)]}
def _tz(value):
    try:return max(-900,min(900,int(value or 0)))
    except (TypeError,ValueError):return 0
def time_list(project_id,filters=None):
    filters=filters if isinstance(filters,dict) else {}
    tz_offset=_tz(filters.get("tz_offset"))
    project=_store.get(project_id)
    with _store.connection() as con:rows=con.execute("SELECT "+",".join(COLUMNS)+" FROM ProjectTime WHERE project_id=? ORDER BY started_at DESC,id DESC",(project["id"],)).fetchall()
    entries=[_view(row) for row in rows]
    live=running()
    return {"project_id":project["id"],"entries":entries,"totals":totals(entries,tz_offset),"running":live if live and live["project_id"]==project["id"] else None,"running_elsewhere":live if live and live["project_id"]!=project["id"] else None,"operator":operator_name()}
def summary(project_id,tz_offset=0):
    data=time_list(project_id,{"tz_offset":tz_offset})
    first,last=_activity.first_last(project_id)
    return {"total_seconds":data["totals"]["total_seconds"],"total_label":data["totals"]["total_label"],"hours":round(data["totals"]["total_seconds"]/3600,2),"entries":len(data["entries"]),"days":data["totals"]["days"][:60],"weeks":data["totals"]["weeks"][:26],"running":bool(data["running"]),"first_activity":first,"last_activity":last}
def suggest(project_id,filters=None):
    filters=filters if isinstance(filters,dict) else {}
    tz_offset=_tz(filters.get("tz_offset"))
    _project,items=_activity.collect(project_id,dict(filters,kinds=[kind for kind in _activity.KINDS if kind!="time"]))
    points=[]
    for item in items:
        try:start=_parse(item["ts"])
        except ValueError:continue
        try:end=_parse(item.get("ended_at")) if item.get("ended_at") else start
        except ValueError:end=start
        if end<start or (end-start).total_seconds()>ENTRY_SECONDS_MAX:end=start
        points.append((start,end,item["kind"]))
    points.sort()
    with _store.connection() as con:existing=[(_parse(row[0]),_parse(row[1]) if _text(row[1]) else _now()) for row in con.execute("SELECT started_at,ended_at FROM ProjectTime WHERE project_id=?",(int(project_id),)).fetchall()]
    sessions=[]
    for start,end,kind in points:
        day=_local(start,tz_offset).date().isoformat()
        last=sessions[-1] if sessions else None
        if last and last["day"]==day and (start-last["end"]).total_seconds()<SESSION_GAP_SECONDS:
            last["end"]=max(last["end"],end);last["count"]+=1;last["kinds"].add(kind)
        else:sessions.append({"day":day,"start":start,"end":end,"count":1,"kinds":{kind}})
    out=[]
    for session in sessions:
        end=max(session["end"],session["start"]+timedelta(seconds=SESSION_MIN_SECONDS))
        if any(start<end and session["start"]<stop for start,stop in existing):continue
        seconds=int((end-session["start"]).total_seconds())
        out.append({"day":session["day"],"started_at":session["start"].isoformat(),"ended_at":end.isoformat(),"seconds":seconds,"label":_activity.duration_label(seconds),"count":session["count"],"kinds":sorted(session["kinds"])})
    out.sort(key=lambda item:item["started_at"],reverse=True)
    return {"sessions":out[:500],"gap_minutes":SESSION_GAP_SECONDS//60}
def apply_suggestions(project_id,sessions,note="From activity"):
    added=[]
    for session in sessions if isinstance(sessions,list) else []:
        if not isinstance(session,dict):continue
        added.append(time_add(project_id,{"started_at":session.get("started_at"),"ended_at":session.get("ended_at"),"note":session.get("note") or note},"suggested"))
    return {"added":len(added),"entries":added}
TIME_CSV_COLUMNS=(("started_at","Start (UTC)"),("ended_at","End (UTC)"),("hours","Hours"),("operator","Operator"),("source","Source"),("note","Note"))
def export_csv(project_id):
    project=_store.get(project_id)
    scrub=_activity.scrubber(project["uid"])
    entries=time_list(project["id"])["entries"]
    rows=[{"started_at":entry["started_at"],"ended_at":entry["ended_at"],"hours":f"{entry['seconds']/3600:.2f}","operator":entry["operator"],"source":entry["source"],"note":scrub(entry["note"])} for entry in entries]
    return {"format":"csv","filename":_activity._filename(project["name"],"time","csv"),"content":_activity.to_csv(rows,TIME_CSV_COLUMNS),"count":len(rows)}
def _date_label(stamp,tz_offset=0):
    try:return _local(_parse(stamp),tz_offset).date().isoformat()
    except ValueError:return ""
def report_values(project_uid,tz_offset=0):
    project=_store.by_uid(project_uid)
    if project is None:return {}
    first,last=_activity.first_last(project["id"])
    window=""
    if first and last:
        start=_date_label(first,tz_offset);end=_date_label(last,tz_offset)
        window=start if start==end else f"{start} to {end}"
    seconds=totals(time_list(project["id"])["entries"],tz_offset)["total_seconds"]
    return {"testing_window":window,"hours":f"{seconds/3600:.1f}" if seconds else ""}
def activity_table(project_id,limit=200):
    data=_activity.activity(project_id,{"kinds":["job","command","chain_run","evidence","schedule_run","scope_override"],"limit":limit})
    return [{"when":item["ts"],"what":item["title"],"kind":_activity.KIND_LABELS.get(item["kind"],item["kind"]),"detail":item["detail"]} for item in reversed(data["items"])]
