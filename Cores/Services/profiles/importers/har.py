import json,re
from urllib.parse import parse_qsl,urlencode,urlsplit,urlunsplit
from Cores import secret_keys as _secret_keys
from Cores.Services.parsers import common as _common
ENTRIES_MAX=5000
EVIDENCE_MAX=500
BODY_MAX=64*1024
HEADERS_MAX=200
ENDPOINTS_MAX=1000
MASK="[removed]"
TEXT_TYPES=("json","xml","text","html","javascript","x-www-form-urlencoded","graphql","yaml","csv")
EXTRA_SECRET_NAMES=re.compile(r"auth|csrf|xsrf|jwt|signature|sid$|^sig$|^code$|saml|ticket|nonce|assertion",re.I)
_STATIC_RX=re.compile(r"\.(?:png|jpe?g|gif|svg|ico|webp|bmp|css|js|mjs|map|woff2?|ttf|otf|eot|mp4|webm|mp3)$",re.I)
_HAR_RX=re.compile(r"^\s*\{\s*\"log\"\s*:\s*\{",re.S)
_ID_SEGMENT_RX=re.compile(r"^(?:\d+|[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}|[0-9a-f]{16,}|[A-Za-z0-9_-]{24,})$",re.I)
def _text(value,limit=300):return _common.plain(value,limit)
def _dict(value):return value if isinstance(value,dict) else {}
def _list(value):return value if isinstance(value,list) else []
def looks_like(head):
    stripped=head.lstrip("﻿")
    return bool(_HAR_RX.match(stripped)) and "\"entries\"" in stripped[:_common.HEAD_MAX*5]
def secret_name(name):
    name=str(name or "").strip()
    return bool(name) and (_secret_keys.is_secret_key(name) or bool(EXTRA_SECRET_NAMES.search(name)))
class _Counter:
    def __init__(self):self.count=0
    def mask(self):
        self.count+=1;return MASK
def _mask_pairs(pairs,counter):return [(name,counter.mask() if secret_name(name) and value else value) for name,value in pairs]
def mask_url(url,counter):
    try:pieces=urlsplit(str(url or ""))
    except ValueError:return _text(url,2048)
    netloc=pieces.netloc
    if "@" in netloc:
        netloc=MASK+"@"+netloc.rsplit("@",1)[1];counter.count+=1
    query=pieces.query
    if query:query=urlencode(_mask_pairs(parse_qsl(query,keep_blank_values=True),counter),safe="[]")
    return urlunsplit((pieces.scheme,netloc,pieces.path,query,""))[:4096]
def mask_cookie_header(value,counter):
    parts=[]
    for part in str(value or "").split(";"):
        name,equals,rest=part.strip().partition("=")
        if not name:continue
        if equals:parts.append(name+"="+counter.mask())
        elif name.lower() in ("secure","httponly"):parts.append(name)
        else:parts.append(counter.mask())
    return "; ".join(parts)
def mask_header(name,value,counter):
    lowered=str(name or "").lower()
    if lowered in ("cookie","set-cookie"):return mask_cookie_header(value,counter)
    if lowered in ("authorization","proxy-authorization"):
        scheme=str(value or "").strip().split(" ",1)[0]
        return (scheme+" " if scheme and " " in str(value or "").strip() else "")+counter.mask()
    if secret_name(lowered) and value:return counter.mask()
    return _text(value,2000)
def _mask_json(value,counter,depth=0):
    if depth>40:return value
    if isinstance(value,dict):return {key:(counter.mask() if secret_name(key) and value[key] not in (None,"",[],{}) and not isinstance(value[key],(dict,list)) else _mask_json(value[key],counter,depth+1)) for key in value}
    if isinstance(value,list):return [_mask_json(item,counter,depth+1) for item in value]
    return value
def mask_body(text,mime,counter):
    body=str(text or "")
    if not body:return ""
    lowered=str(mime or "").lower()
    stripped=body.lstrip()
    if "json" in lowered or stripped[:1] in ("{","["):
        try:return json.dumps(_mask_json(json.loads(body),counter),indent=1,ensure_ascii=False)[:BODY_MAX]
        except (ValueError,RecursionError):pass
    if "x-www-form-urlencoded" in lowered:return urlencode(_mask_pairs(parse_qsl(body,keep_blank_values=True),counter),safe="[]")[:BODY_MAX]
    return body[:BODY_MAX]
def _is_text(mime):
    lowered=str(mime or "").lower()
    return not lowered or any(word in lowered for word in TEXT_TYPES)
def _header_lines(headers,counter):
    lines=[]
    for header in _list(headers)[:HEADERS_MAX]:
        header=_dict(header)
        name=_text(header.get("name"),200)
        if not name or name.startswith(":"):continue
        lines.append("%s: %s"%(name,mask_header(name,header.get("value"),counter)))
    return lines
