import difflib,html,re
from Cores import elements as _elements
TEXT_MAX=100_000
LISTED_MAX=300
CHOSEN_MAX=200
PAIRS_MAX=400
LIKE_MAX=40
NAME_SHOWN=80
UNFILLED_NODES=("script","comment")
MARKS={"element":"","forced":"=","ignored":"!"}
CODE_WORDS=frozenset("print printf next getline exit begin end nr nf name id ids value values key keys type kind status state data item items node nodes edge edges user_id field fields result results code http_code size length count index i j k n x y z s f v e err error line text msg message body obj object args argv env self this true false null none pass return if else for while do done then function func def class lambda var let const echo cat ls pwd whoami upstream head tail format title label metadata spec".split())
CODE_PROGRAMS=(
    (re.compile(r"(?:^|[\s|;&(/])(?:jq|yq|gojq)\b"),"jq"),
    (re.compile(r"(?:^|[\s|;&(/])(?:g|m|n)?awk\b"),"awk"),
    (re.compile(r"(?:^|[\s|;&(/])(?:python[\d.]*|perl|ruby|node|php|lua)\s+(?:-\S*\s+)*-[ce]\b"),"a script on the command line"),
    (re.compile(r"(?:^|[\s|;&(/])(?:pwsh|powershell(?:\.exe)?)\b|(?:ForEach-Object|Where-Object|Select-Object)\b|(?:^|\s)%\s*\{",re.I),"PowerShell"),
    (re.compile(r"\s(?:-w|--write-out)\b"),"curl --write-out"),
    (re.compile(r"\s(?:--format|--template|-o\s+(?:go-template|jsonpath))\b"),"an output format"),
    (re.compile(r"\b(?:query|mutation|subscription)\b\s*\w*\s*\{",re.I),"GraphQL"),
)
def _text(value):return "" if value is None else str(value)
def _checked(text):
    text=_text(text)
    if len(text)>TEXT_MAX:raise ValueError(f"The command is longer than {TEXT_MAX} characters.")
    return text
def _known(names):return {str(name).strip().lower():str(name) for name in names or [] if str(name or "").strip()}
def rows(text):return [dict(row,index=number) for number,row in enumerate(_elements.explain(text),1)]
def inspect(text,known=None,live=None):
    text=_checked(text)
    by_name=_known(known) if known is not None else None
    filled=_known(live) if live is not None else None
    out=[]
    found=rows(text)
    for row in found[:LISTED_MAX]:
        item={"index":row["index"],"text":text[row["start"]:row["end"]][:NAME_SHOWN],"start":row["start"],"end":row["end"],"name":row["key"][:NAME_SHOWN],"occurrence":row["number"],"kind":row["kind"]}
        if row["kind"]=="plain":item["reason"]=row["reason"]
        if row["kind"] in ("element","forced"):
            if by_name is not None:item["exists"]=row["key"].lower() in by_name
            if filled is not None:item["live_target_has_a_value"]=row["key"].lower() in filled
        out.append(item)
    return {"command":text,"sent":_elements.plain(text),"braces":out,"total":len(found)}
def _picked(found,occurrences,words,every):
    leaves=[row for row in found if row["number"]]
    if every:return leaves,[]
    chosen=[];unknown=[]
    for value in occurrences or []:
        hit=next((row for row in leaves if not isinstance(value,bool) and str(value).strip()==str(row["index"])),None)
        if hit:chosen.append(hit)
        else:unknown.append({"index":value,"reason":"There is no { } with this index that can be changed. command_elements lists them."})
    for value in words or []:
        name=_text(value).strip().strip("{}").lstrip("!=").strip().lower()
        hits=[row for row in leaves if row["key"].lower()==name] if name else []
        chosen+=hits
        if not hits:unknown.append({"name":_text(value)[:NAME_SHOWN],"reason":"The command has no { } with this word."})
    return sorted({row["index"]:row for row in chosen}.values(),key=lambda row:row["index"]),unknown
