import re,html,json
from Cores.Services import report_export as _export
LAYER_VERSION="4.5"
NAVIGATOR_VERSION="5.1.0"
DOMAIN="enterprise-attack"
SCORE_MODES=("count","severity")
SEVERITY_SCORE={"info":1,"low":2,"medium":3,"high":4,"critical":5}
GRADIENT=("#ffe766","#ff9f43","#d63031")
COMMENT_LIMIT=1200
RUN_LIMIT=60
_TECHNIQUE=re.compile(r"\bT\d{4}(?:\.\d{3})?\b")
_TAG=re.compile(r"<[^>]+>")
def _s(value):return "" if value is None else str(value)
def _index():
    service=_export._svc("attack_index")
    if service is None:return {"available":False,"attack_version":"","by_id":{}}
    try:return service.load()
    except Exception:return {"available":False,"attack_version":"","by_id":{}}
def techniques_in_text(text,known):
    plain=html.unescape(_TAG.sub(" ",_s(text)))
    out=[]
    for technique_id in _TECHNIQUE.findall(plain):
        if technique_id in known and technique_id not in out:out.append(technique_id)
    return out
def _note_rows(report):
    service=_export._svc("reports_service")
    if service is None or not hasattr(service,"_load_note") or not hasattr(service,"_db"):return []
    ids=[]
    for finding in report.get("findings") or []:
        source=finding.get("source") if isinstance(finding,dict) and isinstance(finding.get("source"),dict) else {}
        if _s(source.get("kind")).strip().lower()!="note":continue
        try:note_id=int(_s(source.get("ref")).strip())
        except ValueError:continue
        if note_id not in ids:ids.append(note_id)
    rows=[]
    for note_id in ids[:200]:
        try:
            with service._db() as connection:rows.append(service._load_note(connection.cursor(),note_id))
        except Exception:continue
    return rows
def _run_rows(report):
    meta=report.get("meta") if isinstance(report.get("meta"),dict) else {}
    project=meta.get("project") if isinstance(meta.get("project"),dict) else {}
    project_uid=_s(project.get("uid")).strip()
    if not project_uid:return []
    service=_export._svc("chain_history")
    if service is None:return []
    try:items=service.list_runs({"limit":200}).get("items") or []
    except Exception:return []
    rows=[]
    for item in items:
        if not isinstance(item,dict) or _s(item.get("project_uid"))!=project_uid:continue
        text=_s(item.get("chain_name"))+" "+_s(item.get("current_name"))
        try:
            detail=service.run_detail(item.get("run_id"))
            text+=" "+json.dumps(detail.get("titles") or {},ensure_ascii=False)
        except Exception:pass
        rows.append({"name":_s(item.get("chain_name")) or _s(item.get("current_name")) or "Chain run","text":text})
        if len(rows)>=RUN_LIMIT:break
    return rows
def collect(report,options=None):
    options=options if isinstance(options,dict) else {}
    document=_export.prepare(report,options)
    context=document["ctx"]
    known=_index()["by_id"]
    found={}
    def note(technique_id,kind,title,severity=""):
        entry=found.setdefault(technique_id,{"id":technique_id,"count":0,"severity":"","sources":[]})
        entry["count"]+=1
        if severity and SEVERITY_SCORE.get(severity,0)>SEVERITY_SCORE.get(entry["severity"],0):entry["severity"]=severity
        entry["sources"].append({"kind":kind,"title":title,"severity":severity})
    for finding in document["findings"]:
        title=finding["number"]+" "+context.red(finding["title"])
        ids=[technique["id"] for technique in finding["attack"]]
        raw=finding.get("raw") if isinstance(finding.get("raw"),dict) else {}
        for key in ("description","impact","steps","remediation"):
            for technique_id in techniques_in_text(raw.get(key),known):
                if technique_id not in ids:ids.append(technique_id)
        for technique_id in ids:note(technique_id,"finding",title,finding["severity"])
    if options.get("include_sections") is not False:
        for section in report.get("sections") or []:
            if not isinstance(section,dict) or section.get("hidden"):continue
            for technique_id in techniques_in_text(section.get("content"),known):note(technique_id,"section",context.red(_s(section.get("title")).strip() or "Section"))
    if options.get("include_notes") is not False:
        for row in _note_rows(report):
            for technique_id in techniques_in_text(row.get("content"),known):note(technique_id,"note",context.red(_s(row.get("name"))))
    if options.get("include_chain_runs") is not False:
        for row in _run_rows(report):
            for technique_id in techniques_in_text(row["text"],known):note(technique_id,"chain run",context.red(row["name"]))
    return document,[found[key] for key in sorted(found)]
