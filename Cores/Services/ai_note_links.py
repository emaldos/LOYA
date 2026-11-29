import bisect,html,re,secrets
from urllib.parse import unquote
from Cores import common_db as _common_db
from Cores.Services import notes_service as _notes
BUTTON_CLASS="note-link-button"
NAME_MAX=300
MATCHES_MAX=20
LISTED_MAX=100
PENDING_NAME_MAX=120
CONTEXT_MAX=200
_WIKI_RX=re.compile(r"\[\[((?:(?!\[\[)[^\n\r]){1,600}?)\]\](?!\])")
_SPAN_RX=re.compile(r"\[\[(?:(?!\[\[)[^\n\r`]){1,600}?\]\](?!\])")
_PENDING_NAME_RX=re.compile("[^\\W_][\\w .\\-'&()/+#:’]*")
_PLACEHOLDER_NAMES=frozenset(("note","note name","name of the note","name of note","another note","other note","my note","your note","page","page name","title","note title","link","wikilink","wiki link","target note","example","example note"))
_CALL_RX=re.compile(r"[\w\])}]\($")
_FLAG_RX=re.compile(r"--?[A-Za-z]")
_CODE_WORDS=frozenset(("grep","egrep","fgrep","zgrep","rg","sed","awk","echo","printf","print","puts","eval","expr","require","loadstring","dofile","local","elif"))
_STRICT_WORDS=frozenset(("if","while","until","unless","return","test","assert","select-string","findstr","case","const","let","var"))
_SHELL_FOLLOW_RX=re.compile(r"(?:=|&&|\|\||!=|;\s*(?:then|do)\b)")
_CODE_SIGN_RX=re.compile(r"&&|\|\||==|!=|=~|=>|->|:=|\+=|\$[\w({?]|`|;\s*(?:then|do|fi|done|esac)\b|\w\(\)|\bfunction\s*\(|\\[dwsbDWSB]|</|/>|^\s*(?:#!|//|\$ |> |PS )|\s=\s|\w=\S|[{;]\s*(?:\n|$)",re.M)
_PREVIOUS_OK="(–—•“‘«"
_NEXT_OK=",.;:!?)–—”’»"
_CLOSERS=")\"”’»"
_ID_RX=re.compile(r"id:\s*(\d{1,12})$",re.I)
_SCHEME_RX=re.compile(r"(?:notelink:|note:|loya://notes?/)(.*)$",re.I|re.S)
_NUMBER_PATH_RX=re.compile(r"(?:[#/.]*)notes?[-/=:]?(?:id[-/=:]?)?(\d{1,12})$",re.I)
_TAG_NAME_RX=re.compile(r"</?([a-zA-Z][a-zA-Z0-9]*)")
_ATTRIBUTES_RX=re.compile(r"""(?<![\w-])([a-zA-Z][\w-]*)\s*=\s*("[^"]*"|'[^']*'|[^\s"'>]+)""")
_SHOWN_LINK_RX=re.compile(r'<a href="#" class="note-link(?: [^"]*)?" data-note-id="(\d+)" title="[^"]*">((?:(?!<a\b|</a).)*)</a>',re.I|re.S)
_PLAIN_TAGS=("code","pre")
_BREAK_TAGS=("p","div","li","br","tr","td","th","h1","h2","h3","h4","h5","h6","ul","ol","table","blockquote")
_ANY_TAG_RX=re.compile(r"</?[a-zA-Z][a-zA-Z0-9]*[\s/>]")
_MARKDOWN_RX=re.compile(r"^(?:#{1,6} \S|[-*] \S|\d{1,3}\. \S|> \S|```)",re.M)
_BLOCK_HTML_RX=re.compile(r'<a href="cmd:edit:[A-Za-z0-9_-]+"><img src="cmdcard:[A-Za-z0-9_-]+"[^<>]*></a>')
_RENDERED_RX=re.compile(r"""<[a-zA-Z][^<>]*(?:\bclass\s*=\s*["'][^"'<>]*\b(?:cmd-card|note-link|note-index|note-ref)\b|\bhref\s*=\s*["']notelink:)""")
_CODE_SPAN_RX=re.compile(r"```.*?(?:```|\Z)|`[^`\n]+`",re.S)
FORMATS=("auto","html","markdown")
def _clean(text):return " ".join(str(text or "").split())
def _plain(fragment):return _clean(html.unescape(re.sub(r"<[^<>]*>","",fragment)))
def note_html(content,content_format="auto"):
    text=str(content or "")
    chosen=_clean(content_format).lower() or "auto"
    if chosen not in FORMATS:raise ValueError("content_format is auto, html or markdown.")
    bare=_BLOCK_HTML_RX.sub("",text)
    if chosen=="html" or (chosen=="auto" and (_ANY_TAG_RX.search(bare) or not _MARKDOWN_RX.search(bare))):return text
    if _RENDERED_RX.search(_CODE_SPAN_RX.sub("",bare)):raise ValueError("This content holds the HTML of a note (command blocks, links or an index). Markdown would turn it into text, so nothing was saved. Send it with content_format html or auto.")
    kept=Kept()
    text=_fenced(text)
    text=_BLOCK_HTML_RX.sub(lambda match:kept.hide(match.group(0)),text.replace("\x01",""))
    text=_SPAN_RX.sub(lambda match:kept.hide(html.escape(match.group(0))),text)
    text=text.replace("[[",kept.hide("[["))
    return kept.show(_notes._markdown_to_html(text))
