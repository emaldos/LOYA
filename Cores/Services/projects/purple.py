import html,json,secrets,threading
from datetime import datetime,timezone
from Cores import common_db as _common_db
from Cores.Services import attack_index as _attack
from Cores.Services.projects import activity as _activity
from Cores.Services.projects import model as _model
from Cores.Services.projects import store as _store
OUTCOMES=("pending","detected","alerted","blocked","missed")
OUTCOME_LABELS={"pending":"Not reported yet","detected":"Detected","alerted":"Alerted","blocked":"Blocked","missed":"Missed"}
OUTCOME_HINTS={"pending":"The blue team has not answered yet.","detected":"Seen in logs or telemetry, no alert was raised.","alerted":"An alert was raised for an analyst.","blocked":"The action was stopped by a control.","missed":"Nothing was seen."}
SEEN=("detected","alerted","blocked")
COVERAGE_LABELS={"covered":"Covered","partial":"Partly covered","gap":"Gap","pending":"Waiting for the blue team"}
HISTORY_KINDS=("job","command_run")
SOURCES=("user","ai")
LIMITS={"command":4000,"target":200,"expected":2000,"detection_source":200,"blue_notes":4000,"notes":4000}
RUNS_MAX=2000
HISTORY_MAX=200
FORMATS=("csv","json","html")
JSON_FORMAT="loya-purple-team"
NOT_FOUND="Purple team run not found."
NO_RUNS="Record at least one technique run before exporting."
TABLES=(
    "CREATE TABLE IF NOT EXISTS PurpleRuns(id INTEGER PRIMARY KEY AUTOINCREMENT,uid TEXT NOT NULL UNIQUE,project_uid TEXT NOT NULL,technique_id TEXT NOT NULL,technique_name TEXT NOT NULL DEFAULT '',tactic TEXT NOT NULL DEFAULT '',ran_at TEXT NOT NULL,command TEXT NOT NULL DEFAULT '',target TEXT NOT NULL DEFAULT '',expected TEXT NOT NULL DEFAULT '',outcome TEXT NOT NULL DEFAULT 'pending',detection_source TEXT NOT NULL DEFAULT '',blue_notes TEXT NOT NULL DEFAULT '',notes TEXT NOT NULL DEFAULT '',history_kind TEXT NOT NULL DEFAULT '',history_ref TEXT NOT NULL DEFAULT '',source TEXT NOT NULL DEFAULT 'user',created_at TEXT NOT NULL,updated_at TEXT NOT NULL)",
    "CREATE INDEX IF NOT EXISTS idx_purple_runs_project ON PurpleRuns(project_uid,ran_at)",
)
COLUMNS=("id","uid","project_uid","technique_id","technique_name","tactic","ran_at","command","target","expected","outcome","detection_source","blue_notes","notes","history_kind","history_ref","source","created_at","updated_at")
EXPORT_COLUMNS=(("ran_at","Time (UTC)"),("technique_id","ATT&CK ID"),("technique_name","Technique"),("tactic","Tactic"),("target","Target"),("command","Command"),("expected","Expected detection"),("outcome_label","Blue team result"),("detection_source","Detected by"),("blue_notes","Blue team notes"),("notes","Operator notes"),("from_terminal","From LOYA terminal"),("url","ATT&CK link"))
_ready=set()
_schema_lock=threading.Lock()
def ensure(con):
    key=_common_db.db_path() or ""
    if key in _ready:return
    with _schema_lock:
        if key in _ready:return
        for statement in TABLES:con.execute(statement)
        con.commit()
        _ready.add(key)
def forget():
    with _schema_lock:_ready.clear()
class _Connection:
    def __enter__(self):
        self.inner=_store.connection()
        con=self.inner.__enter__()
        try:ensure(con)
        except Exception:
            self.inner.__exit__(None,None,None)
            raise
        return con
    def __exit__(self,kind,value,trace):return self.inner.__exit__(kind,value,trace)
def connection():return _Connection()
def _text(value):return _model.text(value)
def _audit(event,detail):
    try:
        from Cores.Services import security_service as _security
        _security.log_audit_event(event,detail,True)
    except Exception:pass
def attack_status():
    status=_attack.status()
    return {"available":bool(status["available"]),"version":status["attack_version"],"count":status["count"],"notice":status["notice"]}
def techniques(query="",limit=20):
    found=_attack.search(query,limit)
    return {"available":bool(found.get("available")),"version":found.get("attack_version",""),"results":found.get("results") or []}
