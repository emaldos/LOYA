import os,re,json,threading
TABLES_FOLDER=os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),"Assets","compliance")
FRAMEWORK_FILES=(("pci_dss","pci_dss_4_0.json"),("iso_27001","iso_27001_2022.json"),("nist_csf","nist_csf_2_0.json"),("owasp_asvs","owasp_asvs_4_0_3.json"))
FRAMEWORK_IDS=tuple(framework_id for framework_id,_file in FRAMEWORK_FILES)
CATEGORIES_FILE="categories.json"
_CWE_PATTERN=re.compile(r"(?i)\bCWE\s*[-:]?\s*(\d{1,5})\b")
_OWASP_PATTERN=re.compile(r"(?i)\bA\s*(\d{1,2})\s*:\s*2021\b")
_lock=threading.Lock()
_cache={}
def _read_json(name,folder=None):
    with open(os.path.join(folder or TABLES_FOLDER,name),"r",encoding="utf-8") as handle:return json.load(handle)
def load_tables(folder=None):
    key=folder or TABLES_FOLDER
    with _lock:
        if key in _cache:return _cache[key]
        frameworks={}
        for framework_id,file_name in FRAMEWORK_FILES:
            document=_read_json(file_name,folder)
            if document.get("id")!=framework_id:raise ValueError(f"Compliance table {file_name} has the wrong id.")
            titles={}
            for control in document.get("controls") or []:
                control_id=str(control.get("id") or "").strip()
                if not control_id or control_id in titles:raise ValueError(f"Compliance table {file_name} repeats or misses a control id: {control_id or '(empty)'}.")
                titles[control_id]=str(control.get("title") or "").strip()
            for source in ("cwe","categories"):
                for driver,ids in (document.get(source) or {}).items():
                    missing=[control_id for control_id in ids if control_id not in titles]
                    if missing:raise ValueError(f"Compliance table {file_name} maps {driver} to unknown controls: {', '.join(missing)}.")
            frameworks[framework_id]={"id":framework_id,"name":document.get("name") or framework_id,"version":str(document.get("version") or ""),"titles":titles,"order":list(titles),"cwe":dict(document.get("cwe") or {}),"categories":dict(document.get("categories") or {})}
        categories=[]
        for category in _read_json(CATEGORIES_FILE,folder).get("categories") or []:
            keywords=[str(word).strip().lower() for word in category.get("keywords") or [] if str(word).strip()]
            categories.append({"id":category["id"],"title":category.get("title") or category["id"],"owasp":[str(code).upper() for code in category.get("owasp") or []],"keywords":keywords,"patterns":[re.compile(r"(?<![a-z0-9])"+re.escape(word)+r"(?![a-z0-9])") for word in keywords]})
        _cache[key]={"frameworks":frameworks,"categories":categories}
        return _cache[key]
def framework_label(framework):return f"{framework['name']} {framework['version']}".strip()
def frameworks(folder=None):
    tables=load_tables(folder)
    return [{"id":framework_id,"name":tables["frameworks"][framework_id]["name"],"version":tables["frameworks"][framework_id]["version"],"label":framework_label(tables["frameworks"][framework_id]),"controls":len(tables["frameworks"][framework_id]["titles"])} for framework_id in FRAMEWORK_IDS]
def chosen_frameworks(value):
    if isinstance(value,str):value=[part.strip() for part in value.split(",")]
    if not isinstance(value,(list,tuple)):return list(FRAMEWORK_IDS)
    wanted={str(item).strip().lower() for item in value}
    return [framework_id for framework_id in FRAMEWORK_IDS if framework_id in wanted]
def parse_cwes(value):
    if isinstance(value,(list,tuple)):value=" ".join(str(item) for item in value)
    text=str(value or "").strip()
    if re.fullmatch(r"\d{1,5}",text):text="CWE-"+text
    found=[]
    for match in _CWE_PATTERN.finditer(text):
        cwe=f"CWE-{int(match.group(1))}"
        if cwe not in found:found.append(cwe)
    return found
