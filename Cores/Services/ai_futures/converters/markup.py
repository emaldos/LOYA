import base64,dataclasses,json,math,re
from html.parser import HTMLParser
from Cores.Services.ai_futures import layout as _layout
from Cores.Services.ai_futures import models as _models
from Cores import html_guard as _html_guard
TOKEN_METHOD="ascii_chars_div_4_plus_other_chars_v1"
TOKEN_ESTIMATE_LABEL=_layout.TOKEN_ESTIMATE_LABEL
NOTE_SOURCE_KEY="db:Notes"
REDACTED_TEXT="[redacted]"
CREDENTIAL_BLOCK_TEXT="[credential block removed]"
PLACEHOLDER_TEXTS=(REDACTED_TEXT,CREDENTIAL_BLOCK_TEXT)
REMOVED_KINDS=("credential_markup","executable_markup","command_cards","images")
EXECUTABLE_TAGS=frozenset(("script","style","iframe","frame","frameset","object","embed","applet","noscript","template","svg","math","form","textarea","select","option","button","input","meta","link","base","portal","dialog"))
IGNORED_TAGS=frozenset(("head","title","audio","video","canvas","source","track","map","area","colgroup","col"))
VOID_TAGS=frozenset(("area","base","br","col","embed","hr","img","input","link","meta","param","source","track","wbr"))
HEADING_TAGS=frozenset(("h1","h2","h3","h4","h5","h6"))
BLOCK_TAGS=frozenset(("p","div","section","article","header","footer","main","aside","nav","ul","ol","li","pre","blockquote","table","thead","tbody","tfoot","tr","td","th","caption","hr","figure","figcaption","details","summary","dl","dt","dd","body","html","address","center","fieldset","legend","hgroup"))|HEADING_TAGS
STRONG_TAGS=frozenset(("strong","b"))
EMPHASIS_TAGS=frozenset(("em","i","cite"))
DELETED_TAGS=frozenset(("del","s","strike"))
CODE_TAGS=frozenset(("code","kbd","samp","tt"))
SECRET_CLASSES=frozenset(("note-secret","rpt-redact","secret","masked","redacted","credential","cred-mask"))
SECRET_ATTRIBUTES=("data-secret","data-masked","data-credential","data-redacted")
_P_CLOSERS=("p","div","ul","ol","pre","table","blockquote","hr","section","article","header","footer","dl","figure","details","address","aside","nav","main","h1","h2","h3","h4","h5","h6")
_P_SCOPE=frozenset(("div","li","td","th","blockquote","section","article","dd","table","figure","details","body","aside","nav","main","header","footer"))
_ROW_GROUPS=frozenset(("thead","tbody","tfoot"))
_AUTOCLOSE={**{tag:(frozenset(("p",)),_P_SCOPE) for tag in _P_CLOSERS},"li":(frozenset(("li",)),frozenset(("ul","ol","table"))),"dt":(frozenset(("dt","dd")),frozenset(("dl","table"))),"dd":(frozenset(("dt","dd")),frozenset(("dl","table"))),"tr":(frozenset(("tr",)),frozenset(("table","thead","tbody","tfoot"))),"td":(frozenset(("td","th")),frozenset(("tr","table"))),"th":(frozenset(("td","th")),frozenset(("tr","table"))),"thead":(_ROW_GROUPS,frozenset(("table",))),"tbody":(_ROW_GROUPS,frozenset(("table",))),"tfoot":(_ROW_GROUPS,frozenset(("table",)))}
_EXECUTABLE_NAMES="script|style|iframe|frame|frameset|object|embed|applet|meta|link|base|form|input|button|textarea|select|option|svg|math|noscript|template|portal|dialog"
_DANGEROUS_TAG_RX=re.compile(r"<(?=\s*/?\s*(?:"+_EXECUTABLE_NAMES+r")\b)|<(?=[A-Za-z][^<>]*?(?:\bon[a-z]+\s*=|javascript:|vbscript:|data:\s*text/html|\bsrcdoc\b))",re.I)
_EXECUTABLE_BLOCK_RX=re.compile(r"<\s*("+_EXECUTABLE_NAMES+r")\b[^>]*>.*?<\s*/\s*\1\s*>",re.I|re.S)
_EXECUTABLE_TAG_RX=re.compile(r"<\s*/?\s*(?:"+_EXECUTABLE_NAMES+r")\b[^>]*>",re.I)
_MARKED_START_RX=re.compile(r"""<([A-Za-z][A-Za-z0-9-]*)\b[^>]*?(?:\bclass\s*=\s*["'][^"']*?(?<![\w-])(?:note-secret|rpt-redact|secret|masked|redacted|credential|cred-mask)(?![\w-])[^"']*["']|\bdata-(?:secret|masked|credential|redacted)\b|\bdata-callout\s*=\s*["']?credential\b)[^>]*>""",re.I)
_ANY_TAG_RX=re.compile(r"<(/?)([A-Za-z][A-Za-z0-9-]*)\b[^>]*>")
_CREDENTIAL_ALERT_RX=re.compile(r"^[ \t]*>[ \t]*\[!credential\][^\n]*(?:\n[ \t]*>[^\n]*)*",re.I|re.M)
_COMMAND_CARD_MD_RX=re.compile(r"!\[[^\]\n]*\]\(cmdcard:[^)\s]*\)|\[[^\]\n]*\]\(cmd:[^)\s]*\)|<a\b[^>]*\bhref\s*=\s*[\"']?cmd:[^>]*>.*?</a\s*>|<img\b[^>]*\bsrc\s*=\s*[\"']?cmdcard:[^>]*>",re.I|re.S)
_NOTE_LINK_MD_RX=re.compile(r"\[([^\]\n]*)\]\(notelink:([A-Za-z0-9_-]+)\)")
_NOTE_LINK_TOKEN_RX=re.compile(r"^[A-Za-z0-9_-]{1,4096}$")
_HTML_HINT_RX=re.compile(r"<(?:p|div|br|span|strong|b|em|i|u|ul|ol|li|table|tr|td|th|pre|code|a|h[1-6]|blockquote|img|hr|section|article)\b[^>]*>|</(?:p|div|span|strong|b|em|i|ul|ol|li|table|pre|code|a|h[1-6]|blockquote)\s*>",re.I)
_CONTROL_RX=re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
FENCE_OPEN_RX=re.compile(r"^[ \t]*(`{3,}|~{3,})")
HEADING_RX=re.compile(r"^ {0,3}(#{1,6})[ \t]+(.*?)(?:[ \t]+#+)?[ \t]*$")
TABLE_SEPARATOR_RX=re.compile(r"^\s*\|?\s*:?-{1,}:?\s*(?:\|\s*:?-{1,}:?\s*)*\|?\s*$")
@dataclasses.dataclass(frozen=True)
class MarkupResult:
    text:str
    removed:dict=dataclasses.field(default_factory=dict)
    links:tuple=()
