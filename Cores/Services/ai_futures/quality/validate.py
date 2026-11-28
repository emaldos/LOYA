from Cores.Services.ai_futures import contracts as _contracts
from Cores.Services.ai_futures import layout as _layout
from Cores.Services.ai_futures import models as _models
from Cores.Services.ai_futures import profiles as _profiles
NOT_CORRECTNESS="Schema validity is not technical correctness: commands, findings and expected answers still need a human check."
STRUCTURED_FORMATS=("jsonl","json","yaml","parquet")
TEXT_FORMATS=("md","txt")
MESSAGE_ROLES=("system","user","assistant","tool")
RECORD_MARKERS=("schema_version","record_type","content_hash","review_status")
def _issue(code,message,row=None,severity=_contracts.ISSUE_ERROR,record_ids=()):
    path=""
    if row is not None:
        path=str(row.path or "")
        record_ids=tuple(row.record_ids or ()) or tuple(record_ids)
    return _contracts.Issue(code,severity,message,tuple(record_ids),path)
def _error_locations(errors):
    return sorted({str(error).split(":",1)[0] for error in errors})
def _encoding_ok(value):
    if isinstance(value,str):
        try:value.encode("utf-8")
        except UnicodeEncodeError:return False
        return "\x00" not in value
    if isinstance(value,dict):return all(_encoding_ok(key) and _encoding_ok(item) for key,item in value.items())
    if isinstance(value,(list,tuple)):return all(_encoding_ok(item) for item in value)
    return True
def _json_ok(value):
    try:_models.canonical_json(value)
    except (ValueError,TypeError):return False
    return True
def _primary_paths(profile):
    return {path for path in profile.primary_files if "*" not in path}
def _is_primary(row,profile):
    primary=_primary_paths(profile)
    if _layout.SPLIT_PLACEHOLDER in row.path:return any(row.path.replace(_layout.SPLIT_PLACEHOLDER,split) in primary for split in _layout.SPLITS)
    return row.path in primary
def _filled(value):return isinstance(value,str) and bool(value.strip()) or isinstance(value,(dict,list)) and bool(value)
def shape_problems(profile_id,payload):
    if not isinstance(payload,dict):return ["the row is not an object"]
    problems=[]
    if profile_id==_profiles.SFT:
        messages=payload.get("messages")
        if not isinstance(messages,list) or not messages:return ["messages are missing"]
        for position,message in enumerate(messages):
            if not isinstance(message,dict) or message.get("role") not in MESSAGE_ROLES:problems.append(f"message {position} has no known role")
            elif not _filled(message.get("content")):problems.append(f"message {position} is empty")
        if isinstance(messages[-1],dict) and messages[-1].get("role")!="assistant":problems.append("the last message is not the expected assistant answer")
        if not any(isinstance(message,dict) and message.get("role")=="user" for message in messages):problems.append("there is no user message")
    elif profile_id==_profiles.DPO:
        for name in ("prompt","chosen","rejected"):
            if not _filled(payload.get(name)):problems.append(f"{name} is missing")
        if not problems and _models.canonical_json(payload.get("chosen"))==_models.canonical_json(payload.get("rejected")):problems.append("chosen and rejected are the same")
    elif profile_id==_profiles.EVALUATION:
        if not _filled(payload.get("question")):problems.append("question is missing")
        if not _filled(payload.get("expected_answer")):problems.append("expected_answer is missing")
        criteria=payload.get("criteria")
        if not isinstance(criteria,list) or not criteria:problems.append("criteria are missing")
        elif not all(isinstance(item,dict) and _filled(item.get("id")) and _filled(item.get("kind")) for item in criteria):problems.append("a criterion has no id or kind")
    return problems
