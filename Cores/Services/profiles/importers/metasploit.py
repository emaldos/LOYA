import re
from Cores.Services.parsers import common as _common
FORMAT="metasploit"
SOURCE="metasploit"
ROOTS=("MetasploitV5","MetasploitV4","MetasploitV6")
CREDENTIALS_MAX=5000
LOOT_MAX=2000
NOTES_MAX=50
NOTE_MAX=300
SECRET_MAX=4096
HASH_TYPES=("smb_hash","ntlm_hash","nonreplayable_hash","postgres_md5","hash","ntlm","lm")
KEY_TYPES=("ssh_key","ssh_pubkey","ssh_private_key","ssl_key")
_MARSHAL_RX=re.compile(r"^BAh[A-Za-z0-9+/=]{4,}$")
def looks_like(head):
    root,_attributes=_common.xml_root(head)
    return root in ROOTS
def _child(element,*names):
    for name in names:
        found=element.find(name)
        if found is not None and found.text is not None and str(found.text).strip():return str(found.text).strip()
    return ""
def _plain(value,limit=300):return _common.plain(value,limit)
def _note_text(element):
    kind=_plain(_child(element,"ntype","type"),120)
    data=_child(element,"data")
    if not kind or not data or _MARSHAL_RX.match(data.strip()):return ""
    return _plain("%s: %s"%(kind,_common.clean_line(data,NOTE_MAX)),NOTE_MAX+130)
def _secret_kind(ptype,secret):
    ptype=ptype.lower()
    if any(word in ptype for word in KEY_TYPES):return "key"
    if any(word in ptype for word in HASH_TYPES):return "hash"
    if "password" in ptype or ptype=="":return "password" if secret else "username"
    return "other"
class _State:
    def __init__(self,collector):
        self.collector=collector;self.loot=[];self.records={};self.warnings=[];self.loot_seen=set();self.dropped=0
    def credential(self,user,secret,ptype,host_text,service,realm=""):
        user=_plain(user,500);secret=str(secret if secret is not None else "").strip()
        if len(secret)>SECRET_MAX:secret=""
        if not user and not secret:return
        if realm and user and "\\" not in user and "@" not in user:user=_plain("%s\\%s"%(realm,user),500)
        key=(user.lower(),secret,host_text)
        if key in self.loot_seen:return
        if len(self.loot)>=CREDENTIALS_MAX+LOOT_MAX:
            self.dropped+=1;return
        self.loot_seen.add(key)
        where=", ".join(part for part in (host_text,service) if part)
        kind=_secret_kind(ptype,secret)
        item={"kind":kind,"username":user,"secret":secret,"note":_plain("Metasploit credential"+(" ("+ptype+")" if ptype else "")+(" seen on "+where if where else ""),400),"source":SOURCE}
        if kind=="hash" and ptype:item["hash_type"]=_plain(ptype,120)
        self.loot.append(item)
    def loot_file(self,element,host_text):
        kind=_plain(_child(element,"ltype"),120);name=_plain(_child(element,"name"),200);info=_plain(_child(element,"info"),300);path=_plain(_child(element,"path"),400)
        label=name or kind or "loot"
        key=("loot",label.lower(),host_text,path)
        if key in self.loot_seen or len(self.loot)>=CREDENTIALS_MAX+LOOT_MAX:return
        self.loot_seen.add(key)
        parts=["Metasploit loot"+(" "+kind if kind else "")]
        if host_text:parts.append("from "+host_text)
        if info:parts.append(info)
        if path:parts.append("file "+path+" (the file itself was not imported)")
        self.loot.append({"kind":"other","username":_plain("%s (%s)"%(label,host_text) if host_text else label,500),"secret":"","note":_plain(", ".join(parts),1000),"source":SOURCE})
