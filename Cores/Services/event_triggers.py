import hashlib,json,logging,queue,re,threading,time
from datetime import date,timedelta
from Cores import common_db
from Cores.Services import run_schedules as _schedules
NODE_TYPE=_schedules.EVENT_NODE_TYPE
KINDS=("port_opened","port_closed","new_subdomain","held_item","finding_status","certificate")
KIND_LABELS={"port_opened":"Port opened","port_closed":"Port closed","new_subdomain":"New subdomain","held_item":"New held OSINT item","finding_status":"Finding status changed","certificate":"Certificate changed or expiring"}
SEVERITIES=("critical","high","medium","low","info")
FINDING_COLUMNS=("new","confirmed","reported","retest","fixed")
MAX_PER_HOUR_DEFAULT=4
MAX_PER_HOUR_LIMIT=20
COOLDOWN_DEFAULT_MINUTES=10
COOLDOWN_MAX_MINUTES=1440
EXPIRING_DAYS_DEFAULT=30
EXPIRING_DAYS_MAX=365
DEDUPE_SECONDS=24*3600
DEDUPE_MAX=2000
ITEMS_MAX=50
LABEL_MAX=200
QUEUE_MAX=500
ARMED_TTL_SECONDS=15
FINDING_TARGETS_MAX=5
DROPS_KEEP=100
THREAD_NAME="loya-event-triggers"
PORT_RANGE_PATTERN=re.compile(r"^(\d{1,5})(?:-(\d{1,5}))?$")
_lock=threading.RLock()
_queue=queue.Queue(QUEUE_MAX)
_state={"thread":None,"armed":False,"armed_at":0.0}
_seen={}
_fired={}
_current={}
_drops=[]
def _norm(value):return (str(value) if value is not None else "").strip()
def _log(tag,message):
    try:logging.getLogger("Note").info(f"{tag} Event triggers: {message}")
    except Exception:pass
def _scheduler():
    from Cores.Services import run_scheduler as _run_scheduler
    return _run_scheduler
def _whole(raw,default,low,high):
    try:number=int(float(raw))
    except (TypeError,ValueError):return default
    return max(low,min(high,number))
def port_ranges(text):
    out=[]
    for part in re.split(r"[,;\s]+",_norm(text)):
        match=PORT_RANGE_PATTERN.match(part)
        if not match:continue
        low=int(match.group(1));high=int(match.group(2) or low)
        if 0<low<=high<=65535:out.append((low,high))
    return out[:200]
def clean_config(raw):
    raw=raw if isinstance(raw,dict) else {}
    kind=_norm(raw.get("event")).lower()
    severity=_norm(raw.get("severity")).lower()
    status=_norm(raw.get("status")).lower()
    return {"event":kind if kind in KINDS else KINDS[0],"ports":port_ranges(raw.get("ports")),"severity":severity if severity in SEVERITIES else "any","status":status if status in FINDING_COLUMNS else "any","expiring_days":_whole(raw.get("expiring_days"),EXPIRING_DAYS_DEFAULT,0,EXPIRING_DAYS_MAX),"max_per_hour":_whole(raw.get("max_per_hour"),MAX_PER_HOUR_DEFAULT,1,MAX_PER_HOUR_LIMIT),"cooldown_minutes":_whole(raw.get("cooldown_minutes"),COOLDOWN_DEFAULT_MINUTES,0,COOLDOWN_MAX_MINUTES)}
def enabled():
    try:return bool(_schedules.get_settings().get("event_triggers"))
    except Exception:return False
def trigger_rows():
    with _schedules.connection() as con:
        rows=[_schedules._row_view(row) for row in con.execute("SELECT "+",".join(_schedules.SCHEDULE_COLUMNS)+" FROM RunSchedules WHERE enabled=1 AND kind='diagram' ORDER BY id").fetchall()]
    return [row for row in rows if _schedules.is_event(row["spec"]) and _schedules.entry_node_of(row["spec"])]
def forget_armed():
    with _lock:_state["armed_at"]=0.0
