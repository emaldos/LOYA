from Cores.Services import report_templates as _report_templates
from Cores.Services.ai_futures import models as _models
from Cores.Services.ai_futures import registry as _registry
from Cores.Services.ai_futures.adapters import base as _base
REPORTS_KEY="db:Reports"
SECTIONS_KEY="db:ReportSections"
FINDINGS_KEY="db:ReportFindings"
REPORT_TARGETS_KEY="db:ReportTargets"
FINDING_TARGETS_KEY="db:ReportFindingTargets"
LIBRARY_KEY="db:FindingLibrary"
TEMPLATES_KEY="db:ReportTemplates"
VERSIONS_KEY="db:ReportVersions"
BUILTIN_TEMPLATES_KEY="builtin:report_templates.BUILTIN"
BUILTIN_LIBRARY_KEY="builtin:report_templates.LIBRARY"
FINDING_SECTIONS=(("description","Description"),("impact","Impact"),("steps","Steps to reproduce"),("remediation","Remediation"))
REPORT_META_FIELDS=("report_type","methodology","classification")
TEMPLATE_META_FIELDS=("report_type","methodology","classification","rules_of_engagement")
def as_list(value):return value if isinstance(value,list) else []
def as_dict(value):return value if isinstance(value,dict) else {}
def severity(value):
    value=_base.text(value).strip().lower()
    return value if value in _models.SEVERITIES else None
def report_uids(context):
    out={}
    for row in _base.read_table(context,REPORTS_KEY):
        fields=_registry.project(REPORTS_KEY,row)
        if fields.get("id") is not None and _base.text(fields.get("uid")).strip():out[fields["id"]]=_base.text(fields["uid"]).strip()
    return out
def report_record_id(report_uid):return _base.record_key("report",REPORTS_KEY,report_uid)
def finding_natural_key(report_uid,finding_uid):return _base.text(report_uid)+"/"+_base.text(finding_uid)
def finding_record_id(report_uid,finding_uid):return _base.record_key("finding",FINDINGS_KEY,finding_natural_key(report_uid,finding_uid))
def finding_content(data):
    parts=[]
    for name,heading in FINDING_SECTIONS:
        body=_base.text(data.get(name)).strip()
        if body:parts.append("<h2>"+heading+"</h2>"+body)
    if _base.text(data.get("likelihood")).strip():parts.append("<h2>Likelihood</h2><p>"+_base.html_text(data.get("likelihood"))+"</p>")
    if _base.text(data.get("retest_notes")).strip():parts.append("<h2>Retest notes</h2><p>"+_base.html_text(data.get("retest_notes"))+"</p>")
    return "".join(parts)
def library_template_id(source,context):
    source=as_dict(source)
    reference=_base.text(source.get("ref")).strip()
    if _base.text(source.get("kind")).strip().lower()!="library" or not reference:return None
    if reference.startswith("builtin-") or reference=="builtin":
        return _base.record_key("finding_template",BUILTIN_LIBRARY_KEY,reference) if reference!="builtin" and context.selected(BUILTIN_LIBRARY_KEY) else None
    return _base.record_key("finding_template",LIBRARY_KEY,reference) if context.selected(LIBRARY_KEY) else None
