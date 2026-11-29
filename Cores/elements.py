import bisect,re
_NAME=r"[A-Za-z_](?:[A-Za-z0-9_ /]{0,62}[A-Za-z0-9_/])?"
_TOKEN=re.compile(r"\{(!*[!=])("+_NAME+r')\}|[{}"]')
_MARKS=re.compile(r"!*[!=]|")
_PLAIN=re.compile(r"\{("+_NAME+r")\}")
_WHOLE_NAME=re.compile(_NAME+r"\Z")
_GIT_REFS=frozenset(("upstream","u","push"))
_CURL_VARIABLES=frozenset("certs conn_id content_type errormsg exitcode filename_effective ftp_entry_path header_json http_code http_connect http_version json local_ip local_port method num_certs num_connects num_headers num_redirects num_retries onerror proxy_ssl_verify_result proxy_used redirect_url referer remote_ip remote_port response_code scheme size_download size_header size_request size_upload speed_download speed_upload ssl_verify_result stderr stdout time_appconnect time_connect time_namelookup time_posttransfer time_pretransfer time_queue time_redirect time_starttransfer time_total tls_earlydata url urlnum xfer_id".split())
_WORD_CHARACTERS=frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789")
_KINDS={"!":"ignored","=":"forced"}
_REASON_LENGTH=40
REASONS={
    "dollar":"A $ is right before it, so it belongs to the shell.",
    "shell":"It is inside ${ }, which belongs to the shell.",
    "double":"It is inside {{ }}, which belongs to a template.",
    "not_name":"It is not a name: a name starts with a letter or _, has only letters, digits, _, spaces and /, and at most 64 characters.",
    "space":"It has a space right inside the braces.",
    "literal":"It is text: {!!name} is sent as {!name}, and {!=name} as {=name}.",
    "comment":"It is a comment of a template such as {{!name}}.",
    "git":"It is a git revision such as @{upstream}.",
    "curl":"It is a variable of curl --write-out such as %{http_code}.",
    "graphql":"It is inside other braces right after a word, like a field in GraphQL.",
    "inside":"It is inside other braces, but not in a string and not right after : , [ = or /.",
    "holds":"It holds other braces.",
}
_LOOKALIKE=frozenset(("space","git","curl","graphql","inside"))
_OLDER=re.compile(r"(?<![${])\{([^{}\r\n]+)\}")
_OLDER_BAD=frozenset("\"'$`,;=|<>()*\\")
_NUMBERS=re.compile(r"[\d\s.]+\Z")
def _text(value):return "" if value is None else str(value)
def _is_comment(text,at,end):
    if at==0 or text[at-1]!="{" or text[end:end+1]!="}":return False
    first=at
    while first and text[first-1]=="{":first-=1
    return (at-first)%2==1
def _braces(text):
    found=[]
    for match in _TOKEN.finditer(text):
        at,end=match.span()
        if match.group(1)=="!" and _is_comment(text,at,end):found+=[(at,at+1,"",""),(end-1,end,"","")]
        else:found.append((at,end,match.group(1) or "",match.group(2) or ""))
    doubles=[];last=-2
    for at,_end,mark,_key in found:
        if not mark and text[at]=="}":
            if at==last+1:doubles.append(last)
            last=at
    marks={token[0] for token in found if token[2]}
    tokens=[];stack=[];closes=set();opened=set();shells=[];templates=[]
    resume=0;inside=0;single=0;next_double=0
    for token in found:
        at=token[0];character=text[at];mark=token[2]
        if at<resume:continue
        after_dollar=character=="{" and at>0 and text[at-1]=="$"
        if after_dollar:
            if single!=-1 and single<at:single=text.find("}",at)
            if single!=-1:
                resume=single+1
                shells.append((at,resume))
                continue
        if mark:
            if not after_dollar:tokens.append(token)
            continue
        if at<inside:continue
        if character=="{":
            if not after_dollar and text.startswith("{",at+1) and at+1 not in marks:
                while next_double<len(doubles) and doubles[next_double]<at+2:next_double+=1
                if next_double<len(doubles):
                    inside=doubles[next_double]+2
                    templates.append((at,inside))
                    continue
            stack.append(at)
        elif character=="}" and stack:
            opened.add(stack.pop())
            closes.add(at)
        tokens.append(token)
    return tokens,closes,opened,shells,templates
def _refused(text,start,end,name,outer,quotes):
    before=text[start-1] if start else ""
    if before=="@" and name in _GIT_REFS:return "git"
    if before=="%" and name in _CURL_VARIABLES:return "curl"
    if text[max(0,start-7):start] in ("%header","%output"):return "curl"
    if not outer:return ""
    after=text[end:end+1]
    if before in _WORD_CHARACTERS and after and after in "}{ ":return "graphql"
    if (quotes-outer[-1])%2==1 or (before!="" and before in ":,[=/"):return ""
    place=start
    while place and text[place-1] in " \t\r\n":place-=1
    return "" if place and text[place-1]==":" else "inside"