def _comment(entry):
    lines=[]
    for source in entry["sources"]:
        line=source["kind"].title()+": "+source["title"]
        if source["severity"]:line+=" ("+_export.SEV_LABELS[source["severity"]]+")"
        if line not in lines:lines.append(line)
    text="\n".join(lines)
    return text if len(text)<=COMMENT_LIMIT else text[:COMMENT_LIMIT-3].rstrip()+"..."
def build_layer(report,options=None):
    options=options if isinstance(options,dict) else {}
    mode=options.get("score") if options.get("score") in SCORE_MODES else "count"
    document,entries=collect(report,options)
    index=_index()
    attack_version=_s(index.get("attack_version")) or "20.1"
    techniques=[]
    for entry in entries:
        score=entry["count"] if mode=="count" else SEVERITY_SCORE.get(entry["severity"],1)
        known=index["by_id"].get(entry["id"]) or {}
        metadata=[{"name":"Sources","value":str(entry["count"])}]
        if entry["severity"]:metadata.append({"name":"Highest severity","value":_export.SEV_LABELS[entry["severity"]]})
        if known.get("name"):metadata.append({"name":"Technique","value":known["name"]})
        techniques.append({"techniqueID":entry["id"],"score":score,"comment":_comment(entry),"enabled":True,"metadata":metadata,"links":[],"showSubtechniques":"." in entry["id"]})
    for parent in sorted({entry["id"].split(".")[0] for entry in entries if "." in entry["id"]}-{entry["id"] for entry in entries}):
        techniques.append({"techniqueID":parent,"enabled":True,"comment":"","metadata":[],"links":[],"showSubtechniques":True})
    highest=max([technique.get("score",0) for technique in techniques]+[1]) if mode=="count" else 5
    meta=document["meta"]
    description="ATT&CK techniques used in \""+document["title"]+"\""+(" for "+meta["client"] if meta["client"] else "")+". Score: "+("number of findings, notes and chain runs per technique" if mode=="count" else "highest finding severity (1 info to 5 critical)")+"."
    legend=[] if mode=="count" else [{"label":_export.SEV_LABELS[name],"color":_export.SEV_COLORS[name]} for name in ("critical","high","medium","low","info")]
    return {"name":document["title"][:120],"versions":{"attack":attack_version.split(".")[0],"navigator":NAVIGATOR_VERSION,"layer":LAYER_VERSION},"domain":DOMAIN,"description":description,"filters":{"platforms":[]},"sorting":3,
        "layout":{"layout":"side","aggregateFunction":"max","showID":True,"showName":True,"showAggregateScores":False,"countUnscored":False,"expandedSubtechniques":"annotated"},"hideDisabled":False,"techniques":techniques,
        "gradient":{"colors":list(GRADIENT),"minValue":0,"maxValue":highest},"legendItems":legend,
        "metadata":[{"name":"ATT&CK data version","value":attack_version},{"name":"Generated by","value":"LOYA NG"},{"name":"Report date","value":meta["report_date"]},{"name":"Score","value":mode}],
        "links":[],"showTacticRowBackground":False,"tacticRowBackground":"#dddddd","selectTechniquesAcrossTactics":True,"selectSubtechniquesWithParent":False,"selectVisibleTechniques":False}
def write_layer(report,out_path,options=None):
    layer=build_layer(report,options)
    _export._write_json(layer,out_path)
    return layer
