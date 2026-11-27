import dataclasses,json,re
from Cores.Services.ai_futures import contracts as _contracts
from Cores.Services.ai_futures import layout as _layout
from Cores.Services.ai_futures import models as _models
from Cores.Services.ai_futures import profiles as _profiles
from Cores.Services.ai_futures.converters import markup as _markup
DOCUMENTS_PATH=_layout.KNOWLEDGE_DIR+"/documents.jsonl"
CHUNKS_PATH=_layout.KNOWLEDGE_DIR+"/chunks.jsonl"
INDEX_PATH=_layout.KNOWLEDGE_DIR+"/index.json"
MARKDOWN_FOLDER=_layout.KNOWLEDGE_DIR+"/documents"
INDEX_FORMAT="loya-rag-index"
INDEX_FORMAT_VERSION=1
DOCUMENT_SCHEMA_VERSION="1.0"
CHUNK_MODES=("heading","token","none")
DEFAULT_CHUNK_MODE="heading"
CHUNK_STRATEGIES={"heading":"heading_aware_token_window_v1","token":"token_window_v1","none":"documents_only"}
MIN_CHUNK_TOKENS=64
MAX_CHUNK_TOKENS=32768
OFFSET_UNIT="unicode_code_points"
_SOURCE_FIELDS=("key","origin","natural_key","licenses","source_hash","version","url")
_STRING_ARRAY={"type":"array","items":{"type":"string"}}
_TOKEN_SCHEMA={"type":"object","required":["tokens","label","method"],"additionalProperties":False,"properties":{"tokens":{"type":"integer","minimum":0},"label":{"const":_layout.TOKEN_ESTIMATE_LABEL},"method":{"const":_markup.TOKEN_METHOD}}}
_SOURCE_SCHEMA={"type":"object","required":["key","origin","natural_key","licenses","source_hash"],"additionalProperties":False,"properties":{"key":{"type":"string","minLength":1},"origin":{"type":"string"},"natural_key":{"type":"string"},"licenses":_STRING_ARRAY,"source_hash":{"type":"string","pattern":_models.HASH_PATTERN},"version":{"type":"string"},"url":{"type":"string"}}}
_REMOVED_SCHEMA={"type":"object","additionalProperties":False,"properties":{kind:{"type":"integer","minimum":1} for kind in _markup.REMOVED_KINDS}}
DOCUMENT_SCHEMA={"title":"LOYA RAG document","type":"object","required":["schema_version","id","record_type","title","content","content_format","source","content_hash","token_estimate","chunk_count"],"additionalProperties":False,"properties":{"schema_version":{"const":DOCUMENT_SCHEMA_VERSION},"id":{"type":"string","pattern":_models.RECORD_ID_PATTERN},"record_type":{"enum":list(_models.RECORD_TYPES)},"entity_id":{"type":"string"},"title":{"type":"string","minLength":1},"content":{"type":"string","minLength":1},"content_format":{"const":"markdown"},"path":{"type":"string"},"category_path":_STRING_ARRAY,"tags":_STRING_ARRAY,"platform":_STRING_ARRAY,"technology":_STRING_ARRAY,"headings":{"type":"array","items":{"type":"object","required":["level","text"],"additionalProperties":False,"properties":{"level":{"type":"integer","minimum":1,"maximum":6},"text":{"type":"string"}}}},"links":{"type":"array","items":{"type":"string","pattern":_models.RECORD_ID_PATTERN}},"references":{"type":"array","items":{"type":"object"}},"relationships":{"type":"array","items":{"type":"object","required":["type","target"]}},"source":_SOURCE_SCHEMA,"content_hash":{"type":"string","pattern":_models.HASH_PATTERN},"created_at":{"type":["string","null"]},"updated_at":{"type":["string","null"]},"token_estimate":_TOKEN_SCHEMA,"chunk_count":{"type":"integer","minimum":0},"removed":_REMOVED_SCHEMA}}
CHUNK_SCHEMA={"title":"LOYA RAG chunk","type":"object","required":["schema_version","id","parent_id","record_type","title","chunk_index","chunk_count","text","heading_path","contains","offsets","source","parent_content_hash","token_estimate","chunking"],"additionalProperties":False,"properties":{"schema_version":{"const":DOCUMENT_SCHEMA_VERSION},"id":{"type":"string","pattern":_models.RECORD_ID_PATTERN},"parent_id":{"type":"string","pattern":_models.RECORD_ID_PATTERN},"record_type":{"enum":list(_models.RECORD_TYPES)},"title":{"type":"string"},"chunk_index":{"type":"integer","minimum":0},"chunk_count":{"type":"integer","minimum":1},"text":{"type":"string","minLength":1},"heading_path":_STRING_ARRAY,"contains":{"type":"array","items":{"enum":["heading","text","code","table"]},"minItems":1,"uniqueItems":True},"offsets":{"type":"object","required":["start","end","unit","verbatim","overlap_chars"],"additionalProperties":False,"properties":{"start":{"type":"integer","minimum":0},"end":{"type":"integer","minimum":0},"unit":{"const":OFFSET_UNIT},"verbatim":{"type":"boolean"},"overlap_chars":{"type":"integer","minimum":0}}},"part":{"type":"object","required":["index","count","of"],"additionalProperties":False,"properties":{"index":{"type":"integer","minimum":0},"count":{"type":"integer","minimum":2},"of":{"enum":["code","table"]}}},"category_path":_STRING_ARRAY,"tags":_STRING_ARRAY,"links":{"type":"array","items":{"type":"string","pattern":_models.RECORD_ID_PATTERN}},"source":_SOURCE_SCHEMA,"parent_content_hash":{"type":"string","pattern":_models.HASH_PATTERN},"token_estimate":_TOKEN_SCHEMA,"chunking":{"type":"object","required":["mode","max_tokens","overlap_tokens","strategy"],"additionalProperties":False,"properties":{"mode":{"enum":list(CHUNK_MODES)},"max_tokens":{"type":"integer"},"overlap_tokens":{"type":"integer"},"strategy":{"type":"string"}}}}}
SKIP_REASONS={"not_accepted":"Only approved records of the RAG record types are exported.","no_content":"The record has no content left after cleanup."}
@dataclasses.dataclass(frozen=True)
class ChunkSettings:
    mode:str
    max_tokens:int
    overlap_tokens:int
    markdown_files:bool=True
    def describe(self):return {"mode":self.mode,"max_tokens":self.max_tokens,"overlap_tokens":self.overlap_tokens,"strategy":CHUNK_STRATEGIES[self.mode]}
    def id_part(self):return f"{self.mode}:{self.max_tokens}:{self.overlap_tokens}"
