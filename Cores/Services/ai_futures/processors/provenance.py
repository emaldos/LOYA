import re
from Cores.Services.ai_futures import contracts as _contracts
from Cores.Services.ai_futures import models as _models
from Cores.Services.ai_futures import registry as _registry
from Cores.Services.ai_futures.processors import common as _common
from Cores.Services.ai_futures.processors import restricted as _restricted
from Cores.Services.ai_futures.processors import sanitize as _sanitize
from Cores.Services.ai_futures.processors import secrets as _secrets
SOURCE_NOT_READABLE="source_not_readable"
SOURCE_HASH_MISSING="source_hash_missing"
SOURCE_HASH_INVALID="source_hash_invalid"
NATURAL_KEY_MISSING="natural_key_missing"
ORIGIN_UNKNOWN="origin_unknown"
ORIGIN_MISMATCH="origin_mismatch"
AI_DRAFT_WRONG_TYPE="ai_draft_wrong_type"
LICENSE_MISSING="license_missing"
LICENSE_UNKNOWN="license_unknown"
LICENSE_MISMATCH="license_mismatch"
RECORD_ID_INVALID="record_id_invalid"
SCHEMA_INVALID="schema_invalid"
RESIDUAL_SECRET="residual_secret"
RESIDUAL_MARKUP="executable_markup_left"
class ProvenanceCheck(_contracts.Processor):
    name="provenance"
    def __init__(self,restricted=None):
        self.restricted=_restricted.source(restricted)
    def source_problems(self,record):
        source=record.source if isinstance(record.source,dict) else {}
        entry=_registry.decision(source.get("key"))
        if not entry.readable:return {_contracts.REJECT:[SOURCE_NOT_READABLE]}
        found={_contracts.REJECT:[],_contracts.QUARANTINE:[]}
        hash_value=source.get("source_hash")
        if not hash_value:found[_contracts.QUARANTINE].append(SOURCE_HASH_MISSING)
        elif not re.match(_models.HASH_PATTERN,str(hash_value)):found[_contracts.QUARANTINE].append(SOURCE_HASH_INVALID)
        if not str(source.get("natural_key") or "").strip():found[_contracts.QUARANTINE].append(NATURAL_KEY_MISSING)
        origin=source.get("origin")
        drafted=origin==_models.ORIGIN_AI_DRAFT
        if origin not in _models.RECORD_ORIGINS:found[_contracts.QUARANTINE].append(ORIGIN_UNKNOWN)
        elif drafted and record.record_type!="generated_example":found[_contracts.REJECT].append(AI_DRAFT_WRONG_TYPE)
        elif not drafted and origin!=entry.origin:found[_contracts.QUARANTINE].append(ORIGIN_MISMATCH)
        licenses=source.get("licenses") or []
        if not licenses:found[_contracts.QUARANTINE].append(LICENSE_MISSING)
        elif any(item not in _registry.LICENSES for item in licenses):found[_contracts.QUARANTINE].append(LICENSE_UNKNOWN)
        elif not drafted and set(licenses)-set(entry.licenses):found[_contracts.QUARANTINE].append(LICENSE_MISMATCH)
        if not _models.is_record_id(record.id) or not record.id.startswith(str(record.record_type)+":"):found[_contracts.QUARANTINE].append(RECORD_ID_INVALID)
        return found
    def residual_problems(self,record,context):
        found={_contracts.REJECT:set(),_contracts.QUARANTINE:set()}
        restricted=self.restricted.get(context)
        for text,key in _common.record_strings(record):
            if key in _secrets.CHECKSUM_KEYS and _secrets.CHECKSUM_RX.match(text):continue
            kinds,reasons=_secrets.find_secrets(text,restricted)
            if kinds:found[_contracts.QUARANTINE].add(RESIDUAL_SECRET)
            found[_contracts.REJECT].update(reason for reason in reasons if reason in _restricted.REASONS or reason==_secrets.LOOT_EXPORT_CONTENT)
        cleaning=_sanitize.Cleaning()
        _common.map_record(record,cleaning.value,cleaning.content)
        if cleaning.residual or any(cleaning.counts[kind] for kind in (_sanitize.EXECUTABLE_MARKUP,_sanitize.EMBEDDED_DATA,_sanitize.UNSAFE_URL)):found[_contracts.QUARANTINE].add(RESIDUAL_MARKUP)
        return found
    def process(self,record,context):
        record=_common.as_record(record).finalized()
        found=self.source_problems(record)
        if found.get(_contracts.REJECT):return _common.outcome(record,_contracts.REJECT,found[_contracts.REJECT])
        if _models.validate_record(record):found[_contracts.QUARANTINE].append(SCHEMA_INVALID)
        residual=self.residual_problems(record,context)
        rejected=list(found[_contracts.REJECT])+sorted(residual[_contracts.REJECT])
        quarantined=list(found[_contracts.QUARANTINE])+sorted(residual[_contracts.QUARANTINE])
        if rejected:return _common.outcome(record,_contracts.REJECT,rejected+quarantined)
        if quarantined:return _common.outcome(record,_contracts.QUARANTINE,quarantined)
        return _common.outcome(record,_contracts.ACCEPT,())