def armed():
    now=time.monotonic()
    with _lock:
        if _state["armed_at"] and now-_state["armed_at"]<ARMED_TTL_SECONDS:return _state["armed"]
    try:found=(not common_db.db_locked()) and enabled() and bool(trigger_rows())
    except Exception:found=False
    with _lock:_state["armed"]=found;_state["armed_at"]=now
    return found
def _values(stored):
    if isinstance(stored,dict):return _values(stored.get("value")) if "value" in stored else []
    if isinstance(stored,(list,tuple)):return [text for item in stored for text in _values(item)]
    if isinstance(stored,bool) or not isinstance(stored,(str,int,float)):return []
    text=" ".join(str(stored).split())[:LABEL_MAX]
    return [text] if text else []
def _first(stored):
    found=_values(stored)
    return found[0] if found else ""
def snapshot(row):
    profile=(row or {}).get("profile") if isinstance((row or {}).get("profile"),dict) else {}
    ports={}
    for entry in profile.get("ports") or []:
        if not isinstance(entry,dict) or entry.get("stale") or _norm(entry.get("status")).lower()!="open":continue
        try:number=int(entry.get("port"))
        except (TypeError,ValueError):continue
        ports[(_norm(entry.get("host_address")),number,_norm(entry.get("protocol") or "tcp").lower())]=True
    subdomains=set()
    for path,stored in (profile.get("fields") if isinstance(profile.get("fields"),dict) else {}).items():
        if str(path).split(".")[-1]=="subdomains":subdomains.update(text.lower() for text in _values(stored))
    certificates={}
    for section_id,records in (profile.get("records") if isinstance(profile.get("records"),dict) else {}).items():
        for record in records if isinstance(records,list) else []:
            fields=record.get("fields") if isinstance(record,dict) and isinstance(record.get("fields"),dict) else {}
            subdomains.update(text.lower() for text in _values(fields.get("subdomains")))
            if section_id!="certificates":continue
            name=_first(fields.get("common_name")).lower()
            if name:certificates[name]=(_first(fields.get("sha256_fingerprint")).lower().replace(":",""),_first(fields.get("serial_number")).lower(),_first(fields.get("valid_until"))[:10])
    return {"ports":ports,"subdomains":subdomains,"certificates":certificates}
def watch(row):
    try:return snapshot(row) if armed() else None
    except Exception:return None
def _port_item(key):return {"label":f"{key[0] or '?'} {key[1]}/{key[2]}","host":key[0],"port":key[1],"protocol":key[2]}
def _days_left(text,today):
    try:return (date.fromisoformat(_norm(text)[:10])-today).days
    except ValueError:return None
def profile_events(before,after,today=None):
    today=today or date.today()
    out={}
    opened=sorted(set(after["ports"])-set(before["ports"]))
    closed=sorted(set(before["ports"])-set(after["ports"]))
    if opened:out["port_opened"]=[_port_item(key) for key in opened]
    if closed:out["port_closed"]=[_port_item(key) for key in closed]
    fresh=sorted(after["subdomains"]-before["subdomains"])
    if fresh:out["new_subdomain"]=[{"label":name} for name in fresh]
    certificates=[]
    for name,found in sorted(after["certificates"].items()):
        old=before["certificates"].get(name)
        left=_days_left(found[2],today)
        change="new" if old is None else "changed" if old!=found else "expiring" if left is not None and left<=EXPIRING_DAYS_MAX else ""
        if change:certificates.append({"label":name,"change":change,"valid_until":found[2],"days_left":left})
    if certificates:out["certificate"]=certificates
    return out
def profile_changed(workspace_id,target_id,watched,row,source=""):
    if watched is None:return 0
    try:
        found=profile_events(watched,snapshot(row))
        for kind,items in found.items():emit(kind,workspace_id,target_id,items,source=source)
        return len(found)
    except Exception as error:
        _log("[-]",f"profile change not checked ({type(error).__name__})")
        return 0