def _scan(text):
    tokens,closes,opened,shells,templates=_braces(text)
    spans=[];plain={};outer=[];quotes=0;resume=0
    for token in tokens:
        at,end,mark,key=token
        if at<resume:continue
        if mark:
            spans.append({"start":at,"end":end,"key":mark[1:]+key,"kind":"literal"} if len(mark)>1 else {"start":at,"end":end,"key":key,"kind":_KINDS[mark]})
            continue
        character=text[at]
        if character=='"':quotes+=1
        elif character=="}":
            if at in closes and outer:outer.pop()
        else:
            match=_PLAIN.match(text,at)
            if match and not (at and text[at-1]=="$"):
                resume=match.end()
                refused=_refused(text,at,resume,match.group(1),outer,quotes)
                if refused:plain[at]=refused
                else:spans.append({"start":at,"end":resume,"key":match.group(1),"kind":"element"})
            elif at in opened:outer.append(quotes)
    return spans,plain,shells,templates
def tokens(text):
    text=_text(text)
    return _scan(text)[0] if "{" in text else []
def parse(text):return [span for span in tokens(text) if span["kind"]!="literal"]
def literal(text):
    text=_text(text)
    out=[];last=0
    for span in tokens(text):
        if span["kind"]=="element":continue
        out+=[text[last:span["start"]+1],"!"]
        last=span["start"]+1
    return "".join(out)+text[last:]
def fill(text,lookup):
    text=_text(text)
    out=[];last=0
    for span in tokens(text):
        value=lookup(span["key"]) if span["kind"] in ("element","forced") else None
        out.append(text[last:span["start"]])
        out.append("{"+span["key"]+"}" if value is None else str(value))
        last=span["end"]
    out.append(text[last:])
    return "".join(out)
def plain(text):return fill(text,lambda _key:None)
def _written(text,edits):
    out=[];starts=[];last=0;length=0
    for start,end,replacement in edits:
        out.append(text[last:start])
        length+=start-last
        starts.append(length)
        out.append(replacement)
        length+=len(replacement)
        last=end
    out.append(text[last:])
    return "".join(out),starts
def _kinds_at(text,starts):
    found={span["start"]:span["kind"] for span in parse(text)}
    return [found.get(start,"plain") for start in starts]
def toggle(text,start):
    text=_text(text)
    for span in parse(text):
        if span["start"]!=start:continue
        bare="{"+span["key"]+"}"
        if span["kind"]=="element":
            ignored=text[:start]+"{!"+span["key"]+"}"+text[span["end"]:]
            return ignored if _kinds_at(ignored,[start])==["ignored"] else text
        unmarked=text[:start]+bare+text[span["end"]:]
        is_element=_kinds_at(unmarked,[start])==["element"]
        if span["kind"]=="ignored":return unmarked if is_element else text[:start]+"{="+span["key"]+"}"+text[span["end"]:]
        return text[:start]+"{!"+span["key"]+"}"+text[span["end"]:] if is_element else unmarked
    return text
def _bare(inner):return inner[_MARKS.match(inner).end():].strip(" ")
def _pairs(text):
    pairs=[];stack=[]
    for match in re.finditer("[{}]",text):
        if match.group(0)=="{":stack.append([match.start(),True])
        elif stack:
            start,leaf=stack.pop()
            pairs.append((start,match.end(),leaf))
            if stack:stack[-1][1]=False
    return sorted(pairs)
def force(text,start,end):
    text=_text(text)
    first=min(start,end);last=max(start,end)
    pairs=_pairs(text)
    for opening,closing,_leaf in pairs:
        if start!=end and (min(start,end)<=opening<max(start,end) or min(start,end)<closing<=max(start,end)):
            first=min(first,opening);last=max(last,closing)
    kinds={span["start"]:span["kind"] for span in parse(text)}
    refused=[];chosen=[]
    for opening,closing,leaf in pairs:
        if start==end or not leaf or opening<first or closing>last or kinds.get(opening) in ("element","forced"):continue
        inner=text[opening+1:closing-1]
        name=_bare(inner)
        if not _WHOLE_NAME.match(name):refused.append((opening,inner,"Not a name: "+(inner[:_REASON_LENGTH]+"..." if len(inner)>_REASON_LENGTH else inner or "{}")))
        elif opening and text[opening-1]=="$":refused.append((opening,inner,"After $ it belongs to the shell: "+name))
        elif _MARKS.match(inner).group(0)=="!" and kinds.get(opening)!="ignored" and text[max(0,opening-2):opening]!="${" and _is_comment(text,opening,closing):refused.append((opening,inner,"A comment of a template: "+name))
        else:chosen.append({"start":opening,"end":closing,"name":name,"mark":"","inner":inner})
    def written():return _written(text,[(item["start"],item["end"],"{"+item["mark"]+item["name"]+"}") for item in chosen])
    result,starts=written()
    for _round in range(4):
        wrong=[item for item,kind in zip(chosen,_kinds_at(result,starts)) if kind not in ("element","forced")]
        if not wrong:break
        lost={item["start"] for item in wrong if item["mark"]}
        for item in wrong:
            if item["start"] in lost:refused.append((item["start"],item["inner"],"Inside ${ } it belongs to the shell: "+item["name"]))
            else:item["mark"]="="
        chosen=[item for item in chosen if item["start"] not in lost]
        result,starts=written()
    return {"text":result,"count":len(chosen),"refused":[{"name":inner.strip(" "),"reason":reason} for _at,inner,reason in sorted(refused)]}
