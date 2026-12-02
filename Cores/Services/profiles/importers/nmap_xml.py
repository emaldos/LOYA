import re
import xml.etree.ElementTree as ElementTree
from defusedxml import DefusedXmlException
from defusedxml import ElementTree as SafeElementTree
HOSTS_MAX=5000
PORTS_MAX=50000
NAMES_MAX=500
CPES_MAX=100
CERTIFICATES_MAX=50
RANGES_MAX=2000
NAME_SHORT={"commonName":"CN","organizationName":"O","organizationalUnitName":"OU","countryName":"C","stateOrProvinceName":"ST","localityName":"L"}
_DATE_RX=re.compile(r"(\d{4}-\d{2}-\d{2})")
_SAN_RX=re.compile(r"DNS:\s*([^,\s]+)")
_SHA256_RX=re.compile(r"SHA-?256:\s*((?:[0-9a-fA-F]{2}[\s:]?){31}[0-9a-fA-F]{2})")
_FINGERPRINT_RX=re.compile(r"^[0-9a-f]{64}$")
def clean(value,limit=300):return " ".join(str(value if value is not None else "").replace("\x00"," ").replace("\\x00"," ").split())[:limit]
def parse_root(text):
    start=min([index for index in (text.find("<?xml"),text.find("<nmaprun")) if index>=0],default=-1)
    if start<0:raise ValueError("This is not nmap XML output.")
    end=text.rfind("</nmaprun>")
    body=text[start:end+len("</nmaprun>")] if end>start else text[start:]
    try:root=SafeElementTree.fromstring(body.encode("utf-8","replace"),forbid_dtd=False,forbid_entities=True,forbid_external=True)
    except DefusedXmlException:raise ValueError("The XML declares an entity, so it was refused.") from None
    except (ElementTree.ParseError,LookupError,ValueError) as error:raise ValueError("The nmap XML could not be read (%s). Was the scan cut short?"%error) from None
    if root.tag!="nmaprun":raise ValueError("This is not nmap XML output.")
    return root
def _unique(items,limit):
    out=[]
    for item in items:
        if item and item not in out:out.append(item)
        if len(out)>=limit:break
    return out
def _ranges(services):
    out=[]
    for part in str(services or "").split(","):
        part=part.strip().split(":")[-1]
        match=re.fullmatch(r"(\d{1,5})(?:-(\d{1,5}))?",part)
        if not match:continue
        low=int(match.group(1));high=int(match.group(2) or low)
        if low<=high<=65535:out.append([low,high])
        if len(out)>=RANGES_MAX:break
    return out
def scanned_ranges(root):
    out={}
    for info in root.findall("scaninfo"):
        protocol=clean(info.get("protocol"),12).lower()
        if protocol in ("tcp","udp","sctp"):out.setdefault(protocol,[]).extend(_ranges(info.get("services")))
    return out
def _name_text(table):
    if table is None:return ""
    parts=[]
    for child in table.findall("elem"):
        key=child.get("key") or "";value=clean(child.text,200)
        if key and value:parts.append("%s=%s"%(NAME_SHORT.get(key,key),value))
    return ", ".join(parts)[:300]
def _date(value):
    match=_DATE_RX.search(str(value or ""))
    return match.group(1) if match else ""
def _output_line(output,label):
    match=re.search(r"^[\s|_]*%s:[ \t]*(.+)$"%re.escape(label),output,re.M)
    return clean(match.group(1),300) if match else ""
def _fingerprint(value):
    text=re.sub(r"[\s:]","",str(value or "")).lower()
    return text if _FINGERPRINT_RX.match(text) else ""
def certificate(script):
    output=str(script.get("output") or "")
    subject=script.find("table[@key='subject']")
    issuer=script.find("table[@key='issuer']")
    validity=script.find("table[@key='validity']")
    common_name=clean(subject.findtext("elem[@key='commonName']") if subject is not None else "",300)
    if not common_name:
        match=re.search(r"Subject:\s*commonName=([^/\n]+)",output)
        common_name=clean(match.group(1),300) if match else ""
    names=[]
    for extension in script.findall("table[@key='extensions']/table"):
        if "Subject Alternative Name" in str(extension.findtext("elem[@key='name']") or ""):names.extend(_SAN_RX.findall(str(extension.findtext("elem[@key='value']") or "")))
    if not names:names=_SAN_RX.findall(_output_line(output,"Subject Alternative Name"))
    names=_unique([clean(name,253).lower().rstrip(".") for name in names],NAMES_MAX)
    issuer_text=_name_text(issuer) or _output_line(output,"Issuer").replace("/",", ")
    valid_from=_date(validity.findtext("elem[@key='notBefore']") if validity is not None else "") or _date(_output_line(output,"Not valid before"))
    valid_until=_date(validity.findtext("elem[@key='notAfter']") if validity is not None else "") or _date(_output_line(output,"Not valid after"))
    fingerprint=_fingerprint(script.findtext("elem[@key='sha256']"))
    if not fingerprint:
        match=_SHA256_RX.search(output)
        fingerprint=_fingerprint(match.group(1)) if match else ""
    if not common_name and names:common_name=names[0]
    if not common_name and not fingerprint:return None
    return {"common_name":common_name or fingerprint,"names":names,"issuer":issuer_text[:300],"valid_from":valid_from,"valid_until":valid_until,"sha256":fingerprint}
