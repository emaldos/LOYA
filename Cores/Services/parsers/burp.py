from Cores.Services.parsers import common as _common
FORMAT="burp"
LABEL="Burp Suite issues XML"
SEVERITIES={"high":"high","medium":"medium","low":"low","information":"info","info":"info"}
def looks_like(head):
    name,tag=_common.xml_root(head)
    return name=="issues" and "burpVersion" in tag
def _issue(element,collector,applications):
    host_node=element.find("host")
    if host_node is None:return
    scan=_common.scan()
    parts=_common.url_parts(_common.plain(host_node.text,2048))
    if not parts:return
    ip=scan._ip_or_empty(host_node.get("ip"))
    hostname="" if scan._ip_or_empty(parts["host"]) else parts["host"]
    host=collector.host(ip or parts["host"],hostname)
    if host is None:return
    collector.add_url(host,parts["base"])
    collector.add_port(host,scan._port(parts["port"],"tcp","open",parts["scheme"]))
    url=_common.full_url(parts,element.findtext("path"))
    applications.add(host,parts,url)
    severity=SEVERITIES.get(_common.plain(element.findtext("severity"),40).lower(),"")
    if not severity or severity=="info":return
    name=element.findtext("name") or "Burp issue"
    issue_type=_common.plain(element.findtext("type"),40)
    confidence=_common.plain(element.findtext("confidence"),40)
    location=_common.clean_line(element.findtext("location"),300)
    detail=element.findtext("issueDetail") or ""
    description=_common.join_text(element.findtext("issueBackground") or "",detail,("Location: "+location) if location else "",("Confidence: "+confidence) if confidence else "")
    solution=_common.join_text(element.findtext("remediationBackground") or "",element.findtext("remediationDetail") or "")
    cves=_common.cves_in(name,detail,element.findtext("references"),element.findtext("vulnerabilityClassifications"))
    collector.add_finding(host,_common.finding(name,severity,FORMAT,description,solution,cves,("Burp issue type %s"%issue_type) if issue_type else "Burp Suite",url,issue_type))
def parse(text,collector,options=None):
    if not looks_like(text[:_common.HEAD_MAX]):raise ValueError("This is not a Burp Suite issues XML export.")
    applications=_common.Applications()
    for event,element in _common.iterate(text,"Burp issues export"):
        if event=="end" and element.tag=="issue":
            _issue(element,collector,applications);element.clear()
        elif event=="end" and element.tag=="requestresponse":element.clear()
    return _common.extras({"applications":applications.items()})
