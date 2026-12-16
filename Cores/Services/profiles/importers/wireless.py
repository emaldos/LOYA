import csv,io,re
from Cores.Services.parsers import common as _common
NETWORKS_MAX=2000
CLIENTS_MAX=500
BSSIDS_MAX=200
LOOT_MAX=2000
_MAC_RX=re.compile(r"^[0-9A-Fa-f]{2}(?::[0-9A-Fa-f]{2}){5}$")
_AIRODUMP_RX=re.compile(r"^\s*BSSID\s*,\s*First time seen\s*,",re.M)
_HIDDEN_RX=re.compile(r"^(?:(?:\\x00)+|<length:\s*\d+>)$",re.I)
_KISMET_XML_RX=re.compile(r"<detection-run\b|<wireless-network\b")
def _text(value,limit=300):return _common.plain(value,limit)
def _dict(value):return value if isinstance(value,dict) else {}
def _list(value):return value if isinstance(value,list) else []
def mac(value):
    text=_text(value,40).upper()
    return text if _MAC_RX.match(text) and text!="FF:FF:FF:FF:FF:FF" else ""
def looks_like_airodump(head):return bool(_AIRODUMP_RX.search(head[:4000]))
def looks_like_kismet(head):
    stripped=head.lstrip("﻿ \t\r\n")
    if stripped.startswith("<"):return bool(_KISMET_XML_RX.search(stripped[:_common.HEAD_MAX]))
    return stripped[:1] in ("[","{") and "\"kismet.device.base.macaddr\"" in stripped[:_common.HEAD_MAX]
def authentication_mode(text):
    words=str(text or "").upper().replace("+"," ").replace("-"," ").replace("/"," ")
    tokens=set(words.split())
    if not tokens or tokens<={"OPN","OPEN","NONE"}:return "Open" if tokens else ""
    if "WEP" in tokens and not tokens.intersection({"WPA","WPA2","WPA3"}):return "WEP"
    enterprise=bool(tokens.intersection({"MGT","EAP","802.1X","ENTERPRISE","8021X"}))
    if "WPA3" in tokens or "SAE" in tokens or "OWE" in tokens:return "WPA3-Enterprise" if enterprise else "WPA3-SAE"
    if "WPA2" in tokens or "CCMP" in tokens or "AES" in tokens or "CCM" in tokens or "AES CCM" in words:return "WPA2-Enterprise" if enterprise else "WPA2-PSK"
    if "WPA" in tokens:return "WPA2-Enterprise" if enterprise else "Other"
    return "Other"
def band(channel,frequency=""):
    try:mhz=float(str(frequency or "").split()[0]) if frequency else 0.0
    except (ValueError,IndexError):mhz=0.0
    if mhz>100000:mhz=mhz/1000.0
    if 2400<=mhz<2500:return "2.4 GHz"
    if 5000<=mhz<5900:return "5 GHz"
    if 5900<=mhz<7200:return "6 GHz"
    try:number=int(str(channel or "").strip().split()[0])
    except (ValueError,IndexError):return ""
    if 1<=number<=14:return "2.4 GHz"
    if 32<=number<=177:return "5 GHz"
    return ""
class _Networks:
    def __init__(self,source,label):
        self.source=source;self.label=label;self.records={};self.by_bssid={};self.loot=[];self.loot_seen=set();self.dropped=0
    def network(self,ssid,bssid,encryption="",channel="",frequency="",hidden=False):
        ssid=_text(ssid,32).replace("\x00","");bssid=mac(bssid)
        if _HIDDEN_RX.match(ssid):ssid=""
        if not bssid and not ssid:return None
        key=("ssid",ssid) if ssid else ("bssid",bssid)
        record=self.records.get(key)
        if record is None:
            if len(self.records)>=NETWORKS_MAX:
                self.dropped+=1;return None
            name=ssid or "Hidden network (%s)"%bssid
            fields={"network_name":name}
            if ssid:fields["ssid"]=ssid
            fields["hidden"]="Yes" if hidden or not ssid else "No"
            record=self.records[key]={"match":{"ssid":ssid} if ssid else {"bssids":bssid},"fields":fields}
        fields=record["fields"]
        if bssid:
            bssids=fields.setdefault("bssids",[])
            if bssid not in bssids and len(bssids)<BSSIDS_MAX:bssids.append(bssid)
            self.by_bssid[bssid]=record
        encryption=_text(encryption,120)
        if encryption:
            mode=authentication_mode(encryption)
            if mode and "authentication_mode" not in fields:fields["authentication_mode"]=mode
            if "encryption_details" not in fields:fields["encryption_details"]=encryption
        channel=_text(channel,20)
        if channel and channel not in ("-1","0"):
            channels=fields.setdefault("channels",[])
            if channel not in channels and len(channels)<50:channels.append(channel)
        found=band(channel,frequency)
        if found:
            bands=fields.setdefault("frequency_bands",[])
            if found not in bands:bands.append(found)
        return record
    def client(self,record,client_mac):
        client_mac=mac(client_mac)
        if record is None or not client_mac:return
        clients=record["fields"].setdefault("client_macs",[])
        if client_mac not in clients and len(clients)<CLIENTS_MAX:clients.append(client_mac)
    def handshake(self,record,bssid,detail):
        if record is None:return
        key=(record["fields"]["network_name"],bssid)
        if key in self.loot_seen or len(self.loot)>=LOOT_MAX:return
        self.loot_seen.add(key)
        label="WPA handshake for %s"%record["fields"]["network_name"]+(" (%s)"%bssid if bssid else "")
        self.loot.append({"kind":"other","username":_text(label,500),"secret":"","note":_text("%s saw %s. Only the metadata was imported: keep the capture file with your evidence and crack it offline."%(self.label,detail),1000),"source":self.source})
    def result(self,label):
        warnings=[]
        for record in self.records.values():
            if record["fields"].get("client_macs") is not None and not record["fields"]["client_macs"]:record["fields"].pop("client_macs")
        if self.dropped:warnings.append({"path":label,"value":"%d networks"%self.dropped,"reason":"More wireless networks than LOYA takes from one capture: the rest was skipped"})
        if not self.records:warnings.append({"path":label,"value":"","reason":"The capture holds no wireless networks"})
        out=_common.extras({"wireless":list(self.records.values())},None,warnings)
        out.update(held=[],credentials=[],loot=self.loot)
        return out
