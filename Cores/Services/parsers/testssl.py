import re
from Cores.Services.parsers import common as _common
from Cores.Services.parsers import tls as _tls
FORMAT="testssl"
LABEL="testssl.sh JSON"
SEVERITIES={"low":"low","medium":"medium","high":"high","critical":"critical"}
PROTOCOL_IDS={"sslv2":"SSLv2","sslv3":"SSLv3","tls1":"TLS 1.0","tls1_1":"TLS 1.1"}
GROUPS_MAX=5000
ENTRIES_MAX=5000
_FLAT_RX=re.compile(r"\"finding\"\s*:")
_SEVERITY_RX=re.compile(r"\"severity\"\s*:\s*\"(?:OK|INFO|LOW|MEDIUM|HIGH|CRITICAL|WARN|DEBUG|FATAL)\"")
_PRETTY_RX=re.compile(r"\"scanResult\"\s*:\s*\[")
_SUFFIX_RX=re.compile(r"\s*<(?:hostCert|cert)#(\d+)>\s*$",re.I)
def looks_like(head):
    if not _common.is_json(head):return False
    return bool(_PRETTY_RX.search(head)) or bool(_FLAT_RX.search(head) and _SEVERITY_RX.search(head) and "\"port\"" in head)
def _entry(raw):
    if not isinstance(raw,dict):return None
    entry_id=_common.as_text(raw.get("id"),120).strip()
    if not entry_id:return None
    return {"id":entry_id,"severity":_common.as_text(raw.get("severity"),20).strip().lower(),"finding":_common.as_text(raw.get("finding"),2000),"cve":_common.as_text(raw.get("cve"),2000),"cwe":_common.as_text(raw.get("cwe"),200)}
def _split_target(raw):
    text=_common.plain(raw,400)
    name,separator,address=text.partition("/")
    return (name,address) if separator else (text,"")
def _groups(data):
    groups={}
    def group(target,ip,port):
        name,address=_split_target(target)
        key=(name.lower(),_common.plain(ip,100) or address,_common.plain(port,10))
        if key not in groups and len(groups)<GROUPS_MAX:groups[key]={"name":name,"ip":key[1],"port":key[2],"entries":[],"rdns":""}
        return groups.get(key)
    items=_common.as_list(data)
    for item in items:
        if not isinstance(item,dict):continue
        results=item.get("scanResult")
        if isinstance(results,list):
            for scan in results:
                if not isinstance(scan,dict):continue
                found=group(_common.as_text(scan.get("targetHost"),300) or _common.as_text(scan.get("ip"),300),_common.as_text(scan.get("ip"),100),_common.as_text(scan.get("port"),10))
                if found is None:continue
                found["rdns"]=_common.as_text(scan.get("rDNS"),255)
                if scan.get("service"):found["entries"].append({"id":"service","severity":"info","finding":_common.as_text(scan.get("service"),40),"cve":"","cwe":""})
                for value in scan.values():
                    if not isinstance(value,list):continue
                    for raw in value[:ENTRIES_MAX]:
                        entry=_entry(raw)
                        if entry and len(found["entries"])<ENTRIES_MAX:found["entries"].append(entry)
            continue
        entry=_entry(item)
        if entry is None:continue
        found=group(_common.as_text(item.get("ip"),300),"",_common.as_text(item.get("port"),10))
        if found is not None and len(found["entries"])<ENTRIES_MAX:found["entries"].append(entry)
    return list(groups.values())
def _cert_key(entry_id):
    match=_SUFFIX_RX.search(entry_id)
    if not match:return entry_id,"1"
    return entry_id[:match.start()],match.group(1)
def _certificates(entries):
    certs={}
    for entry in entries:
        base,index=_cert_key(entry["id"])
        if base.startswith("cert_"):certs.setdefault(index,{})[base]=entry
    return certs
def _title(entry):
    name=PROTOCOL_IDS.get(entry["id"].lower())
    if name and "offered" in entry["finding"].lower() and "not offered" not in entry["finding"].lower():return _tls.protocol_title(name)
    return "TLS %s: %s"%(entry["id"],_common.clean_line(entry["finding"],150))
def _group(group,collector,certificates):
    scan=_common.scan()
    ip=scan._ip_or_empty(group["ip"])
    name=group["name"].lower().rstrip(".")
    hostname=name if _common.hostname_ok(name) else ""
    host=collector.host(ip or hostname,hostname)
    if host is None:return
    collector.add_name(host,group["rdns"])
    try:port=int(group["port"])
    except ValueError:port=0
    service=next((entry["finding"] for entry in group["entries"] if entry["id"]=="service"),"")
    if 0<port<=65535:collector.add_port(host,scan._port(port,"tcp","open",_common.plain(service,40).lower() or "ssl"))
    matched="%d/tcp"%port if 0<port<=65535 else ""
    label="%s:%s"%(hostname or ip,port) if port else (hostname or ip)
    weak=False;expired=False;self_signed=False
    for entry in group["entries"]:
        severity=SEVERITIES.get(entry["severity"])
        lower=entry["finding"].lower()
        if entry["id"].startswith("cert_expirationStatus") and "expired" in lower:expired=True
        if entry["id"].startswith("cert_chain_of_trust") and "self signed" in lower.replace("-"," "):self_signed=True
        if not severity:continue
        if not entry["id"].startswith("cert"):weak=True
        cves=_common.cves_in(entry["cve"])
        reference="testssl.sh check %s"%entry["id"]+((", "+entry["cwe"]) if entry["cwe"] else "")
        description="testssl.sh reported on %s: %s"%(label,entry["finding"])
        collector.add_finding(host,_common.finding(_title(entry),severity,FORMAT,description,"",cves,reference,matched,entry["id"]))
    status=_tls.status_of(expired,self_signed,weak)
    for fields in _certificates(group["entries"]).values():
        def value(key):return fields[key]["finding"] if key in fields else ""
        certificates.add(host,value("cert_commonName"),re.split(r"[\s,]+",value("cert_subjectAltName")),value("cert_caIssuers"),value("cert_serialNumber"),_tls.date_of(value("cert_notBefore")),_tls.date_of(value("cert_notAfter")),value("cert_fingerprintSHA256"),status)
def parse(text,collector,options=None):
    if not looks_like(text[:_common.HEAD_MAX]):raise ValueError("This is not testssl.sh JSON output (--json or --json-pretty).")
    data=_common.load_json(text,"testssl.sh JSON")
    certificates=_common.Certificates()
    for group in _groups(data):_group(group,collector,certificates)
    return _common.extras({"certificates":certificates.items()})