def mark(text,make,occurrences=None,words=None,every=False):
    text=_checked(text)
    wanted=_text(make).strip().lower().replace(" ","_")
    if wanted not in ("element","not_element"):raise ValueError("make is element or not_element.")
    found=rows(text)
    chosen,refused=_picked(found,occurrences,words,bool(every))
    if not chosen and not refused:raise ValueError("Say which { } to change: occurrences (the index numbers of command_elements), words, or all=true.")
    if len(chosen)>CHOSEN_MAX:raise ValueError(f"At most {CHOSEN_MAX} {{ }} can be changed at once.")
    before=text;changed=[]
    for row in chosen:
        now=rows(text)[row["index"]-1]
        name=now["key"][:NAME_SHOWN]
        if wanted=="element":
            if now["kind"] in ("element","forced"):
                if not every:refused.append({"index":row["index"],"name":name,"reason":"It is an element already."})
                continue
            made=_elements.force(text,now["start"],now["end"])
            if made["count"]!=1:
                refused.append({"index":row["index"],"name":name,"reason":(made["refused"] or [{"reason":now["reason"] or "It cannot be an element here."}])[0]["reason"]})
                continue
            text=made["text"]
        else:
            if now["kind"] in ("ignored","plain"):
                if not every:refused.append({"index":row["index"],"name":name,"reason":"It is ignored already." if now["kind"]=="ignored" else "It is no element: "+now["reason"]})
                continue
            text=_elements.toggle(text,now["start"])
        changed.append({"index":row["index"],"name":name,"from":row["kind"],"to":rows(text)[row["index"]-1]["kind"]})
    return {"before":before,"after":text,"changed":changed,"refused":refused,"sent":_elements.plain(text)}
def _words_at(text,row):
    start=max(text.rfind(" ",0,row["start"]),text.rfind("\n",0,row["start"]))+1
    ends=[place for place in (text.find(" ",row["end"]),text.find("\n",row["end"])) if place!=-1]
    return text[start:row["start"]],text[row["end"]:min(ends) if ends else len(text)]
def _aligned(old_rows,new_rows,old_plain,new_plain):
    pairs={}
    if [row["key"] for row in old_rows]==[row["key"] for row in new_rows]:return {number:number for number in range(len(new_rows))}
    prefix=0;limit=min(len(old_plain),len(new_plain))
    while prefix<limit and old_plain[prefix]==new_plain[prefix]:prefix+=1
    suffix=0
    while suffix<limit-prefix and old_plain[-1-suffix]==new_plain[-1-suffix]:suffix+=1
    head=0
    while head<min(len(old_rows),len(new_rows)) and old_rows[head]["plain_end"]<=prefix and new_rows[head]["plain_end"]<=prefix and old_rows[head]["key"]==new_rows[head]["key"]:
        pairs[head]=head;head+=1
    tail=0
    while tail<min(len(old_rows),len(new_rows))-head and old_rows[-1-tail]["plain_start"]>=len(old_plain)-suffix and new_rows[-1-tail]["plain_start"]>=len(new_plain)-suffix and old_rows[-1-tail]["key"]==new_rows[-1-tail]["key"]:
        pairs[len(new_rows)-1-tail]=len(old_rows)-1-tail;tail+=1
    old_middle=list(range(head,len(old_rows)-tail));new_middle=list(range(head,len(new_rows)-tail))
    if len(old_middle)<=PAIRS_MAX and len(new_middle)<=PAIRS_MAX:
        for shape in ("context","key"):
            left=[number for number in old_middle if number not in pairs.values()];right=[number for number in new_middle if number not in pairs]
            first=[(old_rows[number]["key"],old_rows[number]["around"] if shape=="context" else "") for number in left]
            second=[(new_rows[number]["key"],new_rows[number]["around"] if shape=="context" else "") for number in right]
            for block in difflib.SequenceMatcher(None,first,second,autojunk=False).get_matching_blocks():
                for step in range(block.size):
                    old_number=left[block.a+step];new_number=right[block.b+step]
                    same_count=sum(1 for number in left if old_rows[number]["key"]==old_rows[old_number]["key"])==sum(1 for number in right if new_rows[number]["key"]==new_rows[new_number]["key"])
                    if shape=="context" or same_count:pairs[new_number]=old_number
    return pairs
