import html,re
from collections import Counter
from Cores import elements as _elements
TEXT_MAX=100_000
LISTED_MAX=300
EDIT_MAX=20_000
BRACES_MAX=50
NAME_SHOWN=80
UNFILLED_NODES=("script","comment")
MARKED=("ignored","forced","literal")
GONE="not in the new text"
NONE="not in the old text"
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
    text=_text(text)
    if len(text)>EDIT_MAX:raise ValueError(f"The command is longer than {EDIT_MAX} characters, so its marks can only be changed in LOYA.")
    wanted=_text(make).strip().lower().replace(" ","_")
    if wanted not in ("element","not_element"):raise ValueError("make is element or not_element.")
    found=rows(text)
    chosen,refused=_picked(found,occurrences,words,bool(every))
    if not chosen and not refused:raise ValueError("Say which { } to change: occurrences (the index numbers of command_elements), words, or all=true.")
    if len(chosen)>BRACES_MAX:raise ValueError(f"At most {BRACES_MAX} {{ }} can be changed at once.")
    before=text;changed=[]
    for row in reversed(chosen):
        name=row["key"][:NAME_SHOWN]
        now=dict(row)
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
        changed.append({"index":row["index"],"name":name,"from":row["kind"],"to":""})
    final=rows(text)
    for item in changed:item["to"]=final[item["index"]-1]["kind"]
    return {"before":before,"after":text,"changed":changed[::-1],"refused":sorted(refused,key=lambda item:item["index"] if isinstance(item.get("index"),int) else 0),"sent":_elements.plain(text)}
def spans(text):
    out=[];removed=0;counts={}
    for span in _elements.tokens(_text(text)):
        key=span["key"];counts[key]=counts.get(key,0)+1
        shown=span["start"]-removed
        out.append(dict(span,shown=shown,shown_end=shown+len(key)+2,number=counts[key]))
        if span["kind"]!="element":removed+=span["end"]-span["start"]-len(key)-2
    return out
def marked(text):return [span for span in spans(text) if span["kind"] in MARKED]
def _entry(span,**fields):return dict({"name":span["key"][:NAME_SHOWN],"occurrence":span["number"]},**fields)
def lost(text,**fields):return [_entry(span,**dict({"from":span["kind"],"to":GONE},**fields)) for span in marked(text)]
def added(text,**fields):return [_entry(span,**dict({"from":NONE,"to":span["kind"]},**fields)) for span in marked(text)]
def _same_ends(first,second,overlap=False):
    limit=min(len(first),len(second));head=0
    while head<limit and first[head]==second[head]:head+=1
    tail=0
    while tail<limit-(0 if overlap else head) and first[-1-tail]==second[-1-tail]:tail+=1
    return head,tail
def _list_difference(old,new):
    left=marked(old);right=marked(new);out=[]
    pool={}
    for span in left:pool.setdefault((span["key"],span["kind"]),[]).append(span)
    for span in right:
        same=pool.get((span["key"],span["kind"]))
        if same:same.pop()
        else:out.append(_entry(span,**{"from":NONE,"to":span["kind"]}))
    return [_entry(span,**{"from":span["kind"],"to":GONE}) for same in pool.values() for span in same]+out
def _write(text,edits):
    edits=sorted(edits,key=lambda edit:edit["at"])
    for _round in range(3):
        parts=[];last=0;starts=[];length=0
        for edit in edits:
            piece=text[last:edit["at"]];parts.append(piece);length+=len(piece);starts.append(length)
            parts.append(edit["text"]);length+=len(edit["text"]);last=edit["end"]
        parts.append(text[last:])
        made="".join(parts)
        kinds={span["start"]:(span["kind"],span["key"]) for span in _elements.tokens(made)}
        good=[edit for edit,start in zip(edits,starts) if kinds.get(start)==(edit["span"]["kind"],edit["span"]["key"])]
        if len(good)==len(edits):return made,edits
        edits=good
    return text,[]