def _fenced(text):
    out=[];block=[];fence=False;previous="";listed=False
    def close():
        if not block:return
        tail=len(block)
        while tail and not block[tail-1].strip():tail-=1
        out.extend(["```"]+[line[4:] if line.startswith("    ") else line[1:] if line.startswith("\t") else line for line in block[:tail]]+["```"]+block[tail:])
        block.clear()
    for line in text.replace("\r\n","\n").split("\n"):
        indented=line.startswith(("    ","\t")) and bool(line.strip())
        if not fence and (indented and (block or (not previous.strip() and not listed)) or (block and not line.strip())):block.append(line)
        else:
            close()
            if line.lstrip().startswith("```"):fence=not fence
            if line.strip() and not indented:listed=bool(re.match(r"\s*(?:[-*]|\d{1,3}\.)\s",line))
            out.append(line)
        previous=line
    close()
    return "\n".join(out)
class Kept:
    def __init__(self):
        self.mark=secrets.token_hex(8)
        self.items=[]
    def hide(self,text):
        self.items.append(text)
        return f"\x02{self.mark}.{len(self.items)-1}\x02"
    def show(self,text):
        if not self.items:return text
        return re.sub("\x02"+self.mark+r"\.(\d+)"+"\x02",lambda match:self.items[int(match.group(1))],text)
def looks_like_name(name):
    text=str(name or "")
    if not 2<=len(text)<=PENDING_NAME_MAX or text!=_clean(text) or text.lower() in _PLACEHOLDER_NAMES:return False
    if not _PENDING_NAME_RX.fullmatch(text) or text.count("(")!=text.count(")"):return False
    if not any(char.isalpha() and (char.isupper() or not char.islower()) for char in text):return False
    if re.search(r":(?! )|//",text):return False
    return " " in text or not re.search(r"[A-Za-z]\.[A-Za-z]|[_()&:']",text)
def reads_as_link(before,after,strict):
    previous=before[-1:];following=after[:1]
    if previous and not previous.isspace() and previous not in _PREVIOUS_OK:return False
    if _CALL_RX.search(before[-2:]):return False
    if following and not following.isspace() and following not in _NEXT_OK and not after.startswith(("'s ","'s.","'s,")):return False
    if following and following in ",.;:" and after[1:2] and not after[1].isspace() and after[1] not in _CLOSERS:return False
    if before.rfind("[[")>before.rfind("]]"):return False
    line=before.rsplit("\n",1)[-1]
    tail=line.rstrip();head=after.split("\n",1)[0].lstrip()
    if not tail and before.rstrip().endswith(("=","(","[","{","\\")):return False
    if tail.endswith(("=","&&","||","$","\\","--")) or _SHELL_FOLLOW_RX.match(head):return False
    last=tail.split()[-1] if tail else ""
    word=re.sub(r"^\W+","",last).lower()
    if last=="!" or _FLAG_RX.match(last) or word in _CODE_WORDS:return False
    if strict and (word in _STRICT_WORDS or _CODE_SIGN_RX.search(before[-CONTEXT_MAX:]+"."+after[:CONTEXT_MAX])):return False
    return True
