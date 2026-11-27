from Cores.Services.ai_futures import contracts,models,profiles
from Cores.Services.ai_futures.converters import technical
EVIDENCE_JSONL=technical.primary_file(profiles.EVIDENCE,0)
STATE_PRECEDENCE=("confirmed","false_positive","suspected","observed","informational","inconclusive","not_tested")
CAPTURED_TYPES=("evidence","evidence_asset","target_observation")
DEFAULT_CONTENT_CHARS=20000
WITHHELD_COMMAND="command_withheld_real_value"
def assessment(record):
    if record.assessment in models.EVIDENCE_STATES:return record.assessment,"record"
    states=[item.get("state") for item in record.observations or [] if item.get("state") in models.EVIDENCE_STATES]
    if states:return min(states,key=STATE_PRECEDENCE.index),"observations"
    if record.record_type in CAPTURED_TYPES:return "observed","captured_evidence"
    return "inconclusive","not_stated"
def observation_view(item):
    state=item.get("state")
    return technical.compact({"kind":item.get("kind"),"text":item.get("text"),"state":state,"state_label":models.EVIDENCE_STATE_LABELS.get(state),"observed_at":item.get("observed_at"),"attributes":item.get("attributes")})
class EvidenceConverter(contracts.Converter):
    profile_id=profiles.EVIDENCE
    def content(self,record,context):
        limit=int(technical.option(context,"evidence_max_chars",DEFAULT_CONTENT_CHARS))
        text=technical.to_markdown(record.content,record.content_format) if record.record_type!="finding" else ""
        return text[:limit],len(text)>limit
    def command(self,record):
        value=technical.attribute(record,"command")
        if not isinstance(value,str) or not value.strip():return None,None
        value=models.normalize_text(value).strip()
        if technical.real_values(value):return None,WITHHELD_COMMAND
        return value,"generic"
    def convert(self,record,context):
        if not self.accepts(record):return
        state,basis=assessment(record)
        content,truncated=self.content(record,context)
        command,command_status=self.command(record)
        observations=sorted((observation_view(item) for item in record.observations or []),key=models.canonical_json)
        captions=sorted({str((item.get("attributes") or {}).get("caption")) for item in technical.relationships_of(record,"evidence_for") if (item.get("attributes") or {}).get("caption")})
        payload=technical.compact({"schema":technical.schema_name(self.profile_id),"id":record.id,"kind":record.record_type,"evidence_kind":technical.attribute(record,"kind","evidence_kind"),"title":record.title,"assessment":state,"assessment_label":models.EVIDENCE_STATE_LABELS[state],"assessment_basis":basis,"severity":record.severity,"confidence":record.confidence,"observations":observations,"interpretation":technical.prose(record.interpretation) if record.interpretation else None,"summary":technical.first_paragraph(record.content,record.content_format) if record.record_type=="finding" else None,"content":content,"content_truncated":truncated or None,"command":command,"command_status":command_status,"parameters":technical.placeholders(command) if command else [],"exit_code":technical.attribute(record,"exit_code"),"redacted":technical.attribute(record,"redacted"),"captions":captions or technical.text_list(technical.attribute(record,"caption")),"evidence_for":technical.related(record,"evidence_for"),"targets":sorted(set(technical.related(record,"observed_on"))|set(technical.related(record,"affects_target"))),"cve":technical.strip_namespace(technical.entities(record)["cve"]),"tags":list(record.tags or []),"observed_at":models.normalize_timestamp(technical.attribute(record,"started_at","observed_at")) or record.created_at,"provenance":technical.provenance(record)})
        group=(payload.get("evidence_for") or [record.id])[0]
        yield technical.output_row(self.profile_id,EVIDENCE_JSONL,"jsonl",payload,(record.id,),group,"\n".join(filter(None,(record.title,payload.get("interpretation"),content))))