def held_added(workspace_id,target_id,count,source=""):
    try:
        if int(count or 0)>0 and armed():emit("held_item",workspace_id,target_id,[{"label":f"{int(count)} held item"+("" if int(count)==1 else "s"),"count":int(count)}],source=source)
    except Exception:pass
def findings_moved(moved):
    try:
        if not moved or not armed():return
        items=[{"label":_norm(item.get("uid"))[:80] or "finding "+_norm(item.get("id")),"finding_id":item.get("id"),"from":_norm(item.get("from")),"to":_norm(item.get("to")),"moved_at":_norm(item.get("updated_at"))} for item in moved if isinstance(item,dict)]
        if items:emit("finding_status","","",items,source="findings board")
    except Exception:pass
def emit(kind,workspace_id,target_id,items,source=""):
    if kind not in KINDS or not items:return False
    event={"kind":kind,"workspace_id":_norm(workspace_id),"target_id":_norm(target_id),"items":list(items)[:ITEMS_MAX*20],"source":_norm(source)[:40],"at":_schedules.iso(_schedules.utc_now())}
    try:_queue.put_nowait(event)
    except queue.Full:
        _drop(None,event,"queue_full")
        return False
    _ensure_thread()
    return True
def _ensure_thread():
    with _lock:
        thread=_state["thread"]
        if thread is not None and thread.is_alive():return
        thread=threading.Thread(target=_loop,name=THREAD_NAME,daemon=True)
        _state["thread"]=thread
    thread.start()
def _loop():
    while True:
        event=_queue.get()
        try:dispatch(event)
        except Exception as error:_log("[-]",f"event not handled ({type(error).__name__})")
def drain(now=None):
    started=[]
    while True:
        try:event=_queue.get_nowait()
        except queue.Empty:return started
        started+=dispatch(event,now,True)
def _with_severity(items):
    try:
        from Cores.Services import reports_service as _reports
    except Exception:return items
    for item in items:
        if "severity" in item:continue
        try:item["severity"]=_norm(_reports.get_finding(item.get("finding_id")).get("severity")).lower()
        except Exception:item["severity"]=""
    return items
def matching_items(config,event):
    kind=event["kind"];items=event["items"]
    if kind in ("port_opened","port_closed") and config["ports"]:return [item for item in items if any(low<=int(item.get("port") or 0)<=high for low,high in config["ports"])]
    if kind=="finding_status":
        found=[item for item in items if config["status"] in ("any",item.get("to"))]
        if found and config["severity"]!="any":found=[item for item in _with_severity(found) if item.get("severity")==config["severity"]]
        return found
    if kind=="certificate":return [item for item in items if item.get("change") in ("new","changed") or (item.get("days_left") is not None and item["days_left"]<=config["expiring_days"])]
    return list(items)
def _entry_config(row):
    from Cores.Services import flow_service as _flow_service
    entry=_schedules.entry_node_of(row["spec"])
    graph=_flow_service.get(int(row["chain_id"]))["graph"]
    node=next((item for item in graph.get("nodes") or [] if isinstance(item,dict) and item.get("id")==entry),None)
    if node is None or node.get("type")!=NODE_TYPE:return None
    return clean_config(node.get("config"))
def _signature(row,event,items,targets):
    body={"trigger":row["id"],"kind":event["kind"],"targets":sorted(targets),"items":sorted(_norm(item.get("label"))+"|"+_norm(item.get("change"))+"|"+_norm(item.get("to"))+"|"+_norm(item.get("moved_at")) for item in items)}
    if event["kind"]=="held_item":body["at"]=event["at"]
    return hashlib.sha256(json.dumps(body,sort_keys=True,ensure_ascii=False).encode("utf-8","replace")).hexdigest()[:32]
def _drop(row,event,reason):
    entry={"trigger_id":row["id"] if row else None,"kind":event["kind"],"reason":reason,"at":_schedules.iso(_schedules.utc_now())}
    with _lock:
        _drops.append(entry)
        del _drops[:-DROPS_KEEP]
    _log("[*]",f"{event['kind']} event not run"+(f" for trigger {row['id']}" if row else "")+f" ({reason})")
    return entry