@dataclasses.dataclass
class MarkdownBlock:
    kind:str
    start:int
    end:int
    level:int=0
    title:str=""
def text_counts(text):
    ascii_count=len((text or "").encode("ascii","ignore"))
    return ascii_count,len(text or "")-ascii_count
def tokens_from_counts(ascii_count,other_count):return math.ceil(ascii_count/4)+other_count
def estimate_tokens(text):return tokens_from_counts(*text_counts(text))
def token_estimate(text):return {"tokens":estimate_tokens(text),"label":TOKEN_ESTIMATE_LABEL,"method":TOKEN_METHOD}
def neutralize(text):return _DANGEROUS_TAG_RX.sub("&lt;",text or "")
def clean_controls(text):return _CONTROL_RX.sub("",_models.normalize_text(text or ""))
def one_line(text):return re.sub(r"\s+"," ",text or "").strip()
def merge_removed(*counts):
    merged={}
    for item in counts:
        for kind,count in (item or {}).items():merged[kind]=merged.get(kind,0)+int(count)
    return {kind:merged[kind] for kind in REMOVED_KINDS if merged.get(kind)}
def meaningful(text):
    remainder=text or ""
    for placeholder in PLACEHOLDER_TEXTS:remainder=remainder.replace(placeholder," ")
    return len(re.findall(r"\w",remainder))>=2
