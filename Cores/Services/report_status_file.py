import base64,hashlib,json,os,re
from datetime import datetime
from Cores.Services import reports_service as _reports
from Cores.Services import report_workflow as _workflow
from Cores.Services import osint_privacy as _privacy
FORMAT="loya-status-file"
VERSION=1
KDF="PBKDF2-SHA256"
ITERATIONS=600000
SALT_BYTES=16
IV_BYTES=12
KEY_BYTES=32
AAD=b"loya-status-file-v1"
PASSWORD_MIN=10
PASSWORD_MAX=256
FINDING_LIMIT=5000
TARGETS_PER_FINDING=20
PERSONAL_MIN=3
FILE_TITLE="Findings status (protected)"
STATUS_LABELS={"open":"Open","retest":"In retest","fixed":"Fixed","accepted":"Risk accepted"}
TEMPLATE_DIR=os.path.join(os.path.dirname(os.path.abspath(__file__)),"status_file")
_EMAIL_RX=_privacy._EMAIL
def check_password(password):
    if not isinstance(password,str):raise ValueError("Choose a password for the status file.")
    if len(password)<PASSWORD_MIN:raise ValueError(f"The password needs at least {PASSWORD_MIN} characters.")
    if len(password)>PASSWORD_MAX:raise ValueError(f"The password can have at most {PASSWORD_MAX} characters.")
    if len(set(password))<4 or password.strip()!=password:raise ValueError("Choose a password with more different characters and no space at either end.")
    return password
def _scope(scope):
    if not isinstance(scope,dict):raise ValueError("Choose a report or a project for the status file.")
    report_id=scope.get("report_id");project_uid=scope.get("project_uid")
    if report_id not in (None,"",0):
        if isinstance(report_id,bool) or not isinstance(report_id,int) or report_id<0:raise ValueError("Report not found.")
        return report_id,""
    if isinstance(project_uid,str) and _reports._UID_RX.match(project_uid):return 0,project_uid
    raise ValueError("Choose a report or a project for the status file.")
def _report_ids(report_id,project_uid):
    rows=[row for row in _reports.list_reports(False) if (report_id and row["id"]==report_id) or (project_uid and row["project"] and row["project"]["uid"]==project_uid)]
    if not rows:raise ValueError("Report not found." if report_id else "This project has no reports.")
    if len({row["profile_id"] for row in rows})>1:raise ValueError("The reports of this project belong to different workspaces.")
    name=next((row["project"]["name"] for row in rows if project_uid and row["project"]),"")
    return [row["id"] for row in sorted(rows,key=lambda row:(row["title"].lower(),row["id"]))],name
class Masker:
    def __init__(self,report):
        self.mode=_privacy.report_mode(report.get("options") if isinstance(report.get("options"),dict) else {})
        self.values=[]
        if self.mode=="full":return
        classifier=_privacy.Classifier()
        found={}
        for link in report.get("targets") or []:
            snapshot=link.get("snapshot") if isinstance(link,dict) and isinstance(link.get("snapshot"),dict) else {}
            for key,value in (snapshot.get("values") if isinstance(snapshot.get("values"),dict) else {}).items():
                kind=classifier.kind(key)
                text=str(value or "").strip()
                if not kind or len(text)<PERSONAL_MIN:continue
                for part in [text]+[piece.strip() for piece in re.split(r"[\r\n,;]+",text)]:
                    if len(part)>=PERSONAL_MIN:found.setdefault(part.lower(),(part,kind))
        self.values=sorted(found.values(),key=lambda pair:-len(pair[0]))
    def _shown(self,value,kind):return _privacy.mask_value(value,kind) if self.mode=="masked" else _privacy.OMITTED_TEXT
    def text(self,value):
        out=str(value or "")
        if self.mode=="full" or not out:return out
        for raw,kind in self.values:
            if raw.lower() in out.lower():out=re.sub(re.escape(raw),lambda match:self._shown(raw,kind),out,flags=re.I)
        return _EMAIL_RX.sub(lambda match:self._shown(match.group(0),"email"),out)
def _targets(finding,links,masker):
    out=[];seen=set()
    names=[links.get(link.get("uid"),"") for link in finding.get("targets") or [] if isinstance(link,dict)]
    names+=[str(row.get("name") or row.get("value") or "") for row in finding.get("affected") or [] if isinstance(row,dict)]
    for name in names:
        label=" ".join(masker.text(name).split())[:200]
        if not label or label.lower() in seen:continue
        seen.add(label.lower());out.append(label)
        if len(out)>=TARGETS_PER_FINDING:break
    return out
def _finding_row(finding,number,report,links,masker):
    retest=finding["retest_status"] if finding["retest_status"] in _reports.RETEST_RESULTS else ""
    stage=_workflow.column_of(finding,report["status"])
    return {"number":number,"title":masker.text(finding["title"] or "Untitled finding")[:300],"severity":finding["severity"],"cvss":finding["cvss_score"],"stage":stage,"status":finding["status"],"status_label":STATUS_LABELS.get(finding["status"],"Open"),
        "retest":retest,"retest_label":_reports.RETEST_LABELS.get(retest,"") if retest else "","retest_date":finding["retest_date"] if retest else "","targets":_targets(finding,links,masker)}
