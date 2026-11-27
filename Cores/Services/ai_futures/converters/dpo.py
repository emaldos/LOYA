from Cores.Services.ai_futures import models as _models
from Cores.Services.ai_futures import profiles as _profiles
from Cores.Services.ai_futures.converters import training as _training
PREFERENCE_ATTRIBUTE="preference"
PAIR_SCHEMA={"title":"LOYA DPO pair","type":"object","required":["id","prompt","chosen","rejected","metadata"],"additionalProperties":False,"properties":{"id":{"type":"string","pattern":_models.RECORD_ID_PATTERN},"prompt":{"type":"string","minLength":1},"chosen":{"type":"string","minLength":1},"rejected":{"type":"string","minLength":1},"metadata":_training.METADATA_SCHEMA}}
def reviewed_preference(record):
    attributes=record.attributes if isinstance(record.attributes,dict) else {}
    nested=attributes.get(PREFERENCE_ATTRIBUTE)
    if isinstance(nested,dict):return nested,"attributes."+PREFERENCE_ATTRIBUTE
    if record.record_type=="generated_example" and any(name in attributes for name in ("chosen","rejected")):return attributes,"attributes"
    return None,""
class DpoConverter(_training.TrainingConverter):
    profile_id=_profiles.DPO
    def convert(self,record,context):
        if not self.accepts(record):return self.skip(record,"not_accepted")
        framework_ids=self.frameworks(context)
        preference,answer_source=reviewed_preference(record)
        if preference is None:return self.skip(record,"no_reviewed_preference")
        prompt=_training.clean_text(preference.get("prompt"));chosen=_training.clean_text(preference.get("chosen"));rejected=_training.clean_text(preference.get("rejected"))
        if not prompt:return self.skip(record,"missing_prompt")
        if not chosen or not rejected:return self.skip(record,"missing_preference_pair")
        if _training.same_text(chosen,rejected):return self.skip(record,"chosen_equals_rejected")
        text=prompt+"\n\n"+chosen+"\n\n"+rejected
        payload={"id":_models.derived_id(record.id,"dpo:preference"),"prompt":prompt,"chosen":chosen,"rejected":rejected,"metadata":self.metadata(record,"preference_pair",answer_source,text)}
        if _training.validate_preference(payload):return self.skip(record,"invalid_preference")
        tokens=payload["metadata"]["token_estimate"]["tokens"]
        return [self.row(record,payload,tokens=tokens)]+self.framework_rows(record,payload,framework_ids,tokens)