def fenced(code,language=""):
    longest=max((len(run) for run in re.findall(r"`+",code or "")),default=0)
    fence="`"*max(3,longest+1)
    return fence+_safe_language(language)+"\n"+(code or "")+"\n"+fence
def inline_code(text):
    if not text:return ""
    longest=max((len(run) for run in re.findall(r"`+",text)),default=0)
    ticks="`"*(longest+1)
    pad=" " if text.startswith("`") or text.endswith("`") else ""
    return ticks+pad+text+pad+ticks
def is_fence_close(line,fence):return bool(re.match(r"^[ \t]*"+re.escape(fence[0])+"{"+str(len(fence))+r",}[ \t]*$",line))
def split_fences(text):
    parts=[];buffer=[];fence=None
    lines=text.split("\n")
    for index,line in enumerate(lines):
        piece=line+("\n" if index<len(lines)-1 else "")
        if fence is None:
            opening=FENCE_OPEN_RX.match(line)
            if opening:
                if buffer:parts.append(("".join(buffer),False))
                buffer=[piece];fence=opening.group(1)
                continue
            buffer.append(piece)
            continue
        buffer.append(piece)
        if is_fence_close(line,fence):
            parts.append(("".join(buffer),True));buffer=[];fence=None
    if buffer:parts.append(("".join(buffer),fence is not None))
    return parts
def markdown_blocks(text):
    blocks=[];current=None;fence=None;offset=0
    for line in text.split("\n"):
        start=offset;end=start+len(line);offset=end+1
        if fence:
            current.end=end
            if is_fence_close(line,fence):
                blocks.append(current);current=None;fence=None
            continue
        opening=FENCE_OPEN_RX.match(line)
        if opening:
            if current:blocks.append(current)
            current=MarkdownBlock("code",start,end);fence=opening.group(1)
            continue
        if not line.strip():
            if current:blocks.append(current)
            current=None
            continue
        heading=HEADING_RX.match(line)
        if heading:
            if current:blocks.append(current)
            current=None
            blocks.append(MarkdownBlock("heading",start,end,len(heading.group(1)),heading.group(2).strip()))
            continue
        kind="table" if line.lstrip().startswith("|") else "text"
        if current and current.kind!=kind:
            blocks.append(current);current=None
        if current:current.end=end
        else:current=MarkdownBlock(kind,start,end)
    if current:blocks.append(current)
    return blocks
def take_section(markdown,names):
    wanted={one_line(name).lower() for name in names}
    blocks=markdown_blocks(markdown)
    for position,block in enumerate(blocks):
        if block.kind!="heading" or one_line(block.title).rstrip(":").lower() not in wanted:continue
        end=len(markdown)
        for later in blocks[position+1:]:
            if later.kind=="heading" and later.level<=block.level:
                end=later.start;break
        section=markdown[block.end:end].strip("\n").strip()
        remainder=(markdown[:block.start].rstrip()+"\n\n"+markdown[end:].lstrip()).strip()
        return section,remainder
    return "",markdown
def question_sections(markdown):
    blocks=markdown_blocks(markdown);found=[]
    for position,block in enumerate(blocks):
        if block.kind!="heading" or not block.title.rstrip().endswith("?"):continue
        end=len(markdown)
        for later in blocks[position+1:]:
            if later.kind=="heading" and later.level<=block.level:
                end=later.start;break
        answer=markdown[block.end:end].strip()
        if meaningful(answer):found.append((one_line(block.title),answer))
    return found
def note_link_target(token):
    text=str(token or "").strip()
    if not _NOTE_LINK_TOKEN_RX.match(text):return None
    try:data=json.loads(base64.urlsafe_b64decode(text+"="*(-len(text)%4)).decode("utf-8"))
    except ValueError:return None
    note_id=data.get("note_id") if isinstance(data,dict) else None
    if isinstance(note_id,bool) or note_id in (None,""):return None
    try:note_id=int(str(note_id).strip())
    except ValueError:return None
    return _models.stable_id("note",NOTE_SOURCE_KEY,str(note_id)) if note_id>=0 else None
def _safe_language(language):
    text=str(language or "").strip()
    return text if re.match(r"^[A-Za-z0-9_+#.-]{1,32}$",text) else ""