def _technique(payload,current=None):
    technique_id=_text(payload.get("technique_id") if "technique_id" in payload else (current or {}).get("technique_id")).upper()
    if not _attack.TECHNIQUE_ID_RX.match(technique_id):raise ValueError("Pick an ATT&CK technique, like T1110 or T1110.003.")
    known=_attack.get(technique_id)
    if known is None and _attack.status()["available"]:raise ValueError(f"{technique_id} is not in the bundled ATT&CK index.")
    tactics=list(known["tactics"]) if known else []
    wanted=_text(payload.get("tactic") if "tactic" in payload else (current or {}).get("tactic"))
    tactic=next((name for name in tactics if name.lower()==wanted.lower()),tactics[0] if tactics else wanted[:80])
    name=((known["parent"]+": " if known["parent"] else "")+known["name"]) if known else _text((current or {}).get("technique_name"))[:200]
    return technique_id,name,tactic
def _moment(value,fallback):
    text=_text(value)
    if not text:return fallback
    stamp=_activity.iso(text)
    if not stamp:raise ValueError("Use a time like 2026-12-01T14:30.")
    return stamp
def _history_items(project_id):
    _project,items=_activity.collect(project_id,{"kinds":["job","command"],"limit":_activity.PAGE_MAX})
    return [item for item in items if item.get("ref_kind") in HISTORY_KINDS and item.get("ref")]
def history(project_id,query="",limit=50):
    words=[word for word in _text(query).lower().split() if word][:8]
    try:limit=max(1,min(HISTORY_MAX,int(limit)))
    except (TypeError,ValueError):limit=50
    out=[]
    for item in _history_items(project_id):
        if any(word not in item["title"].lower() for word in words):continue
        out.append({"kind":item["ref_kind"],"ref":item["ref"],"command":item["title"],"ran_at":item["ts"],"detail":item.get("detail") or "","source":item.get("source") or ""})
        if len(out)>=limit:break
    return {"items":out,"count":len(out)}
def _history_link(project_id,kind,ref):
    kind=_text(kind);ref=_text(ref)
    if not kind and not ref:return None
    if kind not in HISTORY_KINDS or not ref:raise ValueError("Link a terminal job or a command run of this project.")
    for item in _history_items(project_id):
        if item["ref_kind"]==kind and item["ref"]==ref:return item
    raise ValueError("That command is not in the terminal history of this project.")
def _row(cur,uid):
    row=cur.execute("SELECT "+",".join(COLUMNS)+" FROM PurpleRuns WHERE uid=?",(_text(uid),)).fetchone()
    return dict(zip(COLUMNS,row)) if row else None
def _rows(cur,project_uid):return [dict(zip(COLUMNS,row)) for row in cur.execute("SELECT "+",".join(COLUMNS)+" FROM PurpleRuns WHERE project_uid=? ORDER BY ran_at DESC,id DESC",(project_uid,)).fetchall()]
def _view(row,linked=None):
    out={key:row[key] for key in COLUMNS if key!="project_uid"}
    out["outcome"]=row["outcome"] if row["outcome"] in OUTCOMES else "pending"
    out["outcome_label"]=OUTCOME_LABELS[out["outcome"]]
    out["url"]=_attack.technique_url(row["technique_id"])
    out["from_terminal"]=bool(row["history_ref"])
    out["history_found"]=bool(row["history_ref"]) and (linked is None or (row["history_kind"],row["history_ref"]) in linked)
    return out
def coverage_of(counts):
    reported=sum(counts[name] for name in SEEN)+counts["missed"]
    if not reported:return "pending"
    if not counts["missed"]:return "covered"
    return "partial" if reported>counts["missed"] else "gap"
