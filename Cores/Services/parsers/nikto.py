import re
from Cores.Services.parsers import common as _common
FORMAT="nikto"
LABEL="nikto (XML or JSON)"
TLS_PORTS=(443,8443,9443)
_JSON_VULNS_RX=re.compile(r"\"vulnerabilities\"\s*:\s*\[")
_JSON_MSG_RX=re.compile(r"\"msg\"\s*:")
_JSON_HOST_RX=re.compile(r"\"(?:banner|OSVDB|ip)\"\s*:")
def looks_like(head):
    if _common.is_json(head):return bool(_JSON_VULNS_RX.search(head) and _JSON_MSG_RX.search(head) and _JSON_HOST_RX.search(head))
    return _common.xml_root(head)[0] in ("niktoscan","niktoscans")
def _target(collector,ip,hostname,port,banner,site):
    scan=_common.scan()
    hostname=_common.plain(hostname,255).lower()
    if not _common.hostname_ok(hostname):hostname=""
    ip=scan._ip_or_empty(ip)
    try:number=int(str(port or "").strip())
    except ValueError:number=0
    parts=_common.url_parts(_common.plain(site,2048))
    if not parts and 0<number<=65535:
        scheme="https" if number in TLS_PORTS else "http"
        name=hostname or ip
        if name:parts=_common.url_parts("%s://%s:%d"%(scheme,"[%s]"%name if ":" in name else name,number))
    host=collector.host(ip or hostname or (parts["host"] if parts else ""),hostname)
    if host is None:return None,None
    if parts:
        collector.add_url(host,parts["base"])
        number=number or parts["port"]
    if 0<number<=65535:collector.add_port(host,scan._port(number,"tcp","open",parts["scheme"] if parts else "http","",_common.plain(banner,120)))
    return host,parts
def _title(message,uri):
    text=_common.clean_line(message,400)
    uri=_common.plain(uri,300)
    for prefix in (uri+": ",uri+" : "):
        if uri and text.startswith(prefix):text=text[len(prefix):]
    text=re.sub(r"^OSVDB-\d+:\s*","",text)
    if uri and text.startswith(uri+": "):text=text[len(uri)+2:]
    return text[:200]
def _item(collector,applications,host,parts,test_id,message,uri,references,method):
    url=_common.full_url(parts,uri) if parts else ""
    if url:applications.add(host,parts,url)
    title=_title(message,uri)
    if not title:return
    references=_common.plain(references,1000)
    description=_common.join_text(_common.clean_text(message),("Path: %s %s"%(_common.plain(method,10) or "GET",_common.plain(uri,500))) if uri else "",("References: "+references) if references else "")
    collector.add_finding(host,_common.finding(title,"info",FORMAT,description,"",_common.cves_in(message,references),("nikto test %s"%_common.plain(test_id,20)) if test_id else "nikto",url,test_id))
def _parse_xml(text,collector,applications):
    host=parts=None
    for event,element in _common.iterate(text,"nikto XML report"):
        if event=="start" and element.tag=="scandetails":
            host,parts=_target(collector,element.get("targetip"),element.get("targethostname"),element.get("targetport"),element.get("targetbanner"),element.get("sitename"))
        elif event=="end" and element.tag=="item":
            if host is not None:_item(collector,applications,host,parts,element.get("id"),element.findtext("description") or "",element.findtext("uri") or "",element.findtext("references") or "",element.get("method"))
            element.clear()
        elif event=="end" and element.tag=="scandetails":
            host=parts=None;element.clear()
def _parse_json(text,collector,applications):
    data=_common.load_json(text,"nikto JSON report")
    for scan in _common.as_list(data):
        if not isinstance(scan,dict):continue
        host,parts=_target(collector,_common.as_text(scan.get("ip"),100),_common.as_text(scan.get("host"),255),_common.as_text(scan.get("port"),10),_common.as_text(scan.get("banner"),200),"")
        if host is None:continue
        for item in _common.as_list(scan.get("vulnerabilities")):
            if not isinstance(item,dict):continue
            references=_common.as_text(item.get("references"),1000) or ("OSVDB-%s"%_common.as_text(item.get("OSVDB"),20) if _common.as_text(item.get("OSVDB"),20) not in ("","0") else "")
            _item(collector,applications,host,parts,_common.as_text(item.get("id"),40),_common.as_text(item.get("msg")),_common.as_text(item.get("url"),2048),references,_common.as_text(item.get("method"),10))
def parse(text,collector,options=None):
    if not looks_like(text[:_common.HEAD_MAX]):raise ValueError("This is not nikto XML or JSON output.")
    applications=_common.Applications()
    if _common.is_json(text[:_common.HEAD_MAX]):_parse_json(text,collector,applications)
    else:_parse_xml(text,collector,applications)
    return _common.extras({"applications":applications.items()})