class Protected:
    def __init__(self,note=None):
        self.spans=set();self.elements=set();self.links={}
        if not note:return
        stored=_notes.upgrade_legacy_content(note["content"],note["note_name"])
        for token in _notes._NOTE_LINK_TOKEN_RX.findall(stored):
            data=_notes._decode_note_link_data(token)
            if data.get("note_id") is not None:self.links[int(data["note_id"])]=data.get("note_name") or ""
        for text in (note["content"],stored):
            for joint in (""," "):
                plain=_clean(html.unescape(re.sub(r"<[^<>]*>",joint,text)))
                self.spans.update(_clean(match.group(1)) for match in _WIKI_RX.finditer(plain))
            pieces=_segments(text)
            closers=_closers(pieces)
            for index,(kind,piece) in enumerate(pieces):
                if kind=="tag" and index in closers and not _real_link(piece):self.elements.add("".join(part for _kind,part in pieces[index:closers[index]+1]))
    def span(self,body):return _clean(html.unescape(body)) in self.spans
def _real_link(tag):
    attributes=_attributes(tag)
    href=attributes.get("href","").strip()
    if href.lower().startswith(_notes._NOTE_LINK_ANCHOR):
        data=_notes._decode_note_link_data(href[len(_notes._NOTE_LINK_ANCHOR):])
        return data.get("note_id") is not None or bool(data.get("note_name"))
    return _tag_name(tag)=="a" and "note-link" in attributes.get("class","").split() and attributes.get("data-note-id","").strip().isdigit()
def _attributes(tag):
    out={}
    for name,value in _ATTRIBUTES_RX.findall(tag):
        if value[:1] in "\"'":value=value[1:-1]
        out.setdefault(name.lower(),html.unescape(value))
    return out
def _segments(text):
    specials,ends=_notes._san_tag_ends(text)
    out=[];position=0;cursor=0
    while True:
        start=text.find("<",cursor)
        if start==-1:break
        following=text[start+1:start+2]
        if text.startswith("<!--",start):
            close=text.find("-->",start+4)
            end=close+2 if close!=-1 else len(text)-1
        elif following.isalpha() and following.isascii():end=ends[bisect.bisect_left(specials,start+2)]
        elif following=="/" or following=="!":end=text.find(">",start)
        else:
            cursor=start+1;continue
        if end==-1:
            if start>position:out.append(("text",text[position:start]))
            out.append(("raw",text[start:]))
            return out
        if start>position:out.append(("text",text[position:start]))
        out.append(("tag",text[start:end+1]))
        position=cursor=end+1
    if position<len(text):out.append(("text",text[position:]))
    return out
def _closers(pieces):
    closers={}
    pending={"a":[],"button":[]}
    for index,(kind,piece) in enumerate(pieces):
        if kind!="tag":continue
        name=_tag_name(piece)
        if name not in pending:continue
        if piece.startswith("</"):
            if pending[name]:closers[pending[name].pop()]=index
        else:pending[name].append(index)
    return closers
def _runs(pieces):
    runs=[[]];place={};lengths=[0];plain=0
    for index,(kind,piece) in enumerate(pieces):
        if kind=="tag":
            name=_tag_name(piece)
            if name in _PLAIN_TAGS:plain=max(0,plain+(-1 if piece.startswith("</") else 1))
            if name=="br":
                runs[-1].append("\n");lengths[-1]+=1
            elif name in _BREAK_TAGS:
                runs.append([]);lengths.append(0)
            continue
        shown=" " if plain else piece
        place[index]=(len(runs)-1,lengths[-1])
        runs[-1].append(shown);lengths[-1]+=len(shown)
    return ["".join(parts) for parts in runs],place
def _tag_name(tag):
    match=_TAG_NAME_RX.match(tag)
    return match.group(1).lower() if match else ""