def _percent(part,whole):return round(100*part/whole) if whole else 0
def summary(runs):
    counts={name:0 for name in OUTCOMES}
    by_technique={};by_tactic={}
    for run in runs:
        outcome=run["outcome"] if run["outcome"] in OUTCOMES else "pending"
        counts[outcome]+=1
        technique=by_technique.setdefault(run["technique_id"],{"technique_id":run["technique_id"],"technique_name":run["technique_name"],"tactic":run["tactic"],"runs":0,"counts":{name:0 for name in OUTCOMES}})
        technique["runs"]+=1;technique["counts"][outcome]+=1
        tactic=by_tactic.setdefault(run["tactic"] or "No tactic",{"tactic":run["tactic"] or "No tactic","runs":0,"techniques":set(),"counts":{name:0 for name in OUTCOMES}})
        tactic["runs"]+=1;tactic["techniques"].add(run["technique_id"]);tactic["counts"][outcome]+=1
    reported=len(runs)-counts["pending"]
    seen=sum(counts[name] for name in SEEN)
    technique_rows=[]
    for item in sorted(by_technique.values(),key=lambda entry:entry["technique_id"]):
        state=coverage_of(item["counts"])
        technique_rows.append(dict(item,coverage=state,coverage_label=COVERAGE_LABELS[state]))
    tactic_rows=[]
    for item in sorted(by_tactic.values(),key=lambda entry:entry["tactic"]):
        answered=item["runs"]-item["counts"]["pending"]
        tactic_rows.append({"tactic":item["tactic"],"runs":item["runs"],"techniques":len(item["techniques"]),"counts":item["counts"],"seen_percent":_percent(sum(item["counts"][name] for name in SEEN),answered),"reported":answered})
    states=[row["coverage"] for row in technique_rows]
    return {"runs":len(runs),"reported":reported,"counts":counts,"techniques":len(technique_rows),"seen_percent":_percent(seen,reported),"alerted_percent":_percent(counts["alerted"]+counts["blocked"],reported),"blocked_percent":_percent(counts["blocked"],reported),"missed_percent":_percent(counts["missed"],reported),"coverage":{name:states.count(name) for name in COVERAGE_LABELS},"by_technique":technique_rows,"by_tactic":tactic_rows}
def _project_view(project):return {"id":int(project["id"]),"uid":project["uid"],"name":project["name"],"client":project["client"] or "","code":project["code"] or "","archived":bool(_text(project["archived_at"]))}
def list_runs(project_id,check_history=True):
    with connection() as con:
        cur=con.cursor()
        project=_store._row(cur,project_id)
        rows=_rows(cur,project["uid"])
    linked=None
    if check_history and any(row["history_ref"] for row in rows):
        try:linked={(item["ref_kind"],item["ref"]) for item in _history_items(project["id"])}
        except Exception:linked=None
    runs=[_view(row,linked) for row in rows]
    return {"project":_project_view(project),"runs":runs,"count":len(runs),"summary":summary(runs),"outcomes":[{"id":name,"label":OUTCOME_LABELS[name],"hint":OUTCOME_HINTS[name]} for name in OUTCOMES],"attack":attack_status()}
def save(project_id,payload,source="user"):
    payload=payload if isinstance(payload,dict) else {}
    source=source if source in SOURCES else "user"
    uid=_text(payload.get("uid"))
    with connection() as con:
        cur=con.cursor()
        project=_store._writable(_store._row(cur,project_id))
        current=_row(cur,uid) if uid else None
        if uid and (current is None or current["project_uid"]!=project["uid"]):raise ValueError(NOT_FOUND)
        total=int(cur.execute("SELECT COUNT(*) FROM PurpleRuns WHERE project_uid=?",(project["uid"],)).fetchone()[0])
    if current is None and total>=RUNS_MAX:raise ValueError(f"A project can hold up to {RUNS_MAX} purple team runs.")
    technique_id,technique_name,tactic=_technique(payload,current)
    link_sent="history_ref" in payload or "history_kind" in payload
    keep_link=current is not None and (not link_sent or (_text(payload.get("history_kind")),_text(payload.get("history_ref")))==(current["history_kind"],current["history_ref"]))
    found=_history_link(project["id"],payload.get("history_kind"),payload.get("history_ref")) if link_sent and not keep_link else None
    texts={}
    for key,cap in LIMITS.items():
        raw=payload.get(key) if key in payload else (current or {}).get(key)
        texts[key]=(_model.multiline(raw) if key in ("command","expected","blue_notes","notes") else " ".join(_text(raw).split()))[:cap]
    if found is not None and not texts["command"]:texts["command"]=found["title"][:LIMITS["command"]]
    outcome=_text(payload.get("outcome") if "outcome" in payload else (current or {}).get("outcome")).lower() or "pending"
    if outcome not in OUTCOMES:raise ValueError("The blue team result is detected, alerted, blocked, missed or pending.")
    stamp=_store.now()
    ran_at=_moment(payload.get("ran_at"),(found["ts"] if found is not None and found.get("ts") else "") or (current["ran_at"] if current else stamp))
    if not texts["command"] and not texts["expected"] and current is None and found is None and not texts["notes"]:raise ValueError("Write the command that ran or what the blue team should see.")
    row={"uid":current["uid"] if current else secrets.token_hex(16),"project_uid":project["uid"],"technique_id":technique_id,"technique_name":technique_name,"tactic":tactic,"ran_at":ran_at,"outcome":outcome,"history_kind":current["history_kind"] if keep_link else (found["ref_kind"] if found else ""),"history_ref":current["history_ref"] if keep_link else (found["ref"] if found else ""),"source":current["source"] if current else source,"created_at":current["created_at"] if current else stamp,"updated_at":stamp}
    row.update(texts)
    with _store._LOCK,connection() as con:
        cur=con.cursor()
        if current:cur.execute("UPDATE PurpleRuns SET "+",".join(f"{key}=?" for key in row if key!="uid")+" WHERE uid=?",[row[key] for key in row if key!="uid"]+[row["uid"]])
        else:cur.execute("INSERT INTO PurpleRuns("+",".join(row)+") VALUES("+",".join("?"*len(row))+")",list(row.values()))
        con.commit()
        saved=_row(cur,row["uid"])
    _audit("purple_run_saved",f"project {project['uid']} technique {technique_id} result {outcome}"+(" (from the terminal history)" if row["history_ref"] else "")+(" by the AI" if row["source"]=="ai" else ""))
    return _view(saved)
