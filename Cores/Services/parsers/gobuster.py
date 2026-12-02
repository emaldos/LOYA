import re
from Cores.Services.parsers import common as _common
from Cores.Services.profiles.importers import recon as _recon
FORMAT="gobuster"
LABEL="gobuster (dir or dns text)"
NEED_URL="gobuster lists paths without the site. Enter the URL gobuster scanned (the -u value) and load it again."
LINES_MAX=200000
_ANSI_RX=re.compile(r"\x1b\[[0-9;]*[A-Za-z]|\r")
_DIR_RX=re.compile(r"^(\S+)\s+\(Status:\s*(\d{3})\)(?:\s+\[Size:\s*\d+\])?(?:\s+\[-->\s*(\S+?)\])?\s*$")
_DNS_RX=re.compile(r"^Found:\s+([A-Za-z0-9_.*-]+\.?)(?:\s+\[([^\]]{0,2000})\])?\s*$")
_JSON_START_RX=re.compile(r"\s*(?:\{|\[\s*[\[{\]\"\d-])")
_URL_RX=re.compile(r"^\[\+\]\s*Url:\s*(\S+)",re.I)
_NOISE_RX=re.compile(r"^(?:=+|\[[+\-!]\].*|Gobuster v.*|by OJ.*|Progress:.*|Starting gobuster.*|Finished.*|Error:.*|\d{4}/\d{2}/\d{2} .*)$",re.I)
def _lines(text):
    for line in text.splitlines()[:LINES_MAX]:
        line=_ANSI_RX.sub("",line).strip()
        if line:yield line
def looks_like(head):
    if _JSON_START_RX.match(head) or head.lstrip().startswith("<"):return False
    matched=0;other=0
    for line in list(_lines(head))[:300]:
        if _DIR_RX.match(line) or (_DNS_RX.match(line) and "Status:" not in line):matched+=1
        elif not _NOISE_RX.match(line):other+=1
    return matched>0 and (other==0 or "gobuster" in head.lower())
def _base(text,options):
    options=options if isinstance(options,dict) else {}
    for raw in (options.get("base_url"),options.get("url")):
        parts=_common.url_parts(_common.plain(raw,2048))
        if parts:return parts
    for line in _lines(text[:_common.HEAD_MAX]):
        match=_URL_RX.match(line)
        if match:
            parts=_common.url_parts(match.group(1))
            if parts:return parts
    return None
def parse(text,collector,options=None):
    if not looks_like(text[:_common.HEAD_MAX]):raise ValueError("This is not gobuster dir or dns output.")
    applications=_common.Applications()
    names=_recon.Names()
    base=_base(text,options)
    base_host=None
    pending=False
    for line in _lines(text):
        match=_DIR_RX.match(line)
        if match:
            path,status=match.group(1),match.group(2)
            if path.startswith(("http://","https://")):
                host,parts=_common.url_host(collector,path,applications.cache)
                if host is not None:applications.add(host,parts,_common.full_url(parts,path),status)
                continue
            if base is None:
                pending=True;continue
            if base_host is None:base_host,base=_common.url_host(collector,base["base"])
            if base_host is not None:applications.add(base_host,base,_common.full_url(base,path),status)
            continue
        match=_DNS_RX.match(line)
        if not match or "Status:" in line:continue
        name=names.add(match.group(1))
        for address in re.split(r"[\s,]+",match.group(2) or ""):
            if name and address:_recon._add_address(collector,address,name)
    if pending and not applications.records:raise ValueError(NEED_URL)
    out=names.extras()
    out["records"]["applications"]=applications.items()
    return _common.extras(out["records"],out["fields"],out["warnings"])