def _leaves(text):
    found=[]
    removed=0
    plain=_elements.plain(text)
    for row in rows(text):
        marked=row["kind"] in ("ignored","forced")
        if row["number"]:found.append(dict(row,plain_start=row["start"]-removed,plain_end=row["end"]-removed-(1 if marked else 0)))
        if marked:removed+=1
    for row in found:row["around"]=_words_at(plain,{"start":row["plain_start"],"end":row["plain_end"]})
    return found,plain
def _marked(text,wanted):
    for _round in range(4):
        parts=[];last=0
        for row,kind in wanted:
            parts+=[text[last:row["start"]],"{"+MARKS[kind]+row["key"]+"}"];last=row["end"]
        changed="".join(parts)+text[last:]
        now=rows(changed)
        good=[(row,kind) for row,kind in wanted if now[row["index"]-1]["kind"]==kind and now[row["index"]-1]["key"]==row["key"]]
        if len(good)==len(wanted):return changed,wanted
        wanted=good
    return text,[]
def keep_marks(old,new):
    old=_text(old);new=_text(new)
    kept=[];changed=[]
    if len(old)>TEXT_MAX or len(new)>TEXT_MAX:return new,kept,changed
    if old==new or not any(row["kind"] in ("ignored","forced") for row in _elements.parse(old)) and not any(row["kind"] in ("ignored","forced") for row in _elements.parse(new)):return new,kept,changed
    old_rows,old_plain=_leaves(old);new_rows,new_plain=_leaves(new)
    pairs=_aligned(old_rows,new_rows,old_plain,new_plain)
    wanted=[]
    for new_number in sorted(pairs):
        before=old_rows[pairs[new_number]];now=new_rows[new_number]
        entry={"name":now["key"][:NAME_SHOWN],"occurrence":now["number"]}
        if before["kind"]==now["kind"]:continue
        if before["kind"] in ("ignored","forced") and now["kind"] in ("element","plain"):
            wanted.append((now,before["kind"]))
            continue
        changed.append(dict(entry,**{"from":before["kind"],"to":now["kind"]}))
    text,good=_marked(new,wanted)
    kept=[{"name":row["key"][:NAME_SHOWN],"occurrence":row["number"],"kind":kind} for row,kind in good]
    done={row["index"] for row,_kind in good}
    changed+=[{"name":row["key"][:NAME_SHOWN],"occurrence":row["number"],"from":kind,"to":row["kind"]} for row,kind in wanted if row["index"] not in done]
    matched=set(pairs.values())
    for number,row in enumerate(old_rows):
        if number not in matched and row["kind"] in ("ignored","forced"):changed.append({"name":row["key"][:NAME_SHOWN],"occurrence":row["number"],"from":row["kind"],"to":"not in the new text"})
    for number,row in enumerate(new_rows):
        if number not in pairs and row["kind"] in ("ignored","forced"):changed.append({"name":row["key"][:NAME_SHOWN],"occurrence":row["number"],"from":"not in the old text","to":row["kind"]})
    return text,kept,changed
