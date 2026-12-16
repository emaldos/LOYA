import re,csv
from urllib.parse import urlsplit
from Cores.Services import report_export as _export
TRACKERS=("defectdojo","jira","github")
DEFECTDOJO_SEVERITY={"critical":"Critical","high":"High","medium":"Medium","low":"Low","info":"Info"}
JIRA_PRIORITY={"critical":"Highest","high":"High","medium":"Medium","low":"Low","info":"Lowest"}
JIRA_COLUMNS=("Summary","Issue Type","Priority","Description","Environment")
_LABEL=re.compile(r"[^A-Za-z0-9_.\-]+")
_HOST=re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9.\-]{0,251}[A-Za-z0-9])?$")
def _s(value):return "" if value is None else str(value)
def _red(document,text):return document["ctx"].red(_s(text))
def label(text):return _LABEL.sub("-",_s(text).strip()).strip("-")[:50]
def labels(finding):
    out=[]
    for value in ["security","severity-"+finding["severity"]]+list(finding["tags"])+[finding["cwe"]]+[cve["id"] for cve in finding["cves"]]+["attack-"+technique["id"] for technique in finding["attack"]]:
        value=label(value)
        if value and value.lower() not in [item.lower() for item in out]:out.append(value)
    return out
def parts(document,finding):
    return {"number":finding["number"],"title":_red(document,finding["title"]),"description":_export.blocks_text(finding["description"]).strip(),"impact":_export.blocks_text(finding["impact"]).strip(),"steps":_export.blocks_text(finding["steps"]).strip(),
        "remediation":_export.blocks_text(finding["remediation"]).strip(),"affected":[_red(document,item) for item in finding["affected_list"]],"references":list(finding["references"])+[cve["url"] for cve in finding["cves"]]+[technique["url"] for technique in finding["attack"]]}
def body_text(document,finding,markdown=False):
    text=parts(document,finding)
    head=(lambda title:"## "+title) if markdown else (lambda title:title.upper())
    facts=[("Finding",text["number"]),("Severity",_export.SEV_LABELS[finding["severity"]]),("Status",_export.STATUS_LABELS.get(finding["status"],finding["status"].title())),(finding["cvss_label"],(finding["cvss"]+" "+finding["cvss_vector_any"]).strip()),("CWE",finding["cwe"]),("OWASP",finding["owasp"]),
        ("CVE",", ".join(cve["id"] for cve in finding["cves"])),("ATT&CK",", ".join(technique["label"] for technique in finding["attack"])),("Report",document["title"])]
    lines=[("- **"+name+":** "+value if markdown else name+": "+value) for name,value in facts if value]
    for title,value in (("Affected","\n".join(("- " if markdown else "")+item for item in text["affected"])),("Description",text["description"]),("Impact",text["impact"]),("Steps to reproduce",text["steps"]),("Remediation",text["remediation"]),("References","\n".join(("- " if markdown else "")+item for item in text["references"]))):
        if value:lines+=["",head(title),value]
    return "\n".join(lines).strip()
def _endpoint(value):
    value=_s(value).strip()
    if not value:return None
    if re.match(r"(?i)^[a-z][a-z0-9+.\-]*://",value):
        try:
            split=urlsplit(value)
            host=split.hostname or ""
            port=split.port
        except ValueError:return None
        if not _HOST.match(host):return None
        out={"host":host,"protocol":split.scheme.lower()}
        if port:out["port"]=port
        if split.path and split.path!="/":out["path"]=split.path.lstrip("/")
        return out
    match=re.match(r"^([A-Za-z0-9.\-]+)(?::(\d{1,5}))?$",value)
    if not match or not _HOST.match(match.group(1)):return None
    out={"host":match.group(1)}
    if match.group(2) and 0<int(match.group(2))<65536:out["port"]=int(match.group(2))
    return out
def build_defectdojo(document):
    rows=[]
    for finding in document["findings"]:
        text=parts(document,finding)
        row={"title":(text["number"]+" "+text["title"])[:511],"description":text["description"] or text["title"],"severity":DEFECTDOJO_SEVERITY[finding["severity"]],"mitigation":text["remediation"],"impact":text["impact"],"steps_to_reproduce":text["steps"],
            "references":"\n".join(text["references"]),"date":document["meta"]["report_date"],"active":finding["status"] in ("open","retest"),"verified":True,"false_p":False,"duplicate":False,"risk_accepted":finding["status"]=="accepted","is_mitigated":finding["status"]=="fixed",
            "static_finding":False,"dynamic_finding":True,"unique_id_from_tool":finding["uid"] or text["number"],"vuln_id_from_tool":text["number"],"tags":labels(finding)}
        match=re.fullmatch(r"CWE-(\d+)",finding["cwe"])
        if match:row["cwe"]=int(match.group(1))
        if finding["cvss"] and finding["cvss_version"] in ("3.0","3.1"):
            row["cvssv3_score"]=float(finding["cvss"])
            if finding["cvss_vector_any"]:row["cvssv3"]=finding["cvss_vector_any"]
        if finding["cves"]:row["vulnerability_ids"]=[cve["id"] for cve in finding["cves"]]
        endpoints=[]
        for item in finding["affected_items"]:
            endpoint=_endpoint(_red(document,item.get("value")) if isinstance(item,dict) else "")
            if endpoint and endpoint not in endpoints:endpoints.append(endpoint)
        if endpoints:row["endpoints"]=endpoints
        if text["affected"]:row["component_name"]=", ".join(text["affected"])[:200]
        rows.append(row)
    return {"name":document["title"],"type":"LOYA NG penetration test report","findings":rows}
def jira_rows(document):
    rows=[];width=0
    for finding in document["findings"]:
        text=parts(document,finding)
        names=labels(finding)
        width=max(width,len(names))
        rows.append(([(text["number"]+" "+text["title"])[:254],"Bug",JIRA_PRIORITY[finding["severity"]],body_text(document,finding),"\n".join(text["affected"])],names))
    header=list(JIRA_COLUMNS)+["Labels"]*max(width,1)
    return header,[row+names+[""]*(max(width,1)-len(names)) for row,names in rows]
def write_jira(document,out_path):
    header,rows=jira_rows(document)
    with open(out_path,"w",encoding="utf-8-sig",newline="") as handle:
        writer=csv.writer(handle,quoting=csv.QUOTE_ALL,lineterminator="\r\n")
        writer.writerow(header)
        for row in rows:writer.writerow([_export.csv_safe(cell) for cell in row])
def build_github(document):
    return [{"title":(parts(document,finding)["number"]+" "+parts(document,finding)["title"])[:256],"body":body_text(document,finding,True),"labels":labels(finding)[:20],"state":"closed" if finding["status"]=="fixed" else "open"} for finding in document["findings"]]
def write(document,kind,out_path):
    if kind=="defectdojo":_export._write_json(build_defectdojo(document),out_path)
    elif kind=="jira":write_jira(document,out_path)
    elif kind=="github":_export._write_json(build_github(document),out_path)
    else:raise ValueError("Unsupported tracker.")