class SchemaCheck(_contracts.QualityCheck):
    name="schema"
    def row_issues(self,row):
        issues=[]
        if row.profile_id not in _profiles.BY_ID:return [_issue("unknown_profile","The row belongs to no known export profile.",row)]
        if row.file_format not in _layout.FILE_FORMATS:return [_issue("unknown_format","The row has an unknown file format.",row)]
        probe=str(row.path or "").replace(_layout.SPLIT_PLACEHOLDER,_layout.SPLITS[0])
        if not _layout.is_safe_relative_path(probe):return [_issue("unsafe_path","The row path is not a safe package path, so it would not be written.",row)]
        if "/" not in probe:return [_issue("unsafe_path","Rows cannot write the package root files.",row)]
        if not probe.endswith(_layout.file_extension(row.file_format)):issues.append(_issue("extension_mismatch","The file name does not end with the extension of its format.",row))
        profile=_profiles.get(row.profile_id)
        if profile.folder and not probe.startswith(profile.folder+"/"):issues.append(_issue("wrong_folder","The row is outside the folder of its profile.",row))
        if row.split is not None and row.split not in _layout.SPLITS:issues.append(_issue("invalid_split","The row has an unknown split name.",row))
        if not row.record_ids:issues.append(_issue("no_provenance","The row names no source record, so its provenance cannot be checked.",row,_contracts.ISSUE_WARNING))
        elif not all(_models.is_record_id(item) for item in row.record_ids):issues.append(_issue("invalid_record_id","The row names a record id that is not valid.",row))
        if row.token_estimate is not None and (not isinstance(row.token_estimate,int) or isinstance(row.token_estimate,bool) or row.token_estimate<0):issues.append(_issue("invalid_token_estimate","The token estimate is not a whole number of zero or more.",row))
        payload=row.payload
        if not _encoding_ok(payload):issues.append(_issue("invalid_encoding","The row holds text that is not valid UTF-8 or contains NUL characters.",row));return issues
        if row.file_format in TEXT_FORMATS:
            if not isinstance(payload,str):issues.append(_issue("text_row_not_text","A Markdown or text row must be text.",row))
            return issues
        if not _json_ok(payload):issues.append(_issue("not_json_value","The row holds values JSON cannot store (NaN, infinity or objects).",row));return issues
        if row.file_format in ("jsonl","parquet") and not isinstance(payload,dict):issues.append(_issue("row_not_object","A JSONL or Parquet row must be an object.",row));return issues
        if isinstance(payload,dict) and all(marker in payload for marker in RECORD_MARKERS):
            errors=_models.validate_record(payload)
            if errors:issues.append(_issue("invalid_record","The record fails the record schema at "+", ".join(_error_locations(errors))+".",row))
        if row.profile_id in (_profiles.SFT,_profiles.DPO,_profiles.EVALUATION) and _is_primary(row,profile):
            problems=shape_problems(row.profile_id,payload)
            if problems:issues.append(_issue(row.profile_id+"_shape","The row does not have the expected shape: "+"; ".join(problems)+". "+NOT_CORRECTNESS,row))
        return issues
    def check(self,rows,context=None):
        total=passed=0
        for row in rows:
            total+=1
            found=self.row_issues(row)
            if not any(issue.severity==_contracts.ISSUE_ERROR for issue in found):passed+=1
            yield from found
        if total:yield _contracts.Issue("schema_not_correctness",_contracts.ISSUE_INFO,f"{passed} of {total} rows passed the schema checks. "+NOT_CORRECTNESS)
    def check_records(self,records,context=None):
        total=passed=0
        for record in records:
            total+=1
            data=record.to_dict() if isinstance(record,_models.Record) else record
            if not isinstance(data,dict):
                yield _contracts.Issue("invalid_record",_contracts.ISSUE_ERROR,"The record is not a JSON object.");continue
            if not _encoding_ok(data):
                yield _contracts.Issue("invalid_encoding",_contracts.ISSUE_ERROR,"The record holds text that is not valid UTF-8 or contains NUL characters.",_record_ids(data));continue
            try:errors=_models.validate_record(data)
            except (KeyError,TypeError,ValueError):errors=["$: the record cannot be read"]
            if errors:yield _contracts.Issue("invalid_record",_contracts.ISSUE_ERROR,"The record fails the record schema at "+", ".join(_error_locations(errors))+".",_record_ids(data))
            else:passed+=1
        if total:yield _contracts.Issue("schema_not_correctness",_contracts.ISSUE_INFO,f"{passed} of {total} records passed the record schema. "+NOT_CORRECTNESS)
def _record_ids(data):
    value=data.get("id") if isinstance(data,dict) else None
    return (value,) if _models.is_record_id(value) else ()