def _profile_options(context,profile_id):
    options=context.options if isinstance(context.options,dict) else {}
    value=options.get(profile_id)
    return value if isinstance(value,dict) else {}
def chunk_settings(context):
    options=_profile_options(context,_profiles.RAG)
    mode=str(options.get("chunk_mode") or DEFAULT_CHUNK_MODE)
    if mode not in CHUNK_MODES:raise ValueError("Choose heading, token or none for RAG chunking.")
    if isinstance(context.chunk_tokens,bool) or isinstance(context.chunk_overlap,bool):raise ValueError("Chunk size and overlap are whole numbers of tokens.")
    try:max_tokens=int(context.chunk_tokens);overlap_tokens=int(context.chunk_overlap)
    except (TypeError,ValueError):raise ValueError("Chunk size and overlap are whole numbers of tokens.") from None
    if not MIN_CHUNK_TOKENS<=max_tokens<=MAX_CHUNK_TOKENS:raise ValueError(f"Chunk size must be between {MIN_CHUNK_TOKENS} and {MAX_CHUNK_TOKENS} estimated tokens.")
    if overlap_tokens<0 or overlap_tokens*2>max_tokens:raise ValueError("Chunk overlap must be between 0 and half the chunk size.")
    return ChunkSettings(mode,max_tokens,overlap_tokens,bool(options.get("markdown_files",True)))
@dataclasses.dataclass
class _Unit:
    kind:str
    start:int
    end:int