def _body_text(content,mime,counter):
    content=_dict(content)
    text=content.get("text")
    if not isinstance(text,str) or not text:return ""
    if str(content.get("encoding") or "").lower()=="base64" or not _is_text(mime):return "[%s body of %s characters, not imported]"%(_text(mime,80) or "binary",len(text))
    return mask_body(text,mime,counter)
def _redact_all(text):
    from Cores.Services import evidence_service as _evidence
    safe=_common.redact(text)
    try:safe,count=_evidence.redact(safe)
    except Exception:count=0
    return safe,count
def endpoint_path(url):
    try:path=urlsplit(str(url or "")).path or "/"
    except ValueError:return ""
    segments=[("{id}" if _ID_SEGMENT_RX.match(segment) else segment) for segment in path.split("/")]
    return _text("/".join(segments),300) or "/"
def endpoint_line(method,url,status=None):
    path=endpoint_path(url)
    if not path:return ""
    method=_text(method,12).upper()
    line=("%s %s"%(method,path)) if method else path
    return line+(" (%s)"%status if status not in (None,"",0) else "")
class Endpoints:
    def __init__(self):self.by_base={}
    def add(self,base,method,url,status=None):
        lines=self.by_base.setdefault(base,{})
        key=(str(method or "").upper(),endpoint_path(url))
        if not key[1] or _STATIC_RX.search(key[1]) or (key not in lines and len(lines)>=ENDPOINTS_MAX):return
        lines[key]=endpoint_line(method,url,status)
    def lines(self,base):return sorted(self.by_base.get(base,{}).values())
def _entry_evidence(entry,request,response,url,counter):
    method=_text(request.get("method"),12).upper() or "GET"
    status=response.get("status")
    request_lines=["%s %s %s"%(method,url,_text(request.get("httpVersion"),20) or "HTTP/1.1")]+_header_lines(request.get("headers"),counter)
    post=_dict(request.get("postData"))
    body=mask_body(post.get("text"),post.get("mimeType"),counter) if isinstance(post.get("text"),str) else ""
    if not body and _list(post.get("params")):body=urlencode(_mask_pairs([(_text(_dict(item).get("name"),200),_text(_dict(item).get("value"),2000)) for item in _list(post.get("params"))],counter),safe="[]")
    response_lines=[("%s %s %s"%(_text(response.get("httpVersion"),20) or "HTTP/1.1",_text(status,8),_text(response.get("statusText"),80))).strip()]+_header_lines(response.get("headers"),counter)
    response_body=_body_text(response.get("content"),_dict(response.get("content")).get("mimeType"),counter)
    content="\n".join(request_lines)+"\n\n"+body+("\n\n" if body else "\n")+"\n".join(response_lines)+"\n\n"+response_body
    content,count=_redact_all(content)
    title=_text("%s %s (%s)"%(method,url,_text(status,8) or "no response"),200)
    started=_text(entry.get("startedDateTime"),40)
    return {"title":title,"content":content,"redacted":counter.count+count,"started_at":started,"source":"har"}
def parse(text,collector,options=None):
    data=_common.load_json(text,"HAR file")
    log=_dict(_dict(data).get("log"))
    entries=_list(log.get("entries"))
    if not log or not isinstance(log.get("entries"),list):raise ValueError("This is not a HAR file (no log.entries).")
    applications=_common.Applications()
    endpoints=Endpoints()
    evidence=[];warnings=[];skipped=0
    for entry in entries[:ENTRIES_MAX]:
        entry=_dict(entry);request=_dict(entry.get("request"));response=_dict(entry.get("response"))
        counter=_Counter()
        url=mask_url(request.get("url"),counter)
        host,parts=_common.url_host(collector,url,applications.cache)
        if host is None:
            skipped+=1;continue
        status=response.get("status") if isinstance(response.get("status"),int) and not isinstance(response.get("status"),bool) and response.get("status")>0 else None
        applications.add(host,parts,_common.full_url(parts,url.split("?",1)[0]),status)
        endpoints.add(parts["base"],request.get("method"),url,status)
        if len(evidence)<EVIDENCE_MAX:evidence.append(_entry_evidence(entry,request,response,url,counter))
    records=applications.items()
    for record in records:
        lines=endpoints.lines(record["match"]["urls"])
        if lines:record["fields"]["api_endpoints"]=lines
    if len(entries)>ENTRIES_MAX:warnings.append({"path":"har","value":"%d entries"%(len(entries)-ENTRIES_MAX),"reason":"More requests than LOYA takes from one HAR file: the rest was skipped"})
    if len(entries)>EVIDENCE_MAX:warnings.append({"path":"har.evidence","value":"%d requests"%EVIDENCE_MAX,"reason":"Only the first requests become evidence items"})
    if skipped:warnings.append({"path":"har","value":"%d requests"%skipped,"reason":"Requests without an http or https URL were skipped"})
    if not entries:warnings.append({"path":"har","value":"","reason":"The HAR file holds no requests"})
    out=_common.extras({"applications":records},None,warnings)
    out["evidence"]=evidence
    return out