def _safe_url(url):
    text=_CONTROL_RX.sub("",url.strip())
    for character,code in ((" ","%20"),("(","%28"),(")","%29"),("<","%3C"),(">","%3E"),("\n","%0A")):text=text.replace(character,code)
    return text
def _link_label(text):return text.replace("[","\\[").replace("]","\\]")
def _inline_text(text):return neutralize(re.sub(r"\s+"," ",text))
def _tidy(text):
    text=re.sub(r"[ \t]*\n[ \t]*","\n",text)
    text=re.sub(r"[ \t]{2,}"," ",text)
    text=re.sub(r"\n{2,}","\n",text)
    return text.strip()
def _wrap(text,mark):
    core=text.strip()
    if not core:return text
    return (" " if text[:1].isspace() else "")+mark+core+mark+(" " if text[-1:].isspace() else "")
def _integer(value,default):
    try:return int(str(value).strip())
    except (TypeError,ValueError):return default
def _quoted(blocks):
    if not blocks:return []
    return ["\n".join(">"+(" "+line if line else "") for line in "\n\n".join(blocks).split("\n"))]
def _indent(text,indent):
    lines=text.split("\n")
    return "\n".join([lines[0]]+[indent+line if line else line for line in lines[1:]])
def _code_language(node):
    candidates=[node]+[child for child in node["kids"] if isinstance(child,dict) and child["tag"]=="code"][:1]
    for candidate in candidates:
        attributes=candidate["attrs"]
        if attributes.get("data-lang"):return attributes["data-lang"]
        for token in attributes.get("class","").split():
            for prefix in ("language-","lang-"):
                if token.lower().startswith(prefix):return token[len(prefix):]
    return ""
def is_credential(node):
    attributes=node["attrs"]
    if str(attributes.get("data-callout","")).strip().lower()=="credential":return True
    if any(name in attributes for name in SECRET_ATTRIBUTES):return True
    return bool(SECRET_CLASSES.intersection(attributes.get("class","").lower().split()))