def delete(uid):
    with _store._LOCK,connection() as con:
        cur=con.cursor()
        row=_row(cur,uid)
        if row is None:raise ValueError(NOT_FOUND)
        cur.execute("DELETE FROM PurpleRuns WHERE uid=?",(row["uid"],))
        con.commit()
    _audit("purple_run_deleted",f"project {row['project_uid']} technique {row['technique_id']} run deleted")
    return {"deleted":True}
def export_rows(project_id):
    data=list_runs(project_id,False)
    scrub=_activity.scrubber(data["project"]["uid"])
    rows=[]
    for run in sorted(data["runs"],key=lambda item:(item["ran_at"],item["id"])):
        row={key:run[key] for key in ("ran_at","technique_id","technique_name","tactic","outcome","url")}
        for key in LIMITS:row[key]=scrub(run[key])
        row["outcome_label"]=run["outcome_label"];row["from_terminal"]="yes" if run["from_terminal"] else "no"
        rows.append(row)
    return data,rows
def _cell(value):return html.escape(str(value if value is not None else ""),quote=True).replace("{","&#123;").replace("\n","<br>")
def _table(headers,rows):return "<table><thead><tr>"+"".join(f"<th>{_cell(label)}</th>" for label in headers)+"</tr></thead><tbody>"+"".join("<tr>"+"".join(f"<td>{cell}</td>" for cell in row)+"</tr>" for row in rows)+"</tbody></table>"
def summary_html(found):
    counts=found["counts"]
    lead=f"<p>{found['runs']} technique runs across {found['techniques']} ATT&amp;CK techniques. The blue team reported on {found['reported']} runs: {found['seen_percent']}% were seen (detected, alerted or blocked), {found['alerted_percent']}% raised an alert or were blocked, {found['blocked_percent']}% were blocked and {found['missed_percent']}% were missed.</p>"
    totals=_table(["Result","Runs"],[[_cell(OUTCOME_LABELS[name]),str(counts[name])] for name in OUTCOMES])
    tactics=_table(["Tactic","Techniques","Runs","Detected","Alerted","Blocked","Missed","Not reported","Seen"],[[_cell(row["tactic"]),str(row["techniques"]),str(row["runs"]),str(row["counts"]["detected"]),str(row["counts"]["alerted"]),str(row["counts"]["blocked"]),str(row["counts"]["missed"]),str(row["counts"]["pending"]),(str(row["seen_percent"])+"%") if row["reported"] else "-"] for row in found["by_tactic"]])
    techniques_table=_table(["ATT&CK ID","Technique","Tactic","Runs","Coverage"],[[_cell(row["technique_id"]),_cell(row["technique_name"]),_cell(row["tactic"]),str(row["runs"]),_cell(row["coverage_label"])] for row in found["by_technique"]])
    return lead+totals+"<h3>Coverage by tactic</h3>"+tactics+"<h3>Coverage by technique</h3>"+techniques_table
