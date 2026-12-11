import importlib,logging,os,re,shutil,tempfile,threading,uuid
from datetime import timedelta
from Cores import common_db
from Cores.Services import run_schedules as _schedules
TICK_SECONDS=30
FIRST_TICK_SECONDS=10
THREAD_NAME="loya-run-scheduler"
MISSED_GRACE_SECONDS=300
POLL_SECONDS=2
RUN_TIMEOUT_SECONDS=12*3600
NOTICES_MAX=50
DIFF_LINES_MAX=50
NOTICE_MAX=300
TAGS_PRUNE_DAYS=7
FLOW_END_STATES=("done","failed","cancelled","timeout","stopped","error")
JOB_OPEN_STATES=("pending","running")
_lock=threading.RLock()
_state={"thread":None,"stop":None,"started_at":None}
_active={}
_queued=set()
_deferred={}
_waiting={}
_notices=[]
_expiry_noticed=set()
EXPIRY_NOTICE_DAYS=3
_quiet_stop=threading.Event()
def _norm(value):return (str(value) if value is not None else "").strip()
def _log(tag,message):
    try:logging.getLogger("Note").info(f"{tag} Scheduled runs: {message}")
    except Exception:pass
def _stop_event():return _state["stop"] or _quiet_stop
def start(stop_event):
    with _lock:
        thread=_state["thread"]
        if thread is not None and thread.is_alive():return thread
        _state["stop"]=stop_event
        _state["started_at"]=_schedules.utc_now()
        thread=threading.Thread(target=_loop,args=(stop_event,),name=THREAD_NAME,daemon=True)
        _state["thread"]=thread
    thread.start()
    return thread
def _loop(stop_event):
    if stop_event.wait(FIRST_TICK_SECONDS):return
    while True:
        try:tick()
        except Exception as error:_log("[-]",f"tick failed ({error})")
        if stop_event.wait(TICK_SECONDS):return
def active_ids():
    with _lock:return sorted(_active)
def waiting_ids():
    with _lock:return sorted(_waiting)
def status():
    thread=_state["thread"]
    return {"thread":bool(thread is not None and thread.is_alive()),"active":active_ids(),"waiting":waiting_ids(),"queued":sorted(_queued)}
def notify(message,level="info",place=None):
    entry={"id":uuid.uuid4().hex[:12],"message":_schedules.scrub(message)[:NOTICE_MAX],"level":level if level in ("info","success","error") else "info","place":place if isinstance(place,dict) else {"kind":"page","page":"chains"},"ts":_schedules.iso(_schedules.utc_now())}
    with _lock:
        _notices.append(entry)
        del _notices[:-NOTICES_MAX]
    return entry
def _os_enabled():
    try:
        from Cores.Services import settings_service as _settings_service
        return bool(_settings_service.get_notification_settings().get("os_enabled"))
    except Exception:return False
def notices(focused=True,send=None):
    with _lock:
        out=list(_notices)
        _notices.clear()
    if out and focused is False and _os_enabled():
        if send is None:
            from Cores import os_toast as _os_toast
            send=_os_toast.send_async
        for entry in out:
            try:send("LOYA NG",entry["message"])
            except Exception:pass
    return {"notices":out}
def maintenance(now=None):
    now=now or _schedules.utc_now()
    if common_db.db_locked():return None
    try:_tags=importlib.import_module("Cores.Services.tags_service")
    except Exception:return None
    if not callable(getattr(_tags,"prune",None)):return None
    last=_schedules.parse_iso(_schedules.get_settings().get("tags_pruned_at"))
    if last is not None and now-last<timedelta(days=TAGS_PRUNE_DAYS):return None
    try:result=_tags.prune()
    except Exception as error:
        _log("[-]",f"tag links not pruned ({error})")
        return None
    _schedules.update_settings({"tags_pruned_at":_schedules.iso(now)})
    return result