def drops():
    with _lock:return list(_drops)
def limit_problem(row,config,signature,now):
    scheduler=_scheduler()
    with scheduler._lock:
        if row["id"] in scheduler._active:return "running"
        if len(scheduler._active)>=_schedules.get_settings()["max_concurrent"]:return "busy"
    hour_ago=now-timedelta(hours=1)
    with _lock:
        for key in [key for key,moment in _seen.items() if (now-moment).total_seconds()>DEDUPE_SECONDS]:_seen.pop(key,None)
        if signature in _seen:return "duplicate"
        recent=[moment for moment in _fired.get(row["id"],[]) if moment>hour_ago]
        _fired[row["id"]]=recent
    last=_schedules.parse_iso(row.get("last_run_at"))
    moments=recent+([last] if last and last>hour_ago and not recent else [])
    if config["cooldown_minutes"] and any((now-moment).total_seconds()<config["cooldown_minutes"]*60 for moment in moments):return "cool_down"
    if len(recent)>=config["max_per_hour"]:return "rate_limit"
    return ""
def _targets_for(row,event):
    if event["target_id"]:return [event["target_id"]] if event["target_id"] in row["target_ids"] else []
    return list(row["target_ids"])[:FINDING_TARGETS_MAX]
def event_text(kind,items):
    labels=[_norm(item.get("label")) for item in items if _norm(item.get("label"))]
    if kind=="finding_status":labels=[_norm(item.get("label"))+" to "+_norm(item.get("to")) for item in items]
    if kind=="certificate":labels=[_norm(item.get("label"))+" ("+(_norm(item.get("change"))+(", "+str(item["days_left"])+" days left" if item.get("change")=="expiring" and item.get("days_left") is not None else ""))+")" for item in items]
    shown=", ".join(labels[:5])+(f" and {len(labels)-5} more" if len(labels)>5 else "")
    return KIND_LABELS[kind]+(": "+shown if shown else "")
def event_view(kind,items,target_id="",source=""):
    kept=[{key:value for key,value in item.items() if key in ("label","host","port","protocol","change","valid_until","days_left","from","to","severity","count")} for item in items[:ITEMS_MAX]]
    return {"kind":kind,"label":KIND_LABELS[kind],"text":_schedules.scrub(event_text(kind,items))[:400],"count":len(items),"items":kept,"target_id":_norm(target_id),"source":_norm(source)[:40]}
def dispatch(event,now=None,inline=False):
    now=now or _schedules.utc_now()
    started=[]
    if common_db.db_locked() or not enabled():return started
    for row in trigger_rows():
        try:
            if event["workspace_id"] and row["workspace_id"]!=event["workspace_id"]:continue
            config=_entry_config(row)
            if config is None or config["event"]!=event["kind"]:continue
            targets=_targets_for(row,event)
            if not targets:continue
            items=matching_items(config,event)
            if not items:continue
            signature=_signature(row,event,items,targets)
            problem=limit_problem(row,config,signature,now)
            if problem:
                _drop(row,event,problem)
                continue
            with _lock:
                _seen[signature]=now
                if len(_seen)>DEDUPE_MAX:_seen.pop(next(iter(_seen)))
                _fired.setdefault(row["id"],[]).append(now)
            if fire(row,event_view(event["kind"],items,event["target_id"],event["source"]),targets,now,inline):started.append(row["id"])
        except Exception as error:_log("[-]",f"trigger {row.get('id')} not checked ({type(error).__name__})")
    return started