def finding_parts(fields,data,context):
    relationships=_base.Relationships();references=_base.References()
    for cwe in _base.cwe_ids(data.get("cwe")):
        relationships.add("has_cwe",_base.entity("cwe",cwe))
        references.add_kind("cwe",cwe,url="https://cwe.mitre.org/data/definitions/"+cwe.split("-",1)[1]+".html")
    for code in _base.owasp_ids(data.get("owasp")):
        relationships.add("has_owasp",_base.entity("owasp",code))
        references.add_kind("owasp",code,title=_base.clip(data.get("owasp"),500))
    for value in as_list(data.get("references")):
        references.add(_base.url_reference(value))
    best=None;epss_ids=[];known_exploited=False
    for item in as_list(data.get("cves")):
        item={"id":item} if isinstance(item,str) else as_dict(item)
        cve=_base.text(item.get("id")).strip().upper()
        target=_base.entity("cve",cve)
        if not target:continue
        epss=_base.number(item.get("epss"),0,1)
        kev=item.get("kev") is True
        version=_base.text(item.get("cvss_version")).strip()
        relationships.add("references_cve",target,epss=epss,kev=kev,cvss_version=version if version in _models.CVSS_VERSIONS else None)
        references.add_kind("cve",cve,url="https://www.cve.org/CVERecord?id="+cve,title=item.get("title"))
        known_exploited=known_exploited or kev
        if epss is not None:
            epss_ids.append(cve)
            best=epss if best is None or epss>best else best
    for item in as_list(data.get("attack")):
        item={"id":item} if isinstance(item,str) else as_dict(item)
        technique_id=_base.text(item.get("id")).strip().upper()
        target=_base.entity("attack",technique_id)
        if not target:continue
        relationships.add("maps_to_attack",target,tactics=_base.unique_strings(as_list(item.get("tactics"))))
        references.add_kind("attack",technique_id,url=_base.text(item.get("url")) or None,title=item.get("name"))
    template=library_template_id(data.get("source"),context)
    if template:relationships.add("derived_from",template)
    scores={}
    entry=_base.cvss_score_entry(None,fields.get("cvss_vector"),fields.get("cvss_score"))
    if entry:scores["cvss"]=[entry]
    if best is not None:scores["epss"]=_models.epss_entry(best,_base.unique_strings(epss_ids),"max_of_cves")
    if as_list(data.get("cves")):scores["kev"]=known_exploited
    return relationships,references,scores or None
def finding_attributes(fields,data):
    attributes={}
    for name in ("status","category"):
        value=_base.clip(fields.get(name),120)
        if value:attributes[name]=value
    likelihood=_base.text(data.get("likelihood")).strip().lower()
    if likelihood:attributes["likelihood"]=likelihood[:20]
    source=as_dict(data.get("source"))
    if _base.text(source.get("kind")).strip():attributes["source_kind"]=_base.clip(source.get("kind"),20)
    for name in ("description","impact","steps","remediation","retest_notes"):
        if _base.text(data.get(name)).strip():attributes[name]=_base.text(data.get(name))
    return attributes
def template_content(sections):
    parts=[]
    for section in as_list(sections):
        section=as_dict(section)
        title=_base.text(section.get("title")).strip()
        parts.append(("<h2>"+_base.html_text(title)+"</h2>" if title else "")+_base.text(section.get("content")))
    return "".join(parts)
def template_attributes(sections,meta,fields=REPORT_META_FIELDS):
    attributes={name:_base.clip(as_dict(meta).get(name),20000) for name in fields if _base.text(as_dict(meta).get(name)).strip()}
    kinds=[_base.clip(as_dict(section).get("kind"),60) for section in as_list(sections)]
    if kinds:attributes["section_kinds"]=[kind or "custom" for kind in kinds]
    hidden=[position for position,section in enumerate(as_list(sections)) if as_dict(section).get("hidden")]
    if hidden:attributes["hidden_sections"]=hidden
    listed=[{"kind":_base.clip(as_dict(section).get("kind"),60) or "custom","title":_base.text(as_dict(section).get("title")),"content":_base.text(as_dict(section).get("content")),"hidden":bool(as_dict(section).get("hidden"))} for section in as_list(sections)]
    if listed:attributes["sections"]=listed
    return attributes
