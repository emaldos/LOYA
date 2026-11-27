import collections,json,re
from Cores.Services import terminal_service as _terminal
from Cores.Services.ai_futures import contracts as _contracts
from Cores.Services.ai_futures.processors import common as _common
EXECUTABLE_MARKUP="executable_markup"
EMBEDDED_DATA="embedded_data"
CONTROL_CHARACTERS="control_characters"
UNSAFE_URL="unsafe_url"
KINDS=(EXECUTABLE_MARKUP,EMBEDDED_DATA,CONTROL_CHARACTERS,UNSAFE_URL)
EXECUTABLE_MARKUP_LEFT="executable_markup_left"
COMMENT_RX=re.compile(r"<!--[\s\S]*?(?:-->|$)")
BIDI_RX=re.compile("[‪-‮⁦-⁩‎‏؜]")
FENCE_RX=re.compile(r"^[ \t]{0,3}(`{3,}|~{3,})[^\n]*(?:\n|$)[\s\S]*?(?:^[ \t]{0,3}\1[`~]*[ \t]*(?:\n|$)|\Z)",re.M)
INLINE_CODE_RX=re.compile(r"(?<!`)(`+)(?!`)[\s\S]+?(?<!`)\1(?!`)")
UNSAFE_SCHEME=r"(?:javascript|vbscript|livescript|data)\s*:"
MARKDOWN_LINK_RX=re.compile(r"(\]\(\s*<?)\s*"+UNSAFE_SCHEME+r"[^)\s>]*(>?)",re.I)
MARKDOWN_DEFINITION_RX=re.compile(r"^([ \t]{0,3}\[[^\]\n]+\]:[ \t]*<?)\s*"+UNSAFE_SCHEME+r"\S*",re.I|re.M)
AUTOLINK_RX=re.compile(r"<\s*"+UNSAFE_SCHEME+r"[^>]*>",re.I)
RESIDUAL_TAG_RX=re.compile(r"^<\s*/?\s*(?:script|iframe|frame|frameset|object|embed|applet|meta|link|base|form|svg|math|template|portal|noscript)\b|(?<![\w-])on[a-z]+\s*=|(?:javascript|vbscript|livescript)\s*:|srcdoc\s*=",re.I)
RESIDUAL_LINK_RX=re.compile(r"\]\(\s*<?\s*(?:javascript|vbscript|livescript)\s*:",re.I)
URL_ATTRIBUTES=frozenset(("src","href","srcset","poster","background","xlink:href","action","formaction","data","lowsrc","dynsrc"))
UNSAFE_STYLE_RX=re.compile(r"expression\s*\(|(?:javascript|vbscript)\s*:|behavior\s*:|-moz-binding|url\s*\(\s*['\"]?\s*(?:javascript|vbscript|data)\s*:",re.I)
SAFE_URL_RX=re.compile(r"^(?:https?|ftp|mailto)://|^mailto:|^(?![a-z][a-z0-9+.-]*:)",re.I)
def code_parts(text):
    parts=[];position=0
    for fence in FENCE_RX.finditer(text):
        parts.extend(inline_parts(text[position:fence.start()]));parts.append((True,fence.group(0)));position=fence.end()
    parts.extend(inline_parts(text[position:]))
    return parts
def inline_parts(text):
    parts=[];position=0
    for code in INLINE_CODE_RX.finditer(text):
        parts.append((False,text[position:code.start()]));parts.append((True,code.group(0)));position=code.end()
    parts.append((False,text[position:]))
    return [part for part in parts if part[1]]
class Cleaning:
    def __init__(self):
        self.counts=collections.Counter()
        self.residual=False
    def controls(self,text):
        cleaned=BIDI_RX.sub("",_terminal._ANSI_STRIP_RE.sub("",text))
        if cleaned!=text:self.counts[CONTROL_CHARACTERS]+=1
        return cleaned
    def attribute(self,tag,name,value):
        if name in URL_ATTRIBUTES and value.strip().lower().startswith("data:"):
            self.counts[EMBEDDED_DATA]+=1;return ""
        if name=="style" and UNSAFE_STYLE_RX.search(value):
            self.counts[EXECUTABLE_MARKUP]+=1;return ""
        return value
    def markup(self,text):
        from Cores.Services import notes_service as _notes
        uncommented=COMMENT_RX.sub("",text)
        end=uncommented.rfind(">")+1
        cleaned=_notes.sanitize_note_html(uncommented[:end])+uncommented[end:]
        if cleaned!=text:self.counts[EXECUTABLE_MARKUP]+=1
        cleaned=_common.map_html(cleaned,attribute_function=self.attribute)
        for match in _common.find_tags(cleaned):
            if not match.group(0).startswith("<!--") and RESIDUAL_TAG_RX.search(match.group(0)):self.residual=True
        return cleaned
    def prose(self,text):
        cleaned=AUTOLINK_RX.sub("",text)
        cleaned=MARKDOWN_LINK_RX.sub(lambda match:match.group(1)+"#"+match.group(2),cleaned)
        cleaned=MARKDOWN_DEFINITION_RX.sub(lambda match:match.group(1)+"#",cleaned)
        if cleaned!=text:self.counts[UNSAFE_URL]+=1
        if _common.looks_like_html(cleaned):cleaned=self.markup(cleaned)
        if RESIDUAL_LINK_RX.search(cleaned):self.residual=True
        return cleaned
    def text(self,text):return "".join(part if code else self.prose(part) for code,part in code_parts(self.controls(text)))
    def html(self,text):return self.markup(self.controls(text))
    def value(self,value,key=None):
        if not isinstance(value,str):return value
        if key=="url" and value.strip() and not SAFE_URL_RX.match(value.strip()):
            self.counts[UNSAFE_URL]+=1;return ""
        return self.text(value)
    def content(self,content,content_format):
        if not isinstance(content,str):return content
        if content_format=="html":return self.html(content)
        if content_format=="json":
            try:data=json.loads(content)
            except ValueError:data=None
            if isinstance(data,(dict,list)):
                cleaned=_common.walk(data,self.value)
                return content if cleaned==data else json.dumps(cleaned,ensure_ascii=False)
        return self.text(content)
    def outcome(self):
        reasons={"removed_"+kind for kind,count in self.counts.items() if count}
        if self.residual:reasons.add(EXECUTABLE_MARKUP_LEFT)
        return (_contracts.QUARANTINE if self.residual else _contracts.ACCEPT),reasons
def drop_empty_urls(record):
    references=[]
    for item in record.references or []:
        if isinstance(item,dict) and "url" in item and not item["url"]:item={name:value for name,value in item.items() if name!="url"}
        references.append(item)
    source=dict(record.source or {})
    if "url" in source and not source["url"]:source.pop("url")
    record.references=references;record.source=source
    return record
class ContentSanitizer(_contracts.Sanitizer):
    name="sanitize"
    def sanitize_text(self,text,context):
        cleaning=Cleaning()
        cleaned=cleaning.text(str(text or ""))
        return _contracts.SanitizedText(cleaned,_common.removed_pairs(cleaning.counts))
    def sanitize_html(self,text):
        cleaning=Cleaning()
        cleaned=cleaning.html(str(text or ""))
        return _contracts.SanitizedText(cleaned,_common.removed_pairs(cleaning.counts))
    def process(self,record,context):
        record=_common.as_record(record)
        cleaning=Cleaning()
        changed=drop_empty_urls(_common.map_record(record,cleaning.value,cleaning.content))
        decision,reasons=cleaning.outcome()
        return _common.outcome(changed,decision,reasons)