class _Chunker:
    def __init__(self,document,max_tokens,overlap_tokens,respect_headings):
        self.document=document;self.max_tokens=max_tokens;self.overlap_tokens=overlap_tokens;self.respect_headings=respect_headings
        self.chunks=[];self.path=[];self.units=[];self.tokens=0;self.fresh_body=False;self.chunk_path=()
    def estimate(self,start,end):return _markup.estimate_tokens(self.document[start:end])
    def current_path(self):return tuple(title for _level,title in self.path)
    def reset(self):self.units=[];self.tokens=0;self.fresh_body=False
    def run(self):
        for block in _markup.markdown_blocks(self.document):
            if block.kind=="heading":
                if self.respect_headings and self.fresh_body:self.flush(False)
                self.path=[item for item in self.path if item[0]<block.level]+[(block.level,block.title)]
            self.place_block(block)
        self.flush(False)
        return self.chunks
    def place_block(self,block):
        if self.estimate(block.start,block.end)<=self.max_tokens:
            self.place(_Unit(block.kind,block.start,block.end));return
        if block.kind in ("code","table"):
            self.flush(False)
            self.emit_pieces(block)
            return
        for match in re.finditer(r"\S+",self.document[block.start:block.end]):
            start=block.start+match.start();end=block.start+match.end()
            for piece in range(start,end,self.max_tokens):self.place(_Unit("word",piece,min(end,piece+self.max_tokens)))
    def cost(self,unit):return self.estimate(self.units[-1].end if self.units else unit.start,unit.end)
    def place(self,unit):
        cost=self.cost(unit)
        if self.units and self.tokens+cost>self.max_tokens:
            self.flush(self.fresh_body)
            cost=self.cost(unit)
            if self.units and self.tokens+cost>self.max_tokens:
                self.reset();cost=self.cost(unit)
        if not self.fresh_body:self.chunk_path=self.current_path()
        self.units.append(unit);self.tokens+=cost
        if unit.kind!="heading":self.fresh_body=True
    def flush(self,overlap):
        units=self.units
        if units and self.fresh_body:
            start=units[0].start;end=units[-1].end
            self.chunks.append({"start":start,"end":end,"text":self.document[start:end],"heading_path":list(self.chunk_path),"contains":sorted({"text" if unit.kind=="word" else unit.kind for unit in units}),"verbatim":True})
        carry=self.overlap_units(units) if overlap and units and self.fresh_body else []
        self.reset()
        if carry:
            self.units=carry;self.tokens=self.estimate(carry[0].start,carry[-1].end);self.chunk_path=self.current_path()
    def overlap_units(self,units):
        if self.overlap_tokens<=0:return []
        carried=[];end=units[-1].end
        for unit in reversed(units):
            if unit.kind=="heading":break
            if self.estimate(unit.start,end)<=self.overlap_tokens:
                carried.insert(0,unit);continue
            if unit.kind in ("text","word"):
                tail=self.tail_start(unit,end)
                if tail is not None:carried.insert(0,_Unit("text",tail,unit.end))
            break
        return carried
    def tail_start(self,unit,end):
        best=None
        for match in reversed(list(re.finditer(r"\S+",self.document[unit.start:unit.end]))):
            candidate=unit.start+match.start()
            if self.estimate(candidate,end)>self.overlap_tokens:break
            best=candidate
        return best
    def emit_pieces(self,block):
        lines=[];offset=block.start
        for line in self.document[block.start:block.end].split("\n"):
            lines.append((line,offset,offset+len(line)));offset+=len(line)+1
        if block.kind=="code":
            fence=_markup.FENCE_OPEN_RX.match(lines[0][0]).group(1)
            closed=len(lines)>1 and _markup.is_fence_close(lines[-1][0],fence)
            head=[lines[0][0]];tail=[lines[-1][0] if closed else re.match(r"^[ \t]*",lines[0][0]).group(0)+fence]
            items=lines[1:-1] if closed else lines[1:]
        else:
            header=2 if len(lines)>1 and _markup.TABLE_SEPARATOR_RX.match(lines[1][0]) else 1
            head=[line for line,_start,_end in lines[:header]];tail=[]
            items=lines[header:]
        pieces=self.pieces(head,items,tail)
        for index,(text,start,end) in enumerate(pieces):
            chunk={"start":start,"end":end,"text":text,"heading_path":list(self.current_path()),"contains":[block.kind],"verbatim":False}
            if len(pieces)>1:chunk["part"]={"index":index,"count":len(pieces),"of":block.kind}
            self.chunks.append(chunk)
    def pieces(self,head,items,tail):
        frame=head+tail
        frame_ascii=sum(_markup.text_counts(line)[0] for line in frame);frame_other=sum(_markup.text_counts(line)[1] for line in frame)
        def cost(ascii_count,other_count,line_count):return _markup.tokens_from_counts(frame_ascii+ascii_count+len(frame)+line_count-1,frame_other+other_count)
        available=max(1,self.max_tokens-cost(0,0,1))
        expanded=[]
        for text,start,end in items:
            if cost(*_markup.text_counts(text),1)<=self.max_tokens or not text:
                expanded.append((text,start,end));continue
            for position in range(0,len(text),available):expanded.append((text[position:position+available],start+position,min(end,start+position+available)))
        groups=[];current=[];ascii_count=other_count=0
        for text,start,end in expanded:
            line_ascii,line_other=_markup.text_counts(text)
            if current and cost(ascii_count+line_ascii,other_count+line_other,len(current)+1)>self.max_tokens:
                groups.append(current);current=[];ascii_count=other_count=0
            current.append((text,start,end));ascii_count+=line_ascii;other_count+=line_other
        if current:groups.append(current)
        return [("\n".join(head+[text for text,_start,_end in group]+tail),group[0][1],group[-1][2]) for group in groups]