def parse_owasp(value):
    found=[]
    for match in _OWASP_PATTERN.finditer(str(value or "")):
        code=f"A{int(match.group(1)):02d}:2021"
        if code not in found:found.append(code)
    return found
def finding_bases(finding,folder=None):
    tables=load_tables(folder)
    finding=finding if isinstance(finding,dict) else {}
    known={cwe for framework in tables["frameworks"].values() for cwe in framework["cwe"]}
    cwe_bases=[{"kind":"cwe","id":cwe,"label":cwe} for cwe in parse_cwes(finding.get("cwe")) if cwe in known]
    if cwe_bases:return cwe_bases
    owasp_codes=parse_owasp(finding.get("owasp"))
    title=str(finding.get("title") or "").lower()
    bases=[]
    for category in tables["categories"]:
        code=next((code for code in category["owasp"] if code in owasp_codes),"")
        keyword=next((word for word,pattern in zip(category["keywords"],category["patterns"]) if pattern.search(title)),"")
        if code:bases.append({"kind":"category","id":category["id"],"label":f"{category['title']} (OWASP {code})","via":code})
        elif keyword:bases.append({"kind":"category","id":category["id"],"label":f"{category['title']} (title: {keyword})","via":keyword})
    return bases
def map_finding(finding,framework_ids=None,folder=None):
    tables=load_tables(folder)
    chosen=chosen_frameworks(framework_ids)
    bases=finding_bases(finding,folder)
    controls={}
    for framework_id in chosen:
        framework=tables["frameworks"][framework_id]
        rows={}
        for basis in bases:
            source=framework["cwe"] if basis["kind"]=="cwe" else framework["categories"]
            for control_id in source.get(basis["id"],[]):rows.setdefault(control_id,[]).append(basis["label"])
        controls[framework_id]=[{"id":control_id,"title":framework["titles"][control_id],"basis":rows[control_id]} for control_id in framework["order"] if control_id in rows]
    return {"bases":bases,"controls":controls,"mapped":any(controls.values())}
def map_findings(findings,framework_ids=None,folder=None):
    tables=load_tables(folder)
    chosen=chosen_frameworks(framework_ids)
    per_finding=[]
    for position,finding in enumerate(item for item in findings or [] if isinstance(item,dict)):
        result=map_finding(finding,chosen,folder)
        reference=str(finding.get("number") or finding.get("uid") or position+1)
        per_finding.append({"reference":reference,"title":str(finding.get("title") or "").strip() or "Untitled finding","severity":str(finding.get("severity") or "").strip().lower(),"bases":result["bases"],"controls":result["controls"],"mapped":result["mapped"]})
    summary=[]
    for framework_id in chosen:
        framework=tables["frameworks"][framework_id]
        rows={}
        for entry in per_finding:
            for control in entry["controls"][framework_id]:
                row=rows.setdefault(control["id"],{"id":control["id"],"title":control["title"],"findings":[],"basis":[]})
                if entry["reference"] not in row["findings"]:row["findings"].append(entry["reference"])
                for label in control["basis"]:
                    if label not in row["basis"]:row["basis"].append(label)
        summary.append({"id":framework_id,"name":framework["name"],"version":framework["version"],"label":framework_label(framework),"controls":[rows[control_id] for control_id in framework["order"] if control_id in rows]})
    return {"frameworks":summary,"findings":per_finding,"unmapped":[entry["reference"] for entry in per_finding if not entry["mapped"]]}
def map_report(report,framework_ids=None,folder=None):
    report=report if isinstance(report,dict) else {}
    findings=[finding for finding in report.get("findings") or [] if isinstance(finding,dict)]
    numbered=[]
    prefix=str((report.get("options") or {}).get("finding_id_prefix") or "F-") if isinstance(report.get("options"),dict) else "F-"
    for position,finding in enumerate(findings):
        kept=str(finding.get("original_number") or "").strip()
        numbered.append(dict(finding,number=kept or f"{prefix}{position+1:02d}"))
    return map_findings(numbered,framework_ids,folder)
def preview(report_id,framework_ids=None):
    from Cores.Services import reports_service
    return map_report(reports_service.get_report(report_id),framework_ids)