class LinkResolver:
    def __init__(self,show_matches=True,notes=None):
        self.notes=_notes._load_notes(_notes._db_path()) if notes is None else notes
        self.by_id={int(note["id"]):note for note in self.notes}
        self.show_matches=show_matches
        self.linked={};self.unresolved=[];self.ambiguous={};self.dead=[];self.kept=[]
        self.protected=Protected()
    def find(self,note_id=None,name=""):
        if note_id is not None:
            hit=self.by_id.get(int(note_id))
            return ("linked",hit) if hit else ("unresolved",None)
        wanted=_clean(name)
        if not wanted:return "unresolved",None
        exact=[note for note in self.notes if note["note_name"]==str(name).strip()] or [note for note in self.notes if _clean(note["note_name"])==wanted]
        if len(exact)==1:return "linked",exact[0]
        hits=exact or [note for note in self.notes if _clean(note["note_name"]).lower()==wanted.lower()]
        if len(hits)==1:return "linked",hits[0]
        return ("ambiguous",hits) if hits else ("unresolved",None)
    def take(self,note_id=None,name=""):
        state,hit=self.find(note_id,name)
        shown=_clean(name)[:NAME_MAX] if note_id is None else f"id:{int(note_id)}"
        if state=="linked":self.linked[int(hit["id"])]=hit["note_name"]
        elif state=="ambiguous":self.ambiguous[shown]=[{"id":int(note["id"]),"name":note["note_name"],"category":note["group_name"]} for note in hit[:MATCHES_MAX]]
        elif shown and shown not in self.unresolved:self.unresolved.append(shown)
        return state,hit
    def anchor(self,note_id,name,inner,button=True):
        shape=f' class="{BUTTON_CLASS}"' if button else ""
        return f'<a{shape} href="{_notes._NOTE_LINK_ANCHOR}{_notes._encode_note_link_data({"note_id":note_id,"note_name":name})}">{inner}</a>'
    def wiki(self,body,original,before="",after=""):
        text=html.unescape(body)
        if self.protected.span(body):
            name=_clean(text.partition("|")[0])
            if self.find(None,name)[0]=="linked" and name not in self.kept:self.kept.append(name)
            return original
        target,bar,label=text.partition("|")
        number=_ID_RX.match(target.strip())
        if number:
            state,hit=self.take(int(number.group(1)))
            if state!="linked":return original
            return self.anchor(int(hit["id"]),hit["note_name"],html.escape(_clean(label) or hit["note_name"],quote=False))
        if bar and self.find(None,text)[0]=="linked":target,label=text,""
        name=_clean(target)
        state=self.find(None,target.strip())[0] if len(name)<=NAME_MAX else "unresolved"
        known=state!="unresolved" and any(char.isalpha() for char in name)
        if not (known or looks_like_name(name)) or not reads_as_link(before,after,not known):
            self._dead(text)
            return original
        state,hit=self.take(None,target.strip())
        if state=="ambiguous":return original
        shown=html.escape(_clean(label) or name,quote=False)
        return self.anchor(int(hit["id"]),hit["note_name"],shown) if state=="linked" else self.anchor(None,name,shown)
    def wiki_text(self,text,run=None,offset=0):
        whole=text if run is None else run
        def made(match):
            start=offset+match.start();end=offset+match.end()
            return self.wiki(match.group(1),match.group(0),html.unescape(whole[max(0,start-CONTEXT_MAX):start]),html.unescape(whole[end:end+CONTEXT_MAX]))
        return _WIKI_RX.sub(made,text)
    def element(self,tag,inner):
        attributes=_attributes(tag)
        label=_plain(inner)
        whole=_WIKI_RX.fullmatch(label)
        if whole:
            original=html.escape(label,quote=False)
            made=self.wiki(html.escape(whole.group(1),quote=False),original)
            return made if made!=original else None
        classes=attributes.get("class","").split()
        button=BUTTON_CLASS in classes or "note-link" not in classes
        number=attributes.get("data-note-id","").strip()
        if number.isdigit() and len(number)<13:return self.by_reference(int(number),"",inner,button)
        href=attributes.get("href","").strip()
        scheme=_SCHEME_RX.match(href)
        if scheme:
            payload=scheme.group(1).strip()
            data=_notes._decode_note_link_data(payload) if re.fullmatch(r"[A-Za-z0-9_-]{8,}",payload) else {}
            if data.get("note_id") is not None or data.get("note_name"):return self.by_reference(data.get("note_id"),data.get("note_name",""),inner,BUTTON_CLASS in classes)
            if payload.isdigit() and len(payload)<13:return self.by_reference(int(payload),"",inner,button)
            return self.by_reference(None,unquote(payload) or label,inner,button)
        path=_NUMBER_PATH_RX.match(href)
        if path:return self.by_reference(int(path.group(1)),"",inner,button)
        if href in ("","#") and label:
            state,hit=self.find(None,label)
            if state=="linked":
                self.take(None,label)
                return self.anchor(int(hit["id"]),hit["note_name"],inner,button)
            self._dead(label)
        return None
    def by_reference(self,note_id,name,inner,button):
        state,hit=self.find(note_id,"") if note_id is not None else ("unresolved",None)
        if state!="linked" and name:state,hit=self.find(None,name)
        if state=="linked":
            self.linked[int(hit["id"])]=hit["note_name"]
            return self.anchor(int(hit["id"]),hit["note_name"],inner or html.escape(hit["note_name"],quote=False),button)
        if note_id is not None and int(note_id) in self.protected.links:return self.anchor(int(note_id),self.protected.links[int(note_id)],inner,button)
        if name:
            state,_hit=self.take(None,name)
            return self.anchor(None,_clean(name)[:NAME_MAX],inner or html.escape(name,quote=False),button) if state=="unresolved" else inner
        self.take(note_id)
        return inner
    def resolve(self,content,protected=None):
        self.protected=protected or Protected()
        text=str(content or "")
        if "[[" not in text and "<a" not in text.lower() and "<button" not in text.lower():return text
        text=_notes.sanitize_note_html(text)
        pieces=_segments(text)
        closers=_closers(pieces)
        runs,place=_runs(pieces)
        out=[];index=0;plain=0
        while index<len(pieces):
            kind,piece=pieces[index]
            if kind=="tag":
                name=_tag_name(piece)
                if name in _PLAIN_TAGS:plain=max(0,plain+(-1 if piece.startswith("</") else 1))
                if name in ("a","button") and not piece.startswith("</") and not plain and index in closers:
                    inner="".join(part for _kind,part in pieces[index+1:closers[index]])
                    made=None if piece+inner+pieces[closers[index]][1] in self.protected.elements else self.element(piece,inner)
                    if made is not None:
                        out.append(made)
                        index=closers[index]+1
                        continue
                    self._report_text(_plain(inner))
                    out.append("".join(part for _kind,part in pieces[index:closers[index]+1]))
                    index=closers[index]+1
                    continue
                out.append(piece)
            elif kind=="text" and not plain:out.append(self.wiki_text(piece,runs[place[index][0]],place[index][1]))
            else:out.append(piece)
            index+=1
        result="".join(out)
        self._leftovers(pieces,closers)
        return result
    def _leftovers(self,pieces,closers):
        plain=0;parts=[];index=0
        while index<len(pieces):
            kind,piece=pieces[index]
            if kind=="tag":
                name=_tag_name(piece)
                if name in _PLAIN_TAGS:plain=max(0,plain+(-1 if piece.startswith("</") else 1))
                elif name in _BREAK_TAGS:parts.append("\n")
                elif not plain and index in closers:
                    parts.append(" ");index=closers[index]
            elif not plain:parts.append(piece if kind=="raw" else _WIKI_RX.sub(" ",piece))
            index+=1
        self._report_text("".join(parts))
    def _report_text(self,raw):
        for match in _WIKI_RX.finditer(html.unescape(raw)):
            body=re.sub(r"<[^<>]*>","",match.group(1))
            if not self.protected.span(html.escape(body,quote=False)):self._dead(body)
    def _dead(self,text):
        name=_clean(text)[:NAME_MAX]
        if name and name not in self.dead:self.dead.append(name)
    def report(self):
        out={}
        if self.linked:out["linked"]=[{"id":note_id,"name":name} for note_id,name in list(self.linked.items())[:LISTED_MAX]]
        if self.unresolved:
            out["unresolved"]=self.unresolved[:LISTED_MAX]
            out["unresolved_help"]="No note has these names yet. Create a note with exactly that name and its button starts to work, or correct the name. Use notes_list to see the names."
        if self.ambiguous:
            out["ambiguous"]=[{"name":name,"matches":matches} if self.show_matches else {"name":name} for name,matches in list(self.ambiguous.items())[:LISTED_MAX]]
            out["ambiguous_help"]="Several notes match these names, so they stayed plain text. Write [[id:12]] with the id of the note you mean."
        if self.dead:
            out["not_links"]=self.dead[:LISTED_MAX]
            out["not_links_help"]="These could not be turned into note links and stayed plain text. A pending link needs text that reads like a note name in a sentence (see the link rule). Write [[id:12]] to link a note for sure, or [[Note name]] without tags inside the brackets."
        if self.kept:
            out["kept_as_text"]=self.kept[:LISTED_MAX]
            out["kept_as_text_help"]="The note already held these in brackets as plain text, so they were not changed. Only when the operator wants a link there, write [[id:12]] with the id of the note."
        return out