def keep_marks(old,new):
    old=_text(old);new=_text(new)
    if old==new:return new,[],[]
    shown=_elements.plain(old)
    left=marked(old)
    if new==shown:return old,[_entry(span,kind=span["kind"]) for span in left],[]
    right=spans(new)
    new_marks=[span for span in right if span["kind"] in MARKED]
    if not left and not new_marks:return new,[],[]
    if len(old)>EDIT_MAX or len(new)>EDIT_MAX or old.count("{")>BRACES_MAX or new.count("{")>BRACES_MAX:return new,[],_list_difference(old,new)
    settled=set();used=set();edits=[];changed=[]
    if _elements.plain(new)==shown:
        at={span["shown"]:span for span in right}
        for number,span in enumerate(left):
            settled.add(number)
            now=at.get(span["shown"])
            if now is not None:used.add(now["start"])
            if now is not None and now["kind"]==span["kind"] and now["key"]==span["key"]:continue
            if now is not None and now["kind"] in MARKED:
                changed.append(_entry(now,**{"from":span["kind"],"to":now["kind"]}));continue
            start=now["start"] if now is not None else span["shown"]+sum(other["end"]-other["start"]-len(other["key"])-2 for other in right if other["kind"]!="element" and other["shown"]<span["shown"])
            edits.append({"at":start,"end":start+len(span["key"])+2,"text":old[span["start"]:span["end"]],"span":span})
    else:
        head,tail=_same_ends(old,new)
        shift=len(new)-len(old)
        by_start={span["start"]:span for span in new_marks}
        for number,span in enumerate(left):
            place=span["start"] if span["end"]<=head else span["start"]+shift if span["start"]>=len(old)-tail else None
            now=by_start.get(place)
            if now is not None and now["kind"]==span["kind"] and now["key"]==span["key"]:settled.add(number);used.add(place)
        head,tail=_same_ends(shown,new,True)
        shift=len(new)-len(shown)
        kinds={span["shown"]:(span["kind"],span["key"]) for span in spans(old)}
        for number,span in enumerate(left):
            if number in settled:continue
            places={place for place,inside in ((span["shown"],span["shown_end"]<head),(span["shown"]+shift,span["shown"]>len(shown)-tail)) if inside}
            if len(places)!=1:continue
            place=places.pop()
            rivals=[origin for origin,inside in ((place,place+len(span["key"])+2<head),(place-shift,place>len(new)-tail)) if inside and origin!=span["shown"]]
            if any(kinds.get(origin)!=(span["kind"],span["key"]) for origin in rivals) or place in used or not new.startswith("{"+span["key"]+"}",place):continue
            settled.add(number);used.add(place)
            edits.append({"at":place,"end":place+len(span["key"])+2,"text":old[span["start"]:span["end"]],"span":span})
        for number,span in enumerate(left):
            if number in settled or span["kind"]!="literal":continue
            now=next((other for other in new_marks if other["start"] not in used and new.startswith("{"+span["key"]+"}",other["start"])),None)
            if now is None:continue
            settled.add(number);used.add(now["start"])
            edits.append({"at":now["start"],"end":now["end"],"text":old[span["start"]:span["end"]],"span":span})
    text,good=_write(new,edits)
    if _elements.plain(text)!=_elements.plain(new) and not any(edit["span"]["kind"]=="literal" for edit in good):return new,[],_list_difference(old,new)
    done={id(edit) for edit in good}
    kept=[_entry(edit["span"],kind=edit["span"]["kind"]) for edit in good]
    for edit in edits:
        if id(edit) not in done:changed.append(_entry(edit["span"],**{"from":edit["span"]["kind"],"to":GONE}))
        if id(edit) not in done:used.discard(edit["at"])
    changed+=[_entry(span,**{"from":span["kind"],"to":GONE}) for number,span in enumerate(left) if number not in settled]
    changed+=[_entry(span,**{"from":NONE,"to":span["kind"]}) for span in new_marks if span["start"] not in used]
    if not _adds_up(left,text,changed):return new,[],_list_difference(old,new)
    return text,kept,changed
def _adds_up(left,text,changed):
    count=Counter((span["key"],span["kind"]) for span in left)
    count.subtract((item["name"],item["from"]) for item in changed if item["from"]!=NONE)
    count.update((item["name"],item["to"]) for item in changed if item["to"]!=GONE)
    count.subtract((span["key"],span["kind"]) for span in marked(text))
    return not any(count.values())
def _title(value):return _text(value).strip()[:NAME_SHOWN]
def _shown_both(text):return (_elements.plain(text),text)
def _pair(old,new,rules):
    partner={};taken=set()
    for old_key,new_keys in rules:
        pool={}
        for place,unit in enumerate(old):
            if place not in taken:pool.setdefault(old_key(unit),[]).append(place)
        for places in pool.values():places.reverse()
        for number,unit in enumerate(new):
            places=next((pool[key] for key in new_keys(unit) if pool.get(key)),None) if number not in partner else None
            if places:
                partner[number]=places.pop();taken.add(partner[number])
    return partner,[place for place in range(len(old)) if place not in taken]
def _units(text):
    from Cores.Services import notes_service as _notes
    out=[]
    for match in re.finditer(_notes._CMD_CARD_A_RX.pattern+"|"+_notes._CMD_CARD_IMG_RX.pattern,text,re.I):
        token=match.group(1) or match.group(2)
        out.append({"start":match.start(),"end":match.end(),"token":token,"data":_notes._decode_cmd_data(token)})
    return out
