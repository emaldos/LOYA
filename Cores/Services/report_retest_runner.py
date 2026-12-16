import re,html,json,uuid,threading
from datetime import datetime
from Cores.Services import reports_service as _reports
from Cores.Services import evidence_service as _evidence
RESULTS=("fixed","not_fixed","partially_fixed")
PROPOSAL_LABELS={"fixed":"Fixed","not_fixed":"Still open","":"Review by hand"}
ORIGIN_KINDS=("command","chain","manual")
JOB_RUNNING=("running","queued","pending","waiting")
CHAIN_FINAL=("done","failed","cancelled","timeout")
FIXED_SHARE=0.5
DIFF_ROWS=40
RUN_MEMORY=400
CONFIRM_REFUSED="Confirm the retest list before anything runs."
NOT_RUNNABLE="This finding has no command to run again. Retest it by hand."
UNKNOWN_RUN="This retest run is not known. Start it again."
_KNOWN_SOURCES=("","evidence","note","library","manual","profile","osint")
_CHAIN_NOTE_RX=re.compile(r"run ([A-Za-z0-9_-]{4,64})\s*$")
_TAG_RX=re.compile(r"<[^>]+>")
_RUNS={}
_LOCK=threading.Lock()
def _terminal():
    from Cores.Services import terminal_service
    return terminal_service
def _flows():
    from Cores.Services import flow_service
    return flow_service
def _diff(before,after):
    from Cores.Services import flow_nodes
    return flow_nodes.compute_diff(str(before or ""),str(after or ""),"lines")
def _audit(event,detail,success=True):
    try:
        from Cores.Services import security_service
        security_service.log_audit_event(event,str(detail)[:600],bool(success))
    except Exception:pass
def _today():return datetime.now().strftime("%Y-%m-%d")
def _plain(text):return html.unescape(_TAG_RX.sub("",str(text or ""))).strip()
def _finding_id(value):
    try:return int(value)
    except (TypeError,ValueError):raise ValueError("Finding not found.")
def _original(finding):
    uid=str(finding.get("retest_of") or "")
    if not uid:return None
    with _reports._db() as con:row=con.execute("SELECT id FROM ReportFindings WHERE uid=?",(uid,)).fetchone()
    if not row:return None
    try:return _reports.get_finding(row[0])
    except ValueError:return None
def _evidence_rows(findings):
    uids=[]
    for finding in findings:
        source=finding.get("source") if isinstance(finding.get("source"),dict) else {}
        wanted=[str(entry.get("evidence_uid") or "") for entry in finding.get("evidence") or [] if isinstance(entry,dict)]
        if source.get("kind")=="evidence":wanted.append(str(source.get("ref") or ""))
        for uid in wanted:
            if uid and uid not in uids:uids.append(uid)
    rows=[]
    for uid in uids:
        try:rows.append(_evidence.get(uid))
        except Exception:continue
    return rows
def _holds_finding(value,finding_ids):
    if isinstance(value,dict):
        if value.get("finding_id") in finding_ids:return True
        return any(_holds_finding(item,finding_ids) for item in value.values())
    if isinstance(value,list):return any(_holds_finding(item,finding_ids) for item in value)
    return False
def _created_findings(value,found=None):
    found=[] if found is None else found
    if isinstance(value,dict):
        number=value.get("finding_id")
        if isinstance(number,int) and not isinstance(number,bool) and number not in found:found.append(number)
        for item in value.values():_created_findings(item,found)
    elif isinstance(value,list):
        for item in value:_created_findings(item,found)
    return found
def _chain_row(row):
    if not row or row[1] in (None,""):return None
    return {"run_id":str(row[0]),"chain_id":int(row[1]),"chain_name":str(row[2] or "Chain"),"target":str(row[3] or "")}
