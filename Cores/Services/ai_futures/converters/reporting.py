from Cores.Services.ai_futures import contracts,models,profiles
from Cores.Services.ai_futures.converters import technical
FINDINGS_JSONL=technical.primary_file(profiles.REPORTING,0)
SECTIONS_JSONL=technical.primary_file(profiles.REPORTING,1)
REPORT_DOCUMENT_TYPES=("report","report_revision","report_template")
WRITE_UP_FIELDS=("description","impact","likelihood","steps","remediation","retest_notes")
WRITE_UP_HEADINGS={"description":"Description","impact":"Impact","likelihood":"Likelihood","steps":"Steps to reproduce","remediation":"Remediation","retest_notes":"Retest notes"}
SEVERITY_ORDER=("critical","high","medium","low","info")
META_FIELDS=("report_type","methodology","classification")
def position_of(record):
    value=technical.attribute(record,"position")
    if isinstance(value,int) and not isinstance(value,bool):return value
    for item in record.relationships or []:
        attributes=item.get("attributes") or {}
        if item.get("type")=="part_of" and isinstance(attributes.get("position"),int):return attributes["position"]
    return 0
def inline_sections(record):
    value=technical.attribute(record,"sections")
    value=value if isinstance(value,list) else technical.parse_json(value)
    return [item for item in value or [] if isinstance(item,dict)]
class ReportingConverter(contracts.Converter):
    profile_id=profiles.REPORTING
    def __init__(self):
        self.documents={};self.sections={};self.findings={}
    def write_up(self,record):
        out={}
        for field in WRITE_UP_FIELDS:
            text=technical.prose_markdown(technical.attribute(record,field))
            if text:out[field]=text
        if "description" not in out:
            text=technical.to_markdown(record.content,record.content_format)
            if text:out["description"]=text
        return out
    def convert_finding(self,record):
        found=technical.entities(record)
        write_up=self.write_up(record)
        parents=technical.related(record,"part_of")
        payload=technical.compact({"schema":technical.schema_name(self.profile_id),"id":record.id,"kind":record.record_type,"title":record.title,"severity":record.severity,"confidence":record.confidence,"status":technical.attribute(record,"status"),"cvss":[dict(item) for item in (record.scores or {}).get("cvss") or []],"write_up":write_up,"remediation_language":technical.plain_text(write_up.get("remediation",""),"markdown"),"category":list(record.category_path or []),"cwe":technical.strip_namespace(found["cwe"]),"owasp":technical.strip_namespace(found["owasp"]),"cve":technical.strip_namespace(found["cve"]),"attack":technical.strip_namespace(found["attack"]),"references":technical.urls(record),"tags":list(record.tags or []),"report":parents[0] if parents else None,"derived_from":technical.related(record,"derived_from"),"position":position_of(record) if parents else None,"provenance":technical.provenance(record)})
        for parent in parents:self.findings.setdefault(parent,{})[record.id]=(position_of(record),record.title,record.severity)
        yield technical.output_row(self.profile_id,FINDINGS_JSONL,"jsonl",payload,(record.id,),parents[0] if parents else record.id,"\n".join([record.title]+list(write_up.values())))
    def section_payload(self,record_id,kind,title,content,position,parent,provenance_view,pattern):
        return technical.compact({"schema":technical.schema_name(self.profile_id),"id":record_id,"kind":pattern,"section_kind":kind,"title":title,"position":position,"content":content,"words":len(content.split()) if content else 0,"report":parent,"provenance":provenance_view})
    def convert_section(self,record):
        if technical.attribute(record,"hidden") in (True,1,"1","true"):return
        content=technical.to_markdown(record.content,record.content_format)
        parents=technical.related(record,"part_of")
        kind=technical.attribute(record,"kind","section_kind")
        position=position_of(record)
        payload=self.section_payload(record.id,kind,record.title,content,position,parents[0] if parents else None,technical.provenance(record),"section")
        for parent in parents:self.sections.setdefault(parent,{})[record.id]=(position,record.title,content)
        yield technical.output_row(self.profile_id,SECTIONS_JSONL,"jsonl",payload,(record.id,),parents[0] if parents else record.id,"\n".join(filter(None,(record.title,content))))
    def convert_document(self,record):
        meta=technical.attribute(record,"meta") if isinstance(technical.attribute(record,"meta"),dict) else {}
        details={field:technical.attribute(record,field) or meta.get(field) for field in META_FIELDS}
        sections=[]
        for position,item in enumerate(inline_sections(record)):
            if item.get("hidden") in (True,1,"1","true"):continue
            content=technical.prose_markdown(item.get("content") or item.get("boilerplate") or "")
            title=str(item.get("title") or item.get("kind") or "").strip()
            if not title and not content:continue
            part_id=models.derived_id(record.id,"section:"+str(position))
            sections.append((position,title,content))
            pattern="template_section" if record.record_type=="report_template" else "revision_section" if record.record_type=="report_revision" else "section"
            yield technical.output_row(self.profile_id,SECTIONS_JSONL,"jsonl",self.section_payload(part_id,item.get("kind"),title,content,position,record.id,technical.provenance(record),pattern),(record.id,),record.id,"\n".join(filter(None,(title,content))))
        self.documents[record.id]={"record":record,"details":technical.compact(details),"inline":sections,"summary":technical.to_markdown(record.content,record.content_format) if record.content_format!="json" else ""}
    def convert(self,record,context):
        if not self.accepts(record):return
        if record.record_type in ("finding","finding_template"):yield from self.convert_finding(record)
        elif record.record_type=="report_section":yield from self.convert_section(record)
        elif record.record_type in REPORT_DOCUMENT_TYPES:yield from self.convert_document(record)
    def markdown(self,document_id):
        document=self.documents[document_id]
        record=document["record"]
        labels={"report":"Report","report_revision":"Report revision","report_template":"Report template"}
        lines=["# "+record.title,"","- Kind: "+labels[record.record_type]]
        for field,value in sorted(document["details"].items()):lines.append("- "+field.replace("_"," ").capitalize()+": "+technical.plain_text(value).replace("\n"," "))
        if document["summary"]:lines+=["",document["summary"]]
        sections=sorted(document["inline"]+list(self.sections.get(document_id,{}).values()),key=lambda item:(item[0],item[1]))
        for position,title,content in sections:
            lines+=["","## "+(title or "Section")]
            if content:lines+=["",content]
        findings=sorted(self.findings.get(document_id,{}).items(),key=lambda item:(SEVERITY_ORDER.index(item[1][2]) if item[1][2] in SEVERITY_ORDER else len(SEVERITY_ORDER),item[1][0],item[0]))
        if findings:
            lines+=["","## Findings",""]
            for finding_id,(position,title,severity) in findings:lines.append("- "+title+(" ("+severity+")" if severity else ""))
        return "\n".join(lines)+"\n"
    def finish(self,context):
        for document_id in sorted(self.documents):
            record=self.documents[document_id]["record"]
            text=self.markdown(document_id)
            ids=[document_id]+sorted(self.sections.get(document_id,{}))+sorted(self.findings.get(document_id,{}))
            yield technical.output_row(self.profile_id,technical.file_pattern_path(self.profile_id,2,technical.record_stem(record)),"md",text,ids,document_id,text)
