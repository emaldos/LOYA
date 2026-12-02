import re
from Cores.Services.profiles.importers import nmap_xml as _nmap_xml
from Cores.Services.parsers import common as _common
from Cores.Services.parsers import tls as _tls
SCRIPTS=("vulners","ssl-enum-ciphers")
VULNERS_REFERENCE="nmap vulners script"
CIPHERS_REFERENCE="nmap ssl-enum-ciphers script"
LISTED_MAX=25
ENTRIES_MAX=2000
GRADES=("A","B","C","D","E","F")
_VULNERS_LINE_RX=re.compile(r"^\s*([A-Za-z0-9_:.\-]{3,120})\s+(\d{1,2}(?:\.\d)?)\s+(?:https?://\S+)?\s*(\*EXPLOIT\*)?\s*$")
_CPE_LINE_RX=re.compile(r"^\s*(cpe:/\S+):\s*$")
def wanted(text):return any(('id="%s"'%name) in text or ("id='%s'"%name) in text for name in SCRIPTS)
def _float(value):
    try:return float(str(value or "").strip())
    except ValueError:return -1.0
def _vulners_entries(script):
    groups={}
    for table in script.findall("table"):
        cpe=_common.plain(table.get("key"),200)
        rows=groups.setdefault(cpe,[])
        for row in table.findall("table"):
            values={child.get("key"):_common.plain(child.text,120) for child in row.findall("elem") if child.get("key")}
            if values.get("id") and len(rows)<ENTRIES_MAX:rows.append({"id":values["id"],"cvss":_float(values.get("cvss")),"type":values.get("type","").lower(),"exploit":values.get("is_exploit","").lower()=="true"})
    if groups:return groups
    cpe=""
    for line in str(script.get("output") or "").splitlines()[:ENTRIES_MAX*2]:
        match=_CPE_LINE_RX.match(line)
        if match:
            cpe=_common.plain(match.group(1),200);groups.setdefault(cpe,[]);continue
        match=_VULNERS_LINE_RX.match(line)
        if match and cpe and len(groups[cpe])<ENTRIES_MAX:groups[cpe].append({"id":match.group(1),"cvss":_float(match.group(2)),"type":"cve" if match.group(1).upper().startswith("CVE-") else "","exploit":bool(match.group(3))})
    return groups
def _product(cpe,port):
    parts=[part for part in cpe.split(":")[2:] if part]
    if len(parts)>=2:return " ".join(parts[1:3])
    service=port.find("service")
    if service is not None:return _common.plain(" ".join(part for part in (service.get("product"),service.get("version")) if part),120)
    return cpe or "the service"
def _vulners(script,port,matched,label,collector,host):
    for cpe,rows in _vulners_entries(script).items():
        if not rows:continue
        rows.sort(key=lambda row:-row["cvss"])
        top=rows[0]["cvss"]
        severity=_common.severity_from_score(top)
        if severity in ("","info"):continue
        product=_product(cpe,port)
        cves=_common.cves_in(*[row["id"] for row in rows if row["type"] in ("cve","") ])
        exploits=sum(1 for row in rows if row["exploit"])
        listed="\n".join("%s CVSS %s%s"%(row["id"],row["cvss"] if row["cvss"]>=0 else "?"," (public exploit)" if row["exploit"] else "") for row in rows[:LISTED_MAX])
        description=_common.join_text("vulners lists %d known vulnerabilities for %s on %s (%s), highest CVSS %s, %d with a public exploit."%(len(rows),product,label,cpe,top,exploits),listed)
        collector.add_finding(host,_common.finding("Known vulnerabilities in %s"%product,severity,"nmap",description,"Update %s to a release that fixes the listed CVE ids."%product,cves,VULNERS_REFERENCE,matched,cpe))
def _ciphers(script,matched,label,collector,host):
    offered=[];weak=[];notes=[];worst_grade="A"
    for table in script.findall("table"):
        protocol=_tls.protocol_name(table.get("key"))
        if not protocol:continue
        if protocol not in offered:offered.append(protocol)
        for cipher in table.findall("table[@key='ciphers']/table"):
            values={child.get("key"):_common.plain(child.text,120) for child in cipher.findall("elem") if child.get("key")}
            name=values.get("name","");grade=values.get("strength","").upper()[:1]
            if grade in GRADES and GRADES.index(grade)>GRADES.index(worst_grade):worst_grade=grade
            if name and (grade in ("C","D","E","F") or _tls.is_weak_cipher(name)):
                line="%s %s (grade %s)"%(table.get("key"),name,grade or "?")
                if line not in weak:weak.append(line)
        for warning in table.findall("table[@key='warnings']/elem"):
            text=_common.plain(warning.text,200)
            if text and text not in notes:notes.append(text)
    least=_common.plain(script.findtext("elem[@key='least strength']"),4).upper()[:1]
    if least in GRADES and GRADES.index(least)>GRADES.index(worst_grade):worst_grade=least
    findings=[_tls.protocol_finding(protocol,"nmap",label,matched,CIPHERS_REFERENCE) for protocol in offered if protocol in _tls.OLD_PROTOCOLS]
    if weak:findings.append(_tls.cipher_finding(weak,"nmap",label,matched,CIPHERS_REFERENCE,"high" if worst_grade=="F" else "medium",["Least strength: %s"%worst_grade]+notes))
    for found in findings:collector.add_finding(host,found)
    return bool(findings) or worst_grade!="A"
def _mark_certificates(host,port_number):
    for found in (host.get("details") or {}).get("certificates") or []:
        if found.get("port")==port_number and not found.get("configuration_status"):found["configuration_status"]="Weak"
def extend(text,collector):
    if not wanted(text):return _common.extras()
    root=_nmap_xml.parse_root(text)
    scan=_common.scan()
    for element in root.iter("host"):
        ip="";fallback=""
        for address in element.findall("address"):
            kind=address.get("addrtype");value=_nmap_xml.clean(address.get("addr"),100)
            if kind in ("ipv4","ipv6") and not ip:ip=value
            elif kind!="mac" and not fallback:fallback=value
        names=[name for name in (_nmap_xml.clean(node.get("name"),255) for node in element.findall("hostnames/hostname")) if scan._clean_hostname(name)]
        host=collector.host(ip or fallback,names[0] if names else "")
        if host is None:continue
        for port in element.findall("ports/port"):
            scripts=[script for script in port.findall("script") if script.get("id") in SCRIPTS]
            if not scripts:continue
            try:number=int(str(port.get("portid") or "").strip())
            except ValueError:continue
            protocol=_nmap_xml.clean(port.get("protocol"),12).lower() or "tcp"
            matched="%d/%s"%(number,protocol)
            label="%s:%d"%(host["hostname"] or host["ip"],number)
            for script in scripts:
                if script.get("id")=="vulners":_vulners(script,port,matched,label,collector,host)
                elif _ciphers(script,matched,label,collector,host):_mark_certificates(host,number)
    return _common.extras()