def _chain_origin(finding_ids,evidence_rows):
    with _reports._db() as con:
        for finding_id in finding_ids:
            rows=con.execute("SELECT run_id,playbook_id,chain_name,target,data FROM ChainRuns WHERE data LIKE ? OR data LIKE ? ORDER BY id DESC LIMIT 50",('%"finding_id": '+str(finding_id)+"%",'%"finding_id":'+str(finding_id)+"%")).fetchall()
            for row in rows:
                try:data=json.loads(row[4] or "{}")
                except ValueError:continue
                if _holds_finding(data,(finding_id,)) and _chain_row(row):return _chain_row(row)
        for item in evidence_rows:
            if item.get("source")!="chain":continue
            match=_CHAIN_NOTE_RX.search(str((item.get("meta") or {}).get("notes") or ""))
            if not match:continue
            found=_chain_row(con.execute("SELECT run_id,playbook_id,chain_name,target FROM ChainRuns WHERE run_id=?",(match.group(1),)).fetchone())
            if found:return found
    return None
def _chain_exists(chain_id):
    try:return bool(_flows().get(chain_id))
    except Exception:return False
def origin_of(finding):
    original=_original(finding)
    findings=[finding]+([original] if original else [])
    rows=_evidence_rows(findings)
    baseline=original or finding
    chain=_chain_origin([item["id"] for item in findings],rows)
    if chain and _chain_exists(chain["chain_id"]):return dict(chain,kind="chain",label="Run the chain "+chain["chain_name"]+" again",baseline=_plain(baseline.get("description")),reason="")
    command=next((row for row in rows if row.get("kind")=="command" and str(row.get("command") or "").strip()),None)
    if command:return {"kind":"command","command":command["command"].strip(),"evidence_uid":command["uid"],"project_uid":command.get("project_uid") or "","target":command.get("target") or "","label":command["command"].strip(),"reason":""}
    source=baseline.get("source") if isinstance(baseline.get("source"),dict) else {}
    kind=str(source.get("kind") or "")
    if chain:reason="The chain that created this finding no longer exists."
    elif kind and kind not in _KNOWN_SOURCES:reason="This finding came from a "+kind+" import and no command was stored with it. Run the tool again and compare by hand."
    else:reason="No terminal command or chain run is linked to this finding."
    return {"kind":"manual","label":"Manual retest","reason":reason}
def _item(finding,number):
    origin=origin_of(finding)
    return {"finding_id":finding["id"],"title":finding.get("title") or "Untitled finding","number":number,"severity":finding.get("severity") or "info","status":finding.get("status") or "open","retest_status":finding.get("retest_status") or "","origin":origin["kind"],"label":origin["label"],"reason":origin.get("reason") or "","command":origin.get("command") or "","chain_id":origin.get("chain_id"),"chain_name":origin.get("chain_name") or "","target":origin.get("target") or "","project_uid":origin.get("project_uid") or ""}
def plan(report_id,finding_ids=None):
    report=_reports.get_report(report_id)
    wanted=None if finding_ids is None else {_finding_id(value) for value in (finding_ids if isinstance(finding_ids,(list,tuple)) else [finding_ids])}
    items=[]
    for index,finding in enumerate(report.get("findings") or []):
        if wanted is not None and finding["id"] not in wanted:continue
        items.append(_item(finding,str(finding.get("original_number") or "") or "F-%02d"%(index+1)))
    counts={kind:sum(1 for item in items if item["origin"]==kind) for kind in ORIGIN_KINDS}
    return {"report_id":report["id"],"is_retest":bool((report.get("options") or {}).get("retest_of")),"items":items,"counts":counts}
def _remember(run_key,entry):
    with _LOCK:
        while len(_RUNS)>=RUN_MEMORY:_RUNS.pop(next(iter(_RUNS)))
        _RUNS[run_key]=entry
def _entry(run_key):
    with _LOCK:entry=_RUNS.get(str(run_key or ""))
    if entry is None:raise ValueError(UNKNOWN_RUN)
    return entry
