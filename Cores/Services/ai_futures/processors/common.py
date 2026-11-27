import dataclasses,html,re
from Cores import secret_keys as _secret_keys
from Cores.Services.ai_futures import contracts as _contracts
from Cores.Services.ai_futures import models as _models
MARKER="[REDACTED]"
HTML_HINT_RX=re.compile(r"<[a-zA-Z][\w:-]*(?:\s[^<>]*)?/?>|</[a-zA-Z][\w:-]*\s*>")
TAG_RX=re.compile(r"""<!--[\s\S]*?(?:-->|$)|<[a-zA-Z/!?](?:[^>"']|"[^"]*"|'[^']*'|["'])*>""")
TAG_NAME_RX=re.compile(r"^<\s*/?\s*([a-zA-Z][\w:-]*)")
ATTRIBUTE_RX=re.compile(r"""(\s[^\s=/>"']+\s*=\s*)("[^"]*"|'[^']*'|[^\s>"']+)""")
ENTITY_RX=re.compile(r"&(?:#\d{1,7}|#[xX][0-9a-fA-F]{1,6}|[A-Za-z][A-Za-z0-9]{1,31});")
BLOCK_TAGS=frozenset(("address","article","aside","blockquote","br","dd","div","dl","dt","figcaption","figure","footer","h1","h2","h3","h4","h5","h6","header","hr","li","main","nav","ol","p","pre","section","table","tbody","td","tfoot","th","thead","tr","ul"))
SECRET_NAME_EXACT=frozenset(("pass","passwd","password","passwords","passphrase","pwd","secret","secrets","token","tokens","hash","hashes","nthash","lmhash","ntlm","cookie","cookies","cred","creds","credential","credentials","otp","pin","bearer","apikey","privatekey","secretkey","accesskey","sessionid","sessionkey","sessiontoken","sshkey"))
SECRET_NAME_PAIRS=frozenset((("api","key"),("private","key"),("secret","key"),("access","key"),("ssh","key"),("session","id"),("session","key"),("session","token"),("auth","token"),("access","token"),("refresh","token"),("client","secret"),("nt","hash"),("lm","hash")))
SECRET_NAME_PREFIXES=("pass","pwd","secret","token","cred","cookie","ntlm","bearer")
SAFE_NAMES=frozenset(("hash_type","hashcat_mode","source_hash","content_hash","token_estimate","token_count","tokens_estimated","sha256","key","keys","element_key"))
NAME_SPLIT_RX=re.compile(r"[^A-Za-z0-9]+|(?<=[a-z0-9])(?=[A-Z])")
def secret_name(name):
    text=str(name or "").strip()
    if not text or text.lower() in SAFE_NAMES or not _secret_keys.is_secret_key(text):return False
    words=[word.lower() for word in NAME_SPLIT_RX.split(text) if word]
    if any(word in SECRET_NAME_EXACT or word.startswith(SECRET_NAME_PREFIXES) for word in words):return True
    return any((first,second) in SECRET_NAME_PAIRS for first,second in zip(words,words[1:]))
def looks_like_html(text):return bool(HTML_HINT_RX.search(str(text or "")))
def find_tags(raw,position=0):
    end=raw.rfind(">")+1
    return TAG_RX.finditer(raw,position,end) if end>position else iter(())
def tag_name(tag):
    found=TAG_NAME_RX.match(tag)
    return found.group(1).lower() if found else ""
def merge_spans(spans):
    merged=[]
    for start,end in sorted((int(start),int(end)) for start,end in spans if end>start):
        if merged and start<=merged[-1][1]:merged[-1][1]=max(merged[-1][1],end)
        else:merged.append([start,end])
    return [(start,end) for start,end in merged]
class PlainView:
    def __init__(self,raw,markup=False):
        self.raw=str(raw or "")
        self.markup=bool(markup)
        if not self.markup:
            self.text=self.raw;self.spans=None;return
        characters=[];self.spans=[]
        position=0
        for match in find_tags(self.raw):
            self._text(position,match.start(),characters)
            if tag_name(match.group(0)) in BLOCK_TAGS:
                characters.append("\n");self.spans.append(None)
            position=match.end()
        self._text(position,len(self.raw),characters)
        self.text="".join(characters)
    def _text(self,start,end,characters):
        index=start
        while index<end:
            if self.raw[index]=="&":
                entity=ENTITY_RX.match(self.raw,index,end)
                if entity:
                    for character in html.unescape(entity.group(0)):
                        characters.append(character);self.spans.append((index,entity.end()))
                    index=entity.end();continue
            characters.append(self.raw[index]);self.spans.append((index,index+1));index+=1
    def _raw_ranges(self,start,end):
        if self.spans is None:return [(start,end)]
        ranges=[]
        for item in self.spans[start:end]:
            if item is None:continue
            if ranges and item[0]<=ranges[-1][1]:ranges[-1][1]=max(ranges[-1][1],item[1])
            else:ranges.append([item[0],item[1]])
        return ranges
    def masked(self,plain_spans,marker=MARKER):
        ranges=[]
        for start,end in merge_spans(plain_spans):
            for position,raw_range in enumerate(self._raw_ranges(start,end)):ranges.append([raw_range[0],raw_range[1],marker if position==0 else ""])
        ranges.sort(key=lambda item:(item[0],item[1]))
        merged=[]
        for item in ranges:
            if merged and item[0]<merged[-1][1]:
                merged[-1][1]=max(merged[-1][1],item[1]);merged[-1][2]=merged[-1][2] or item[2]
            else:merged.append(item)
        out=self.raw
        for start,end,replacement in reversed(merged):out=out[:start]+replacement+out[end:]
        return out
