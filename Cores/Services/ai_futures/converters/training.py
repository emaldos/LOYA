import json,re
from Cores.Services.ai_futures import contracts as _contracts
from Cores.Services.ai_futures import layout as _layout
from Cores.Services.ai_futures import models as _models
from Cores.Services.ai_futures.converters import frameworks as _frameworks
from Cores.Services.ai_futures.converters import markup as _markup
ROLES=("system","user","assistant")
SKIP_MESSAGES={
    "not_accepted":"Only approved records of this profile's record types are used.",
    "missing_expected_answer":"The record holds no answer that could serve as a training label.",
    "missing_command":"The command record has no command text.",
    "missing_documented_purpose":"The command has no documented purpose, so no question can be answered from it.",
    "missing_interpretation":"The record has no analyst interpretation to use as the answer.",
    "missing_prompt_input":"The record has nothing to ask about.",
    "no_question_answer_pairs":"The note has no headings phrased as questions with an answer below them.",
    "no_answered_turn":"The conversation has no user turn followed by an assistant answer.",
    "invalid_conversation":"The example failed role or schema validation.",
    "no_content":"The record has no content left after cleanup.",
    "too_short":"The record text is shorter than the minimum for the corpus.",
    "no_reviewed_preference":"The record carries no reviewed prompt, chosen and rejected answers.",
    "missing_prompt":"The preference pair has no prompt.",
    "missing_preference_pair":"The preference pair needs both a chosen and a rejected answer.",
    "chosen_equals_rejected":"The chosen and rejected answers are the same.",
    "invalid_preference":"The preference pair failed schema validation.",
}
_STRING_ARRAY={"type":"array","items":{"type":"string"}}
METADATA_SCHEMA={"type":"object","required":["task","source_record_id","record_type","source_key","licenses","content_hash","answer_source"],"additionalProperties":False,"properties":{"task":{"type":"string","pattern":r"^[a-z_]+(:\d+)?$"},"source_record_id":{"type":"string","pattern":_models.RECORD_ID_PATTERN},"record_type":{"enum":list(_models.RECORD_TYPES)},"source_key":{"type":"string","minLength":1},"origin":{"type":"string"},"licenses":_STRING_ARRAY,"content_hash":{"type":"string","pattern":_models.HASH_PATTERN},"answer_source":{"type":"string","minLength":1},"title":{"type":"string"},"tags":_STRING_ARRAY,"token_estimate":{"type":"object","required":["tokens","label","method"],"properties":{"tokens":{"type":"integer","minimum":0},"label":{"const":_layout.TOKEN_ESTIMATE_LABEL},"method":{"const":_markup.TOKEN_METHOD}}}}}
def profile_options(context,profile_id):
    options=context.options if isinstance(context.options,dict) else {}
    value=options.get(profile_id)
    return value if isinstance(value,dict) else {}
def same_text(first,second):return re.sub(r"\s+"," ",first or "").strip().casefold()==re.sub(r"\s+"," ",second or "").strip().casefold()
def validate_messages(messages):
    if not isinstance(messages,list) or not messages:return ["conversation_empty"]
    errors=[];roles=[]
    for message in messages:
        if not isinstance(message,dict) or set(message)!={"role","content"}:
            errors.append("message_shape");continue
        if message["role"] not in ROLES:errors.append("unknown_role")
        if not isinstance(message["content"],str) or not message["content"].strip():errors.append("empty_content")
        roles.append(message["role"])
    if "system" in roles[1:]:errors.append("system_not_first")
    turns=[role for role in roles if role!="system"]
    if not turns or turns[0]!="user":errors.append("first_turn_not_user")
    if any(turns[position]==turns[position+1] for position in range(len(turns)-1)):errors.append("roles_not_alternating")
    if not turns or turns[-1]!="assistant":errors.append("last_turn_not_assistant")
    return list(dict.fromkeys(errors))