def expiry_reminders(now=None):
    now=now or _schedules.utc_now()
    if common_db.db_locked():return []
    sent=[]
    try:rows=_schedules.enabled_rows()
    except Exception:return []
    for row in rows:
        expires=_schedules.parse_iso((row.get("approval") or {}).get("expires_at"))
        if expires is None or expires<=now or expires-now>timedelta(days=EXPIRY_NOTICE_DAYS):continue
        key=(row["id"],_schedules.iso(expires))
        with _lock:
            if key in _expiry_noticed:continue
            _expiry_noticed.add(key)
        days=max(1,-int(-(expires-now).total_seconds()//86400))
        notify(f"The approval of schedule '{row['name'][:80]}' ends in {days} day{'s' if days!=1 else ''}. Check and approve it again so it keeps running.","info",{"kind":"page","page":"chains","schedule_id":row["id"]})
        sent.append(row["id"])
    return sent
def tick(now=None,inline=False):
    now=now or _schedules.utc_now()
    maintenance(now)
    expiry_reminders(now)
    report={"skipped":"","started":[],"missed":[],"deferred":[],"window_passed":[]}
    if common_db.db_locked():
        report["skipped"]="locked"
        return report
    settings=_schedules.get_settings()
    with _lock:queued=sorted(_queued)
    due=[]
    for schedule_id in queued:
        try:due.append((_schedules.raw(schedule_id),True))
        except ValueError:
            with _lock:_queued.discard(schedule_id)
    if settings["enabled"]:
        listed={row["id"] for row,_manual in due}
        for row in _schedules.enabled_rows():
            planned=_schedules.parse_iso(row["next_run_at"])
            if row["id"] not in listed and planned is not None and planned<=now:due.append((row,False))
    elif not due:
        report["skipped"]="off"
        return report
    for row,manual in due:
        schedule_id=row["id"]
        with _lock:
            busy=schedule_id in _active
            running=len(_active)
            waiting=_waiting.get(schedule_id)
            deferred=schedule_id in _deferred
        if busy:continue
        planned=now if manual else _schedules.parse_iso(row["next_run_at"])
        caught_up=False
        if not manual and waiting:
            following=_schedules.next_run(row["spec"],planned)
            if following is None or following<=now:
                _window_passed(row,waiting,now)
                report["window_passed"].append(schedule_id)
                continue
        elif not manual and not deferred and (now-planned).total_seconds()>MISSED_GRACE_SECONDS:
            late=(now-planned).total_seconds()
            if not (settings["catch_up"] and late<_schedules.CATCH_UP_LIMIT_SECONDS):
                _record_missed(row,planned,now)
                report["missed"].append(schedule_id)
                continue
            caught_up=True
        if running>=settings["max_concurrent"]:
            with _lock:
                if manual:_queued.add(schedule_id)
                else:_deferred.setdefault(schedule_id,_schedules.iso(planned))
            report["deferred"].append(schedule_id)
            continue
        launch(row,planned,manual,now,caught_up,inline)
        report["started"].append(schedule_id)
    return report
def _advance(row,planned,now,ran=True):
    once=row["spec"].get("type")=="once"
    upcoming=None if once else _schedules.next_run(row["spec"],max(now,planned))
    _schedules.set_run_times(row["id"],last_run_at=_schedules.iso(now) if ran else None,next_run_at=_schedules.iso(upcoming) if upcoming else "",enabled=False if once or upcoming is None else None)
def _record_missed(row,planned,now):
    _schedules.add_log(row["id"],_schedules.iso(planned),"missed","Missed while LOYA was closed or locked"+(" (more than 2 hours late, so it did not catch up)" if _schedules.get_settings().get("catch_up") else ""),ended_at=_schedules.iso(now))
    _advance(row,planned,now,False)
    notify(f"Scheduled run '{row['name']}' was missed while LOYA was closed or locked.","info",_place(row))
def _window_passed(row,waiting,now):
    with _lock:_waiting.pop(row["id"],None)
    _schedules.update_log(waiting["log_id"],state="skipped",ended_at=_schedules.iso(now),message="The project test window did not open before the next run time.")
    _advance(row,_schedules.parse_iso(waiting["planned"]) or now,now,False)
    notify(f"Scheduled run '{row['name']}' was skipped: it stayed outside the project test window.","info",_place(row))
def launch(row,planned,manual=False,now=None,caught_up=False,inline=False):
    now=now or _schedules.utc_now()
    schedule_id=row["id"]
    with _lock:
        _active[schedule_id]={"planned":_schedules.iso(planned),"started":_schedules.iso(now)}
        _queued.discard(schedule_id)
        _deferred.pop(schedule_id,None)
        waiting=_waiting.get(schedule_id)
    try:
        if waiting:
            log_id=waiting["log_id"]
            _schedules.update_log(log_id,state="running",started_at=_schedules.iso(now))
        else:log_id=_schedules.add_log(schedule_id,_schedules.iso(planned),"running","Caught up after LOYA was closed" if caught_up else ("Run now" if manual else ""),started_at=_schedules.iso(now))
    except Exception:
        with _lock:_active.pop(schedule_id,None)
        raise
    trigger="manual" if manual else "catch_up" if caught_up else "schedule"
    if inline:return _worker(row,planned,manual,log_id,now,trigger)
    threading.Thread(target=_worker,args=(row,planned,manual,log_id,now,trigger),name="loya-schedule-run",daemon=True).start()
    return None
def _worker(row,planned,manual,log_id,now,trigger="schedule"):
    try:return execute(row,planned,log_id,manual,now,trigger)
    except Exception as error:
        _log("[-]",f"schedule {row['id']} failed ({error})")
        try:_schedules.update_log(log_id,state="failed",ended_at=_schedules.iso(_schedules.utc_now()),message="The run could not start: "+str(error))
        except Exception:pass
        return {"state":"failed"}
    finally:
        with _lock:_active.pop(row["id"],None)
def run_now(schedule_id):
    if common_db.db_locked():raise ValueError("LOYA is locked.")
    row=_schedules.raw(schedule_id)
    problem=_schedules.approval_problem(row)
    if problem:
        _schedules.set_run_times(row["id"],state=problem[0],enabled=False)
        raise ValueError(problem[1])
    now=_schedules.utc_now()
    with _lock:
        if row["id"] in _active:raise ValueError("This schedule is running already.")
        full=len(_active)>=_schedules.get_settings()["max_concurrent"]
        if full:_queued.add(row["id"])
    if full:return {"started":False,"queued":True}
    launch(row,now,True,now)
    return {"started":True,"queued":False}
def _project_of(row):
    uid=_norm(row.get("project_uid"))
    if not uid:return None
    try:
        from Cores.Services.projects import store as _projects
        return _projects.by_uid(uid)
    except Exception:return None
def _place(row,project=None):
    project=project if project is not None else _project_of(row)
    if project:return {"kind":"project","id":project["id"],"name":project.get("name",""),"tab":"schedules"}
    return {"kind":"page","page":"chains"}
def _safe_name(text):return re.sub(r"[^A-Za-z0-9_-]","_",_norm(text))[:40] or "profile"
def execute(row,planned,log_id,manual=False,now=None,trigger=""):
    now=now or _schedules.utc_now()
    schedule_id=row["id"]
    problem=_schedules.approval_problem(row,now)
    if problem:
        state,message=problem
        _schedules.set_run_times(schedule_id,state=state,enabled=False)
        _schedules.update_log(log_id,state="needs_approval",ended_at=_schedules.iso(now),message=message)
        notify(f"Scheduled run '{row['name']}' did not run: {message}","error",_place(row))
        return {"state":"needs_approval","message":message}
    source=_schedules.source_of(row["kind"] if row["kind"]!="diagram" else "chain",row.get("chain_id"),row.get("command_id"),row["spec"].get("command_src",""))
    needs_output=source["kind"]=="rescan" and _schedules.OUTPUT_KEY in {name.lower() for name in _schedules.element_names(source["texts"])}
    folder=tempfile.mkdtemp(prefix="loya_rescan_") if needs_output else None
    try:
        prepared=[]
        for target_id in row["target_ids"]:
            output_path=os.path.join(folder,"scan_"+_safe_name(target_id)+".out") if folder else None
            item=_schedules.resolve_target(source,row,target_id,output_path,True,now)
            item["output_path"]=output_path
            prepared.append(item)
        ready=[item for item in prepared if item["state"]=="ready"]
        if not ready and not manual and any(item["state"]=="waiting" for item in prepared):
            with _lock:_waiting[schedule_id]={"planned":_schedules.iso(planned),"log_id":log_id}
            _schedules.update_log(log_id,state="waiting",message="Waiting for the project test window.",summary={"targets":[_skipped(item) for item in prepared]})
            return {"state":"waiting"}
        with _lock:_waiting.pop(schedule_id,None)
        if not manual:_advance(row,planned,now)
        else:_schedules.set_run_times(schedule_id,last_run_at=_schedules.iso(now))
        results=[]
        for item in prepared:
            if item["state"]!="ready":
                results.append(_skipped(item))
                continue
            if _stop_event().is_set():
                results.append({"target_id":item["target_id"],"name":item["name"],"state":"stopped","reason":"LOYA closed before this profile ran.","run_ref":""})
                continue
            results.append(run_target(source,row,item))
        return _finish(row,log_id,results,trigger or ("manual" if manual else "schedule"))
    finally:
        if folder:shutil.rmtree(folder,ignore_errors=True)
def _skipped(item):return {"target_id":item["target_id"],"name":item["name"],"state":"skipped","reason":" ".join(item["reasons"])[:400] or "Skipped.","run_ref":""}
def run_target(source,row,item):
    base={"target_id":item["target_id"],"name":item["name"],"state":"failed","reason":"","run_ref":""}
    try:
        if source["kind"]=="chain":return dict(base,**_run_chain(row,item))
        if source["kind"]=="diagram":return dict(base,**_run_diagram(row,item))
        return dict(base,**_run_rescan(row,item))
    except Exception as error:
        return dict(base,reason=_schedules.scrub(str(error))[:400] or "The run failed.")
def _wait(check,cancel):
    stop=_stop_event()
    waited=0
    while waited<RUN_TIMEOUT_SECONDS:
        if not check():return "ended"
        if stop.wait(POLL_SECONDS):
            cancel()
            return "stopped"
        waited+=POLL_SECONDS
    cancel()
    return "timeout"
def _run_chain(row,item):
    from Cores.Services import terminal_service as _terminal
    started=_terminal.start_chain("",item["items"],"stop","schedule",row["name"][:120],{"target_id":item["target_id"],"name":item["name"]},None,item["values"],None,row.get("project_uid",""))
    chain_id=started["chain_id"]
    outcome=_wait(lambda:bool((_terminal.chain_status(chain_id) or {}).get("active")),lambda:_terminal.cancel_chain(chain_id))
    status=_terminal.chain_status(chain_id) or {"steps":[],"failed":0}
    if outcome!="ended":return {"state":"stopped" if outcome=="stopped" else "failed","reason":"LOYA closed while it ran." if outcome=="stopped" else "Timed out.","run_ref":chain_id}
    bad=[step for step in status["steps"] if step.get("state") in ("failed","killed","orphaned")]
    if bad:return {"state":"failed","reason":"Step "+str(int(bad[0].get("chain_pos") or 0)+1)+" failed"+(" (exit code "+str(bad[0].get("exit_code"))+")" if bad[0].get("exit_code") is not None else "")+".","run_ref":chain_id}
    return {"state":"done","reason":"","run_ref":chain_id}
def _run_diagram(row,item):
    from Cores.Services import flow_engine as _flow_engine
    from Cores.Services import flow_service as _flow_service
    _flow_engine.prepare_scope(int(row["chain_id"]),{"project_uid":_norm(row.get("project_uid")),"allow":False,"path":"schedule"})
    try:started=_flow_service.run(int(row["chain_id"]),{"mode":"run","source":"schedule","confirmed":True,"target_id":item["target_id"],"from_node":_schedules.entry_node_of(row.get("spec")) or None,"fingerprint":(item.get("diagram") or {}).get("fingerprint")})
    finally:_flow_engine.drop_scope(int(row["chain_id"]))
    run_id=started["run_id"]
    def running():
        found=_flow_service.wait(run_id,POLL_SECONDS)
        return _norm(found.get("state")) not in FLOW_END_STATES
    outcome=_wait(running,lambda:_flow_service.stop(run_id))
    final=_flow_service.run_status(run_id)
    state=_norm(final.get("state"))
    if outcome!="ended":return {"state":"stopped" if outcome=="stopped" else "failed","reason":"LOYA closed while it ran." if outcome=="stopped" else "Timed out.","run_ref":run_id}
    out={"state":"done" if state=="done" else "failed","reason":"" if state=="done" else (_norm(final.get("reason")) or state.capitalize()),"run_ref":run_id}
    entities=diagram_entity_diff(final)
    if entities["total"]:out["entity_diff"]=entities
    return out
def _run_rescan(row,item):
    from Cores.Services import terminal_service as _terminal
    from Cores.Services import scan_import as _scan_import
    job=dict(item["items"][0],profile={"target_id":item["target_id"],"name":item["name"]})
    started=_terminal.start_batch("",[job],1,"schedule",row.get("project_uid",""))
    job_key=started["job_keys"][0]
    outcome=_wait(lambda:_norm((_terminal.get_job(job_key) or {}).get("state")) in JOB_OPEN_STATES,lambda:_terminal.cancel_batch_job(job_key))
    if outcome!="ended":return {"state":"stopped" if outcome=="stopped" else "failed","reason":"LOYA closed while it ran." if outcome=="stopped" else "Timed out.","run_ref":job_key}
    finished=_terminal.get_job(job_key) or {}
    path=item.get("output_path")
    text=_scan_import.read_file(path) if path and os.path.isfile(path) else _terminal.batch_output(job_key,True)
    if not _norm(text):return {"state":"failed","reason":"The scan wrote no output"+(" (exit code "+str(finished.get("exit_code"))+")" if finished.get("exit_code") is not None else "")+".","run_ref":job_key}
    diff=import_rescan(row["workspace_id"],item["target_id"],text,row["name"])
    entities=diff.pop("entity_diff",None)
    state="done" if finished.get("state")=="done" else "failed"
    out={"state":state,"reason":"" if state=="done" else "The scan ended with exit code "+str(finished.get("exit_code"))+"; its output was imported.","run_ref":job_key,"diff":diff}
    if entities and entities.get("total"):out["entity_diff"]=entities
    return out
def port_map(row):
    profile=(row or {}).get("profile") if isinstance((row or {}).get("profile"),dict) else {}
    out={}
    for entry in profile.get("ports") or []:
        if not isinstance(entry,dict) or entry.get("stale") or _norm(entry.get("status")).lower()!="open":continue
        try:port=int(entry.get("port"))
        except (TypeError,ValueError):continue
        key=(_norm(entry.get("host_address")),port,_norm(entry.get("protocol") or "tcp").lower())
        out[key]=" ".join(part for part in (_norm(entry.get("service")),_norm(entry.get("product")),_norm(entry.get("version"))) if part)
    return out
def _port_text(key,service):return f"{key[0] or '?'} {key[1]}/{key[2]}"+(f" {service}" if service else "")
def port_diff(before,after):
    added=sorted(set(after)-set(before))
    closed=sorted(set(before)-set(after))
    changed=sorted(key for key in set(before)&set(after) if before[key]!=after[key])
    lines=["+ "+_port_text(key,after[key]) for key in added]+["- "+_port_text(key,before[key]) for key in closed]+["~ "+_port_text(key,before[key])+" -> "+(after[key] or "unknown") for key in changed]
    return {"new":len(added),"closed":len(closed),"changed":len(changed),"lines":lines[:DIFF_LINES_MAX]}
def import_rescan(workspace_id,target_id,text,label=""):
    from Cores.Services import flow_nodes as _flow_nodes
    from Cores.Services import scan_import as _scan_import
    from Cores.Services import targets_service as _targets_service
    from Cores.Services.profiles import ingest as _ingest
    from Cores.Services.profiles import model as _model
    parsed=_scan_import.parse(text,"auto")
    batch=_scan_import.profile_batch(parsed,{},("Scheduled: "+_norm(label))[:200])
    store=_targets_service.Store(workspace_id)
    row=store.get_target(target_id)
    before=port_map(row)
    osint=_scan_import.is_osint(parsed.get("format"))
    entities_before=_flow_nodes.profile_entities(row) if osint else []
    by="schedule" if "schedule" in _model.IMPORT_BY else "chain"
    result=_ingest.commit(store,target_id,batch,by)
    fresh=_targets_service.Store(workspace_id).get_target(target_id)
    after=port_map(fresh)
    diff=port_diff(before,after)
    diff["import_id"]=result.get("import_id","")
    diff["format"]=_norm(parsed.get("format"))
    if osint:diff["entity_diff"]=_flow_nodes.entity_counts(_flow_nodes.compute_diff(entities_before,_flow_nodes.profile_entities(fresh),"entities"))
    return diff
def diagram_entity_diff(status):
    totals={"new":{},"removed":{},"changed":{}}
    for record in ((status or {}).get("nodes") or {}).values():
        counts=((record or {}).get("output") or {}).get("entity_diff") if isinstance(record,dict) else None
        if not isinstance(counts,dict):continue
        for change in totals:
            for type_name,count in (counts.get(change) or {}).items():
                if isinstance(count,int) and count>0:totals[change][str(type_name)[:40]]=totals[change].get(str(type_name)[:40],0)+count
    totals["total"]=sum(sum(counts.values()) for counts in totals.values())
    return totals
def entity_text(results):
    from Cores.Services import flow_nodes as _flow_nodes
    parts=[]
    for item in results:
        counts=item.get("entity_diff") if isinstance(item.get("entity_diff"),dict) else None
        text=_flow_nodes.entity_summary(counts) if counts else ""
        if text:parts.append((_norm(item.get("name"))[:80] or _norm(item.get("target_id")) or "Profile")+": "+text)
    return "; ".join(parts)
def _overall(results):
    states=[item["state"] for item in results]
    if states and all(state=="done" for state in states):return "done"
    if "done" in states:return "partial"
    if any(state in ("failed","stopped") for state in states):return "failed"
    return "skipped"
def _message(row,state,results):
    counts={}
    for item in results:counts[item["state"]]=counts.get(item["state"],0)+1
    parts=[f"{count} {name}" for name,count in sorted(counts.items())]
    verb={"done":"finished","partial":"partly finished","failed":"failed","skipped":"was skipped"}.get(state,state)
    text=f"Scheduled run '{row['name']}' {verb}: "+", ".join(parts)
    diffs=[item["diff"] for item in results if isinstance(item.get("diff"),dict)]
    if diffs:text+=". Ports: %d new, %d closed, %d changed"%(sum(d["new"] for d in diffs),sum(d["closed"] for d in diffs),sum(d["changed"] for d in diffs))
    entities=entity_text(results)
    if entities:text+=". "+entities
    reasons=[item["reason"] for item in results if item["state"]!="done" and item.get("reason")]
    if reasons and state!="done":text+=". "+reasons[0]
    return text
def _finish(row,log_id,results,trigger="schedule"):
    state=_overall(results)
    message=_message(row,state,results)
    summary={"trigger":trigger,"targets":[{key:item.get(key) for key in ("target_id","name","state","reason","run_ref")} for item in results]}
    diffs=[dict(item["diff"],target_id=item["target_id"],name=item["name"]) for item in results if isinstance(item.get("diff"),dict)]
    if diffs:summary["diff"]=diffs
    entity_diffs=[dict(item["entity_diff"],target_id=item["target_id"],name=item["name"]) for item in results if isinstance(item.get("entity_diff"),dict)]
    if entity_diffs:summary["entity_diff"]=entity_diffs
    refs=",".join(item["run_ref"] for item in results if item.get("run_ref"))
    _schedules.update_log(log_id,state=state,ended_at=_schedules.iso(_schedules.utc_now()),run_ref=refs[:200],summary=summary,message=message)
    project=_project_of(row)
    if project:_project_event(project,row,state,message,diffs)
    notify(message,"success" if state=="done" else "error" if state in ("failed","partial") else "info",_place(row,project))
    _send_to_channels(row,state,results)
    return {"state":state,"results":results,"message":message}
def _send_to_channels(row,state,results):
    try:
        from Cores.Services import notify_channels as _channels
        _channels.schedule_finished(row,state,results)
    except Exception as error:_log("[-]",f"channel message not queued ({type(error).__name__})")
def _project_event(project,row,state,message,diffs):
    try:
        from Cores.Services.projects import store as _projects
        detail=message
        for diff in diffs:detail+="\n"+_norm(diff.get("name"))+":\n"+"\n".join(diff.get("lines") or [])
        _projects.add_event(project["id"],"schedule_run",f"Scheduled run '{row['name'][:120]}' {state}",_schedules.scrub(detail)[:3900],"schedule",row["uid"],"system")
    except Exception as error:_log("[*]",f"project event not added ({error})")
