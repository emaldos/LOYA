from Cores.Services import osint_ai as _osint_ai
from Cores.Services import osint_privacy as _privacy
SECTION_KIND="external_footprint"
FINDING_TEXT_KEYS=("title","description","impact","steps","remediation","retest_notes")
EVIDENCE_NOTE="Raw OSINT tool output is left out of this export because the report does not show personal data in full. The sealed original stays in LOYA NG; its SHA-256 is kept with this entry."
TARGETS_MAX=50
class Omitter(_osint_ai.Masker):
    def __init__(self):super().__init__("never")
    def replace(self,value,kind="value"):
        text=_osint_ai._text(value)
        if not text:return text
        if text not in self.values and len(self.values)<_osint_ai.VALUES_MAX:
            self.values[text]=_privacy.OMITTED_TEXT;self.pattern=None
        return _privacy.OMITTED_TEXT
def is_osint_finding(finding):
    source=finding.get("source") if isinstance(finding,dict) and isinstance(finding.get("source"),dict) else {}
    return str(source.get("kind") or "").lower()=="osint"
def is_footprint(section):return isinstance(section,dict) and section.get("kind")==SECTION_KIND
def _pairs(report):
    out=[]
    def add(workspace_id,target_id):
        pair=(str(workspace_id or ""),str(target_id or ""))
        if pair[1] and pair not in out:out.append(pair)
    for section in report.get("sections") or []:
        if not is_footprint(section):continue
        options=section.get("options") if isinstance(section.get("options"),dict) else {}
        for item in options.get("osint_targets") if isinstance(options.get("osint_targets"),list) else []:
            if isinstance(item,dict):add(item.get("workspace_id"),item.get("target_id"))
    for link in report.get("targets") or []:
        if isinstance(link,dict):add(link.get("profile_id"),link.get("target_id"))
    for finding in report.get("findings") or []:
        if is_osint_finding(finding):add("",finding["source"].get("ref"))
    return out[:TARGETS_MAX]
def _rows(report):
    from Cores import target_profiles as _target_profiles
    from Cores.Services import targets_service as _targets_service
    stores={};rows=[]
    def store_of(workspace_id):
        if workspace_id not in stores:
            try:stores[workspace_id]=_targets_service.Store(workspace_id or None)
            except Exception:stores[workspace_id]=None
        return stores[workspace_id]
    try:known=[str(profile.get("id") or "") for profile in _target_profiles.list_profiles()]
    except Exception:known=[]
    for workspace_id,target_id in _pairs(report):
        for candidate in ([workspace_id] if workspace_id else known or [""]):
            store=store_of(candidate)
            try:row=store.get_target(target_id) if store is not None else None
            except Exception:row=None
            if row is not None:
                rows.append(row);break
    return rows
def needed(report):return any(is_footprint(section) for section in report.get("sections") or [])or any(is_osint_finding(finding) for finding in report.get("findings") or [])
def masker(report,mode):
    if mode=="full" or not isinstance(report,dict) or not needed(report):return None
    found=Omitter() if mode=="omitted" else _osint_ai.Masker("never")
    for row in _rows(report):found.learn_row(row)
    return found
def apply(report,mode):
    found=masker(report,mode)
    if found is None:return report
    for section in report.get("sections") or []:
        if not is_footprint(section):continue
        if isinstance(section.get("content"),str):section["content"]=found.text(section["content"])
        if isinstance(section.get("options"),dict):section["options"]=dict(section["options"],osint_mode=mode)
    for finding in report.get("findings") or []:
        if not is_osint_finding(finding):continue
        for key in FINDING_TEXT_KEYS:
            if isinstance(finding.get(key),str):finding[key]=found.text(finding[key])
        for item in finding.get("affected") if isinstance(finding.get("affected"),list) else []:
            if isinstance(item,dict) and isinstance(item.get("value"),str):item["value"]=found.text(item["value"])
        for name in ("evidence","retest_evidence"):
            for item in finding.get(name) if isinstance(finding.get(name),list) else []:
                if isinstance(item,dict) and isinstance(item.get("caption"),str):item["caption"]=found.text(item["caption"])
    return report
def evidence(row,mode):
    if mode=="full" or not _osint_ai.is_osint_evidence(row):return row
    out=dict(row)
    out["content"]=EVIDENCE_NOTE
    out["command"]=""
    meta=dict(out.get("meta") or {}) if isinstance(out.get("meta"),dict) else {}
    meta["osint_personal"]=mode;meta["notes"]=EVIDENCE_NOTE
    out["meta"]=meta
    return out