def _card_label(data):return "|".join(" ".join(_text(data.get(name)).split()).lower() for name in ("cmd_note_title","category","sub_category"))
def keep_marks_in_cards(content,stored_content,note_name="",on_changed=None):
    from Cores.Services import notes_service as _notes
    old=[data for data in (_notes._decode_cmd_data(token) for token in dict.fromkeys(_notes._CMD_CARD_IMG_RX.findall(_notes.upgrade_legacy_content(stored_content,note_name)))) if _text(data.get("command")).strip()]
    text=_text(content)
    if not any(row["kind"] in ("ignored","forced") for data in old for row in _elements.parse(data.get("command"))):return text,[],[]
    tokens=[token for token in dict.fromkeys(_notes._CMD_CARD_IMG_RX.findall(text))]
    cards={token:_notes._decode_cmd_data(token) for token in tokens}
    stored_texts={_text(data.get("command")) for data in old}
    open_old=[data for data in old if _text(data.get("command")) not in {_text(card.get("command")) for card in cards.values()}]
    kept=[];changed=[];replace={}
    waiting=[token for token in tokens if _text(cards[token].get("command")) and _text(cards[token].get("command")) not in stored_texts]
    for same in (lambda card,data:_elements.plain(card.get("command"))==_elements.plain(data.get("command")) and _card_label(card)==_card_label(data),lambda card,data:_elements.plain(card.get("command"))==_elements.plain(data.get("command")),lambda card,data:_card_label(card)==_card_label(data)):
        for token in list(waiting):
            match=next((data for data in open_old if same(cards[token],data)),None)
            if match is None:continue
            open_old.remove(match);waiting.remove(token)
            card=dict(cards[token])
            made,card_kept,card_changed=keep_marks(match.get("command"),card.get("command"))
            title=" ".join(_text(card.get("cmd_note_title")).split())[:NAME_SHOWN]
            kept+=[dict(item,block=title) for item in card_kept];changed+=[dict(item,block=title) for item in card_changed]
            if card_changed and on_changed:on_changed(made)
            if made!=card.get("command"):
                card["command"]=made;card["cid"]=_notes._cmd_id(card)
                replace[token]=_notes._encode_cmd_data(card)
    if replace:text=re.sub(r"((?:cmdcard|cmd:edit):)([A-Za-z0-9_-]+)",lambda match:match.group(1)+replace.get(match.group(2),match.group(2)),text)
    return text,kept,changed
def keep_marks_in_graph(graph,stored_graph):
    if not isinstance(graph,dict) or not isinstance(stored_graph,dict):return graph,[],[]
    old={node.get("id"):node for node in stored_graph.get("nodes") or [] if isinstance(node,dict)}
    kept=[];changed=[];nodes=[]
    for node in graph.get("nodes") or []:
        before=old.get(node.get("id")) if isinstance(node,dict) else None
        if before is None or before.get("type")!=node.get("type") or node.get("type") in UNFILLED_NODES:
            nodes.append(node);continue
        label=_text(node.get("title") or node.get("id"))[:NAME_SHOWN]
        config,found_kept,found_changed=_keep_in_value(node.get("config"),before.get("config"))
        kept+=[dict(item,node=label) for item in found_kept];changed+=[dict(item,node=label) for item in found_changed]
        nodes.append(dict(node,config=config) if config is not node.get("config") else node)
    return dict(graph,nodes=nodes),kept,changed
def _likeness(first,second):
    if not isinstance(first,str) or not isinstance(second,str):return 0
    return difflib.SequenceMatcher(None,first[:400],second[:400],autojunk=False).ratio()
def _plain_value(value):
    if isinstance(value,str):return _elements.plain(value)
    if isinstance(value,dict):return _elements.plain(value["text"]) if isinstance(value.get("text"),str) else {name:_plain_value(item) for name,item in value.items()}
    return value
def _keep_in_value(value,before):
    if isinstance(value,str) and isinstance(before,str):return keep_marks(before,value)
    if isinstance(value,list) and isinstance(before,list):
        out=[];kept=[];changed=[]
        free=list(range(len(before)));partner={}
        plain_before=[_plain_value(item) for item in before]
        for number,item in enumerate(value):
            hit=next((place for place in free if plain_before[place]==_plain_value(item)),None)
            if hit is not None:
                partner[number]=hit;free.remove(hit)
        for number,item in enumerate(value):
            if number in partner or not free:continue
            best=max(free,key=lambda place:(_likeness(_plain_value(item),plain_before[place]),place==number)) if len(free)<=LIKE_MAX else number if number in free else None
            if best is not None and (best==number or _likeness(_plain_value(item),plain_before[best])>=0.5):
                partner[number]=best;free.remove(best)
        for number,item in enumerate(value):
            made,item_kept,item_changed=_keep_in_value(item,before[partner[number]]) if number in partner else (item,[],[])
            out.append(made);kept+=item_kept;changed+=item_changed
        return out,kept,changed
    if isinstance(value,dict) and isinstance(before,dict):
        out={};kept=[];changed=[]
        for name,item in value.items():
            made,item_kept,item_changed=_keep_in_value(item,before[name]) if name in before else (item,[],[])
            out[name]=made;kept+=item_kept;changed+=item_changed
        return out,kept,changed
    return value,[],[]
