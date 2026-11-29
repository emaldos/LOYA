import bisect,html,re
from urllib.parse import unquote
from Cores.Services import notes_service as _notes
BUTTON_CLASS="note-link-button"
NAME_MAX=300
MATCHES_MAX=20
LISTED_MAX=100
_WIKI_RX=re.compile(r"\[\[(?!\s)((?:(?!\[\[)[^\n\r]){1,600}?)\]\](?!\])")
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
FORMATS=("auto","html","markdown")
def _clean(text):return " ".join(str(text or "").split())
def _plain(fragment):return _clean(html.unescape(re.sub(r"<[^<>]*>","",fragment)))
def note_html(content,content_format="auto"):
    text=str(content or "")
    chosen=_clean(content_format).lower() or "auto"
    if chosen not in FORMATS:raise ValueError("content_format is auto, html or markdown.")
    bare=_BLOCK_HTML_RX.sub("",text)
    if chosen=="html" or (chosen=="auto" and (_ANY_TAG_RX.search(bare) or not _MARKDOWN_RX.search(bare))):return text
    kept=[]
    def keep(match):
        kept.append(match.group(0))
        return f"\x02{len(kept)-1}\x02"
    text=_BLOCK_HTML_RX.sub(keep,re.sub(r"[\x00-\x03]","",text)).replace("[[","\x03")
    made=_notes._markdown_to_html(text).replace("\x03","[[")
    return re.sub(r"\x02(\d+)\x02",lambda match:kept[int(match.group(1))],made)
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
def _tag_name(tag):
    match=_TAG_NAME_RX.match(tag)
    return match.group(1).lower() if match else ""
class LinkResolver:
    def __init__(self,show_matches=True,notes=None):
        self.notes=_notes._load_notes(_notes._db_path()) if notes is None else notes
        self.by_id={int(note["id"]):note for note in self.notes}
        self.show_matches=show_matches
        self.linked={};self.unresolved=[];self.ambiguous={};self.dead=[]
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
    def wiki(self,body,original):
        text=html.unescape(body)
        target,bar,label=text.partition("|")
        number=_ID_RX.match(target.strip())
        if number:
            state,hit=self.take(int(number.group(1)))
            if state!="linked":return original
            return self.anchor(int(hit["id"]),hit["note_name"],html.escape(_clean(label) or hit["note_name"],quote=False))
        if bar and self.find(None,text)[0]=="linked":target,label=text,""
        name=_clean(target)
        if not name or len(name)>NAME_MAX:
            self._dead(text)
            return original
        state,hit=self.take(None,target.strip())
        if state=="ambiguous":return original
        shown=html.escape(_clean(label) or name,quote=False)
        return self.anchor(int(hit["id"]),hit["note_name"],shown) if state=="linked" else self.anchor(None,name,shown)
    def wiki_text(self,text):return _WIKI_RX.sub(lambda match:self.wiki(match.group(1),match.group(0)),text)
    def element(self,tag,inner):
        attributes=_attributes(tag)
        label=_plain(inner)
        whole=_WIKI_RX.fullmatch(label)
        if whole:return self.wiki(html.escape(whole.group(1),quote=False),html.escape(label,quote=False))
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
            return inner
        return None
    def by_reference(self,note_id,name,inner,button):
        state,hit=self.find(note_id,"") if note_id is not None else ("unresolved",None)
        if state!="linked" and name:state,hit=self.find(None,name)
        if state=="linked":
            self.linked[int(hit["id"])]=hit["note_name"]
            return self.anchor(int(hit["id"]),hit["note_name"],inner or html.escape(hit["note_name"],quote=False),button)
        if name:
            state,_hit=self.take(None,name)
            return self.anchor(None,_clean(name)[:NAME_MAX],inner or html.escape(name,quote=False),button) if state=="unresolved" else inner
        self.take(note_id)
        return inner
    def resolve(self,content):
        text=str(content or "")
        if "[[" not in text and "<a" not in text.lower() and "<button" not in text.lower():return text
        text=_notes.sanitize_note_html(text)
        pieces=_segments(text)
        closers={}
        pending={"a":[],"button":[]}
        for index,(kind,piece) in enumerate(pieces):
            if kind!="tag":continue
            name=_tag_name(piece)
            if name not in pending:continue
            if piece.startswith("</"):
                if pending[name]:closers[pending[name].pop()]=index
            else:pending[name].append(index)
        out=[];index=0;plain=0
        while index<len(pieces):
            kind,piece=pieces[index]
            if kind=="tag":
                name=_tag_name(piece)
                if name in _PLAIN_TAGS:plain=max(0,plain+(-1 if piece.startswith("</") else 1))
                if name in ("a","button") and not piece.startswith("</") and not plain and index in closers:
                    inner="".join(part for _kind,part in pieces[index+1:closers[index]])
                    made=self.element(piece,inner)
                    if made is not None:
                        out.append(made)
                        index=closers[index]+1
                        continue
                    for match in _WIKI_RX.finditer(_plain(inner)):self._dead(match.group(1))
                    out.append("".join(part for _kind,part in pieces[index:closers[index]+1]))
                    index=closers[index]+1
                    continue
                out.append(piece)
            elif kind=="text" and not plain:out.append(self.wiki_text(piece))
            else:out.append(piece)
            index+=1
        result="".join(out)
        self._leftovers(pieces)
        return result
    def _leftovers(self,pieces):
        plain=0;parts=[]
        for kind,piece in pieces:
            if kind=="tag":
                name=_tag_name(piece)
                if name in _PLAIN_TAGS:plain=max(0,plain+(-1 if piece.startswith("</") else 1))
                elif name in _BREAK_TAGS:parts.append("\n")
            elif not plain:parts.append(piece if kind=="raw" else _WIKI_RX.sub("",piece))
        for match in _WIKI_RX.finditer(html.unescape("".join(parts))):
            self._dead(re.sub(r"<[^<>]*>","",match.group(1)))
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
            out["not_links_help"]="These could not be turned into note links and stayed plain text. Write [[Note name]] as plain text, without tags inside the brackets."
        return out