def smb_details(script):
    output=str(script.get("output") or "")
    values={child.get("key"):clean(child.text,200) for child in script.findall("elem") if child.get("key")}
    def pick(key,*labels):
        if values.get(key):return values[key]
        return next((found for found in (_output_line(output,label) for label in labels) if found),"")
    return {"os":pick("os","OS"),"netbios_name":pick("server","NetBIOS computer name","Computer name"),"netbios_domain":pick("domain","NetBIOS domain name","Workgroup"),"domain":pick("domain_dns","Domain name"),"forest":pick("forest_dns","Forest name"),"fqdn":pick("fqdn","FQDN")}
def _os(element):
    found=element.find("os")
    if found is None:return "","",[]
    best=None;best_accuracy=-1
    for match in found.findall("osmatch"):
        try:accuracy=int(match.get("accuracy") or 0)
        except ValueError:accuracy=0
        if accuracy>best_accuracy:best,best_accuracy=match,accuracy
    if best is None:return "","",[]
    osclass=best.find("osclass")
    version=clean(osclass.get("osgen"),120) if osclass is not None else ""
    cpes=[clean(cpe.text,200) for item in best.findall("osclass") for cpe in item.findall("cpe")]
    return clean(best.get("name"),300),version,cpes
def _port(element):
    state=element.find("state")
    service=element.find("service")
    def attribute(name,limit):return clean(service.get(name),limit) if service is not None else ""
    try:number=int(str(element.get("portid") or "").strip())
    except ValueError:return None
    if not 0<=number<=65535:return None
    version=" ".join(part for part in (attribute("version",200),attribute("extrainfo",200)) if part)
    cpes=[clean(cpe.text,200) for cpe in service.findall("cpe")] if service is not None else []
    certificates=[]
    for script in element.findall("script"):
        if script.get("id")=="ssl-cert":
            found=certificate(script)
            if found:certificates.append(found)
    return {"port":number,"proto":clean(element.get("protocol"),12).lower(),"state":clean(state.get("state") if state is not None else "",24).lower(),"service":attribute("name",120),"product":attribute("product",120),"version":version[:300],"cpes":cpes,"certificates":certificates}
def _host(element,budget):
    ip="";fallback="";mac="";vendor=""
    for address in element.findall("address"):
        kind=address.get("addrtype");value=clean(address.get("addr"),100)
        if kind in ("ipv4","ipv6") and not ip:ip=value
        elif kind=="mac" and not mac:mac,vendor=value,clean(address.get("vendor"),120)
        elif not fallback:fallback=value
    names=_unique([clean(name.get("name"),255) for name in element.findall("hostnames/hostname")],NAMES_MAX)
    status=element.find("status")
    os_name,os_version,cpes=_os(element)
    ports=[];certificates=[]
    for port in element.findall("ports/port"):
        if budget[0]>=PORTS_MAX:break
        row=_port(port)
        if row is None:continue
        ports.append(row);budget[0]+=1
        cpes.extend(row["cpes"])
        for found in row.pop("certificates"):
            if len(certificates)<CERTIFICATES_MAX:certificates.append(dict(found,port=row["port"]))
    smb={}
    for script in element.findall("hostscript/script"):
        if script.get("id")=="smb-os-discovery":smb=smb_details(script)
    return {"ip":ip or fallback,"hostnames":names,"state":clean(status.get("state") if status is not None else "up",24).lower() or "up","mac":mac,"mac_vendor":vendor,"os":os_name,"os_version":os_version,"cpes":_unique(cpes,CPES_MAX),"ports":ports,"certificates":certificates,"smb":smb}
def parse(text):
    root=parse_root(text)
    hosts=[];budget=[0]
    for element in root.iter("host"):
        hosts.append(_host(element,budget))
        if len(hosts)>=HOSTS_MAX or budget[0]>=PORTS_MAX:break
    return {"scanner":clean(root.get("scanner"),40).lower(),"scanned":scanned_ranges(root),"hosts":hosts}
