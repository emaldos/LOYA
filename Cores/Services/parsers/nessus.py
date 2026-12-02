import io,re
import xml.etree.ElementTree as ElementTree
from defusedxml import DefusedXmlException
from defusedxml import ElementTree as SafeElementTree
from Cores import html_guard as _html_guard
FORMAT="nessus"
LABEL="Nessus (.nessus v2)"
SEVERITIES={0:"info",1:"low",2:"medium",3:"high",4:"critical"}
TEXT_MAX=4000
CVES_MAX=50
MARKER="<NessusClientData_v2"
_CVE_RX=re.compile(r"^CVE-\d{4}-\d{4,7}$",re.I)
_TAG_RX=re.compile(r"<[^>]{0,500}>")
def _scan():
    from Cores.Services import scan_import
    return scan_import
def looks_like(head):return MARKER in head
def clean_text(value,limit=TEXT_MAX):
    text=_html_guard.defuse_markup_declarations(str(value if value is not None else "").replace("\x00"," "))
    text=_TAG_RX.sub(" ",text)
    lines=[" ".join(line.split()) for line in text.replace("\r\n","\n").split("\n")]
    out=[];blank=False
    for line in lines:
        if not line:
            blank=bool(out);continue
        if blank:out.append("")
        out.append(line);blank=False
    return "\n".join(out)[:limit]
def _severity(raw):
    try:return SEVERITIES.get(int(str(raw or "0").strip()),"info")
    except ValueError:return "info"
def _properties(element):
    out={}
    for tag in element.findall("HostProperties/tag"):
        name=str(tag.get("name") or "")
        if name and name not in out:out[name]=" ".join(str(tag.text or "").split())[:300]
    return out
def _cves(item):
    found=[]
    for node in item.findall("cve"):
        value=str(node.text or "").strip().upper()
        if _CVE_RX.match(value) and value not in found:found.append(value)
        if len(found)>=CVES_MAX:break
    return found
def _finding(item,severity):
    plugin=" ".join(str(item.get("pluginID") or "").split())[:20]
    name=clean_text(item.get("pluginName") or item.findtext("plugin_name") or "Nessus finding",200).replace("\n"," ")
    description=clean_text(item.findtext("description") or item.findtext("synopsis") or "")
    return {"name":name,"severity":severity,"template":plugin,"matched":"","tool":FORMAT,"description":description,"solution":clean_text(item.findtext("solution") or ""),"cves":_cves(item),"reference":("Nessus plugin %s"%plugin) if plugin else "Nessus"}
def _host(element,collector):
    scan=_scan()
    properties=_properties(element)
    name=" ".join(str(element.get("name") or "").split())[:255]
    ip=scan._ip_or_empty(properties.get("host-ip")) or scan._ip_or_empty(name)
    hostname=properties.get("host-fqdn") or properties.get("hostname") or ("" if scan._ip_or_empty(name) else name)
    host=collector.host(ip or hostname,hostname)
    if host is None:return
    collector.add_name(host,properties.get("netbios-name"))
    details={}
    if properties.get("operating-system"):details["os"]=properties["operating-system"].split("\n")[0][:300]
    mac=properties.get("mac-address","").split()
    if mac:details["mac"]=mac[0][:40]
    if details:host["details"]=dict(host.get("details") or {},**details)
    for item in element.findall("ReportItem"):
        try:port=int(str(item.get("port") or "0").strip())
        except ValueError:port=0
        if 0<port<=65535:collector.add_port(host,scan._port(port,str(item.get("protocol") or "tcp").lower(),"open",str(item.get("svc_name") or "").rstrip("?")))
        severity=_severity(item.get("severity"))
        if severity=="info":continue
        finding=_finding(item,severity)
        if port:finding["matched"]="%s/%s"%(port,str(item.get("protocol") or "tcp").lower())
        collector.add_finding(host,finding)
def parse(text,collector,options=None):
    if MARKER not in text[:200000]:raise ValueError("This is not a Nessus v2 report (.nessus).")
    seen_root=False
    try:
        for event,element in SafeElementTree.iterparse(io.BytesIO(text.encode("utf-8","replace")),events=("start","end"),forbid_dtd=True,forbid_entities=True,forbid_external=True):
            if event=="start":
                if not seen_root:
                    if element.tag!="NessusClientData_v2":raise ValueError("This is not a Nessus v2 report (.nessus).")
                    seen_root=True
                continue
            if element.tag=="ReportHost":
                _host(element,collector)
                element.clear()
    except DefusedXmlException:raise ValueError("The XML declares a DTD or an entity, so it was refused.") from None
    except (ElementTree.ParseError,LookupError) as error:raise ValueError("The Nessus report could not be read (%s). Was the file cut short?"%error) from None
    return {"records":{},"fields":{},"warnings":[]}