def start(finding_id,confirmed=False):
    if confirmed is not True:raise ValueError(CONFIRM_REFUSED)
    finding=_reports.get_finding(_finding_id(finding_id))
    origin=origin_of(finding)
    if origin["kind"]!="command":raise ValueError(NOT_RUNNABLE)
    run_key="rt"+uuid.uuid4().hex[:10]
    title=finding.get("title") or "Untitled finding"
    _terminal().start_batch("",[{"job_key":run_key,"command":origin["command"],"label":"Retest: "+title[:60]}],1,"retest",origin["project_uid"])
    _remember(run_key,{"kind":"command","finding_id":finding["id"],"title":title,"command":origin["command"],"evidence_uid":origin["evidence_uid"],"project_uid":origin["project_uid"],"proposal":None})
    _audit("report_retest_run","Retest command started for finding "+str(finding["id"])+" '"+title[:120]+"': "+origin["command"][:300])
    return {"run_key":run_key,"kind":"command","finding_id":finding["id"]}
def chain_request(finding_id,confirmed=False):
    if confirmed is not True:raise ValueError(CONFIRM_REFUSED)
    finding=_reports.get_finding(_finding_id(finding_id))
    origin=origin_of(finding)
    if origin["kind"]!="chain":raise ValueError("This finding was not created by a chain.")
    return {"finding_id":finding["id"],"chain_id":origin["chain_id"],"chain_name":origin["chain_name"],"target":origin["target"]}
def chain_started(finding_id,run_id):
    finding=_reports.get_finding(_finding_id(finding_id))
    origin=origin_of(finding)
    if origin["kind"]!="chain":raise ValueError("This finding was not created by a chain.")
    run_key=str(run_id or "")
    status=_flows().run_status(run_key)
    if str(status.get("playbook_id"))!=str(origin["chain_id"]):raise ValueError("This run belongs to another chain.")
    title=finding.get("title") or "Untitled finding"
    _remember(run_key,{"kind":"chain","finding_id":finding["id"],"title":title,"chain_id":origin["chain_id"],"chain_name":origin["chain_name"],"baseline":origin["baseline"],"known":_created_findings(status),"proposal":None})
    _audit("report_retest_run","Retest chain run "+run_key+" started for finding "+str(finding["id"])+" '"+title[:120]+"': chain "+origin["chain_name"][:120])
    return {"run_key":run_key,"kind":"chain","finding_id":finding["id"]}
def status(run_key):
    entry=_entry(run_key)
    if entry["kind"]=="command":
        job=_terminal().get_job(run_key) or {}
        state=str(job.get("state") or "failed")
        return {"run_key":str(run_key),"kind":"command","finding_id":entry["finding_id"],"state":state,"finished":state not in JOB_RUNNING,"waiting_approval":False}
    found=_flows().run_status(run_key)
    state=str(found.get("state") or "")
    return {"run_key":str(run_key),"kind":"chain","finding_id":entry["finding_id"],"state":state,"finished":state in CHAIN_FINAL,"waiting_approval":bool(found.get("approval"))}
def _propose(state_ok,difference):
    if not state_ok:return "","The run did not finish cleanly, so nothing is proposed."
    if not difference["changed"]:return "not_fixed","The new output matches the original evidence."
    gone=len(difference["removed"]);kept=int(difference["unchanged"] or 0)
    if gone/max(1,gone+kept)>=FIXED_SHARE:return "fixed","Most of the original evidence is gone from the new output ("+difference["summary"]+")."
    return "not_fixed","Most of the original evidence is still in the new output ("+difference["summary"]+")."
def _result(run_key,entry,proposal,why,difference,evidence_uid,state,exit_code=None):
    entry["proposal"]=proposal;entry["why"]=why
    _audit("report_retest_result","Retest of finding "+str(entry["finding_id"])+" '"+entry["title"][:120]+"' finished ("+state+"): proposed "+PROPOSAL_LABELS[proposal]+". "+why)
    return {"run_key":str(run_key),"kind":entry["kind"],"finding_id":entry["finding_id"],"state":state,"exit_code":exit_code,"proposal":proposal,"proposal_label":PROPOSAL_LABELS[proposal],"why":why,"summary":difference["summary"],"added":[str(line) for line in difference["added"][:DIFF_ROWS]],"removed":[str(line) for line in difference["removed"][:DIFF_ROWS]],"unchanged":int(difference["unchanged"] or 0),"evidence_uid":evidence_uid}
