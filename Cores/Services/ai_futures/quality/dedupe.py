import dataclasses
from Cores.Services.ai_futures import contracts as _contracts
from Cores.Services.ai_futures import models as _models
from Cores.Services.ai_futures.quality import fingerprints as _fingerprints
EXACT="exact"
NEAR="near"
@dataclasses.dataclass(frozen=True)
class Duplicate:
    kind:str
    index:int
    original:int
    similarity:float
def _merge_ids(first,second):
    merged=[]
    for item in tuple(first or ())+tuple(second or ()):
        if item not in merged:merged.append(item)
    return tuple(merged)
class DuplicateCheck(_contracts.QualityCheck):
    name="duplicates"
    def __init__(self,threshold=_fingerprints.NEAR_THRESHOLD,near=True):
        self.threshold=threshold
        self.near=near
    def find(self,rows):
        rows=list(rows)
        exact_seen={}
        near_indexes={}
        found=[]
        for index,row in enumerate(rows):
            scope=(row.profile_id,row.path)
            text=_fingerprints.row_text(row.payload)
            key=_fingerprints.exact_key(text)
            if key is None:continue
            if (scope,key) in exact_seen:
                found.append(Duplicate(EXACT,index,exact_seen[(scope,key)],1.0));continue
            exact_seen[(scope,key)]=index
            if not self.near:continue
            index_for_scope=near_indexes.setdefault(scope,_fingerprints.NearIndex(self.threshold))
            sketch_values=_fingerprints.sketch(text)
            matches=index_for_scope.add(index,sketch_values)
            if matches:
                original=min(matches)
                found.append(Duplicate(NEAR,index,original,_fingerprints.similarity(sketch_values,index_for_scope.sketches[original])))
        return found
    def exact_duplicate_indexes(self,rows):return sorted(item.index for item in self.find(rows) if item.kind==EXACT)
    def check(self,rows,context=None):
        rows=list(rows)
        for item in self.find(rows):
            row=rows[item.index]
            record_ids=_merge_ids(rows[item.original].record_ids,row.record_ids)
            if item.kind==EXACT:yield _contracts.Issue("exact_duplicate",_contracts.ISSUE_WARNING,"This row repeats an earlier row of the same file (same normalized text).",record_ids,row.path)
            else:yield _contracts.Issue("near_duplicate",_contracts.ISSUE_WARNING,f"This row is nearly the same as an earlier row of the same file (about {int(round(item.similarity*100))}% shared text). Splits keep both in one split.",record_ids,row.path)
    def check_records(self,records,context=None):
        seen={}
        for record in records:
            data=record.to_dict() if isinstance(record,_models.Record) else dict(record)
            digest=data.get("content_hash") or _models.content_hash(data)
            key=(data.get("record_type"),digest)
            if key in seen:yield _contracts.Issue("duplicate_record",_contracts.ISSUE_WARNING,"This record has the same content hash as an earlier record.",_merge_ids((seen[key],),(data.get("id"),)))
            else:seen[key]=data.get("id")