def stored_blocks(content,note_name=""):
    from Cores.Services import notes_service as _notes
    return _units(_notes.upgrade_legacy_content(content,note_name))
def cid_of(unit):
    from Cores.Services import notes_service as _notes
    return _text(unit["data"].get("cid")).strip() or _notes._cmd_id(unit["data"])
def _has_own_cid(unit):
    from Cores.Services import notes_service as _notes
    return cid_of(unit)!=_notes._cmd_id(unit["data"])
def _block_title(unit):return _text(unit["data"].get("cmd_note_title"))
def command_of(unit):return _text(unit["data"].get("command"))
def keep_marks_in_cards(content,stored_content,note_name=""):
    from Cores.Services import notes_service as _notes
    text=_text(content)
    old=stored_blocks(stored_content,note_name);new=_units(text)
    partner,free=_pair(old,new,(
        (lambda unit:unit["token"],lambda unit:(unit["token"],)),
        (cid_of,lambda unit:(cid_of(unit),)),
        (lambda unit:(_block_title(unit),_elements.plain(command_of(unit))),lambda unit:() if _has_own_cid(unit) else [(_block_title(unit),shown) for shown in _shown_both(command_of(unit))]),
    ))
    kept=[];changed=[];parts=[];last=0;touched=[]
    for number,unit in enumerate(new):
        title=_title(unit["data"].get("cmd_note_title"));command=command_of(unit);cid=cid_of(unit)
        if number in partner:
            match=old[partner[number]]
            made,unit_kept,unit_changed=keep_marks(command_of(match),command)
            kept+=[dict(item,block=title) for item in unit_kept];changed+=[dict(item,block=title) for item in unit_changed]
            if made!=command or (unit["token"]!=match["token"] and cid_of(match)!=cid):
                card=dict(unit["data"],command=made,cid=cid_of(match))
                fresh=_notes._encode_cmd_data(card)
                parts+=[text[last:unit["start"]],text[unit["start"]:unit["end"]].replace(unit["token"],fresh)];last=unit["end"]
                cid=cid_of(match)
        else:
            unit_changed=added(command,block=title);changed+=unit_changed
        if unit_changed:touched.append(cid)
    for place in free:changed+=lost(command_of(old[place]),block=_title(old[place]["data"].get("cmd_note_title")))
    return "".join(parts)+text[last:],kept,changed,touched
def card_difference(before,after):
    old=_units(_text(before));new=_units(_text(after))
    partner,free=_pair(old,new,((lambda unit:unit["token"],lambda unit:(unit["token"],)),))
    changed=[];touched=[]
    for place in free:changed+=lost(command_of(old[place]),block=_title(_block_title(old[place])))
    for number,unit in enumerate(new):
        found=added(command_of(unit),block=_title(_block_title(unit))) if number not in partner else []
        if found:changed+=found;touched.append(cid_of(unit))
    return changed,touched
def marks_of_cards(content):return Counter((span["key"],span["kind"]) for unit in _units(_text(content)) for span in marked(command_of(unit)))
def marks_of_graph(graph):return Counter((span["key"],span["kind"]) for node in _nodes(graph) if node.get("type") not in UNFILLED_NODES for _path,text in _texts(node.get("config")) for span in marked(text))
def graph_difference(before,after):
    _graph,kept,changed=keep_marks_in_graph(after,before)
    return [dict({name:value for name,value in item.items() if name!="kind"},**{"from":item["kind"],"to":GONE}) for item in kept]+changed
def _texts(value,path=()):
    if isinstance(value,str):return [(path,value)]
    if isinstance(value,list):return [found for number,item in enumerate(value) for found in _texts(item,path+(number,))]
    if isinstance(value,dict):return [found for name,item in value.items() for found in _texts(item,path+(str(name),))]
    return []
def _put(value,path,text):
    if not path:return text
    if isinstance(value,list):return [_put(item,path[1:],text) if number==path[0] else item for number,item in enumerate(value)]
    return {name:_put(item,path[1:],text) if str(name)==path[0] else item for name,item in value.items()}
