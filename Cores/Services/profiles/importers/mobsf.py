from Cores.Services.parsers import common as _common
FINDINGS_MAX=2000
PERMISSIONS_MAX=500
SEVERITY={"high":"High","critical":"Critical","warning":"Medium","medium":"Medium","low":"Low","info":"Informational","hotspot":"Low"}
APPSEC_LEVELS=("high","warning","info","hotspot")
def _text(value,limit=300):return _common.plain(value,limit)
def _dict(value):return value if isinstance(value,dict) else {}
def _list(value):return value if isinstance(value,list) else []
def looks_like(item):
    if not isinstance(item,dict):return False
    if not (item.get("app_name") or item.get("file_name")):return False
    if not (item.get("package_name") or item.get("bundle_id")):return False
    return any(key in item for key in ("permissions","appsec","manifest_analysis","security_score","binary_analysis","ats_analysis","code_analysis"))
def looks_like_text(head):
    lowered=head[:_common.HEAD_MAX].lower()
    return lowered.lstrip("﻿ \t\r\n")[:1]=="{" and ("\"package_name\"" in lowered or "\"bundle_id\"" in lowered) and "\"app_name\"" in lowered and any(key in lowered for key in ("\"permissions\"","\"appsec\"","\"manifest_analysis\"","\"security_score\""))
class _Findings:
    def __init__(self,application_match):
        self.records={};self.application_match=application_match;self.dropped=0
    def add(self,title,severity,description="",remediation="",reference=""):
        title=_common.clean_line(title,200)
        if not title:return
        key=title.lower()
        if key in self.records:return
        if len(self.records)>=FINDINGS_MAX:
            self.dropped+=1;return
        fields={"title":title,"status":"New","verification":"Observed","affected_applications":[{"match":dict(self.application_match)}]}
        severity=SEVERITY.get(str(severity or "").strip().lower(),"")
        if severity:fields["severity"]=severity
        body=_common.join_text(_common.clean_text(description),("Source: "+_text(reference,300)) if reference else "")
        if body:fields["business_impact"]=body[:4000]
        if remediation:fields["corrective_action"]=_common.clean_text(remediation)
        self.records[key]={"match":{"title":title},"fields":fields}
def _permissions(data):
    out=[]
    permissions=data.get("permissions")
    if isinstance(permissions,dict):
        for name,info in list(permissions.items())[:PERMISSIONS_MAX]:
            status=_text(_dict(info).get("status"),40)
            out.append(_text("%s (%s)"%(name,status) if status else name,300))
    elif isinstance(permissions,list):
        for info in permissions[:PERMISSIONS_MAX]:
            if isinstance(info,str):out.append(_text(info,300))
            elif isinstance(info,dict) and info.get("name"):out.append(_text(info.get("name"),300))
    return [item for item in dict.fromkeys(out) if item]
def _appsec(data,findings):
    appsec=_dict(data.get("appsec"))
    used=False
    for level in APPSEC_LEVELS:
        for item in _list(appsec.get(level)):
            item=_dict(item)
            if item.get("title"):
                findings.add(item.get("title"),level,item.get("description"),"",item.get("section"));used=True
    return used
def _analysis(data,findings):
    manifest=data.get("manifest_analysis")
    rows=_list(_dict(manifest).get("manifest_findings")) if isinstance(manifest,dict) else _list(manifest)
    for item in rows:
        item=_dict(item)
        findings.add(item.get("title") or item.get("rule"),item.get("severity") or _dict(item.get("metadata")).get("severity"),item.get("description") or _dict(item.get("metadata")).get("description"),"","manifest")
    code=_dict(_dict(data.get("code_analysis")).get("findings")) or _dict(data.get("code_analysis"))
    for rule,item in code.items():
        metadata=_dict(_dict(item).get("metadata"))
        if not metadata:continue
        reference=", ".join(_text(metadata.get(key),120) for key in ("cwe","owasp-mobile","masvs") if metadata.get(key))
        findings.add(metadata.get("description") or rule,metadata.get("severity"),metadata.get("description"),"",reference or rule)
    for item in _list(_dict(data.get("certificate_analysis")).get("certificate_findings")):
        if isinstance(item,list) and len(item)>=3:findings.add(item[2],item[0],item[1],"","certificate")
def parse(text,collector,options=None):
    data=_common.load_json(text,"MobSF report")
    if isinstance(data,list):data=next((item for item in data if looks_like(item)),None)
    if not looks_like(data):raise ValueError("This is not a MobSF JSON report.")
    platform="iOS" if data.get("bundle_id") and not data.get("package_name") else "Android"
    package=_text(data.get("package_name") or data.get("bundle_id"),300)
    name=_text(data.get("app_name") or data.get("file_name") or package,300)
    version=_text(data.get("version_name") or data.get("app_version") or data.get("version"),120)
    fields={"application_name":name,"application_type":"Mobile app","mobile_platform":platform,"package_identifier":package}
    if version:fields["product_version"]=version
    permissions=_permissions(data)
    if permissions:fields["mobile_permissions"]=permissions
    extra=[]
    for label,key in (("Minimum SDK","min_sdk"),("Target SDK","target_sdk"),("Minimum OS","min_os_version"),("Security score","security_score"),("File SHA-256","sha256"),("File MD5","md5")):
        value=_text(data.get(key) if key!="security_score" else (data.get(key) or _dict(data.get("appsec")).get(key)),200)
        if value:extra.append({"label":label,"value":value})
    if extra:fields["extra"]=extra
    application={"match":{"package_identifier":package,"application_name":name},"fields":fields}
    findings=_Findings({"package_identifier":package})
    if not _appsec(data,findings):_analysis(data,findings)
    warnings=[]
    secrets=_list(data.get("secrets"))
    if secrets:warnings.append({"path":"mobsf.secrets","value":"%d items"%len(secrets),"reason":"MobSF lists possible hardcoded secrets: their values were not imported, check them in the MobSF report"})
    if findings.dropped:warnings.append({"path":"mobsf","value":"%d findings"%findings.dropped,"reason":"More findings than LOYA takes from one report: the rest was skipped"})
    return _common.extras({"applications":[application],"findings":list(findings.records.values())},None,warnings)
