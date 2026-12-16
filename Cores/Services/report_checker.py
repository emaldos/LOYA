import re,html
from Cores import elements as _elements
from Cores.Services import report_export as _export
LEVELS=("error","warning","info")
LEVEL_LABELS={"error":"Error","warning":"Warning","info":"Info"}
CVSS_BANDS=((9.0,"critical"),(7.0,"high"),(4.0,"medium"),(0.1,"low"),(0.0,"info"))
RICH_FIELDS=(("description","Description"),("impact","Impact"),("steps","Steps to reproduce"),("remediation","Remediation"))
ISSUE_LIMIT=400
_REDACT_SPAN=re.compile(r"<span\b[^>]*\brpt-redact\b[^>]*>.*?</span>",re.I|re.S)
_TAG=re.compile(r"<[^>]+>")
_TOKEN=re.compile(r"\{\{\s*([^{}]{0,80}?)\s*\}\}")
_WIKI=re.compile(r"\[\[[^\[\]\r\n]{0,80}\]\]")
_TODO=re.compile(r"\b(TODO|TBD|FIXME|XXX)\b")
_BRACKET=re.compile(r"\[(?:Tool name|Insert|Your |Client name|Company name|Add |Describe |Enter )[^\[\]\r\n]{0,80}\]",re.I)
_ISO_DATE=re.compile(r"(?<![\d-])(\d{4})-(\d{2})-(\d{2})(?![\d-]|T?\d)")
_DAY=re.compile(r"^\d{4}-\d{2}-\d{2}$")
_EVIDENCE_MARK=re.compile(r"<figure\b|<img\b|data-evidence=",re.I)
_COMPANY_SUFFIX=re.compile(r"(?:,?\s+(?:ltd|limited|inc|incorporated|llc|gmbh|corp|corporation|co|plc|ag|sa|bv|pty|srl))\.?$",re.I)
_SUFFIX_AFTER=re.compile(r",?\s+(?:Ltd|Limited|Inc|Incorporated|LLC|GmbH|Corp|Corporation|PLC|AG)\b\.?",re.I)
_CODE_BLOCK=re.compile(r"<(pre|figure)\b[^>]*>.*?</\1\s*>",re.I|re.S)
def _s(value):return "" if value is None else str(value)
def plain_text(markup):
    text=_REDACT_SPAN.sub(" ",_s(markup))
    text=re.sub(r"<(?:br|/p|/li|/h\d|/tr|/pre|/div)\b[^>]*>","\n",text,flags=re.I)
    return html.unescape(_TAG.sub(" ",text))
def prose_text(markup):return plain_text(_CODE_BLOCK.sub(" ",_s(markup)))
def cvss_band(score):
    try:number=float(score)
    except (TypeError,ValueError):return ""
    if number<0 or number>10:return ""
    for floor,name in CVSS_BANDS:
        if number>=floor:return name
    return "info"
def name_core(name):
    text=" ".join(_s(name).split())
    while True:
        shorter=_COMPANY_SUFFIX.sub("",text).strip()
        if shorter==text:return text
        text=shorter
def name_key(name):return re.sub(r"[^a-z0-9]+","",name_core(name).casefold())
def name_pattern(name):
    words=[re.escape(word) for word in re.findall(r"[A-Za-z0-9]+",name_core(name))]
    if not words or len("".join(words))<3:return None
    return re.compile(r"(?<![A-Za-z0-9.@/\-])"+r"[\s.,&'\-]{0,3}".join(words)+r"(?![A-Za-z0-9]|[.@/\-][A-Za-z0-9])",re.I)
def name_variant(found,client):
    found=" ".join(_s(found).split());client=" ".join(_s(client).split())
    if found==client or name_key(found)!=name_key(client):return False
    if name_core(found)!=name_core(client):return True
    return found!=name_core(found) and client!=name_core(client)
def _same_spelling(left,right):return " ".join(_s(left).split())==" ".join(_s(right).split())
class _Issues:
    def __init__(self):
        self.rows=[]
        self.seen=set()
    def add(self,code,level,message,target=None,where=""):
        target=target if isinstance(target,dict) else {"kind":"report"}
        key=(code,target.get("kind"),target.get("id"),message)
        if key in self.seen or len(self.rows)>=ISSUE_LIMIT:return
        self.seen.add(key)
        self.rows.append({"code":code,"severity":level,"label":LEVEL_LABELS[level],"message":message,"where":where,"target":target})