def mask_archived(content,live_ids):
    def shown(match):
        if int(match.group(1)) in live_ids:return match.group(0)
        return _missing(_plain(match.group(2)),match.group(2))
    return _SHOWN_LINK_RX.sub(shown,content or "")
def _missing(title,label):return f'<span class="note-link note-link-missing" title="Note not found: {html.escape(title)}">{label}</span>'
def _stored_pairs(note,notes,live_ids):
    text=_notes.upgrade_legacy_content(note["content"],note["note_name"])
    text=_notes.ensure_db_cards(text,_notes._load_note_commands(_notes._db_path(),note_id=note["id"],note_name=note["note_name"]))
    lookup=_notes._note_lookup(notes)
    for pattern in (_notes._CMD_CARD_A_RX,_notes._CMD_CARD_IMG_RX):
        for match in pattern.finditer(text):yield _notes._cmd_card_html(match.group(1)),match.group(0)
        text=pattern.sub("",text)
    for match in _notes._NOTE_LINK_A_RX.finditer(text):yield mask_archived(_notes._note_link_repl(match,lookup),live_ids),match.group(0)
    for match in _notes._NOTE_REF_HTML_RX.finditer(text):yield mask_archived(_notes._note_ref_text_repl(match,lookup),live_ids),match.group(0)
    for match in _SHOWN_LINK_RX.finditer(text):
        hit=lookup[0].get(int(match.group(1)))
        if int(match.group(1)) in live_ids:continue
        token=f'<a href="{_notes._NOTE_LINK_ANCHOR}{_notes._encode_note_link_data({"note_id":hit["id"],"note_name":hit["note_name"]})}">{match.group(2)}</a>' if hit else match.group(0)
        yield mask_archived(match.group(0),live_ids),token
    for match in _notes._NOTE_LINK_A_RX.finditer(text):
        for title in (_plain(match.group(2)),_notes._note_refs.note_ref_name(_notes._decode_note_link_data(match.group(1)))):yield _missing(title,match.group(2)),match.group(0)
