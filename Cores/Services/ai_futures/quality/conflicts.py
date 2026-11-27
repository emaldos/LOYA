from Cores.Services.ai_futures import contracts as _contracts
from Cores.Services.ai_futures import models as _models
from Cores.Services.ai_futures import profiles as _profiles
from Cores.Services.ai_futures.quality import fingerprints as _fingerprints
REVIEW_HINT="Review which one is right; schema validity is not technical correctness."
LABEL_FIELDS=("severity","assessment","confidence")
def _merge(*groups):
    merged=[]
    for group in groups:
        for item in group or ():
            if item and item not in merged:merged.append(item)
    return tuple(merged)
def _entity(payload):
    if not isinstance(payload,dict):return None
    for name in ("entity_id","id"):
        value=payload.get(name)
        if _models.is_entity_id(value) and not str(value).startswith("target:"):return value
    return None
def _cvss_scores(payload):
    scores=payload.get("scores") if isinstance(payload,dict) else None
    out={}
    if isinstance(scores,dict):
        for item in scores.get("cvss") or ():
            if isinstance(item,dict) and item.get("version") and item.get("score") is not None:out.setdefault(item["version"],set()).add(float(item["score"]))
    return out
class ConflictCheck(_contracts.QualityCheck):
    name="conflicts"
    def check(self,rows,context=None):
        answers={}
        preferences={}
        entities={}
        for row in rows:
            payload=row.payload
            ids=tuple(row.record_ids or ())
            prompt,answer=_fingerprints.prompt_answer(payload)
            if row.profile_id==_profiles.DPO and isinstance(payload,dict):
                prompt_key=_fingerprints.exact_key(_fingerprints.answer_text(payload.get("prompt")))
                chosen_key=_fingerprints.exact_key(_fingerprints.answer_text(payload.get("chosen")))
                rejected_key=_fingerprints.exact_key(_fingerprints.answer_text(payload.get("rejected")))
                if prompt_key and chosen_key and rejected_key:
                    if chosen_key==rejected_key:yield _contracts.Issue("conflicting_preference",_contracts.ISSUE_ERROR,"The chosen and rejected answers are the same, so the pair teaches nothing. "+REVIEW_HINT,ids,row.path)
                    reverse=preferences.get((prompt_key,rejected_key,chosen_key))
                    if reverse is not None:yield _contracts.Issue("conflicting_preference",_contracts.ISSUE_ERROR,"Two preference pairs for the same prompt prefer opposite answers. "+REVIEW_HINT,_merge(reverse,ids),row.path)
                    preferences.setdefault((prompt_key,chosen_key,rejected_key),ids)
            elif prompt is not None and answer is not None:
                prompt_key=_fingerprints.exact_key(_fingerprints.answer_text(prompt))
                answer_key=_fingerprints.exact_key(_fingerprints.answer_text(answer))
                if prompt_key and answer_key:
                    scope=(_fingerprints.family(row.profile_id),prompt_key)
                    known=answers.setdefault(scope,{})
                    if answer_key not in known and known:
                        earlier=next(iter(known.values()))
                        yield _contracts.Issue("conflicting_answers",_contracts.ISSUE_WARNING,"Two rows give different expected answers to the same prompt. "+REVIEW_HINT,_merge(earlier,ids),row.path)
                    known.setdefault(answer_key,ids)
            entity=_entity(payload)
            if entity:
                state=entities.setdefault(entity,{"labels":{},"cvss":{},"ids":()})
                state["ids"]=_merge(state["ids"],ids)
                for name in LABEL_FIELDS:
                    value=payload.get(name)
                    if value in (None,""):continue
                    if name in state["labels"] and state["labels"][name]!=value:yield _contracts.Issue("conflicting_"+name,_contracts.ISSUE_WARNING,f"Rows about the same {entity.split(':',1)[0].upper()} entry disagree on {name}. "+REVIEW_HINT,state["ids"],row.path)
                    state["labels"].setdefault(name,value)
                for version,values in _cvss_scores(payload).items():
                    known_scores=state["cvss"].setdefault(version,set())
                    if known_scores and not values<=known_scores or len(values)>1:yield _contracts.Issue("conflicting_scores",_contracts.ISSUE_WARNING,f"Rows about the same entry give different CVSS {version} scores. "+REVIEW_HINT,state["ids"],row.path)
                    known_scores.update(values)
    def check_records(self,records,context=None):
        rows=[]
        for record in records:
            data=record.to_dict() if isinstance(record,_models.Record) else dict(record)
            rows.append(_contracts.OutputRow(profile_id=_profiles.COMPLETE,path="metadata/records.jsonl",file_format="jsonl",payload=data,record_ids=(data.get("id"),) if data.get("id") else ()))
        return self.check(rows,context)