def _finding_target(finding):return {"kind":"finding","id":finding.get("id"),"uid":_s(finding.get("uid"))}
def _section_target(section):return {"kind":"section","id":section.get("id"),"uid":_s(section.get("uid"))}
def _finding_name(finding,index):return _s(finding.get("title")).strip() or "Finding "+str(index+1)
def _section_name(section):return _s(section.get("title")).strip() or _s(section.get("kind")).replace("_"," ").title() or "Section"
def _texts(report,findings,sections,skip_code=False):
    extract=prose_text if skip_code else plain_text
    out=[]
    for section in sections:
        if section.get("hidden"):continue
        out.append((_section_target(section),_section_name(section),"title",_s(section.get("title"))))
        out.append((_section_target(section),_section_name(section),"text",extract(section.get("content"))))
    for index,finding in enumerate(findings):
        name=_finding_name(finding,index)
        out.append((_finding_target(finding),name,"title",_s(finding.get("title"))))
        for key,label in RICH_FIELDS:out.append((_finding_target(finding),name+": "+label,"text",extract(finding.get(key))))
        out.append((_finding_target(finding),name+": Retest notes","text",_s(finding.get("retest_notes"))))
    out.append(({"kind":"details"},"Report title","title",_s(report.get("title"))))
    return out
def _check_evidence(issues,findings):
    for index,finding in enumerate(findings):
        attached=[entry for entry in finding.get("evidence") or [] if isinstance(entry,dict) and (_s(entry.get("evidence_uid")).strip() or _s(entry.get("asset_uid")).strip())]
        inline=any(_EVIDENCE_MARK.search(_s(finding.get(key))) for key,_label in RICH_FIELDS)
        if attached or inline:continue
        severity=_export.sev(finding.get("severity"))
        level="error" if severity in ("critical","high") else ("info" if severity=="info" else "warning")
        issues.add("no_evidence",level,"\""+_finding_name(finding,index)+"\" has no evidence attached.",_finding_target(finding),_finding_name(finding,index))
def _check_cvss(issues,findings):
    for index,finding in enumerate(findings):
        score=finding.get("cvss_score")
        if score is None or score=="":continue
        band=cvss_band(score)
        severity=_export.sev(finding.get("severity"))
        name=_finding_name(finding,index)
        if not band:issues.add("cvss_range","error","\""+name+"\" has a CVSS score outside 0.0 to 10.0.",_finding_target(finding),name)
        elif band!=severity:issues.add("cvss_mismatch","warning","\""+name+"\" is rated "+_export.SEV_LABELS[severity]+" but its CVSS score "+_export._cvss_text(finding)+" is in the "+_export.SEV_LABELS[band]+" band.",_finding_target(finding),name)
def _check_placeholders(issues,texts,values):
    for target,where,_kind,text in texts:
        if not text:continue
        for match in _TOKEN.finditer(text):
            token=match.group(1).strip().lower()
            if token in values and values[token]!="":continue
            reason="has no value yet" if token in values else "is not a known field"
            issues.add("placeholder","error","The placeholder {{"+match.group(1).strip()+"}} "+reason+" ("+where+").",target,where)
        for match in _WIKI.finditer(text):issues.add("placeholder","error","The placeholder "+match.group(0)+" is still in the text ("+where+").",target,where)
        for match in _TODO.finditer(text):issues.add("placeholder","warning","\""+match.group(1)+"\" is still in the text ("+where+").",target,where)
        for match in _BRACKET.finditer(text):issues.add("placeholder","warning","The template text "+match.group(0)+" was not replaced ("+where+").",target,where)
        try:spans=_elements.parse(_TOKEN.sub(" ",text))
        except Exception:spans=[]
        for span in spans[:10]:
            name=_s(span.get("key")).strip()
            if name:issues.add("placeholder","warning","The element placeholder {"+name[:60]+"} is still in the text ("+where+").",target,where)
def _template_kinds(report):
    template_id=_s(report.get("template_id")).strip()
    if not template_id:return []
    service=_export._svc("reports_service")
    if service is None or not hasattr(service,"template_get"):return []
    try:template=service.template_get(template_id)
    except Exception:return []
    out=[]
    for section in template.get("sections") or [] if isinstance(template,dict) else []:
        if isinstance(section,dict) and _s(section.get("kind")).strip() and not section.get("hidden"):out.append((_s(section.get("kind")).strip(),_s(section.get("title")).strip()))
    return out