def mask_archived(content,live_ids):
    def shown(match):
        if int(match.group(1)) in live_ids:return match.group(0)
        return f'<span class="note-link note-link-missing" title="Note not found: {html.escape(_plain(match.group(2)))}">{match.group(2)}</span>'
    return _SHOWN_LINK_RX.sub(shown,content or "")
def _stored_pairs(note,notes,live_ids):
    text=_notes.upgrade_legacy_content(note["content"],note["note_name"])
    text=_notes.ensure_db_cards(text,_notes._load_note_commands(_notes._db_path(),note_id=note["id"],note_name=note["note_name"]))
    lookup=_notes._note_lookup(notes)
    for pattern in (_notes._CMD_CARD_A_RX,_notes._CMD_CARD_IMG_RX):
        for match in pattern.finditer(text):yield _notes._cmd_card_html(match.group(1)),match.group(0)
        text=pattern.sub("",text)
    for match in _notes._NOTE_LINK_A_RX.finditer(text):yield mask_archived(_notes._note_link_repl(match,lookup),live_ids),match.group(0)
    for match in _notes._NOTE_REF_HTML_RX.finditer(text):yield mask_archived(_notes._note_ref_text_repl(match,lookup),live_ids),match.group(0)
def restore_rendered(content,note):
    text=re.sub(r"[\x00-\x03]","",str(content or ""))
    kept=[]
    if "cmd-card" not in text and "note-link" not in text and "note-ref" not in text:return text,kept
    notes=_notes._load_notes(_notes._db_path(),True)
    live_ids={int(entry["id"]) for entry in notes if not entry.get("archived")}
    for shown,stored in _stored_pairs(note,notes,live_ids):
        if shown not in text:continue
        kept.append(stored)
        text=text.replace(shown,f"\x02{len(kept)-1}\x02")
    return text,kept
def put_back(text,kept):
    return re.sub(r"\x02(\d+)\x02",lambda match:kept[int(match.group(1))] if int(match.group(1))<len(kept) else "",text) if kept else text
def settle_pending(note_id,note_name):
    wanted=_clean(note_name).lower()
    notes=_notes._load_notes(_notes._db_path())
    if [int(note["id"]) for note in notes if _clean(note["note_name"]).lower()==wanted]!=[int(note_id)]:return []
    def repl(match):
        data=_notes._decode_note_link_data(match.group(1))
        if data.get("note_id") is not None or _clean(data.get("note_name")).lower()!=wanted:return match.group(0)
        return _notes._NOTE_LINK_ANCHOR+_notes._encode_note_link_data({"note_id":int(note_id),"note_name":note_name})
    waiting=[note for note in notes if int(note["id"])!=int(note_id) and _notes._NOTE_LINK_ANCHOR in (note.get("content") or "") and _notes._NOTE_LINK_TOKEN_RX.sub(repl,note["content"])!=note["content"]]
    return _notes._with_order(lambda cur:_settle_rows(cur,waiting,repl)) if waiting else []
def _settle_rows(cur,waiting,repl):
    settled=[]
    for note in waiting:
        cur.execute("SELECT content FROM Notes WHERE id=?",(int(note["id"]),))
        row=cur.fetchone()
        content=(row[0] or "") if row else ""
        changed=_notes._NOTE_LINK_TOKEN_RX.sub(repl,content)
        if changed==content:continue
        cur.execute("UPDATE Notes SET content=? WHERE id=?",(changed,int(note["id"])))
        cur.execute("UPDATE NotesHistory SET content=? WHERE content=? AND id=(SELECT MAX(id) FROM NotesHistory WHERE note_id=?)",(changed,content,int(note["id"])))
        settled.append({"id":int(note["id"]),"name":note["note_name"]})
    return settled