def _host(state,element):
    collector=state.collector
    address=_child(element,"address")
    name=_child(element,"name")
    host=collector.host(address,name)
    if host is None:return ""
    state_text=_child(element,"state").lower()
    if state_text in ("down","dead"):host["state"]="down"
    os_name=" ".join(part for part in (_child(element,"os-name","os_name"),_child(element,"os-flavor","os_flavor"),_child(element,"os-sp","os_sp")) if part)
    mac=_child(element,"mac")
    details={}
    if os_name:details["os"]=_plain(os_name,200)
    if mac:details["mac"]=_plain(mac,40)
    if details:host["details"]=dict(host.get("details") or {},**details)
    host_text=address or name
    for service in element.findall("services/service"):
        row=_port_row(service)
        if row is not None:collector.add_port(host,row)
    notes=[text for text in (_note_text(note) for note in element.findall("notes/note")[:NOTES_MAX]) if text]
    comments=_plain(_child(element,"comments","info"),NOTE_MAX)
    if comments:notes.insert(0,comments)
    if notes:
        match={"ipv6_addresses" if ":" in host["ip"] else "ipv4_addresses":host["ip"]} if host["ip"] else {"hostnames":host["hostname"]}
        state.records.setdefault("hosts",[]).append({"match":match,"fields":{"notes":"\n".join(dict.fromkeys(notes))[:4000]}})
    for vuln in element.findall("vulns/vuln"):
        title=_child(vuln,"name")
        if not title:continue
        refs=[_plain(ref.text,120) for ref in vuln.findall("refs/ref") if ref.text]
        description=_child(vuln,"info")
        collector.add_finding(host,_common.finding(title,"info",FORMAT,description=description,cves=_common.cves_in(" ".join(refs),title,description),reference=", ".join(ref for ref in refs if not ref.upper().startswith("CVE-"))[:300]))
    for cred in element.findall("creds/cred"):
        port=_child(cred,"port");service=_child(cred,"sname")
        state.credential(_child(cred,"user"),_child(cred,"pass"),_child(cred,"ptype"),host_text,"/".join(part for part in (port,service) if part))
    for loot in element.findall("loots/loot"):state.loot_file(loot,host_text)
    return host_text
def _port_row(service):
    from Cores.Services import scan_import as _scan_import
    port=_child(service,"port");proto=_child(service,"proto") or "tcp";status=_child(service,"state") or "open"
    return _scan_import._port(port,proto,status,_child(service,"name"),_child(service,"info"))
def _credential_element(state,element):
    user=_child(element,"username","user","public")
    secret=_child(element,"private-data","private_data","pass","password","private")
    ptype=_child(element,"private-type","private_type","ptype","type")
    realm=_child(element,"realm-value","realm_value","realm")
    host_text=_child(element,"host","address","origin-host")
    service="/".join(part for part in (_child(element,"port"),_child(element,"service-name","sname","service_name")) if part)
    state.credential(user,secret,ptype,host_text,service,realm)
def parse(text,collector,options=None):
    if not looks_like(text[:_common.HEAD_MAX]):raise ValueError("This is not a Metasploit db_export XML file.")
    state=_State(collector)
    hosts=0;stack=[]
    for event,element in _common.iterate(text,"Metasploit XML export"):
        if event=="start":
            stack.append(element.tag);continue
        parent=stack[-2] if len(stack)>1 else ""
        if element.tag=="host" and parent=="hosts":
            if _host(state,element):hosts+=1
            element.clear()
        elif element.tag in ("credential","cred") and parent in ("credentials","creds") and "host" not in stack[:-2]:
            _credential_element(state,element);element.clear()
        elif element.tag=="loot" and parent=="loots" and "host" not in stack[:-2]:
            state.loot_file(element,_child(element,"host","address"));element.clear()
        stack.pop()
    if state.dropped:state.warnings.append({"path":"metasploit","value":"%d items"%state.dropped,"reason":"More credentials and loot than LOYA takes from one export: the rest was skipped"})
    if not hosts and not state.loot:state.warnings.append({"path":"metasploit","value":"","reason":"The export holds no hosts, credentials or loot"})
    return {"records":{section:items for section,items in state.records.items() if items},"fields":{},"warnings":state.warnings,"held":[],"credentials":[],"loot":state.loot}
