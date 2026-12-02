import re
from Cores.Services.parsers import common as _common
from Cores.Services.parsers import tls as _tls
FORMAT="sslscan"
LABEL="sslscan XML"
REFERENCE="sslscan"
_SAN_RX=re.compile(r"\s*(?:DNS:)?([^,\s]+)")
def looks_like(head):
    name,tag=_common.xml_root(head)
    return name=="document" and ("SSLScan" in tag or "sslscan" in tag.lower() or "<ssltest" in head)
def _flag(value):return str(value or "").strip().lower() in ("1","true","yes")
def _certificate(element):
    if element is None:return None
    pk=element.find("pk")
    return {"subject":_common.plain(element.findtext("subject"),300),"altnames":_common.plain(element.findtext("altnames"),20000),"issuer":_common.plain(element.findtext("issuer"),300),"self_signed":_flag(element.findtext("self-signed")),"expired":_flag(element.findtext("expired")),"not_before":element.findtext("not-valid-before") or "","not_after":element.findtext("not-valid-after") or "","bits":pk.get("bits") if pk is not None else "","key_type":pk.get("type") if pk is not None else "","signature":_common.plain(element.findtext("signature-algorithm"),80)}
def _common_name(subject):
    match=re.search(r"CN\s*=\s*([^,/]+)",subject)
    return _common.plain(match.group(1) if match else subject,300)
def _ssltest(element,collector,certificates):
    scan=_common.scan()
    name=_common.plain(element.get("host"),255).lower().rstrip(".")
    sni=_common.plain(element.get("sniname"),255).lower().rstrip(".")
    ip=scan._ip_or_empty(name)
    hostname=name if _common.hostname_ok(name) else (sni if _common.hostname_ok(sni) else "")
    host=collector.host(ip or hostname,hostname)
    if host is None:return
    try:port=int(str(element.get("port") or "443").strip())
    except ValueError:port=443
    if not 0<port<=65535:port=443
    collector.add_port(host,scan._port(port,"tcp","open","ssl"))
    matched="%d/tcp"%port
    label="%s:%d"%(hostname or ip,port)
    offered=[]
    for protocol in element.findall("protocol"):
        protocol_name=_tls.protocol_name(protocol.get("type"),protocol.get("version"))
        if protocol_name and _flag(protocol.get("enabled")) and protocol_name not in offered:offered.append(protocol_name)
    weak=[]
    for cipher in element.findall("cipher"):
        protocol_name=_tls.protocol_name(cipher.get("sslversion"))
        if protocol_name and protocol_name not in offered:offered.append(protocol_name)
        cipher_name=_common.plain(cipher.get("cipher"),120)
        if cipher_name and _tls.is_weak_cipher(cipher_name,cipher.get("strength"),cipher.get("bits")):
            line="%s %s (%s bits)"%(_common.plain(cipher.get("sslversion"),20),cipher_name,_common.plain(cipher.get("bits"),6))
            if line not in weak:weak.append(line)
    findings=[]
    for protocol_name in offered:
        if protocol_name in _tls.OLD_PROTOCOLS:findings.append(_tls.protocol_finding(protocol_name,FORMAT,label,matched,REFERENCE))
    if weak:findings.append(_tls.cipher_finding(weak,FORMAT,label,matched,REFERENCE))
    if any(_flag(node.get("vulnerable")) for node in element.findall("heartbleed")):findings.append(_common.finding("Heartbleed (OpenSSL heartbeat read overrun)","critical",FORMAT,"%s leaks process memory through the TLS heartbeat extension."%label,"Update OpenSSL and replace the keys and certificates of the server.",["CVE-2014-0160"],REFERENCE,matched))
    renegotiation=element.find("renegotiation")
    if renegotiation is not None and _flag(renegotiation.get("supported")) and not _flag(renegotiation.get("secure")):findings.append(_common.finding("Insecure TLS renegotiation","medium",FORMAT,"%s allows client initiated renegotiation without the secure renegotiation extension."%label,"Turn on secure renegotiation (RFC 5746) or turn off renegotiation.",["CVE-2009-3555"],REFERENCE,matched))
    compression=element.find("compression")
    if compression is not None and _flag(compression.get("supported")):findings.append(_common.finding("TLS compression enabled (CRIME)","medium",FORMAT,"%s compresses TLS records, which leaks secrets through the CRIME attack."%label,"Turn off TLS compression.",["CVE-2012-4929"],REFERENCE,matched))
    nodes=element.findall("certificates/certificate")+element.findall("certificate")
    certificate=next((found for found in (_certificate(node) for node in nodes) if found and (found["subject"] or found["altnames"])),None)
    if certificate:findings.extend(_tls.certificate_findings(FORMAT,label,matched,REFERENCE,certificate["self_signed"],certificate["expired"],certificate["bits"],certificate["key_type"],certificate["signature"]))
    for found in findings:collector.add_finding(host,found)
    if certificate:
        names=[match.group(1) for match in _SAN_RX.finditer(certificate["altnames"])]
        weak_config=any(found["name"]!="Self-signed TLS certificate" and found["name"]!="Expired TLS certificate" for found in findings)
        certificates.add(host,_common_name(certificate["subject"]),names,certificate["issuer"],"",_tls.date_of(certificate["not_before"]),_tls.date_of(certificate["not_after"]),"",_tls.status_of(certificate["expired"],certificate["self_signed"],weak_config))
def parse(text,collector,options=None):
    if not looks_like(text[:_common.HEAD_MAX]):raise ValueError("This is not sslscan XML output (--xml).")
    certificates=_common.Certificates()
    for event,element in _common.iterate(text,"sslscan XML"):
        if event=="end" and element.tag=="ssltest":
            _ssltest(element,collector,certificates);element.clear()
    return _common.extras({"certificates":certificates.items()})