def _collect_command(run_key,entry):
    terminal=_terminal()
    job=terminal.get_job(run_key) or {}
    state=str(job.get("state") or "failed")
    output=terminal.batch_output(run_key,True)
    saved=_evidence.save_job({"command":entry["command"],"output":output,"job_key":str(run_key),"exit_code":job.get("exit_code"),"source":"retest","title":"Retest: "+entry["title"][:180],"started_at":job.get("started_at"),"ended_at":job.get("ended_at"),"cwd":job.get("cwd"),"project_uid":entry["project_uid"]})
    _evidence.link_finding(saved["uid"],entry["finding_id"],"Retest output "+_today(),True)
    try:before=_evidence.get(entry["evidence_uid"])["content"]
    except Exception:before=""
    difference=_diff(before,saved["content"])
    started=job.get("exit_code") is not None or bool(str(output).strip())
    proposal,why=_propose(state!="killed" and started,difference)
    return _result(run_key,entry,proposal,why,difference,saved["uid"],state,job.get("exit_code"))
def _collect_chain(run_key,entry):
    flows=_flows()
    found=flows.run_status(run_key)
    state=str(found.get("state") or "")
    created=[number for number in _created_findings(found) if number not in entry["known"]]
    after=""
    for number in created:
        try:after=_plain(_reports.get_finding(number).get("description"));break
        except ValueError:continue
    try:log=flows.run_log_text(run_key)
    except Exception:log=""
    saved=_evidence.save_text({"title":"Retest chain run: "+entry["title"][:160],"content":log or "The chain run "+str(run_key)+" left no log.","source":"retest","tags":["retest","chain"],"notes":"Chain '"+entry["chain_name"]+"', run "+str(run_key)})
    _evidence.link_finding(saved["uid"],entry["finding_id"],"Retest chain run "+_today(),True)
    difference=_diff(entry["baseline"],after)
    if state!="done":proposal,why="","The chain run ended as "+(state or "unknown")+", so nothing is proposed."
    elif not created:proposal,why="fixed","The chain ran to the end and did not raise the finding again."
    else:proposal,why="not_fixed","The chain raised the finding again ("+difference["summary"]+")."
    return _result(run_key,entry,proposal,why,difference,saved["uid"],state)
def collect(run_key):
    entry=_entry(run_key)
    if entry.get("result"):return entry["result"]
    if not status(run_key)["finished"]:raise ValueError("The retest run is still going.")
    entry["result"]=_collect_command(run_key,entry) if entry["kind"]=="command" else _collect_chain(run_key,entry)
    return entry["result"]
def confirm(finding_id,result,run_key=""):
    key=str(result or "").strip().lower()
    if key not in RESULTS:raise ValueError("Pick Fixed, Partially fixed or Still open.")
    finding=_reports.get_finding(_finding_id(finding_id))
    with _LOCK:entry=_RUNS.get(str(run_key or ""))
    if entry is not None and entry["finding_id"]!=finding["id"]:entry=None
    proposal=entry.get("proposal") if entry else None
    label=_reports.RETEST_LABELS[key]
    line="Automatic retest "+_today()+": "+("proposed "+PROPOSAL_LABELS[proposal]+", " if proposal is not None else "")+"confirmed "+label+"."+(" "+entry["why"] if entry and entry.get("why") else "")
    notes=str(finding.get("retest_notes") or "").rstrip()
    updated=_reports.update_finding(finding["id"],{"retest_status":key,"retest_date":_today(),"retest_notes":(notes+"\n" if notes else "")+line})
    _audit("report_retest_status","Retest status of finding "+str(finding["id"])+" '"+str(finding.get("title") or "")[:120]+"' set to "+label+(" (proposed "+PROPOSAL_LABELS[proposal]+")" if proposal is not None else " (no proposal)")+", was "+(_reports.RETEST_LABELS.get(finding.get("retest_status") or "","Not retested"))+".")
    if entry is not None:
        with _LOCK:_RUNS.pop(str(run_key),None)
    return updated
def reset():
    with _LOCK:_RUNS.clear()
