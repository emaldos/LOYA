import dataclasses
from Cores.Services.ai_futures import contracts as _contracts
from Cores.Services.ai_futures import models as _models
from Cores.Services.ai_futures import registry as _registry
from Cores.Services.ai_futures.processors import common as _common
SOURCE_MISSING="source_missing"
SOURCE_UNREGISTERED="source_unregistered"
SOURCE_EXCLUDED="source_excluded"
TARGET_LOOT_SOURCE="target_loot_source"
TARGET_STORE_SOURCE="target_store_source"
REVIEW_NOT_INCLUDED="review_source_not_included"
SOURCE_NOT_SELECTED="source_not_selected"
RELATIONSHIP_ONLY="relationship_only_source"
UNKNOWN_RECORD_TYPE="unknown_record_type"
RECORD_TYPE_NOT_ALLOWED="record_type_not_allowed"
REVIEW_STATUS_RESET="review_status_reset"
REVIEW_SOURCE="review_source"
AI_DRAFT="ai_draft"
EMPTY_RECORD="empty_record"
LOOT_KEYS=frozenset(("db:TargetLoot",))
TARGET_STORE_KEYS=frozenset(("doc:Targets.json","doc:Targes.json","doc:Profiles/*/Targets.json","doc:profiles.json","db:ReportTargets","db:TargetKeyStats"))
def source_decision(record):
    key=(record.source or {}).get("key") if isinstance(record.source,dict) else None
    if not key:return None,[SOURCE_MISSING]
    entry=_registry.decision(key)
    if entry.key in LOOT_KEYS or str(key).strip()=="db:TargetLoot":return entry,[TARGET_LOOT_SOURCE,SOURCE_EXCLUDED]
    if entry.key in TARGET_STORE_KEYS and entry.classification==_registry.EXCLUDED:return entry,[TARGET_STORE_SOURCE,SOURCE_EXCLUDED]
    if not entry.registered:return entry,[SOURCE_UNREGISTERED]
    if entry.classification==_registry.EXCLUDED:return entry,[SOURCE_EXCLUDED]
    if entry.relationship_only:return entry,[RELATIONSHIP_ONLY]
    return entry,[]
class SourceClassifier(_contracts.Processor):
    name="classify"
    def classify(self,record,context):
        entry,refused=source_decision(record)
        if refused:return entry,_contracts.REJECT,refused
        key=record.source["key"]
        if entry.classification==_registry.REVIEW and not context.include_review:return entry,_contracts.REJECT,[REVIEW_NOT_INCLUDED]
        if not context.selected(key):return entry,_contracts.REJECT,[SOURCE_NOT_SELECTED]
        if record.record_type not in _models.RECORD_TYPES:return entry,_contracts.REJECT,[UNKNOWN_RECORD_TYPE]
        origin=record.source.get("origin")
        drafted=origin==_models.ORIGIN_AI_DRAFT and record.record_type=="generated_example"
        if record.record_type not in entry.record_types and not drafted:return entry,_contracts.REJECT,[RECORD_TYPE_NOT_ALLOWED]
        reasons=[]
        if entry.classification==_registry.REVIEW:reasons.append(REVIEW_SOURCE)
        if drafted:reasons.append(AI_DRAFT)
        if not str(record.title or "").strip() and not str(record.content or "").strip():return entry,_contracts.QUARANTINE,reasons+[EMPTY_RECORD]
        return entry,_contracts.ACCEPT,reasons
    def process(self,record,context):
        record=_common.as_record(record)
        _entry,decision,reasons=self.classify(record,context)
        if record.review_status!=_models.REVIEW_PENDING:
            record=dataclasses.replace(record,review_status=_models.REVIEW_PENDING);reasons=list(reasons)+[REVIEW_STATUS_RESET]
        return _common.outcome(record,decision,reasons)