def runs_html(rows):
    table=_table(["Time (UTC)","Technique","Target","Command","Expected detection","Result","Blue team notes"],[[_cell(row["ran_at"][:16].replace("T"," ")),_cell(row["technique_id"]+" "+row["technique_name"])+(f"<br><em>{_cell(row['tactic'])}</em>" if row["tactic"] else ""),_cell(row["target"]),f"<code>{_cell(row['command'])}</code>" if row["command"] else "",_cell(row["expected"]),f"<strong>{_cell(row['outcome_label'])}</strong>"+(f"<br>{_cell(row['detection_source'])}" if row["detection_source"] else ""),_cell(row["blue_notes"])] for row in rows])
    return table
def report_sections(project_id):
    data,rows=export_rows(project_id)
    if not rows:raise ValueError(NO_RUNS)
    notice=data["attack"]["notice"]
    return data,rows,[{"kind":"custom","title":"Purple team coverage summary","content":summary_html(data["summary"])},{"kind":"custom","title":"Purple team technique runs","content":runs_html(rows)+(f"<p><em>{_cell(notice)}</em></p>" if notice else "")}]
def report_section(project_id):
    _data,_rows_found,sections=report_sections(project_id)
    return {"kind":"custom","title":"Purple team results","content":"<h3>Coverage summary</h3>"+sections[0]["content"]+"<h3>Technique runs</h3>"+sections[1]["content"]}
def _report(project_id):
    data,rows,sections=report_sections(project_id)
    project=data["project"]
    stamps=[row["ran_at"][:10] for row in rows if row["ran_at"]]
    report={"title":"Purple team results: "+project["name"],"status":"draft","meta":{"client":project["client"],"engagement":project["name"],"project_code":project["code"],"report_type":"Purple team exercise","start_date":min(stamps) if stamps else "","end_date":max(stamps) if stamps else "","classification":"Confidential"},"branding":{},"sections":[dict(section,position=index,id=index+1) for index,section in enumerate(sections)],"findings":[],"targets":[]}
    return data,rows,report
def filename(name,extension):return _activity._filename(name,"purple_team",extension)
def export(project_id,export_format="csv"):
    export_format=_text(export_format).lower() or "csv"
    if export_format not in FORMATS:raise ValueError("Export as csv, json or html.")
    if export_format=="html":
        from Cores.Services import report_export as _report_export
        data,rows,report=_report(project_id)
        content=_report_export.build_html(report,{"include_appendices":False})
    else:
        data,rows=export_rows(project_id)
        if not rows:raise ValueError(NO_RUNS)
        if export_format=="csv":content=_activity.to_csv(rows,EXPORT_COLUMNS)
        else:content=json.dumps({"format":JSON_FORMAT,"version":1,"app":"LOYA NG","generated_at":datetime.now(timezone.utc).isoformat(),"project":{key:data["project"][key] for key in ("uid","name","client","code")},"attack_version":data["attack"]["version"],"summary":data["summary"],"runs":[{key:row[key] for key in ("ran_at","technique_id","technique_name","tactic","target","command","expected","outcome","detection_source","blue_notes","notes","url")}|{"from_terminal":row["from_terminal"]=="yes"} for row in rows]},ensure_ascii=False,indent=2)+"\n"
    _audit("purple_export",f"project {data['project']['uid']} purple team results exported as {export_format}, {len(rows)} runs")
    return {"format":export_format,"filename":filename(data["project"]["name"],export_format),"content":content,"count":len(rows)}
def export_pdf(project_id,path):
    from Cores.Services import report_export as _report_export
    data,rows,report=_report(project_id)
    document=_report_export.prepare(report,{"include_appendices":False})
    result={}
    _report_export.atomic_write(path,lambda temporary:_report_export.write_pdf(document,temporary,result))
    _audit("purple_export",f"project {data['project']['uid']} purple team results exported as pdf, {len(rows)} runs")
    return {"format":"pdf","path":path,"count":len(rows),"engine":result.get("engine","")}
def add_to_report(project_id,report_uid):
    from Cores.Services import reports_service as _reports
    report_uid=_text(report_uid)
    with connection() as con:
        cur=con.cursor()
        project=_store._writable(_store._row(cur,project_id))
        if not _store._linked(cur,project["id"],"report",report_uid):raise ValueError("Pick a report that is linked to this project.")
    section=_reports.add_section(report_uid,report_section(project["id"]))
    _audit("purple_export",f"project {project['uid']} purple team results added to report {report_uid}")
    return {"section_id":section["id"],"title":section["title"],"report_uid":report_uid}