def _in_region(regions,at):
    place=bisect.bisect_right(regions,(at,float("inf")))-1
    return place>=0 and regions[place][0]<=at<regions[place][1]
def explain(text):
    text=_text(text)
    if "{" not in text:return []
    spans,plain,shells,templates=_scan(text)
    kinds={span["start"]:span["kind"] for span in spans}
    out=[];counts={}
    for start,end,leaf in _pairs(text):
        inner=text[start+1:end-1]
        key=_bare(inner) if leaf else ""
        kind=kinds.get(start,"plain")
        code=""
        if kind=="literal":kind,code="plain","literal"
        elif kind=="plain":
            if start and text[start-1]=="$":code="dollar"
            elif _in_region(shells,start):code="shell"
            elif not leaf:code="holds"
            elif not is_name(key):code="not_name"
            elif _MARKS.match(inner).group(0)=="!" and _is_comment(text,start,end):code="comment"
            elif start in plain:code=plain[start]
            elif _in_region(templates,start):code="double"
            else:code="space"
        if leaf:counts[key]=counts.get(key,0)+1
        out.append({"start":start,"end":end,"key":key,"number":counts[key] if leaf else 0,"kind":kind,"code":code,"reason":REASONS.get(code,"")})
    return out
def lookalikes(text,known):
    text=_text(text)
    known={_text(name).strip().lower() for name in known or ()}
    if not known or "{" not in text:return []
    return list(dict.fromkeys(text[item["start"]:item["end"]] for item in explain(text) if item["code"] in _LOOKALIKE and item["key"].lower() in known))
def lookalike_text(found):
    return "Looks like an element but is sent as text: "+", ".join(found)+". Use Element in the command to fill it." if found else ""
def keys(text):return [span["key"] for span in parse(text) if span["kind"]!="ignored"]
def missing(text,lookup):
    out={}
    for key in keys(text):
        if key not in out and lookup(key) is None:out[key]=True
    return list(out)
def names(text):
    found=[span for span in parse(text) if span["kind"]!="ignored"]+older(text)
    return [span["key"] for span in sorted(found,key=lambda span:span["start"])]
def is_name(name):return bool(_WHOLE_NAME.match(_text(name)))
def older(text):
    out=[]
    for match in _OLDER.finditer(_text(text)):
        name=match.group(1).strip()
        if not name or name[0]=="!" or is_name(name) or _NUMBERS.match(name) or any(character in _OLDER_BAD for character in name):continue
        out.append({"start":match.start(),"end":match.end(),"key":name})
    return out
def rename(text,old_keys,new_key):
    text=_text(text)
    edits=rename_edits(text,old_keys,new_key)
    return _written(text,edits)[0] if edits else text
def rename_edits(text,old_keys,new_key):
    text=_text(text)
    olds={_text(key).strip().lower() for key in old_keys}
    valid=is_name(new_key)
    spans=[dict(span,ruled=True) for span in parse(text) if span["kind"]!="ignored"]+[dict(span,ruled=False,kind="older") for span in older(text)]
    chosen=sorted((dict(span,mark="=" if span["kind"]=="forced" and valid else "") for span in spans if span["key"].lower() in olds),key=lambda span:span["start"])
    def edits():return [(span["start"],span["end"],"{"+span["mark"]+new_key+"}") for span in chosen]
    if not chosen or not valid:return edits()
    result,starts=_written(text,edits())
    for span,kind in zip(chosen,_kinds_at(result,starts)):
        if span["ruled"] and kind=="plain":span["mark"]="="
    return edits()
def rename_in_markup(text,old_keys,new_key):
    text=_text(text)
    mark="=" if is_name(new_key) else ""
    for old in old_keys:
        old=_text(old).strip()
        if old and old[0]!="!":text=re.sub(r"(?<!\$)\{(=?)"+re.escape(old)+r"\}",lambda match:"{"+(mark if match.group(1) else "")+new_key+"}",text,flags=re.I)
    return text