class ReportsAdapter(_base.BaseAdapter):
    source_keys=(REPORTS_KEY,)
    record_types=("report",)
    def records_for(self,key,context):
        builtin_ids={item["id"] for item in _report_templates.BUILTIN}
        for row in _base.read_table(context,key,skip=self.skip):
            context.check_cancelled()
            fields=self.project(key,row)
            uid=_base.text(fields.get("uid")).strip()
            if not uid:
                self.skip("missing_id");continue
            meta=as_dict(fields.get("meta"))
            summary={"title":_base.text(fields.get("title")),"status":_base.text(fields.get("status"))}
            summary.update({name:_base.text(meta.get(name)) for name in REPORT_META_FIELDS if _base.text(meta.get(name)).strip()})
            relationships=_base.Relationships()
            template=_base.text(fields.get("template_id")).strip()
            if template in builtin_ids and context.selected(BUILTIN_TEMPLATES_KEY):relationships.add("derived_from",_base.record_key("report_template",BUILTIN_TEMPLATES_KEY,template))
            elif template and template not in builtin_ids and context.selected(TEMPLATES_KEY):relationships.add("derived_from",_base.record_key("report_template",TEMPLATES_KEY,template))
            attributes={name:summary[name] for name in summary if name!="title" and summary[name]}
            yield self.emit("report",key,uid,fields,fields.get("title") or "Untitled report",_models.canonical_json(summary),"json",relationships=relationships.items,attributes=attributes,created_at=fields.get("created_at"),updated_at=fields.get("updated_at"))
class ReportSectionsAdapter(_base.BaseAdapter):
    source_keys=(SECTIONS_KEY,)
    record_types=("report_section",)
    def records_for(self,key,context):
        uids=report_uids(context)
        for row in _base.read_table(context,key,skip=self.skip):
            context.check_cancelled()
            fields=self.project(key,row)
            report_uid=uids.get(fields.get("report_id"));uid=_base.text(fields.get("uid")).strip()
            if not report_uid or not uid:
                self.skip("missing_parent");continue
            relationships=_base.Relationships()
            if context.selected(REPORTS_KEY):relationships.add("part_of",report_record_id(report_uid),position=fields.get("position") if isinstance(fields.get("position"),int) else None)
            attributes={"kind":_base.clip(fields.get("kind"),60) or "custom","hidden":bool(fields.get("hidden"))}
            if isinstance(fields.get("position"),int):attributes["position"]=fields["position"]
            yield self.emit("report_section",key,report_uid+"/"+uid,fields,fields.get("title") or attributes["kind"],_base.text(fields.get("content")),"html",relationships=relationships.items,attributes=attributes,updated_at=fields.get("updated_at"))
class FindingsAdapter(_base.BaseAdapter):
    source_keys=(FINDINGS_KEY,REPORT_TARGETS_KEY,FINDING_TARGETS_KEY)
    record_types=("finding",)
    def target_links(self,context):
        scope={}
        if context.selected(REPORT_TARGETS_KEY):
            for row in _base.read_table(context,REPORT_TARGETS_KEY):
                link=self.project(REPORT_TARGETS_KEY,row);inputs=self.pseudonym_inputs(REPORT_TARGETS_KEY,row)
                pseudonym=_base.target_pseudonym(context,inputs.get("profile_id"),inputs.get("target_id"))
                if pseudonym:scope[(link.get("report_id"),_base.text(link.get("uid")).strip())]=pseudonym
        links={}
        if context.selected(FINDING_TARGETS_KEY):
            for row in _base.read_table(context,FINDING_TARGETS_KEY,"position"):
                link=self.project(FINDING_TARGETS_KEY,row)
                links.setdefault(link.get("finding_id"),[]).append(_base.text(link.get("report_target_uid")).strip())
        return scope,links
    def records_for(self,key,context):
        uids=report_uids(context)
        scope,links=self.target_links(context)
        for row in _base.read_table(context,key,skip=self.skip):
            context.check_cancelled()
            fields=self.project(key,row)
            report_uid=uids.get(fields.get("report_id"));uid=_base.text(fields.get("uid")).strip()
            if not report_uid or not uid:
                self.skip("missing_parent");continue
            data=as_dict(fields.get("data"))
            relationships,references,scores=finding_parts(fields,data,context)
            if context.selected(REPORTS_KEY):relationships.add("part_of",report_record_id(report_uid),position=fields.get("position") if isinstance(fields.get("position"),int) else None)
            for target_uid in links.get(fields.get("id"),[]):relationships.add("affects_target",scope.get((fields.get("report_id"),target_uid)))
            yield self.emit("finding",key,finding_natural_key(report_uid,uid),fields,fields.get("title") or "Untitled finding",finding_content(data),"html",tags=_base.split_tags(as_list(data.get("tags"))),references=references.items,relationships=relationships.items,severity=severity(fields.get("severity")),scores=scores,attributes=finding_attributes(fields,data),created_at=fields.get("created_at"),updated_at=fields.get("updated_at"))
