import re
_NAME=r"[A-Za-z_](?:[A-Za-z0-9_ /]{0,62}[A-Za-z0-9_/])?"
_TOKEN=re.compile(r"\{([!=])("+_NAME+r')\}|[{}"]')
_PLAIN=re.compile(r"\{("+_NAME+r")\}")
_WHOLE_NAME=re.compile(_NAME+r"\Z")
_GIT_REFS=frozenset(("upstream","u","push"))
_CURL_VARIABLES=frozenset("certs conn_id content_type errormsg exitcode filename_effective ftp_entry_path header_json http_code http_connect http_version json local_ip local_port method num_certs num_connects num_headers num_redirects num_retries onerror proxy_ssl_verify_result proxy_used redirect_url referer remote_ip remote_port response_code scheme size_download size_header size_request size_upload speed_download speed_upload ssl_verify_result stderr stdout time_appconnect time_connect time_namelookup time_posttransfer time_pretransfer time_queue time_redirect time_starttransfer time_total tls_earlydata url urlnum xfer_id".split())
_WORD_CHARACTERS=frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789")
_KINDS={"!":"ignored","=":"forced"}
_REASON_LENGTH=40
def _text(value):return "" if value is None else str(value)
def _braces(text):
    found=list(_TOKEN.finditer(text))
    doubles=[];last=-2
    for match in found:
        if match.group(0)=="}":
            if match.start()==last+1:doubles.append(last)
            last=match.start()
    marks={match.start() for match in found if match.group(1)}
    tokens=[];stack=[];closes=set();opened=set()
    resume=0;inside=0;single=0;next_double=0
    for match in found:
        at=match.start();character=text[at]
        if at<resume:continue
        mark=match.group(1)
        after_dollar=character=="{" and at>0 and text[at-1]=="$"
        if after_dollar:
            if single!=-1 and single<at:single=text.find("}",at)
            if single!=-1:
                resume=single+1
                continue
        if mark:
            if not after_dollar:tokens.append(match)
            continue
        if at<inside:continue
        if character=="{":
            if not after_dollar and text.startswith("{",at+1) and at+1 not in marks:
                while next_double<len(doubles) and doubles[next_double]<at+2:next_double+=1
                if next_double<len(doubles):
                    inside=doubles[next_double]+2
                    continue
            stack.append(at)
        elif character=="}" and stack:
            opened.add(stack.pop())
            closes.add(at)
        tokens.append(match)
    return tokens,closes,opened
def _is_element(text,start,end,name,outer,quotes):
    before=text[start-1] if start else ""
    if before=="@" and name in _GIT_REFS:return False
    if before=="%" and name in _CURL_VARIABLES:return False
    if not outer:return True
    after=text[end:end+1]
    if before in _WORD_CHARACTERS and after and after in "}{ ":return False
    return (quotes-outer[-1])%2==1 or (before!="" and before in ":,[=/")
def parse(text):
    text=_text(text)
    if "{" not in text:return []
    tokens,closes,opened=_braces(text)
    spans=[];outer=[];quotes=0;resume=0
    for token in tokens:
        at=token.start()
        if at<resume:continue
        if token.group(1):
            spans.append({"start":at,"end":token.end(),"key":token.group(2),"kind":_KINDS[token.group(1)]})
            continue
        character=text[at]
        if character=='"':quotes+=1
        elif character=="}":
            if at in closes and outer:outer.pop()
        else:
            match=_PLAIN.match(text,at)
            if match and not (at and text[at-1]=="$"):
                resume=match.end()
                if _is_element(text,at,resume,match.group(1),outer,quotes):spans.append({"start":at,"end":resume,"key":match.group(1),"kind":"element"})
            elif at in opened:outer.append(quotes)
    return spans
def fill(text,lookup):
    text=_text(text)
    out=[];last=0
    for span in parse(text):
        value=None if span["kind"]=="ignored" else lookup(span["key"])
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
        if span["kind"]=="element":return text[:start]+"{!"+span["key"]+"}"+text[span["end"]:]
        unmarked=text[:start]+bare+text[span["end"]:]
        is_element=_kinds_at(unmarked,[start])==["element"]
        if span["kind"]=="ignored":return unmarked if is_element else text[:start]+"{="+span["key"]+"}"+text[span["end"]:]
        return text[:start]+"{!"+span["key"]+"}"+text[span["end"]:] if is_element else unmarked
    return text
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
        name=(inner[1:] if inner[:1] in ("!","=") else inner).strip(" ")
        if not _WHOLE_NAME.match(name):refused.append((opening,inner,"Not a name: "+(inner[:_REASON_LENGTH]+"..." if len(inner)>_REASON_LENGTH else inner or "{}")))
        elif opening and text[opening-1]=="$":refused.append((opening,inner,"After $ it belongs to the shell: "+name))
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
def keys(text):return [span["key"] for span in parse(text) if span["kind"]!="ignored"]
def missing(text,lookup):
    out={}
    for key in keys(text):
        if key not in out and lookup(key) is None:out[key]=True
    return list(out)
