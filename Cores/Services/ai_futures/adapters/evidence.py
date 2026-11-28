from Cores.Services.ai_futures import models as _models
from Cores.Services.ai_futures import registry as _registry
from Cores.Services.ai_futures.adapters import base as _base
from Cores.Services.ai_futures.adapters import reports as _reports
EVIDENCE_KEY="db:ReportEvidence"
ASSETS_KEY="db:ReportAssets"
def evidence_links(context):
    by_evidence={};by_asset={}
    if not (context.selected(_reports.FINDINGS_KEY) and _registry.is_readable(_reports.FINDINGS_KEY,context.include_review)):return by_evidence,by_asset
    uids=_reports.report_uids(context)
    for row in _base.read_table(context,_reports.FINDINGS_KEY):
        fields=_registry.project(_reports.FINDINGS_KEY,row)
        report_uid=uids.get(fields.get("report_id"));uid=_base.text(fields.get("uid")).strip()
        if not report_uid or not uid:continue
        finding_id=_reports.finding_record_id(report_uid,uid)
        for item in _reports.as_list(_reports.as_dict(fields.get("data")).get("evidence")):
            item=_reports.as_dict(item)
            caption=_base.clip(item.get("caption"),500)
            evidence_uid=_base.text(item.get("evidence_uid")).strip();asset_uid=_base.text(item.get("asset_uid")).strip()
            if asset_uid.startswith("rptasset:"):asset_uid=asset_uid[9:]
            if evidence_uid:by_evidence.setdefault(evidence_uid,[]).append((finding_id,caption))
            if asset_uid:by_asset.setdefault(asset_uid,[]).append((finding_id,caption))
    return by_evidence,by_asset
def linked_relationships(links):
    relationships=_base.Relationships()
    for finding_id,caption in links:relationships.add("evidence_for",finding_id,caption=caption or None)
    return relationships.items
class EvidenceAdapter(_base.BaseAdapter):
    source_keys=(EVIDENCE_KEY,)
    record_types=("evidence",)
    def records_for(self,key,context):
        by_evidence,_by_asset=evidence_links(context)
        for row in _base.read_table(context,key,skip=self.skip):
            context.check_cancelled()
            if not self.row_allowed(key,row):
                self.skip("row_filtered");continue
            fields=self.project(key,row)
            uid=_base.text(fields.get("uid")).strip()
            if not uid:
                self.skip("missing_id");continue
            meta=_reports.as_dict(fields.get("meta"))
            kind=_base.text(fields.get("kind"))
            exit_code=fields.get("exit_code") if isinstance(fields.get("exit_code"),int) and not isinstance(fields.get("exit_code"),bool) else None
            observations=[]
            if kind=="command" and _base.text(fields.get("command")).strip():observations.append(_models.observation("command_run",_base.text(fields.get("command")),state="observed",observed_at=fields.get("started_at"),exit_code=exit_code))
            attributes={"kind":kind}
            if _base.text(fields.get("source")).strip():attributes["source"]=_base.clip(fields.get("source"),40)
            if exit_code is not None:attributes["exit_code"]=exit_code
            if _base.text(fields.get("command")).strip():attributes["command"]=_base.text(fields.get("command"))
            for name in ("redacted","truncated"):
                if meta.get(name) not in (None,"",False,0):attributes[name]=meta.get(name) if isinstance(meta.get(name),(int,bool)) else True
            for name in ("started_at","ended_at"):
                if _base.text(fields.get(name)).strip():attributes[name]=_base.clip(fields.get(name),40)
            yield self.emit("evidence",key,uid,fields,fields.get("title") or kind.title() or "Evidence",_base.text(fields.get("content")),"text",tags=_base.split_tags(meta.get("tags")),observations=observations,interpretation=_base.text(meta.get("notes")).strip() or None,assessment="observed" if kind=="command" else None,relationships=linked_relationships(by_evidence.get(uid,[])),attributes=attributes,created_at=fields.get("created_at"),updated_at=fields.get("ended_at") or None)
class EvidenceAssetsAdapter(_base.BaseAdapter):
    source_keys=(ASSETS_KEY,)
    record_types=("evidence_asset",)
    def records_for(self,key,context):
        _by_evidence,by_asset=evidence_links(context)
        for row in _base.read_table(context,key,skip=self.skip):
            context.check_cancelled()
            fields=self.project(key,row)
            uid=_base.text(fields.get("uid")).strip()
            if not uid:
                self.skip("missing_id");continue
            links=by_asset.get(uid,[])
            captions=_base.unique_strings([caption for _finding,caption in links],500)
            attributes={name:fields[name] for name in ("width","height") if isinstance(fields.get(name),int) and not isinstance(fields.get(name),bool)}
            for name in ("mime","sha256"):
                if _base.text(fields.get(name)).strip():attributes[name]=_base.clip(fields.get(name),120)
            attributes["derivative"]="caption_only"
            yield self.emit("evidence_asset",key,uid,fields,fields.get("name") or "Report image","\n".join(captions),"text",relationships=linked_relationships(links),attributes=attributes,created_at=fields.get("created_at"))