def _is_empty(section):
    if _s(section.get("kind")).strip() in _export.AUTO_KINDS or _s(section.get("kind")).strip()=="scope":return False
    content=_s(section.get("content"))
    return not plain_text(content).strip() and not re.search(r"<img\b|<figure\b|<table\b|data-widget=",content,re.I)
def _check_sections(issues,report,findings,sections):
    by_kind={}
    for section in sections:by_kind.setdefault(_s(section.get("kind")).strip() or "custom",[]).append(section)
    for kind,title in _template_kinds(report):
        if kind=="custom":continue
        have=by_kind.get(kind) or []
        label=title or kind.replace("_"," ").title()
        if not have:issues.add("section_missing","warning","The template section \""+label+"\" is not in the report.",{"kind":"report"},label)
        elif all(section.get("hidden") for section in have):issues.add("section_hidden","warning","The template section \""+_section_name(have[0])+"\" is hidden and will not be exported.",_section_target(have[0]),_section_name(have[0]))
    for section in sections:
        if section.get("hidden"):
            issues.add("section_hidden_info","info","\""+_section_name(section)+"\" is hidden and will not be exported.",_section_target(section),_section_name(section))
            continue
        if _is_empty(section):issues.add("section_empty","warning","The section \""+_section_name(section)+"\" is empty.",_section_target(section),_section_name(section))
    if findings and not any(not section.get("hidden") for section in by_kind.get("findings") or []):
        issues.add("findings_section","error","The report has findings but no visible Detailed findings section, so they will not be printed.",{"kind":"report"},"Detailed findings")
def _check_secrets(issues,texts,options):
    service=_export._svc("terminal_service")
    detector=getattr(service,"redact_secrets",None) if service is not None else None
    if detector is None:return
    for target,where,_kind,text in texts:
        if not text.strip():continue
        try:found=detector(text,None,True)[1]
        except Exception:continue
        kinds=sorted({_s(row.get("kind")) for row in found if isinstance(row,dict) and row.get("kind")})
        if kinds:issues.add("secret","error","A value that looks like a secret ("+", ".join(kinds)+") is in the text without a mask ("+where+"). Select it and use Redact.",target,where)
    if isinstance(options,dict) and options.get("redact") is False:issues.add("masking_off","warning","\"Mask credentials and secrets\" is off for this export: evidence and code blocks are written as captured.",{"kind":"report"},"Export options")
def _check_client(issues,report,meta,texts):
    client=meta.get("client","")
    project=meta.get("project") if isinstance(meta.get("project"),dict) else {}
    project_client=_s(project.get("client")).strip()
    if client and project_client and not _same_spelling(client,project_client):
        level="warning" if name_key(client)==name_key(project_client) else "info"
        issues.add("client_name",level,"The client is \""+client+"\" in the report details and \""+project_client+"\" in the project.",{"kind":"details"},"Report details")
    if not client:
        issues.add("client_missing","warning","The report has no client name.",{"kind":"details"},"Report details")
        return
    pattern=name_pattern(client)
    if pattern is None:return
    for target,where,_kind,text in texts:
        variants=[]
        for match in pattern.finditer(text):
            suffix=_SUFFIX_AFTER.match(text[match.end():match.end()+20])
            full=" ".join((match.group(0)+(suffix.group(0) if suffix else "")).split())
            if full not in variants and name_variant(full,client):variants.append(full)
        for spelling in variants[:5]:issues.add("client_name","warning","The client name is written \""+spelling+"\" here and \""+client+"\" in the report details ("+where+").",target,where)
def _day(value):
    text=_s(value).strip()[:10]
    if not _DAY.match(text):return ""
    month=int(text[5:7]);day=int(text[8:10])
    return text if 1<=month<=12 and 1<=day<=31 else ""
