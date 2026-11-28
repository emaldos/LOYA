import collections,hashlib,heapq,itertools,math,re,unicodedata
from Cores.Services.ai_futures import profiles as _profiles
SKETCH_SIZE=32
SHINGLE_WORDS=3
MIN_NEAR_TOKENS=8
NEAR_THRESHOLD=0.8
MIN_SHARED_VALUES=6
POSTING_LIMIT=256
CANDIDATE_LIMIT=16
CHARACTERS_PER_TOKEN=4
TRAINING_PROFILES=(_profiles.SFT,_profiles.CPT,_profiles.DPO)
RAG_PROFILES=(_profiles.RAG,)
EVALUATION_PROFILES=(_profiles.EVALUATION,)
METADATA_KEYS=frozenset(("id","record_id","record_ids","source","source_key","source_record_ids","source_ids","metadata","content_hash","split","group_key","references","relationships","token_estimate","tokens","url","created_at","updated_at","schema_version","license","licenses","provenance","chunk_index","position","criteria","answer_format","task","use","grading_note","group","notices","record_type","content_format","review_status"))
_WORD=re.compile(r"\w+")
def row_text(payload):
    parts=[]
    def walk(value):
        if isinstance(value,str):
            if value.strip():parts.append(value)
        elif isinstance(value,dict):
            for key in sorted(value,key=str):
                if str(key) not in METADATA_KEYS:walk(value[key])
        elif isinstance(value,(list,tuple)):
            for item in value:walk(item)
    walk(payload)
    return "\n".join(parts)
def tokens(text):return _WORD.findall(unicodedata.normalize("NFC",str(text or "")).casefold())
def normalized(text):return " ".join(tokens(text))
def exact_key(text):
    flat=normalized(text)
    return hashlib.sha256(flat.encode("utf-8")).hexdigest() if flat else None
def _value(shingle):return int.from_bytes(hashlib.blake2b(shingle.encode("utf-8"),digest_size=8).digest(),"big")
def sketch(text,size=SKETCH_SIZE):
    words=tokens(text)
    if len(words)<MIN_NEAR_TOKENS:return ()
    shingles={" ".join(words[position:position+SHINGLE_WORDS]) for position in range(len(words)-SHINGLE_WORDS+1)}
    return tuple(sorted(heapq.nsmallest(size,{_value(shingle) for shingle in shingles})))
def similarity(first,second,size=SKETCH_SIZE):
    if not first or not second:return 0.0
    shared=set(first)&set(second)
    union=sorted(set(first)|set(second))[:size]
    return sum(1 for value in union if value in shared)/len(union)
def estimate_tokens(text):
    length=len(str(text or ""))
    return int(math.ceil(length/CHARACTERS_PER_TOKEN)) if length else 0
class NearIndex:
    def __init__(self,threshold=NEAR_THRESHOLD):
        self.threshold=threshold
        self.sketches={}
        self.postings={}
        self.order={}
    def matches(self,sketch_values,limit=CANDIDATE_LIMIT):
        if not sketch_values:return []
        shared=collections.Counter(itertools.chain.from_iterable(self.postings.get(value,()) for value in sketch_values))
        needed=max(min(MIN_SHARED_VALUES,len(sketch_values)),math.ceil(self.threshold*len(sketch_values)-1e-9))
        candidates=sorted((item for item,count in shared.items() if count>=needed),key=lambda item:(-shared[item],self.order[item]))[:limit]
        found=[item for item in candidates if similarity(sketch_values,self.sketches[item])>=self.threshold]
        return sorted(found,key=self.order.__getitem__)
    def add(self,item,sketch_values):
        found=self.matches(sketch_values)
        if sketch_values:
            self.sketches[item]=sketch_values
            self.order.setdefault(item,len(self.order))
            for value in sketch_values:
                posting=self.postings.setdefault(value,[])
                if len(posting)<POSTING_LIMIT:posting.append(item)
        return found
class DisjointSet:
    def __init__(self):self.parent={}
    def find(self,item):
        self.parent.setdefault(item,item)
        root=item
        while self.parent[root]!=root:root=self.parent[root]
        while self.parent[item]!=root:self.parent[item],item=root,self.parent[item]
        return root
    def union(self,first,second):
        first_root,second_root=self.find(first),self.find(second)
        if first_root==second_root:return first_root
        keep,drop=sorted((first_root,second_root))
        self.parent[drop]=keep
        return keep
def family(profile_id):
    if profile_id in TRAINING_PROFILES:return "training"
    if profile_id in RAG_PROFILES:return "rag"
    if profile_id in EVALUATION_PROFILES:return "evaluation"
    return "knowledge"
def prompt_answer(payload):
    if not isinstance(payload,dict):return None,None
    messages=payload.get("messages")
    if isinstance(messages,list) and messages:
        last=messages[-1] if isinstance(messages[-1],dict) else {}
        if last.get("role")=="assistant":
            prompt="\n".join(str(item.get("content") or "") for item in messages[:-1] if isinstance(item,dict) and item.get("role")!="system")
            return prompt,last.get("content")
    for question_key,answer_key in (("question","expected_answer"),("question","answer"),("prompt","chosen"),("prompt","completion"),("instruction","output")):
        if question_key in payload and answer_key in payload:return payload.get(question_key),payload.get(answer_key)
    return None,None
def answer_text(value):
    if value is None:return ""
    if isinstance(value,str):return value
    return row_text(value)