def restore_rendered(content,note):
    text=str(content or "")
    kept=Kept()
    if "cmd-card" not in text and "note-link" not in text and "note-ref" not in text:return text,kept
    notes=_notes._load_notes(_notes._db_path(),True)
    live_ids={int(entry["id"]) for entry in notes if not entry.get("archived")}
    wanted={}
    for shown,stored in _stored_pairs(note,notes,live_ids):
        if shown in text:wanted.setdefault(shown,[]).append(stored)
    for shown,values in wanted.items():
        parts=text.split(shown)
        if len(parts)<2:continue
        out=[parts[0]]
        for number,part in enumerate(parts[1:]):out+=[kept.hide(values[min(number,len(values)-1)]),part]
        text="".join(out)
    return text,kept
_LIST_LINE_RX=re.compile(r"\s*(?:[-*]|\d{1,3}\.)\s+\S")
def _addition_html(addition,before,content_format):
    if content_format=="auto" and not before.endswith(">") and _LIST_LINE_RX.match(before.rstrip().rsplit("\n",1)[-1]):
        head,gap,tail=re.match(r"((?:(?!\n[ \t]*\n).)*)(\n[ \t]*\n)?(.*)$",addition,re.S).groups()
        if all(_LIST_LINE_RX.match(line) or not line.strip() for line in head.split("\n")):return head+(gap or "")+(note_html(tail,content_format) if tail.strip() else tail)
    return note_html(addition,content_format) if addition.strip() else addition