def validate_preference(payload):
    errors=[]
    for name in ("prompt","chosen","rejected"):
        if not isinstance(payload.get(name),str) or not payload[name].strip():errors.append("empty_"+name)
    if not errors and same_text(payload["chosen"],payload["rejected"]):errors.append("chosen_equals_rejected")
    return errors
def clean_text(value):
    if not isinstance(value,str) or not value.strip():return ""
    text=_markup.clean_fragment(value).text.strip()
    return text if _markup.meaningful(text) else ""
def attribute_text(record,*names):
    attributes=record.attributes if isinstance(record.attributes,dict) else {}
    for name in names:
        text=clean_text(attributes.get(name))
        if text:return text,"attributes."+name
    return "",""
def normalize_turns(messages):
    system=[dict(messages[0])] if messages and messages[0]["role"]=="system" else []
    turns=[]
    for message in messages:
        if message["role"]=="system":continue
        if turns and turns[-1]["role"]==message["role"]:turns[-1]["content"]+="\n\n"+message["content"]
        else:turns.append(dict(message))
    while turns and turns[0]["role"]!="user":turns.pop(0)
    while turns and turns[-1]["role"]!="assistant":turns.pop()
    return system+turns if turns else []
def read_messages(raw):
    if not isinstance(raw,list):return []
    messages=[]
    for item in raw:
        if not isinstance(item,dict):continue
        role=str(item.get("role") or "").strip().lower()
        text=clean_text(item.get("content"))
        if role in ROLES and text:messages.append({"role":role,"content":text})
    return normalize_turns(messages)
def record_messages(record):
    attributes=record.attributes if isinstance(record.attributes,dict) else {}
    raw=attributes.get("messages")
    if raw is None and record.content_format=="json":
        try:data=json.loads(record.content or "")
        except ValueError:data=None
        raw=data.get("messages") if isinstance(data,dict) else data
    return read_messages(raw)
class TrainingConverter(_contracts.Converter):
    def __init__(self):
        self.skipped=[];self.notices=[]
    def options(self,context):return profile_options(context,self.profile_id)
    def frameworks(self,context):return _frameworks.requested(self.options(context),self.profile_id)
    def split_path(self,file_format="jsonl"):return self.profile().folder+"/"+_layout.SPLIT_PLACEHOLDER+_layout.file_extension(file_format)
    def skip(self,record,reason):
        if reason not in SKIP_MESSAGES:raise ValueError(f"Unknown skip reason {reason!r}.")
        entry={"record_id":record.id,"record_type":record.record_type,"reason":reason}
        if entry not in self.skipped:self.skipped.append(entry)
        return []
    def notice(self,code,message):
        issue=_contracts.Issue(code,_contracts.ISSUE_WARNING,message)
        if issue not in self.notices:self.notices.append(issue)
    def issues(self):return tuple(_contracts.Issue(item["reason"],_contracts.ISSUE_INFO,SKIP_MESSAGES[item["reason"]],(item["record_id"],)) for item in self.skipped)+tuple(self.notices)
    def metadata(self,record,task,answer_source,text=""):
        source=record.source if isinstance(record.source,dict) else {}
        out={"task":task,"source_record_id":record.id,"record_type":record.record_type,"source_key":str(source.get("key") or ""),"origin":str(source.get("origin") or ""),"licenses":[str(item) for item in source.get("licenses") or []],"content_hash":record.content_hash,"answer_source":answer_source,"title":_markup.record_title(record)}
        if record.tags:out["tags"]=[str(tag) for tag in record.tags]
        if text:out["token_estimate"]=_markup.token_estimate(text)
        return out
    def row(self,record,payload,path=None,file_format="jsonl",tokens=None):return _contracts.OutputRow(self.profile_id,path or self.split_path(file_format),file_format,payload,(record.id,),record.id,None,tokens)
    def framework_rows(self,record,payload,framework_ids,tokens=None):
        rows=[]
        for framework_id in framework_ids:
            adapted=_frameworks.adapt(framework_id,payload)
            if adapted is not None:rows.append(self.row(record,adapted,_frameworks.path(framework_id),"jsonl",tokens))
        return rows