def fire(row,view,targets,now=None,inline=False):
    now=now or _schedules.utc_now()
    scheduler=_scheduler()
    with scheduler._lock:
        if row["id"] in scheduler._active:return False
        scheduler._active[row["id"]]={"planned":_schedules.iso(now),"started":_schedules.iso(now)}
    try:log_id=_schedules.add_log(row["id"],_schedules.iso(now),"running","Event: "+view["text"],summary={"trigger":"event","event":view},started_at=_schedules.iso(now))
    except Exception:
        with scheduler._lock:scheduler._active.pop(row["id"],None)
        raise
    _schedules._audit("event_trigger_fired",f"schedule {row['id']} '{row['name'][:80]}' started by event {view['kind']} ({view['count']} item(s)) on {len(targets)} profile(s)")
    if inline:return _work(row,view,targets,log_id,now) or True
    threading.Thread(target=_work,args=(row,view,targets,log_id,now),name="loya-event-run",daemon=True).start()
    return True
def _work(row,view,targets,log_id,now):
    scheduler=_scheduler()
    try:return _execute(row,view,targets,log_id,now)
    except Exception as error:
        _log("[-]",f"trigger {row['id']} failed ({type(error).__name__})")
        try:_schedules.update_log(log_id,state="failed",ended_at=_schedules.iso(_schedules.utc_now()),message="Event: "+view["text"]+". The run could not start: "+str(error))
        except Exception:pass
        return {"state":"failed"}
    finally:
        with scheduler._lock:scheduler._active.pop(row["id"],None)
        with _lock:_current.pop(int(row["chain_id"]),None)
def _execute(row,view,targets,log_id,now):
    scheduler=_scheduler()
    problem=_schedules.approval_problem(row,now)
    if problem:
        state,message=problem
        _schedules.set_run_times(row["id"],state=state,enabled=False)
        _schedules.update_log(log_id,state="needs_approval",ended_at=_schedules.iso(now),message="Event: "+view["text"]+". "+message)
        _schedules._audit("event_trigger_refused",f"schedule {row['id']} '{row['name'][:80]}' did not run on event {view['kind']}: {state}",False)
        scheduler.notify(f"Event trigger '{row['name']}' did not run: {message}","error",scheduler._place(row))
        forget_armed()
        return {"state":"needs_approval","message":message}
    if not enabled():
        _schedules.update_log(log_id,state="skipped",ended_at=_schedules.iso(now),message="Event: "+view["text"]+". Event triggers are off.")
        return {"state":"skipped"}
    source=_schedules.source_of("chain",row.get("chain_id"))
    if source["kind"]!="diagram":raise ValueError("An event run needs a chain with a diagram.")
    with _lock:_current[int(row["chain_id"])]=view
    results=[]
    for target_id in targets:
        item=_schedules.resolve_target(source,row,target_id,None,True,now)
        if item["state"]!="ready":results.append(scheduler._skipped(item))
        elif scheduler._stop_event().is_set():results.append({"target_id":item["target_id"],"name":item["name"],"state":"stopped","reason":"LOYA closed before this profile ran.","run_ref":""})
        else:results.append(scheduler.run_target(source,row,item))
    _schedules.set_run_times(row["id"],last_run_at=_schedules.iso(now))
    out=scheduler._finish(row,log_id,results,"event")
    summary=next((entry["summary"] for entry in _schedules.log(row["id"],5) if entry["id"]==log_id),{})
    summary=dict(summary,trigger="event",event=view)
    _schedules.update_log(log_id,summary=summary,message="Event: "+view["text"]+". "+_norm(out.get("message")))
    return out
def current_event(playbook_id):
    try:
        with _lock:return dict(_current.get(int(playbook_id)) or {})
    except (TypeError,ValueError):return {}
def status():
    rows=[]
    try:rows=trigger_rows() if not common_db.db_locked() else []
    except Exception:rows=[]
    return {"enabled":enabled(),"triggers":len(rows),"queued":_queue.qsize(),"dropped":drops()[-20:],"kinds":[{"id":kind,"label":KIND_LABELS[kind]} for kind in KINDS]}
def reset():
    with _lock:
        _seen.clear();_fired.clear();_current.clear();_drops.clear()
        _state["armed_at"]=0.0
    while True:
        try:_queue.get_nowait()
        except queue.Empty:return