def update_html(content,content_format,shown):
    chosen=_clean(content_format).lower() or "auto"
    text=str(content or "").replace("\r\n","\n");view=str(shown or "");base=view.replace("\r\n","\n").strip()
    if chosen=="html" or not base:return note_html(content,chosen)
    body=text.strip()
    if body==base and chosen=="auto":return view
    if chosen=="auto" and not _ANY_TAG_RX.search(base) and html.unescape(body)==html.unescape(base):return view
    tagged=bool(_ANY_TAG_RX.search(base))
    if chosen!="auto" and not tagged:return note_html(content,chosen)
    place=body.find(base)
    if place>0 and place+len(base)<len(body) and body.count(base)==1:
        top=body[:place];end=body[place+len(base):]
        if (base.startswith("<") or re.search(r"\n[ \t]*\n$",top)) and top.count("```")%2==0 and (end.startswith("\n") if tagged and base.endswith(">") else re.match(r"[ \t]*\n[ \t]*\n",end)):return note_html(top,chosen)+view.strip()+_addition_html(end,base,chosen)
    if body.startswith(base):
        addition=body[len(base):]
        if base.endswith(">") or addition.startswith("\n"):return view.rstrip()+_addition_html(addition,base,chosen)
    if body.endswith(base):
        addition=body[:-len(base)]
        if (base.startswith("<") or re.search(r"\n[ \t]*\n$",addition)) and addition.count("```")%2==0:return note_html(addition,chosen)+view.lstrip()
    return note_html(content,chosen)
def append_html(content,content_format,stored):
    added=note_html(content,content_format)
    before=str(stored or "").rstrip()
    return "<br>"+added if before and not before.endswith(">") and not added.lstrip().startswith("<") else added
def settle_pending(note_id,note_name):
    wanted=_clean(note_name).lower()
    notes=_notes._load_notes(_notes._db_path())
    if [int(note["id"]) for note in notes if _clean(note["note_name"]).lower()==wanted]!=[int(note_id)]:return []
    def repl(match):
        data=_notes._decode_note_link_data(match.group(1))
        if data.get("note_id") is not None or _clean(data.get("note_name")).lower()!=wanted:return match.group(0)
        return _notes._NOTE_LINK_ANCHOR+_notes._encode_note_link_data({"note_id":int(note_id),"note_name":note_name})
    waiting=[note for note in notes if int(note["id"])!=int(note_id) and _notes._NOTE_LINK_ANCHOR in (note.get("content") or "") and _notes._NOTE_LINK_TOKEN_RX.sub(repl,note["content"])!=note["content"]]
    if not waiting or _common_db.db_locked():return []
    try:return _notes._with_order(lambda cur:_settle_rows(cur,waiting,repl,int(note_id)))
    except Exception as error:
        _notes._log("[!]",f"Pending links were not settled ({error})")
        return []
_LIVE_SQL="(archived_at IS NULL OR archived_at='')"
def _settle_rows(cur,waiting,repl,note_id):
    settled=[]
    cur.execute("SELECT 1 FROM Notes WHERE id=? AND "+_LIVE_SQL,(note_id,))
    if not cur.fetchone():return []
    for note in waiting:
        cur.execute("SELECT content FROM Notes WHERE id=? AND "+_LIVE_SQL,(int(note["id"]),))
        row=cur.fetchone()
        content=(row[0] or "") if row else ""
        changed=_notes._NOTE_LINK_TOKEN_RX.sub(repl,content)
        if changed==content:continue
        cur.execute("UPDATE Notes SET content=? WHERE id=?",(changed,int(note["id"])))
        settled.append({"id":int(note["id"]),"name":note["note_name"]})
    return settled