def chunk_markdown(document,max_tokens=_layout.DEFAULT_CHUNK_TOKENS,overlap_tokens=_layout.DEFAULT_CHUNK_OVERLAP,mode=DEFAULT_CHUNK_MODE):
    if mode=="none":return []
    chunks=_Chunker(document,int(max_tokens),int(overlap_tokens),mode=="heading").run()
    previous_end=None
    for chunk in chunks:
        chunk["overlap_chars"]=max(0,previous_end-chunk["start"]) if previous_end is not None else 0
        previous_end=chunk["end"]
    return chunks
def markdown_path(record):return MARKDOWN_FOLDER+"/"+record.id.replace(":","-")+_layout.file_extension("md")
def _source(record):
    source=record.source if isinstance(record.source,dict) else {}
    return {name:_models.canonical(source[name]) for name in _SOURCE_FIELDS if name in source and source[name] not in (None,"")}
def _put(target,name,value):
    if value not in (None,"",[],{},()):target[name]=value
def front_matter(document):
    lines=["---"]
    for name in ("id","record_type","title","path","category_path","tags","content_hash"):
        if name in document:lines.append(name+": "+json.dumps(document[name],ensure_ascii=False))
    lines.append("source_key: "+json.dumps(document["source"].get("key",""),ensure_ascii=False))
    lines.append("token_estimate: "+json.dumps(document["token_estimate"]["tokens"])+" # "+_layout.TOKEN_ESTIMATE_LABEL)
    lines.append("---")
    return "\n".join(lines)