class FindingLibraryAdapter(_base.BaseAdapter):
    source_keys=(LIBRARY_KEY,)
    record_types=("finding_template",)
    def records_for(self,key,context):
        for row in _base.read_table(context,key,skip=self.skip):
            context.check_cancelled()
            fields=self.project(key,row)
            uid=_base.text(fields.get("uid")).strip()
            if not uid:
                self.skip("missing_id");continue
            data=as_dict(_base.parse_json(fields.get("data"),{}))
            relationships,references,scores=finding_parts(fields,data,context)
            yield self.emit("finding_template",key,uid,fields,fields.get("title") or "Untitled finding",finding_content(data),"html",category_path=_base.category_path(fields.get("category")),tags=_base.split_tags(as_list(data.get("tags"))),references=references.items,relationships=relationships.items,severity=severity(fields.get("severity")),scores=scores,attributes=finding_attributes(fields,data),created_at=fields.get("created_at"),updated_at=fields.get("updated_at"))
class ReportTemplatesAdapter(_base.BaseAdapter):
    source_keys=(TEMPLATES_KEY,)
    record_types=("report_template",)
    def records_for(self,key,context):
        for row in _base.read_table(context,key,skip=self.skip):
            context.check_cancelled()
            fields=self.project(key,row)
            uid=_base.text(fields.get("uid")).strip()
            if not uid:
                self.skip("missing_id");continue
            data=as_dict(fields.get("data"))
            attributes=template_attributes(data.get("sections"),data.get("meta"),TEMPLATE_META_FIELDS)
            if _base.text(fields.get("description")).strip():attributes["description"]=_base.clip(fields.get("description"),2000)
            yield self.emit("report_template",key,uid,fields,fields.get("name") or "Report template",template_content(data.get("sections")),"html",attributes=attributes,created_at=fields.get("created_at"),updated_at=fields.get("updated_at"))
class ReportRevisionsAdapter(_base.BaseAdapter):
    source_keys=(VERSIONS_KEY,)
    record_types=("report_revision",)
    def records_for(self,key,context):
        uids=report_uids(context)
        for row in _base.read_table(context,key,skip=self.skip):
            context.check_cancelled()
            fields=self.project(key,row)
            if fields.get("id") is None:
                self.skip("missing_id");continue
            snapshot=as_dict(fields.get("snapshot"))
            relationships=_base.Relationships()
            report_uid=uids.get(fields.get("report_id"))
            if report_uid and context.selected(REPORTS_KEY):relationships.add("revision_of",report_record_id(report_uid),action="saved_version")
            for finding in as_list(snapshot.get("findings")):
                finding_relationships,_references,_scores=finding_parts(as_dict(finding),as_dict(finding),context)
                for item in finding_relationships.items:
                    if item["type"] in ("references_cve","maps_to_attack","has_cwe","has_owasp"):relationships.add(item["type"],item["target"])
            attributes={"finding_count":len(as_list(snapshot.get("findings"))),"section_count":len(as_list(snapshot.get("sections")))}
            if _base.text(fields.get("label")).strip():attributes["label"]=_base.clip(fields.get("label"),200)
            yield self.emit("report_revision",key,str(fields["id"]),fields,fields.get("label") or snapshot.get("title") or "Report version",_models.canonical_json(snapshot),"json",relationships=relationships.items,attributes=attributes,created_at=fields.get("created_at"))