def keep_marks_in_report(content,stored_content):
    from Cores.Services import reports_service as _reports
    old=[]
    _reports.map_command_blocks(stored_content,lambda command:old.append(command) or command)
    if not any(row["kind"] in ("ignored","forced") for command in old for row in _elements.parse(command)):return content,[],[]
    text=_reports._rich(content)
    new=[]
    _reports.map_command_blocks(text,lambda command:new.append(command) or command)
    value,kept,changed=_keep_in_value(new,old)
    queue=iter(value)
    return _reports.map_command_blocks(text,lambda command:next(queue)),kept,changed
def with_marks(result,kept,changed):
    if not isinstance(result,dict):return result
    if kept:result=dict(result,marks_kept=kept[:LISTED_MAX],marks_kept_note="The operator marked these, so the marks stay although the text you sent did not have them. command_elements_save changes a mark.")
    if changed:result=dict(result,marks_changed=changed[:LISTED_MAX])
    return result
def code_program(command):
    return next((label for pattern,label in CODE_PROGRAMS if pattern.search(_text(command))),"")
def looks_like_code(name,program,meaning):
    text=_text(name).strip()
    if meaning or not text or " " in text or text!=text.lower():return ""
    if program:return f"a lower case word in a command with {program}"
    if text in CODE_WORDS:return "a word that is common in code"
    return ""
def understood(commands,known_before,known_after,meaning_of,hardcoded_of,match_of):
    before=_known(known_before);report={"used":[],"new":[],"ignored":[],"forced":[],"plain":[],"warnings":[]}
    def add(kind,value):
        if value not in report[kind] and len(report[kind])<LISTED_MAX:report[kind].append(value)
    for command in commands or []:
        command=_text(command)[:TEXT_MAX]
        program=code_program(command)
        for row in rows(command):
            name=row["key"][:NAME_SHOWN]
            if row["kind"] in ("element","forced"):
                add("used",name)
                if row["kind"]=="forced":add("forced",name)
                if row["key"].lower() not in before:
                    add("new",name)
                    if row["kind"]=="element":
                        why=looks_like_code(row["key"],program,meaning_of(row["key"]))
                        same=match_of(row["key"],known_before)
                        if why:add("warnings",{"name":name,"kind":"looks_like_code","why":f"{{{name}}} is a new element, but it is {why}. If it is code, make it no element with command_elements_save (it is then stored as {{!{name}}}); if it is meant as an element, leave it."})
                        elif same and same.lower()!=row["key"].lower():add("warnings",{"name":name,"kind":"same_meaning","why":f"{{{name}}} is a new element, but {{{same}}} exists and means the same. Use {{{same}}}."})
            elif row["kind"]=="ignored":add("ignored",name)
            elif row["number"]:
                known=row["key"].lower() in before
                if row["code"] in ("double","inside","graphql","space","curl","git") and known:add("warnings",{"name":name,"kind":"plain_element","why":f"{{{name}}} is an element you know, but it stays plain text here. {row['reason']} If it should be filled, make it an element with command_elements_save ({{={name}}})."})
                if row["code"] not in ("dollar","shell") and (known or row["code"] in ("double","inside","graphql","space","curl","git")):add("plain",{"name":name,"why":row["reason"]})
        literal=hardcoded_of(command)
        if literal and any(row["kind"] in ("element","forced") for row in _elements.parse(command)):
            for item in literal:add("warnings",{"name":item["use"],"kind":"hardcoded","why":f"{item['value']} is written out next to elements. Use {item['use']}, so the command works on any target."})
    return report