def collect(scope):
    report_id,project_uid=_scope(scope)
    ids,project_name=_report_ids(report_id,project_uid)
    reports=[];total=0
    stages={key:0 for key in _workflow.COLUMNS};severities={key:0 for key in _reports.SEVERITIES};retests={key:0 for key in _reports.RETEST_RESULTS}
    uids=[]
    for rid in ids:
        report=_reports.get_report(rid)
        masker=Masker(report)
        links={link["uid"]:link.get("name") or "" for link in report.get("targets") or [] if isinstance(link,dict) and link.get("uid")}
        prefix=_reports._s((report.get("options") or {}).get("finding_id_prefix"),10) or "F-"
        rows=[]
        for index,finding in enumerate(report["findings"]):
            if total>=FINDING_LIMIT:break
            number=finding["original_number"] or f"{prefix}{index+1:02d}"
            row=_finding_row(finding,number,report,links,masker)
            rows.append(row);total+=1
            stages[row["stage"]]+=1;severities[row["severity"]]+=1
            if row["retest"]:retests[row["retest"]]+=1
        meta=report.get("meta") if isinstance(report.get("meta"),dict) else {}
        reports.append({"title":masker.text(report["title"])[:300],"client":masker.text(_reports._s(meta.get("client"),200)),"findings":rows})
        uids.append(report["uid"])
    first=reports[0]
    title=project_name or first["title"]
    payload={"format":FORMAT,"version":VERSION,"title":title,"client":next((report["client"] for report in reports if report["client"]),""),"generated":datetime.now().strftime("%Y-%m-%d"),"total":total,
        "stages":[{"id":key,"label":_workflow.COLUMN_LABELS[key],"count":stages[key]} for key in _workflow.COLUMNS],
        "severities":[{"id":key,"label":_reports.SEVERITY_LABELS[key],"count":severities[key]} for key in _reports.SEVERITIES],
        "retests":[{"id":key,"label":_reports.RETEST_LABELS[key],"count":retests[key]} for key in _reports.RETEST_RESULTS],"reports":reports}
    return {"payload":payload,"report_uids":uids,"filename":_reports_slug(title)+"-status-"+payload["generated"]+".html"}
def _reports_slug(text):
    slug=re.sub(r"[^A-Za-z0-9]+","-",str(text or "")).strip("-")[:60]
    return slug or "findings"
def derive_key(password,salt,iterations=ITERATIONS):return hashlib.pbkdf2_hmac("sha256",password.encode("utf-8"),salt,iterations,KEY_BYTES)
def encrypt(payload,password,salt=None,iv=None):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    check_password(password)
    salt=salt or os.urandom(SALT_BYTES);iv=iv or os.urandom(IV_BYTES)
    plain=json.dumps(payload,ensure_ascii=False,separators=(",",":")).encode("utf-8")
    sealed=AESGCM(derive_key(password,salt)).encrypt(iv,plain,AAD)
    encode=lambda raw:base64.b64encode(raw).decode("ascii")
    return {"format":FORMAT,"version":VERSION,"kdf":KDF,"cipher":"AES-256-GCM","iterations":ITERATIONS,"salt":encode(salt),"iv":encode(iv),"aad":encode(AAD),"data":encode(sealed)}
def decrypt(envelope,password):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    decode=base64.b64decode
    key=derive_key(password,decode(envelope["salt"]),int(envelope["iterations"]))
    return json.loads(AESGCM(key).decrypt(decode(envelope["iv"]),decode(envelope["data"]),decode(envelope["aad"])).decode("utf-8"))
def _read(name):
    with open(os.path.join(TEMPLATE_DIR,name),encoding="utf-8") as handle:return handle.read()
def _hash(text):return "sha256-"+base64.b64encode(hashlib.sha256(text.encode("utf-8")).digest()).decode("ascii")
def render(envelope):
    style=_read("page.css").strip();script=_read("page.js").strip()
    data=json.dumps(envelope,separators=(",",":")).replace("<","\\u003c")
    policy=f"default-src 'none'; style-src '{_hash(style)}'; script-src '{_hash(script)}'; base-uri 'none'; form-action 'none'"
    page=_read("page.html")
    for mark,value in (("__POLICY__",policy),("__TITLE__",FILE_TITLE),("__STYLE__",style),("__DATA__",data),("__SCRIPT__",script)):
        if page.count(mark)!=1:raise ValueError("The status file template is damaged.")
        page=page.replace(mark,value)
    return page
def build(scope,password):
    check_password(password)
    plan=collect(scope)
    return render(encrypt(plan["payload"],password)),plan
def _audit(plan):
    try:
        from Cores.Services import security_service as _security
        _security.log_audit_event("status_file_export",f"{plan['payload']['total']} findings; reports {', '.join(plan['report_uids'][:20])}",True)
    except Exception:pass
def write(scope,password,path):
    page,plan=build(scope,password)
    with open(path,"w",encoding="utf-8",newline="\n") as handle:handle.write(page)
    _audit(plan)
    return path
def plan(scope,password):
    check_password(password)
    found=collect(scope)
    return {"filename":found["filename"],"total":found["payload"]["total"],"reports":len(found["payload"]["reports"])}