def _airodump_rows(text):
    access_points=[];stations=[];part=None
    for line in text.splitlines():
        stripped=line.strip()
        if not stripped:continue
        lowered=stripped.lower()
        if lowered.startswith("bssid,"):
            part=access_points;continue
        if lowered.startswith("station mac,"):
            part=stations;continue
        if part is None:continue
        try:cells=next(csv.reader(io.StringIO(stripped),skipinitialspace=True))
        except (csv.Error,StopIteration):continue
        part.append([cell.strip() for cell in cells])
    return access_points,stations
def parse_airodump(text,collector,options=None):
    if not looks_like_airodump(text[:4000]):raise ValueError("This is not an airodump-ng CSV file.")
    networks=_Networks("airodump","airodump-ng")
    access_points,stations=_airodump_rows(text)
    for cells in access_points:
        if len(cells)<14:continue
        privacy=" ".join(part for part in (cells[5],cells[6],cells[7]) if part)
        ssid=cells[13] if len(cells)>13 else ""
        hidden=not ssid.replace("\x00","").strip() or bool(_HIDDEN_RX.match(ssid))
        networks.network(ssid,cells[0],privacy,cells[3],"",hidden)
    for cells in stations:
        if len(cells)<6:continue
        networks.client(networks.by_bssid.get(mac(cells[5])),cells[0])
    return networks.result("airodump")
def _kismet_xml(text,networks):
    for event,element in _common.iterate(text,"Kismet netxml file"):
        if event!="end" or element.tag!="wireless-network":continue
        bssid=element.findtext("BSSID") or ""
        ssid_element=element.find("SSID")
        ssid="";encryption=[];hidden=False
        if ssid_element is not None:
            essid=ssid_element.find("essid")
            if essid is not None:
                ssid=essid.text or "";hidden=str(essid.get("cloaked") or "").lower()=="true"
            encryption=[_text(item.text,60) for item in ssid_element.findall("encryption") if item.text]
        record=networks.network(ssid,bssid," ".join(encryption),element.findtext("channel") or "",element.findtext("freqmhz") or "",hidden)
        for client in element.findall("wireless-client"):networks.client(record,client.findtext("client-mac"))
        element.clear()
def _kismet_json(text,networks):
    data=_common.load_json(text,"Kismet device export")
    devices=[item for item in (data if isinstance(data,list) else [data]) if isinstance(item,dict)]
    pending=[]
    for device in devices:
        kind=str(device.get("kismet.device.base.type") or "").lower()
        dot11=_dict(device.get("dot11.device"))
        device_mac=device.get("kismet.device.base.macaddr")
        if "ap" in kind.split() or kind.endswith(" ap") or "access point" in kind:
            ssids=_list(dot11.get("dot11.device.advertised_ssid_map"))
            if isinstance(dot11.get("dot11.device.advertised_ssid_map"),dict):ssids=list(dot11["dot11.device.advertised_ssid_map"].values())
            first=_dict(ssids[0]) if ssids else {}
            ssid=first.get("dot11.advertisedssid.ssid") or dot11.get("dot11.device.last_beaconed_ssid") or device.get("kismet.device.base.name") or ""
            encryption=first.get("dot11.advertisedssid.crypt_string") or device.get("kismet.device.base.crypt_string") or device.get("kismet.device.base.crypt") or ""
            hidden=bool(first.get("dot11.advertisedssid.cloaked"))
            record=networks.network(ssid if isinstance(ssid,str) else "",device_mac,encryption if isinstance(encryption,str) else "",device.get("kismet.device.base.channel") or "",device.get("kismet.device.base.frequency") or "",hidden)
            clients=dot11.get("dot11.device.associated_client_map")
            for client_mac in (clients.keys() if isinstance(clients,dict) else _list(clients)):networks.client(record,client_mac)
            handshakes=len(_list(dot11.get("dot11.device.wpa_handshake_list")))
            present=dot11.get("dot11.device.wpa_present_handshake")
            if handshakes or (isinstance(present,int) and not isinstance(present,bool) and present>0):networks.handshake(record,mac(device_mac),"a WPA handshake (%d EAPOL packets)"%handshakes if handshakes else "a WPA handshake")
            if dot11.get("dot11.device.pmkid_packet"):networks.handshake(record,mac(device_mac),"a PMKID")
        else:pending.append((dot11.get("dot11.device.last_bssid"),device_mac))
    for bssid,client_mac in pending:networks.client(networks.by_bssid.get(mac(bssid)),client_mac)
def parse_kismet(text,collector,options=None):
    networks=_Networks("kismet","Kismet")
    stripped=text.lstrip("﻿ \t\r\n")
    if stripped.startswith("<"):_kismet_xml(text,networks)
    elif looks_like_kismet(text[:_common.HEAD_MAX]):_kismet_json(text,networks)
    else:raise ValueError("This is not a Kismet netxml file or a Kismet device JSON export.")
    return networks.result("kismet")
