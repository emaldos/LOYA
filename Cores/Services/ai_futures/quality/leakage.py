import dataclasses
from Cores.Services.ai_futures import contracts as _contracts
from Cores.Services.ai_futures import layout as _layout
from Cores.Services.ai_futures.quality import fingerprints as _fingerprints
MIN_CONTAINED_ANSWER_CHARS=24
ANCHOR_WORDS=3
GUARDED_FAMILIES=("training","rag")
@dataclasses.dataclass(frozen=True)
class Leak:
    code:str
    index:int
    other:int
    message:str
def _merge(first,second):
    merged=[]
    for item in tuple(first or ())+tuple(second or ()):
        if item and item not in merged:merged.append(item)
    return tuple(merged)
def _shingles(words,width):return {" ".join(words[position:position+width]) for position in range(len(words)-width+1)}
def contained_answers(answers,guarded,guarded_flat):
    anchors={}
    for index,flat in answers.items():
        words=flat.split()
        width=min(ANCHOR_WORDS,len(words))
        shingles=_shingles(words,width)
        first,last=min(shingles),max(shingles)
        anchors.setdefault(width,{}).setdefault(first,[]).append((index,last," "+flat+" "))
    found={}
    for other in guarded:
        words=guarded_flat[other].split()
        for width,by_anchor in anchors.items():
            present=_shingles(words,width)
            for anchor in [anchor for anchor in present if anchor in by_anchor]:
                for index,last,needle in by_anchor[anchor]:
                    if last in present and needle in guarded_flat[other]:found.setdefault(index,[]).append(other)
    return found
def _where(family):return "training data" if family=="training" else "RAG knowledge"
class LeakageCheck(_contracts.QualityCheck):
    name="leakage"
    def __init__(self,threshold=_fingerprints.NEAR_THRESHOLD,guarded_families=GUARDED_FAMILIES):
        self.threshold=threshold
        self.guarded_families=tuple(guarded_families)
    def find(self,rows):
        rows=list(rows)
        leaks=[]
        exact_by_split={}
        record_split={}
        near_index=_fingerprints.NearIndex(self.threshold)
        texts={}
        for index,row in enumerate(rows):
            texts[index]=_fingerprints.row_text(row.payload)
            if row.split not in _layout.SPLITS:continue
            for record_id in row.record_ids or ():
                earlier=record_split.get(record_id)
                if earlier is not None and rows[earlier].split!=row.split:leaks.append(Leak("cross_split_record",index,earlier,"The same source record is in more than one split, so the test results would be inflated."))
                record_split.setdefault(record_id,index)
            key=_fingerprints.exact_key(texts[index])
            if key is None:continue
            earlier=exact_by_split.get(key)
            if earlier is not None and rows[earlier].split!=row.split:leaks.append(Leak("cross_split_duplicate",index,earlier,"The same text is in more than one split, so the test results would be inflated."))
            exact_by_split.setdefault(key,index)
            for match in near_index.add(index,_fingerprints.sketch(texts[index])):
                if rows[match].split!=row.split and match!=earlier:
                    leaks.append(Leak("cross_split_near_duplicate",index,match,"Nearly the same text is in more than one split, so the test results would be inflated."));break
        guarded=[index for index,row in enumerate(rows) if _fingerprints.family(row.profile_id) in self.guarded_families]
        benchmarks=[index for index,row in enumerate(rows) if _fingerprints.family(row.profile_id)=="evaluation"]
        if not guarded or not benchmarks:return leaks
        guarded_records={}
        guarded_exact={}
        guarded_index=_fingerprints.NearIndex(self.threshold)
        guarded_flat={}
        for index in guarded:
            for record_id in rows[index].record_ids or ():guarded_records.setdefault(record_id,[]).append(index)
            key=_fingerprints.exact_key(texts[index])
            if key:guarded_exact.setdefault(key,[]).append(index)
            guarded_index.add(index,_fingerprints.sketch(texts[index]))
            guarded_flat[index]=" "+_fingerprints.normalized(texts[index])+" "
        answers={}
        for index in benchmarks:
            question,answer=_fingerprints.prompt_answer(rows[index].payload)
            answers[index]=(question,answer,_fingerprints.normalized(_fingerprints.answer_text(answer)))
        contained=contained_answers({index:flat for index,(_question,_answer,flat) in answers.items() if len(flat)>=MIN_CONTAINED_ANSWER_CHARS},guarded,guarded_flat)
        for index in benchmarks:
            row=rows[index]
            question,answer,answer_flat=answers[index]
            hits={}
            for record_id in row.record_ids or ():
                for other in guarded_records.get(record_id,()):hits.setdefault(other,"benchmark_record")
            for key in {_fingerprints.exact_key(texts[index]),_fingerprints.exact_key(_fingerprints.answer_text(question))}:
                for other in guarded_exact.get(key,()) if key else ():hits.setdefault(other,"benchmark_item")
            for other in guarded_index.matches(_fingerprints.sketch(texts[index])):hits.setdefault(other,"benchmark_item")
            if answer_flat:
                answer_key=_fingerprints.exact_key(answer_flat)
                for other in guarded_exact.get(answer_key,()):hits.setdefault(other,"evaluation_answer")
                for other in contained.get(index,()):hits.setdefault(other,"evaluation_answer")
            for other,kind in sorted(hits.items()):
                family=_fingerprints.family(rows[other].profile_id)
                text={"benchmark_record":"A benchmark source record is also in "+_where(family)+", so the benchmark is not independent.","benchmark_item":"A benchmark question is also in "+_where(family)+", so the benchmark is not independent.","evaluation_answer":"A benchmark expected answer appears in "+_where(family)+", so a model could learn it."}[kind]
                leaks.append(Leak(kind+"_in_"+family,other,index,text))
        return leaks
    def check(self,rows,context=None):
        rows=list(rows)
        for leak in self.find(rows):
            row=rows[leak.index]
            yield _contracts.Issue(leak.code,_contracts.ISSUE_ERROR,leak.message,_merge(rows[leak.other].record_ids,row.record_ids),row.path)
    def isolate_benchmark(self,rows):
        rows=list(rows)
        drop={leak.index for leak in self.find(rows) if not leak.code.startswith("cross_split")}
        return [row for index,row in enumerate(rows) if index not in drop],len(drop)
