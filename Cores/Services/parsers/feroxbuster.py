import json,re
from Cores.Services.parsers import common as _common
FORMAT="feroxbuster"
LABEL="feroxbuster (text or JSON)"
LINES_MAX=200000
_ANSI_RX=re.compile(r"\x1b\[[0-9;]*[A-Za-z]|\r")
_TEXT_RX=re.compile(r"^(\d{3})\s+(GET|POST|PUT|HEAD|OPTIONS|PATCH|DELETE|TRACE|CONNECT)\s+(?:-|\d+)l\s+(?:-|\d+)w\s+(?:-|\d+)c\s+(https?://\S+)",re.I)
_JSON_TYPE_RX=re.compile(r"\"type\"\s*:\s*\"(?:response|configuration|statistics)\"")
_JSON_KEYS_RX=re.compile(r"\"(?:original_url|wildcard|scan_type|extension)\"\s*:")
def looks_like(head):
    if _common.is_json(head):return bool(_JSON_TYPE_RX.search(head) and _JSON_KEYS_RX.search(head))
    if head.lstrip().startswith("<"):return False
    return any(_TEXT_RX.match(_ANSI_RX.sub("",line).strip()) for line in head.splitlines()[:300])
def _add(collector,applications,url,status):
    host,parts=_common.url_host(collector,url,applications.cache)
    if host is not None:applications.add(host,parts,_common.full_url(parts,url),status)
def parse(text,collector,options=None):
    if not looks_like(text[:_common.HEAD_MAX]):raise ValueError("This is not feroxbuster text or JSON output.")
    applications=_common.Applications()
    if _common.is_json(text[:_common.HEAD_MAX]):
        for line in text.splitlines()[:LINES_MAX]:
            line=line.strip()
            if not line.startswith("{"):continue
            try:item=json.loads(line)
            except (ValueError,RecursionError):continue
            if not isinstance(item,dict) or item.get("type")!="response":continue
            status=item.get("status")
            _add(collector,applications,_common.as_text(item.get("url"),2048),status if isinstance(status,int) else None)
    else:
        for line in text.splitlines()[:LINES_MAX]:
            match=_TEXT_RX.match(_ANSI_RX.sub("",line).strip())
            if match:_add(collector,applications,match.group(3),match.group(1))
    return _common.extras({"applications":applications.items()})
