import re
from Cores.Services.parsers import common as _common
FORMAT="zap"
LABEL="OWASP ZAP report (XML or JSON)"
RISKS={"0":"info","1":"low","2":"medium","3":"high"}
URIS_MAX=200
_JSON_RX=re.compile(r"\"@programName\"\s*:\s*\"(?:OWASP )?ZAP\"")
_JSON_OLD_RX=re.compile(r"\"@generated\"\s*:")
_SITE_RX=re.compile(r"\"site\"\s*:\s*[\[{]")
def looks_like(head):
    if _common.is_json(head):return bool(_JSON_RX.search(head)) or bool(_JSON_OLD_RX.search(head) and _SITE_RX.search(head) and "\"alerts\"" in head)
    return _common.xml_root(head)[0]=="OWASPZAPReport"
def _site(collector,name,hostname,port,ssl):
    scan=_common.scan()
    parts=_common.url_parts(name)
    if not parts:
        hostname=_common.plain(hostname,255)
        scheme="https" if str(ssl).lower()=="true" else "http"
        parts=_common.url_parts("%s://%s%s"%(scheme,"[%s]"%hostname if ":" in hostname else hostname,(":%s"%port) if str(port).isdigit() else ""))
    if not parts:return None,None
    return _common.url_host(collector,parts["base"])
def _alert(collector,applications,host,parts,alert):
    uris=[]
    for raw in alert["uris"][:URIS_MAX]:
        url=_common.full_url(parts,raw)
        if url:
            applications.add(host,parts,url)
            if url not in uris:uris.append(url)
    severity=RISKS.get(_common.plain(alert["riskcode"],4),"")
    if not severity or severity=="info":return
    plugin=_common.plain(alert["pluginid"],40)
    cwe=_common.plain(alert["cweid"],20)
    reference=", ".join(part for part in (("ZAP plugin %s"%plugin) if plugin else "ZAP",("CWE-%s"%cwe) if cwe.isdigit() and cwe!="0" and cwe!="-1" else "") if part)
    description=_common.join_text(alert["desc"],("Seen at %d URLs"%len(uris)) if len(uris)>1 else "")
    collector.add_finding(host,_common.finding(alert["name"] or "ZAP alert",severity,FORMAT,description,alert["solution"],_common.cves_in(alert["name"],alert["reference"]),reference,uris[0] if uris else parts["base"],plugin))
def _json_alert(raw):
    instances=_common.as_list(raw.get("instances"))
    return {"name":_common.as_text(raw.get("alert") or raw.get("name")),"riskcode":_common.as_text(raw.get("riskcode")),"desc":_common.as_text(raw.get("desc")),"solution":_common.as_text(raw.get("solution")),"reference":_common.as_text(raw.get("reference")),"cweid":_common.as_text(raw.get("cweid")),"pluginid":_common.as_text(raw.get("pluginid")),"uris":[_common.as_text(item.get("uri"),2048) for item in instances if isinstance(item,dict) and item.get("uri")]}
def _parse_json(text,collector,applications):
    data=_common.load_json(text,"ZAP JSON report")
    reports=[item for item in _common.as_list(data) if isinstance(item,dict)]
    for report in reports:
        for site in _common.as_list(report.get("site")):
            if not isinstance(site,dict):continue
            host,parts=_site(collector,_common.as_text(site.get("@name"),2048),_common.as_text(site.get("@host"),255),_common.as_text(site.get("@port"),10),_common.as_text(site.get("@ssl"),10))
            if host is None:continue
            for raw in _common.as_list(site.get("alerts")):
                if isinstance(raw,dict):_alert(collector,applications,host,parts,_json_alert(raw))
def _xml_alert(element):return {"name":element.findtext("alert") or element.findtext("name") or "","riskcode":element.findtext("riskcode") or "","desc":element.findtext("desc") or "","solution":element.findtext("solution") or "","reference":element.findtext("reference") or "","cweid":element.findtext("cweid") or "","pluginid":element.findtext("pluginid") or "","uris":[node.text or "" for node in element.findall("instances/instance/uri")]}
def _parse_xml(text,collector,applications):
    host=parts=None
    for event,element in _common.iterate(text,"ZAP XML report"):
        if event=="start" and element.tag=="site":host,parts=_site(collector,element.get("name"),element.get("host"),element.get("port"),element.get("ssl"))
        elif event=="end" and element.tag=="alertitem":
            if host is not None:_alert(collector,applications,host,parts,_xml_alert(element))
            element.clear()
        elif event=="end" and element.tag=="site":
            host=parts=None;element.clear()
def parse(text,collector,options=None):
    if not looks_like(text[:_common.HEAD_MAX]):raise ValueError("This is not an OWASP ZAP XML or JSON report.")
    applications=_common.Applications()
    if _common.is_json(text[:_common.HEAD_MAX]):_parse_json(text,collector,applications)
    else:_parse_xml(text,collector,applications)
    return _common.extras({"applications":applications.items()})