class _TreeBuilder(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root={"tag":"#root","attrs":{},"kids":[]}
        self.stack=[self.root]
    def _open(self,tag,attributes,void):
        tag=tag.lower()
        rule=_AUTOCLOSE.get(tag)
        if rule:self._close_implied(*rule)
        node={"tag":tag,"attrs":{str(name).lower():"" if value is None else str(value) for name,value in attributes},"kids":[]}
        self.stack[-1]["kids"].append(node)
        if not void and tag not in VOID_TAGS:self.stack.append(node)
    def _close_implied(self,closes,boundaries):
        for position in range(len(self.stack)-1,0,-1):
            name=self.stack[position]["tag"]
            if name in closes:
                del self.stack[position:]
                return
            if name in boundaries:return
    def handle_starttag(self,tag,attrs):self._open(tag,attrs,False)
    def handle_startendtag(self,tag,attrs):self._open(tag,attrs,True)
    def handle_endtag(self,tag):
        tag=tag.lower()
        for position in range(len(self.stack)-1,0,-1):
            if self.stack[position]["tag"]==tag:
                del self.stack[position:]
                return
    def handle_data(self,data):
        if data:self.stack[-1]["kids"].append(data)
class _Renderer:
    def __init__(self):
        self.removed={}
        self.links=[]
    def count(self,kind):self.removed[kind]=self.removed.get(kind,0)+1
    def kind(self,node):
        tag=node["tag"]
        if tag in EXECUTABLE_TAGS:
            self.count("executable_markup")
            return "drop"
        if tag in IGNORED_TAGS:return "drop"
        if is_credential(node):
            self.count("credential_markup")
            return "credential"
        return "block" if tag in BLOCK_TAGS else "inline"
    def blocks(self,nodes):
        out=[];pending=[]
        def flush():
            text=_tidy("".join(pending));pending.clear()
            if text:out.append(text)
        for node in nodes:
            if isinstance(node,str):
                pending.append(_inline_text(node));continue
            kind=self.kind(node)
            if kind=="drop":continue
            if kind=="inline":
                pending.append(self.inline_node(node));continue
            if kind=="credential" and node["tag"] not in BLOCK_TAGS:
                pending.append(REDACTED_TEXT);continue
            flush()
            out.extend([CREDENTIAL_BLOCK_TEXT] if kind=="credential" else self.block(node))
        flush()
        return [block for block in out if block.strip()]
    def inline(self,nodes):
        parts=[]
        for node in nodes:
            if isinstance(node,str):
                parts.append(_inline_text(node));continue
            kind=self.kind(node)
            if kind=="drop":continue
            if kind=="credential":parts.append(REDACTED_TEXT)
            elif kind=="block":parts.append(" "+" ".join(self.block(node))+" ")
            else:parts.append(self.inline_node(node))
        return "".join(parts)
    def raw(self,nodes):
        parts=[]
        for node in nodes:
            if isinstance(node,str):
                parts.append(node);continue
            kind=self.kind(node)
            if kind=="drop":continue
            if kind=="credential":
                parts.append(REDACTED_TEXT);continue
            if node["tag"]=="br":
                parts.append("\n");continue
            if kind=="block" and parts and not parts[-1].endswith("\n"):parts.append("\n")
            parts.append(self.raw(node["kids"]))
        return "".join(parts)
    def inline_node(self,node):
        tag=node["tag"]
        if tag=="br":return "\n"
        if tag=="img":return self.image(node)
        if tag in CODE_TAGS:return inline_code(one_line(self.raw(node["kids"])))
        inner=self.inline(node["kids"])
        if tag in STRONG_TAGS:return _wrap(inner,"**")
        if tag in EMPHASIS_TAGS:return _wrap(inner,"*")
        if tag in DELETED_TAGS:return _wrap(inner,"~~")
        if tag=="a":return self.link(node,inner)
        return inner
    def image(self,node):
        source=str(node["attrs"].get("src","")).strip().lower()
        if source.startswith("cmdcard:"):
            self.count("command_cards")
            return ""
        self.count("images")
        alt=one_line(_inline_text(node["attrs"].get("alt") or node["attrs"].get("title") or ""))
        return "[image: "+alt+"]" if alt else ""
    def link(self,node,inner):
        href=str(node["attrs"].get("href","")).strip()
        lowered=href.lower()
        label=one_line(inner)
        if lowered.startswith("notelink:"):
            target=note_link_target(href[len("notelink:"):])
            if not target:return inner
            if target not in self.links:self.links.append(target)
            return "["+_link_label(label or "note")+"]("+target+")"
        if lowered.startswith(("cmd:","cmdcard:")):return ""
        if lowered.startswith(("javascript:","vbscript:","data:")):
            self.count("executable_markup")
            return inner
        if re.match(r"^(?:https?://|mailto:)",lowered):
            url=_safe_url(href)
            return "["+_link_label(label or url)+"]("+url+")"
        return inner
    def block(self,node):
        tag=node["tag"]
        if tag in HEADING_TAGS:
            text=one_line(self.inline(node["kids"]))
            return ["#"*int(tag[1])+" "+text] if text else []
        if tag=="pre":
            code=self.raw(node["kids"]).strip("\n")
            return [fenced(code,_code_language(node))] if code.strip() else []
        if tag in ("ul","ol"):
            text=self.list_block(node)
            return [text] if text else []
        if tag=="table":return self.table(node)
        if tag=="hr":return ["---"]
        if tag=="blockquote":return _quoted(self.blocks(node["kids"]))
        callout=re.sub(r"[^a-z0-9_-]","",str(node["attrs"].get("data-callout","")).strip().lower())
        if callout:
            inner=self.blocks(node["kids"])
            return _quoted(["[!"+callout+"]"]+inner) if inner else []
        if tag in ("summary","dt"):
            text=one_line(self.inline(node["kids"]))
            return ["**"+text+"**"] if text else []
        if tag=="figcaption":
            text=one_line(self.inline(node["kids"]))
            return ["*"+text+"*"] if text else []
        return self.blocks(node["kids"])
    def list_block(self,node):
        ordered=node["tag"]=="ol"
        number=_integer(node["attrs"].get("start"),1)
        entries=[]
        for child in node["kids"]:
            if isinstance(child,str):
                text=_tidy(_inline_text(child))
                if text:entries.append([text])
                continue
            kind=self.kind(child)
            if kind=="drop":continue
            if kind=="credential":entries.append([REDACTED_TEXT])
            elif child["tag"]=="li":entries.append(self.blocks(child["kids"]))
            elif child["tag"] in ("ul","ol") and entries:entries[-1].extend(self.block(child))
            elif kind=="block":entries.append(self.block(child))
            else:entries.append([_tidy(self.inline_node(child))])
        lines=[]
        for blocks in entries:
            blocks=[block for block in blocks if block and block.strip()]
            if not blocks:continue
            marker=f"{number}. " if ordered else "- "
            number+=1
            lines.append(marker+_indent("\n".join(blocks)," "*len(marker)))
        return "\n".join(lines)
    def table(self,node):
        caption=[];rows=[]
        self.collect_rows(node,rows,caption,False)
        rows=[row for row in rows if row[0]]
        if not rows:return caption
        width=max(sum(span for _text,span in cells) for cells,_head in rows)
        def line(cells):
            values=[]
            for text,span in cells:values.extend([text]+[""]*(span-1))
            values+=[""]*(width-len(values))
            return "| "+" | ".join(values)+" |"
        header_cells,is_header=rows[0]
        header=line(header_cells) if is_header else line([])
        body=rows[1:] if is_header else rows
        separator="| "+" | ".join(["---"]*width)+" |"
        return caption+["\n".join([header,separator]+[line(cells) for cells,_head in body])]
    def collect_rows(self,node,rows,caption,head):
        for child in node["kids"]:
            if isinstance(child,str):continue
            kind=self.kind(child)
            if kind=="drop":continue
            if kind=="credential":
                rows.append(([(REDACTED_TEXT,1)],False));continue
            tag=child["tag"]
            if tag=="caption":
                text=one_line(self.inline(child["kids"]))
                if text:caption.append("*"+text+"*")
            elif tag in ("thead","tbody","tfoot"):self.collect_rows(child,rows,caption,tag=="thead")
            elif tag=="tr":rows.append(self.row(child,head))
            elif tag=="table":self.collect_rows(child,rows,caption,head)
    def row(self,node,head):
        cells=[];all_header=True
        for cell in node["kids"]:
            if isinstance(cell,str):continue
            kind=self.kind(cell)
            if kind=="drop":continue
            if kind=="credential":
                cells.append((REDACTED_TEXT,1));all_header=False;continue
            if cell["tag"] not in ("td","th"):continue
            text=one_line(self.inline(cell["kids"])).replace("|","\\|")
            cells.append((text,min(max(_integer(cell["attrs"].get("colspan"),1),1),50)))
            all_header=all_header and cell["tag"]=="th"
        return cells,bool(head or (all_header and cells))
def html_to_markdown(content):
    builder=_TreeBuilder()
    builder.feed(_html_guard.defuse_markup_declarations(clean_controls(content)))
    builder.close()
    renderer=_Renderer()
    text="\n\n".join(renderer.blocks(builder.root["kids"]))
    return MarkupResult(text,merge_removed(renderer.removed),tuple(renderer.links))
def _matching_end(text,position,tag):
    if tag in VOID_TAGS:return position
    depth=1
    for match in _ANY_TAG_RX.finditer(text,position):
        if match.group(2).lower()!=tag or match.group(0).endswith("/>"):continue
        depth+=-1 if match.group(1) else 1
        if depth==0:return match.end()
    return len(text)
def _remove_marked_elements(text):
    count=0
    while True:
        match=_MARKED_START_RX.search(text)
        if not match:return text,count
        count+=1
        tag=match.group(1).lower()
        placeholder=CREDENTIAL_BLOCK_TEXT if tag in BLOCK_TAGS else REDACTED_TEXT
        text=text[:match.start()]+placeholder+text[_matching_end(text,match.end(),tag):]
def clean_markdown(content):
    removed={};links=[]
    def add(kind,count):
        if count:removed[kind]=removed.get(kind,0)+count
    def note_link(match):
        target=note_link_target(match.group(2))
        if not target:return match.group(1)
        if target not in links:links.append(target)
        return "["+match.group(1)+"]("+target+")"
    def clean(segment):
        segment,count=_EXECUTABLE_BLOCK_RX.subn("",segment);add("executable_markup",count)
        segment,count=_EXECUTABLE_TAG_RX.subn("",segment);add("executable_markup",count)
        segment,count=_remove_marked_elements(segment);add("credential_markup",count)
        segment,count=_CREDENTIAL_ALERT_RX.subn(CREDENTIAL_BLOCK_TEXT,segment);add("credential_markup",count)
        segment,count=_COMMAND_CARD_MD_RX.subn("",segment);add("command_cards",count)
        segment=_NOTE_LINK_MD_RX.sub(note_link,segment)
        return neutralize(segment)
    text="".join(part if is_code else clean(part) for part,is_code in split_fences(clean_controls(content)))
    return MarkupResult(text.strip("\n"),merge_removed(removed),tuple(links))
def clean_fragment(content):
    text=clean_controls(content)
    return html_to_markdown(text) if _HTML_HINT_RX.search(text) else clean_markdown(text)
def _json_block(content):
    try:text=json.dumps(json.loads(content),ensure_ascii=False,indent=2)
    except ValueError:text=content
    return fenced(clean_controls(text).strip("\n"),"json")
def content_markdown(record):
    content=record.content or ""
    if not content.strip():return MarkupResult("")
    if record.content_format=="html":return html_to_markdown(content)
    if record.content_format=="json":return MarkupResult(_json_block(content))
    return clean_markdown(content)
def attribute_string(record,name):
    value=(record.attributes or {}).get(name) if isinstance(record.attributes,dict) else None
    return clean_controls(value) if isinstance(value,str) and value.strip() else ""
def record_title(record):return one_line(neutralize(clean_controls(record.title)))[:500] or "Untitled"
def _reference_line(item):
    kind=one_line(neutralize(str(item.get("kind") or "")))
    value=one_line(neutralize(str(item.get("value") or "")))
    label=one_line(neutralize(str(item.get("title") or ""))) or value
    url=str(item.get("url") or "").strip()
    if re.match(r"^https?://",url,re.I):return "- ["+_link_label(label or url)+"]("+_safe_url(url)+")"+(" ("+kind+")" if kind else "")
    return "- "+(kind+": " if kind else "")+label if label else ""
def record_body(record):
    content=content_markdown(record)
    blocks=[content.text] if content.text.strip() else []
    removed=[content.removed];links=list(content.links)
    command=attribute_string(record,"command").strip("\n")
    if command.strip() and command.strip() not in content.text:blocks.append(fenced(command,""))
    if isinstance(record.interpretation,str) and record.interpretation.strip():
        interpretation=clean_fragment(record.interpretation)
        if interpretation.text.strip():
            blocks.append("## Interpretation\n\n"+interpretation.text);removed.append(interpretation.removed)
            links.extend(link for link in interpretation.links if link not in links)
    references=[line for line in (_reference_line(item) for item in record.references or [] if isinstance(item,dict)) if line]
    if references:blocks.append("## References\n\n"+"\n".join(references))
    return MarkupResult("\n\n".join(blocks),merge_removed(*removed),tuple(links))
def document_text(record,body):
    heading="# "+record_title(record)
    text=body.text
    if text==heading or text.startswith(heading+"\n"):text=text[len(heading):].lstrip("\n")
    return heading+("\n\n"+text if text else "")
def document_markdown(record):
    body=record_body(record)
    return MarkupResult(document_text(record,body),body.removed,body.links)
def markdown_to_plain(markdown):
    out=[]
    for part,is_code in split_fences(markdown):
        if is_code:
            lines=part.split("\n")
            out.append("\n".join(line for line in lines if not FENCE_OPEN_RX.match(line)))
            continue
        text=re.sub(r"(?m)^ {0,3}#{1,6}[ \t]+","",part)
        text=re.sub(r"(?m)^[ \t]*>[ \t]?","",text)
        text=re.sub(r"(?m)^\s*\|?\s*:?-{1,}:?\s*(?:\|\s*:?-{1,}:?\s*)*\|?\s*$\n?","",text)
        text=re.sub(r"(\*\*|__|~~)(.+?)\1",r"\2",text)
        text=re.sub(r"\[([^\]\n]*)\]\([^)\s]*\)",r"\1",text)
        out.append(text)
    return re.sub(r"\n{3,}","\n\n","".join(out)).strip()
