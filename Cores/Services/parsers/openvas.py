import re
from Cores.Services.parsers import common as _common
FORMAT="openvas"
LABEL="OpenVAS or Greenbone XML report"
THREATS={"critical":"critical","high":"high","medium":"medium","low":"low"}
SKIPPED_THREATS=("log","debug","false positive","error")
_PORT_RX=re.compile(r"^(\d{1,5})/(tcp|udp|sctp)$",re.I)
def looks_like(head):
    name,tag=_common.xml_root(head)
    if name=="get_reports_response":return "<report" in head
    return name=="report" and ("format_id=" in tag or "<nvt oid=" in head or "<omp>" in head or "<gmp>" in head)
def _tags(raw):
    out={}
    for part in str(raw or "").split("|"):
        key,separator,value=part.partition("=")
        if separator and key.strip() and key.strip() not in out:out[key.strip()]=value
    return out
def _cves(nvt):
    found=[]
    for ref in nvt.findall("refs/ref"):
        if str(ref.get("type") or "").lower()=="cve":found.append(ref.get("id"))
    found.append(nvt.findtext("cve"))
    return _common.cves_in(*found)
def _severity(element,nvt):
    threat=_common.plain(element.findtext("threat"),40).lower()
    if threat in SKIPPED_THREATS:return ""
    score=element.findtext("severity")
    if score is None or not str(score).strip():score=nvt.findtext("cvss_base") if nvt is not None else ""
    severity=_common.severity_from_score(score)
    if not severity:severity=THREATS.get(threat,"")
    return "" if severity=="info" else severity
def _result(element,collector):
    scan=_common.scan()
    host_node=element.find("host")
    if host_node is None:return
    ip=scan._ip_or_empty(_common.plain(host_node.text,100))
    hostname=_common.plain(host_node.findtext("hostname"),255)
    host=collector.host(ip or hostname,hostname)
    if host is None:return
    port_text=_common.plain(element.findtext("port"),40)
    match=_PORT_RX.match(port_text)
    if match:collector.add_port(host,scan._port(match.group(1),match.group(2).lower(),"open"))
    nvt=element.find("nvt")
    severity=_severity(element,nvt)
    if not severity:return
    tags=_tags(nvt.findtext("tags") if nvt is not None else "")
    name=(nvt.findtext("name") if nvt is not None else "") or element.findtext("name") or "OpenVAS finding"
    oid=_common.plain(nvt.get("oid") if nvt is not None else "",80)
    solution=(nvt.findtext("solution") if nvt is not None else "") or tags.get("solution","")
    description=_common.join_text(tags.get("summary",""),tags.get("insight",""),tags.get("impact",""),("Affected: "+tags["affected"]) if tags.get("affected") else "")
    collector.add_finding(host,_common.finding(name,severity,FORMAT,description,solution,_cves(nvt) if nvt is not None else [],("OpenVAS NVT %s"%oid) if oid else "OpenVAS",port_text if match else "",oid))
def _host_details(element,collector):
    scan=_common.scan()
    ip=scan._ip_or_empty(_common.plain(element.findtext("ip"),100))
    if not ip:return
    details={}
    names=[]
    for detail in element.findall("detail"):
        name=_common.plain(detail.findtext("name"),80).lower()
        value=_common.plain(detail.findtext("value"),300)
        if not value:continue
        if name=="hostname":names.append(value)
        elif name=="best_os_txt" and "os" not in details:details["os"]=value
    host=collector.host(ip,next((name for name in names if _common.hostname_ok(name.lower())),""))
    if host is None:return
    for name in names:collector.add_name(host,name)
    if details:host["details"]=dict(host.get("details") or {},**details)
def parse(text,collector,options=None):
    if not looks_like(text[:_common.HEAD_MAX]):raise ValueError("This is not an OpenVAS or Greenbone XML report.")
    stack=[]
    for event,element in _common.iterate(text,"OpenVAS report"):
        if event=="start":
            stack.append(element.tag);continue
        stack.pop()
        parent=stack[-1] if stack else ""
        if element.tag=="result" and parent=="results":
            _result(element,collector);element.clear()
        elif element.tag=="host" and parent=="report":
            _host_details(element,collector);element.clear()
    return _common.extras()