def build_document(record,settings):
    body=_markup.record_body(record)
    if not body.text.strip():return None,[]
    text=_markup.document_text(record,body)
    chunks=chunk_markdown(text,settings.max_tokens,settings.overlap_tokens,settings.mode)
    document={"schema_version":DOCUMENT_SCHEMA_VERSION,"id":record.id,"record_type":record.record_type}
    _put(document,"entity_id",record.entity_id)
    document.update({"title":_markup.record_title(record),"content":text,"content_format":"markdown"})
    if settings.markdown_files:document["path"]=markdown_path(record)
    for name in ("category_path","tags","platform","technology"):_put(document,name,[str(item) for item in getattr(record,name) or []])
    _put(document,"headings",[{"level":block.level,"text":block.title} for block in _markup.markdown_blocks(text) if block.kind=="heading"])
    _put(document,"links",list(body.links))
    _put(document,"references",_models.canonical(record.references or []))
    _put(document,"relationships",_models.canonical(record.relationships or []))
    document["source"]=_source(record)
    document["content_hash"]=record.content_hash
    _put(document,"created_at",record.created_at)
    _put(document,"updated_at",record.updated_at)
    document["token_estimate"]=_markup.token_estimate(text)
    document["chunk_count"]=len(chunks)
    _put(document,"removed",body.removed)
    payloads=[]
    for index,chunk in enumerate(chunks):
        payload={"schema_version":DOCUMENT_SCHEMA_VERSION,"id":_models.derived_id(record.id,"chunk:"+settings.id_part()+":"+str(index)),"parent_id":record.id,"record_type":record.record_type,"title":document["title"],"chunk_index":index,"chunk_count":len(chunks),"text":chunk["text"],"heading_path":chunk["heading_path"],"contains":chunk["contains"],"offsets":{"start":chunk["start"],"end":chunk["end"],"unit":OFFSET_UNIT,"verbatim":chunk["verbatim"],"overlap_chars":chunk["overlap_chars"]}}
        _put(payload,"part",chunk.get("part"))
        for name in ("category_path","tags"):_put(payload,name,document.get(name))
        _put(payload,"links",[link for link in body.links if link in chunk["text"]])
        payload.update({"source":document["source"],"parent_content_hash":record.content_hash,"token_estimate":_markup.token_estimate(chunk["text"]),"chunking":settings.describe()})
        payloads.append(payload)
    return document,payloads
class RagConverter(_contracts.Converter):
    profile_id=_profiles.RAG
    def __init__(self):
        self.documents={};self.skipped=[]
    def skip(self,record,reason):
        self.skipped.append({"record_id":record.id,"record_type":record.record_type,"reason":reason})
        return []
    def issues(self):return tuple(_contracts.Issue(item["reason"],_contracts.ISSUE_INFO,SKIP_REASONS[item["reason"]],(item["record_id"],)) for item in self.skipped)
    def convert(self,record,context):
        if not self.accepts(record):return self.skip(record,"not_accepted")
        settings=chunk_settings(context)
        document,chunks=build_document(record,settings)
        if document is None:return self.skip(record,"no_content")
        tokens=document["token_estimate"]["tokens"]
        rows=[]
        if settings.markdown_files:rows.append(_contracts.OutputRow(self.profile_id,document["path"],"md",front_matter(document)+"\n"+document["content"]+"\n",(record.id,),record.id,None,tokens))
        rows.append(_contracts.OutputRow(self.profile_id,DOCUMENTS_PATH,"jsonl",document,(record.id,),record.id,None,tokens))
        for chunk in chunks:rows.append(_contracts.OutputRow(self.profile_id,CHUNKS_PATH,"jsonl",chunk,(record.id,),record.id,None,chunk["token_estimate"]["tokens"]))
        self.documents[record.id]={"id":record.id,"record_type":record.record_type,"title":document["title"],"path":document.get("path"),"source_key":document["source"].get("key",""),"content_hash":record.content_hash,"chunk_count":len(chunks),"tokens":tokens,"chunk_tokens":sum(chunk["token_estimate"]["tokens"] for chunk in chunks)}
        return rows
    def finish(self,context):
        settings=chunk_settings(context)
        documents=[self.documents[key] for key in sorted(self.documents)]
        index={"format":INDEX_FORMAT,"format_version":INDEX_FORMAT_VERSION,"chunking":dict(settings.describe(),offset_unit=OFFSET_UNIT),"token_estimate":{"label":_layout.TOKEN_ESTIMATE_LABEL,"method":_markup.TOKEN_METHOD,"documents":sum(item["tokens"] for item in documents),"chunks":sum(item["chunk_tokens"] for item in documents)},"counts":{"documents":len(documents),"chunks":sum(item["chunk_count"] for item in documents),"skipped":len(self.skipped)},"files":{"documents":DOCUMENTS_PATH,"chunks":CHUNKS_PATH,"markdown":MARKDOWN_FOLDER if settings.markdown_files else None},"documents":[{name:value for name,value in item.items() if name!="chunk_tokens" and value is not None} for item in documents],"skipped":sorted(self.skipped,key=lambda item:(item["record_id"],item["reason"]))}
        return [_contracts.OutputRow(self.profile_id,INDEX_PATH,"json",index,tuple(item["id"] for item in documents),"rag-index",None,None)]