def _check_dates(issues,report,meta,findings,texts):
    project=meta.get("project") if isinstance(meta.get("project"),dict) else {}
    start=_day(meta.get("start_date"));end=_day(meta.get("end_date"));report_day=_day(meta.get("report_date"))
    project_start=_day(project.get("start_date"));project_end=_day(project.get("end_date"))
    details={"kind":"details"}
    if start and end and start>end:issues.add("dates_order","error","The test window ends ("+end+") before it starts ("+start+").",details,"Report details")
    if report_day and end and report_day<end:issues.add("report_date","warning","The report date "+report_day+" is before the end of the test window ("+end+").",details,"Report details")
    if report_day and start and report_day<start:issues.add("report_date","error","The report date "+report_day+" is before the test window starts ("+start+").",details,"Report details")
    if project_start and start and start<project_start:issues.add("project_dates","warning","The test window starts ("+start+") before the project does ("+project_start+").",details,"Report details")
    if project_end and end and end>project_end:issues.add("project_dates","warning","The test window ends ("+end+") after the project does ("+project_end+").",details,"Report details")
    low=start or project_start;high=end or project_end
    if not low and not high:
        issues.add("dates_missing","info","The report has no test window, so dates cannot be checked.",details,"Report details")
        return
    latest=max(day for day in (high,report_day) if day) if (high or report_day) else ""
    context=_export._Ctx(report,False)
    for index,finding in enumerate(findings):
        name=_finding_name(finding,index)
        retest=_day(finding.get("retest_date"))
        if retest and low and retest<low:issues.add("retest_date","warning","\""+name+"\" has a retest date ("+retest+") before the test window ("+low+").",_finding_target(finding),name)
        for entry in finding.get("evidence") or []:
            if not isinstance(entry,dict) or not _s(entry.get("evidence_uid")).strip():continue
            try:row=context.evidence(entry.get("evidence_uid"))
            except Exception:row=None
            captured=_day(_export._ev_time(row)) if isinstance(row,dict) else ""
            if captured and ((low and captured<low) or (high and captured>high)):
                issues.add("evidence_date","warning","Evidence of \""+name+"\" was captured on "+captured+", outside the test window ("+(low or "?")+" to "+(high or "?")+").",_finding_target(finding),name)
    for target,where,kind,text in texts:
        if kind!="text":continue
        for match in _ISO_DATE.finditer(text):
            day=_day(match.group(0))
            if not day:continue
            if (low and day<low) or (latest and day>latest):issues.add("text_date","info","The date "+day+" is outside the test window and the report date ("+where+").",target,where)
def _check_titles(issues,findings):
    groups={}
    for index,finding in enumerate(findings):
        key=" ".join(_s(finding.get("title")).casefold().split())
        if not key:
            issues.add("title_missing","warning","Finding "+str(index+1)+" has no title.",_finding_target(finding),"Finding "+str(index+1))
            continue
        groups.setdefault(key,[]).append((index,finding))
    for rows in groups.values():
        if len(rows)<2:continue
        for index,finding in rows[1:]:issues.add("duplicate_title","warning","\""+_finding_name(finding,index)+"\" is the title of "+str(len(rows))+" findings.",_finding_target(finding),_finding_name(finding,index))
def check(report,options=None):
    if not isinstance(report,dict):raise ValueError("Report not found.")
    findings=[finding for finding in report.get("findings") or [] if isinstance(finding,dict)]
    statuses=options.get("findings_status") if isinstance(options,dict) and isinstance(options.get("findings_status"),(list,tuple)) and options.get("findings_status") else None
    if statuses:findings=[finding for finding in findings if (_s(finding.get("status")).strip().lower() or "open") in statuses]
    sections=[section for section in report.get("sections") or [] if isinstance(section,dict)]
    meta=dict(report.get("meta")) if isinstance(report.get("meta"),dict) else {}
    for key in ("client","start_date","end_date","report_date"):meta[key]=_s(meta.get(key)).strip()
    branding=report.get("branding") if isinstance(report.get("branding"),dict) else {}
    values=_export._placeholders(report,dict(meta,report_date=meta["report_date"] or _export.today()),branding,findings)
    texts=_texts(report,findings,sections)
    issues=_Issues()
    _check_evidence(issues,findings)
    _check_cvss(issues,findings)
    _check_placeholders(issues,texts,values)
    _check_sections(issues,report,findings,sections)
    masked=not (isinstance(options,dict) and options.get("redact") is False)
    _check_secrets(issues,_texts(report,findings,sections,True) if masked else texts,options)
    _check_client(issues,report,meta,texts)
    _check_dates(issues,report,meta,findings,texts)
    _check_titles(issues,findings)
    rows=sorted(issues.rows,key=lambda row:LEVELS.index(row["severity"]))
    counts={level:sum(1 for row in rows if row["severity"]==level) for level in LEVELS}
    return {"report_id":report.get("id"),"title":_s(report.get("title")),"issues":rows,"counts":counts,"total":len(rows),"ok":counts["error"]==0,"clean":not rows,"truncated":len(rows)>=ISSUE_LIMIT}