def _nodes(graph):return [node for node in (graph.get("nodes") if isinstance(graph,dict) else None) or [] if isinstance(node,dict)]
def _node_key(node):return (_text(node.get("id")),_text(node.get("type")))
def _node_label(node):return _title(node.get("title") or node.get("id"))
def keep_marks_in_graph(graph,stored_graph):
    if not isinstance(graph,dict):return graph,[],[]
    old=[node for node in _nodes(stored_graph) if node.get("type") not in UNFILLED_NODES]
    new=[node for node in _nodes(graph) if node.get("type") not in UNFILLED_NODES]
    partner,free=_pair(old,new,((_node_key,lambda node:(_node_key(node),)),))
    kept=[];changed=[];nodes=[];number=-1
    for node in graph.get("nodes") or []:
        if not isinstance(node,dict) or node.get("type") in UNFILLED_NODES:
            nodes.append(node);continue
        number+=1
        config,found_kept,found_changed=_keep_in_config(node.get("config"),old[partner[number]].get("config") if number in partner else None)
        kept+=[dict(item,node=_node_label(node)) for item in found_kept];changed+=[dict(item,node=_node_label(node)) for item in found_changed]
        nodes.append(dict(node,config=config) if config is not node.get("config") else node)
    for place in free:changed+=[dict(item,node=_node_label(old[place])) for _path,text in _texts(old[place].get("config")) for item in lost(text)]
    return dict(graph,nodes=nodes),kept,changed
def _keep_in_config(config,before):
    old=_texts(before);new=_texts(config)
    shape=lambda path:tuple(part for part in path if not isinstance(part,int))
    old_lengths=Counter(shape(path) for path,_found in old);new_lengths=Counter(shape(path) for path,_found in new)
    partner,free=_pair(old,new,(
        (lambda item:(shape(item[0]),_elements.plain(item[1])),lambda item:[(shape(item[0]),shown) for shown in _shown_both(item[1])]),
        (lambda item:item[0],lambda item:(item[0],) if old_lengths[shape(item[0])]==new_lengths[shape(item[0])] else ()),
    ))
    kept=[];changed=[]
    for number,(path,text) in enumerate(new):
        made,found_kept,found_changed=keep_marks(old[partner[number]][1],text) if number in partner else (text,[],added(text))
        kept+=found_kept;changed+=found_changed
        if made!=text:config=_put(config,path,made)
    for place in free:changed+=lost(old[place][1])
    return config,kept,changed
_CAPTION_RX=re.compile(r"<figcaption[^<>]*>((?:(?!</figcaption>).)*)</figcaption>",re.S)
def _bare(markup):return html.unescape(re.sub(r"<[^<>]*>","",markup))
def _figures(rich):
    from Cores.Services import reports_service as _reports
    rich=_text(rich);out=[];at=rich.find(_reports._COMMAND_FIGURE)
    while at!=-1:
        end=rich.find("</figure>",at)
        if end==-1:break
        found=[]
        _reports.map_command_blocks(rich[at:end+9],lambda text:found.append(text) or text)
        caption=_CAPTION_RX.search(rich[at:end])
        out.append({"title":_bare(caption.group(1)) if caption else "","texts":tuple(found),"start":at,"end":end+9})
        at=rich.find(_reports._COMMAND_FIGURE,end)
    return out
def keep_marks_in_report(content,stored_content,clean=None):
    from Cores.Services import reports_service as _reports
    text=(clean or _reports.sanitize_html)(content)
    old=_figures(stored_content);new=_figures(text)
    if not old and not new:return content,[],[]
    shown=lambda figure:(figure["title"],tuple(_elements.plain(piece) for piece in figure["texts"]))
    written=lambda figure:(figure["title"],figure["texts"])
    partner,free=_pair(old,new,((written,lambda figure:(written(figure),)),(shown,lambda figure:(shown(figure),written(figure)))))
    kept=[];changed=[];parts=[];last=0
    for number,figure in enumerate(new):
        title=_title(figure["title"])
        if number not in partner:
            changed+=[item for piece in figure["texts"] for item in added(piece,block=title)];continue
        made=[keep_marks(before,piece) for before,piece in zip(old[partner[number]]["texts"],figure["texts"])]
        kept+=[dict(item,block=title) for found in made for item in found[1]];changed+=[dict(item,block=title) for found in made for item in found[2]]
        pieces=tuple(found[0] for found in made)
        if pieces!=figure["texts"]:
            queue=iter(pieces)
            parts+=[text[last:figure["start"]],_reports.map_command_blocks(text[figure["start"]:figure["end"]],lambda _piece:next(queue))];last=figure["end"]
    for place in free:changed+=[item for piece in old[place]["texts"] for item in lost(piece,block=_title(old[place]["title"]))]
    return ("".join(parts)+text[last:]) if parts else text,kept,changed
def with_marks(result,kept,changed):
    if not isinstance(result,dict):return result
    if kept:result=dict(result,marks_kept=kept[:LISTED_MAX],marks_kept_note="The operator marked these, so the marks stay although the text you sent did not have them. command_elements_save changes a mark.")
    if changed:result=dict(result,marks_changed=changed)
    if len(kept)>LISTED_MAX:result=dict(result,marks_kept_total=len(kept))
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