def map_html(raw,text_function=None,attribute_function=None,comment_function=None):
    raw=str(raw or "")
    parts=[];position=0
    for match in find_tags(raw):
        segment=raw[position:match.start()]
        parts.append(text_function(segment) if text_function and segment else segment)
        tag=match.group(0)
        if tag.startswith("<!--"):
            if comment_function:
                closed=tag.endswith("-->") and len(tag)>=7
                body=tag[4:-3] if closed else tag[4:]
                tag="<!--"+comment_function(body)+("-->" if closed else "")
        elif attribute_function and "=" in tag:
            name=tag_name(tag)
            def attribute(found,name=name):
                quoted=found.group(2)
                value=quoted[1:-1] if quoted[:1] in ("'",'"') and len(quoted)>=2 else quoted
                plain=html.unescape(value)
                changed=attribute_function(name,found.group(1).strip().rstrip("=").strip().lower(),plain)
                if changed==plain:return found.group(0)
                return found.group(1)+'"'+html.escape(changed,quote=True)+'"'
            tag=ATTRIBUTE_RX.sub(attribute,tag)
        parts.append(tag)
        position=match.end()
    segment=raw[position:]
    parts.append(text_function(segment) if text_function and segment else segment)
    return "".join(parts)
def walk(value,function,key=None):
    if isinstance(value,dict):return {walk_key(name,function):walk(item,function,name) for name,item in value.items()}
    if isinstance(value,(list,tuple)):return [walk(item,function,key) for item in value]
    return function(value,key)
def walk_key(name,function):
    changed=function(name,None) if isinstance(name,str) else name
    return changed if isinstance(changed,str) else name
def map_record(record,function,content_function=None):
    def text(value,key=None):return function(value,key) if isinstance(value,str) else value
    def strings(items):return [text(item) for item in items or []]
    def references(items):
        out=[]
        for item in items or []:
            if not isinstance(item,dict):out.append(item);continue
            copy=dict(item)
            for name in ("value","url","title"):
                if isinstance(copy.get(name),str):copy[name]=text(copy[name],name)
            out.append(copy)
        return out
    def relationships(items):
        out=[]
        for item in items or []:
            if isinstance(item,dict) and isinstance(item.get("attributes"),dict):item=dict(item,attributes=walk(item["attributes"],function))
            out.append(item)
        return out
    def observations(items):
        out=[]
        for item in items or []:
            if not isinstance(item,dict):out.append(item);continue
            copy=dict(item)
            if isinstance(copy.get("text"),str):copy["text"]=text(copy["text"],"text")
            if isinstance(copy.get("attributes"),dict):copy["attributes"]=walk(copy["attributes"],function)
            out.append(copy)
        return out
    source=dict(record.source or {})
    if isinstance(source.get("url"),str):source["url"]=text(source["url"],"url")
    content=content_function(record.content,record.content_format) if content_function else text(record.content,"content")
    return dataclasses.replace(record,title=text(record.title,"title"),content=content,interpretation=text(record.interpretation,"interpretation"),category_path=strings(record.category_path),tags=strings(record.tags),platform=strings(record.platform),technology=strings(record.technology),references=references(record.references),relationships=relationships(record.relationships),observations=observations(record.observations),attributes=walk(record.attributes or {},function),source=source)
def record_strings(record):
    found=[]
    def collect(value,key=None):
        if isinstance(value,str):found.append((value,key))
        return value
    map_record(record,collect)
    return found
def as_record(record):
    if isinstance(record,_models.Record):return record
    if isinstance(record,dict):return _models.Record.from_dict(record)
    raise ValueError("AI Futures processors take normalized records.")
STATUS_FOR={_contracts.QUARANTINE:_models.REVIEW_QUARANTINED,_contracts.REJECT:_models.REVIEW_REJECTED}
def outcome(record,decision=_contracts.ACCEPT,reasons=()):
    status=STATUS_FOR.get(decision)
    if status:record=dataclasses.replace(record,review_status=status)
    return _contracts.ProcessResult(record.finalized(),decision,tuple(sorted(set(reasons))))
def strictest(decisions):
    decisions=set(decisions)
    if _contracts.REJECT in decisions:return _contracts.REJECT
    if _contracts.QUARANTINE in decisions:return _contracts.QUARANTINE
    return _contracts.ACCEPT
def removed_pairs(counts):return tuple(sorted((kind,count) for kind,count in counts.items() if count))
