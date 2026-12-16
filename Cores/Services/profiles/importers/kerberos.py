import base64,binascii,re,struct
from datetime import datetime,timezone
FORMAT="kerberos"
TICKETS_MAX=2000
DEPTH_MAX=24
COMPONENTS_MAX=16
TEXT_MAX=255
BLOCKS_MAX=200
SOURCE="kerberos"
BARE_MAX=256*1024
ENCTYPES={1:"des-cbc-crc",3:"des-cbc-md5",16:"des3-cbc-sha1",17:"aes128-cts-hmac-sha1-96",18:"aes256-cts-hmac-sha1-96",19:"aes128-cts-hmac-sha256-128",20:"aes256-cts-hmac-sha384-192",23:"rc4-hmac",24:"rc4-hmac-exp",25:"camellia128-cts-cmac",26:"camellia256-cts-cmac"}
FORMAT_WORDS={"kirbi":".kirbi ticket","ccache":"ccache file","keytab":"keytab"}
_MARKER_RX=re.compile(r"base64\(ticket\.kirbi\)\s*:",re.I)
_BASE64_LINE_RX=re.compile(r"^[A-Za-z0-9+/=]{4,}$")
_BARE_RX=re.compile(r"^\s*(doI[A-Za-z0-9+/=\s]{40,})\s*$")
_TIME_RX=re.compile(r"^(\d{4})(\d{2})(\d{2})(\d{2})(\d{2})(\d{2})(?:\.\d+)?Z$")
def _text(value,limit=TEXT_MAX):return " ".join(str(value if value is not None else "").replace("\x00"," ").split())[:limit]
def _decode(raw):return raw.decode("utf-8","replace")
class _Reader:
    def __init__(self,data):
        self.data=data;self.at=0
    def take(self,count):
        if count<0 or self.at+count>len(self.data):raise ValueError("The Kerberos file is cut short.")
        part=self.data[self.at:self.at+count];self.at+=count
        return part
    def u8(self):return self.take(1)[0]
    def u16(self):return struct.unpack(">H",self.take(2))[0]
    def u32(self):return struct.unpack(">I",self.take(4))[0]
    def i32(self):return struct.unpack(">i",self.take(4))[0]
    def left(self):return len(self.data)-self.at
def _der(data,at,end):
    if at+2>end:raise ValueError("The ticket is not valid DER.")
    tag=data[at];at+=1
    if tag&0x1f==0x1f:raise ValueError("The ticket uses a DER tag LOYA does not read.")
    length=data[at];at+=1
    if length&0x80:
        count=length&0x7f
        if count==0 or count>4 or at+count>end:raise ValueError("The ticket is not valid DER.")
        length=int.from_bytes(data[at:at+count],"big");at+=count
    if at+length>end:raise ValueError("The ticket is cut short.")
    return tag,at,at+length
def _children(data,start,end):
    out={};at=start
    while at<end:
        tag,body,stop=_der(data,at,end)
        out.setdefault(tag,(body,stop));at=stop
    return out
def _sequence(data,start,end,depth):
    if depth>DEPTH_MAX:raise ValueError("The ticket nests too deep.")
    tag,body,stop=_der(data,start,end)
    if tag!=0x30:raise ValueError("The ticket is not valid DER.")
    return body,stop
def _explicit(fields,number):
    found=fields.get(0xa0+number)
    return found
def _integer(data,place):
    if place is None:return None
    tag,body,stop=_der(data,place[0],place[1])
    if tag!=0x02 or stop-body>8:return None
    return int.from_bytes(data[body:stop],"big",signed=True)
def _string(data,place):
    if place is None:return ""
    tag,body,stop=_der(data,place[0],place[1])
    return _text(_decode(data[body:stop])) if tag in (0x1b,0x0c,0x16,0x13) else ""
def _time(data,place):
    if place is None:return None
    tag,body,stop=_der(data,place[0],place[1])
    if tag!=0x18:return None
    match=_TIME_RX.match(_decode(data[body:stop]))
    if match is None:return None
    try:return datetime(*[int(part) for part in match.groups()],tzinfo=timezone.utc)
    except ValueError:return None
def _principal(data,place,depth):
    if place is None:return ""
    body,stop=_sequence(data,place[0],place[1],depth)
    fields=_children(data,body,stop)
    names=_explicit(fields,1)
    if names is None:return ""
    inner,inner_stop=_sequence(data,names[0],names[1],depth+1)
    parts=[];at=inner
    while at<inner_stop and len(parts)<COMPONENTS_MAX:
        tag,part_body,part_stop=_der(data,at,inner_stop)
        if tag in (0x1b,0x0c,0x16,0x13):parts.append(_decode(data[part_body:part_stop]))
        at=part_stop
    return _text("/".join(parts))
def _enctype(data,place,depth):
    if place is None:return None
    body,stop=_sequence(data,place[0],place[1],depth)
    return _integer(data,_explicit(_children(data,body,stop),0))
def _ticket_meta(data,start,end,depth):
    tag,body,stop=_der(data,start,end)
    if tag!=0x61:return {}
    inner,inner_stop=_sequence(data,body,stop,depth)
    fields=_children(data,inner,inner_stop)
    return {"realm":_string(data,_explicit(fields,1)),"service":_principal(data,_explicit(fields,2),depth+1),"ticket_etype":_enctype(data,_explicit(fields,3),depth+1)}
def _kirbi(raw):
    tag,body,stop=_der(raw,0,len(raw))
    if tag!=0x76:raise ValueError("This is not a .kirbi ticket (KRB-CRED).")
    inner,inner_stop=_sequence(raw,body,stop,1)
    fields=_children(raw,inner,inner_stop)
    metas=[]
    tickets=_explicit(fields,2)
    if tickets is not None:
        list_body,list_stop=_sequence(raw,tickets[0],tickets[1],2)
        at=list_body
        while at<list_stop and len(metas)<TICKETS_MAX:
            _tag,_part_body,part_stop=_der(raw,at,list_stop)
            metas.append(_ticket_meta(raw,at,part_stop,3));at=part_stop
    infos=[]
    enc=_explicit(fields,3)
    if enc is not None:
        enc_body,enc_stop=_sequence(raw,enc[0],enc[1],2)
        enc_fields=_children(raw,enc_body,enc_stop)
        cipher=_explicit(enc_fields,2)
        if _integer(raw,_explicit(enc_fields,0))==0 and cipher is not None:
            octet_tag,octet_body,octet_stop=_der(raw,cipher[0],cipher[1])
            if octet_tag==0x04:infos=_cred_infos(raw,octet_body,octet_stop)
    out=[]
    for position,meta in enumerate(metas or [{}]):
        info=infos[position] if position<len(infos) else {}
        realm=info.get("client_realm") or meta.get("realm","")
        client=info.get("client","")
        service=info.get("service") or meta.get("service","")
        service_realm=info.get("service_realm") or meta.get("realm","")
        if not client and not service:continue
        out.append({"format":"kirbi","client":client,"client_realm":realm,"service":service,"service_realm":service_realm,"etype":info.get("etype") if info.get("etype") is not None else meta.get("ticket_etype"),"start":info.get("start") or info.get("auth"),"end":info.get("end"),"renew":info.get("renew")})
    if not out:raise ValueError("The .kirbi ticket holds no names LOYA can read.")
    return out
def _cred_infos(data,start,end):
    tag,body,stop=_der(data,start,end)
    if tag!=0x7d:return []
    inner,inner_stop=_sequence(data,body,stop,3)
    fields=_children(data,inner,inner_stop)
    place=_explicit(fields,0)
    if place is None:return []
    list_body,list_stop=_sequence(data,place[0],place[1],4)
    out=[];at=list_body
    while at<list_stop and len(out)<TICKETS_MAX:
        _tag,_part_body,part_stop=_der(data,at,list_stop)
        info_body,info_stop=_sequence(data,at,part_stop,5)
        info=_children(data,info_body,info_stop)
        out.append({"etype":_enctype(data,_explicit(info,0),6),"client_realm":_string(data,_explicit(info,1)),"client":_principal(data,_explicit(info,2),6),"auth":_time(data,_explicit(info,4)),"start":_time(data,_explicit(info,5)),"end":_time(data,_explicit(info,6)),"renew":_time(data,_explicit(info,7)),"service_realm":_string(data,_explicit(info,8)),"service":_principal(data,_explicit(info,9),6)})
        at=part_stop
    return out
def _counted(reader,wide=True):
    size=reader.u32() if wide else reader.u16()
    if size>reader.left():raise ValueError("The Kerberos file is cut short.")
    return reader.take(size)
def _ccache_principal(reader,version):
    name_type=reader.u32() if version!=1 else 0
    count=reader.u32()
    if version==1:count-=1
    if count<0 or count>COMPONENTS_MAX:raise ValueError("The ccache file has a principal LOYA cannot read.")
    realm=_text(_decode(_counted(reader)))
    parts=[_decode(_counted(reader)) for _ in range(count)]
    return _text("/".join(parts)),realm,name_type
def _stamp(value):
    if not value:return None
    try:return datetime.fromtimestamp(value,timezone.utc)
    except (OverflowError,OSError,ValueError):return None
def _ccache(raw):
    reader=_Reader(raw)
    if reader.u8()!=5:raise ValueError("This is not a Kerberos ccache file.")
    version=reader.u8()
    if version not in (3,4):raise ValueError("LOYA reads ccache versions 3 and 4 only.")
    if version==4:reader.take(reader.u16())
    _ccache_principal(reader,version)
    out=[]
    while reader.left()>0 and len(out)<TICKETS_MAX:
        client,client_realm,_type=_ccache_principal(reader,version)
        service,service_realm,_type=_ccache_principal(reader,version)
        etype=reader.u16()
        if version==3:reader.u16()
        _counted(reader)
        auth,start,end,renew=reader.u32(),reader.u32(),reader.u32(),reader.u32()
        reader.u8();reader.u32()
        for _ in range(min(reader.u32(),64)):
            reader.u16();_counted(reader)
        for _ in range(min(reader.u32(),64)):
            reader.u16();_counted(reader)
        _counted(reader);_counted(reader)
        if any(str(part).startswith("X-CACHECONF:") for part in (service_realm,service,client_realm,client)):continue
        out.append({"format":"ccache","client":client,"client_realm":client_realm,"service":service,"service_realm":service_realm,"etype":etype,"start":_stamp(start or auth),"end":_stamp(end),"renew":_stamp(renew)})
    if not out:raise ValueError("The ccache file holds no tickets.")
    return out
def _keytab(raw):
    reader=_Reader(raw)
    if reader.u8()!=5:raise ValueError("This is not a Kerberos keytab.")
    version=reader.u8()
    if version not in (1,2):raise ValueError("LOYA reads keytab versions 1 and 2 only.")
    out=[];seen=set()
    while reader.left()>=4 and len(out)<TICKETS_MAX:
        size=reader.i32()
        if size==0:break
        if size<0:
            reader.take(min(-size,reader.left()));continue
        entry=_Reader(reader.take(size))
        count=entry.u16()
        if version==1:count-=1
        if count<0 or count>COMPONENTS_MAX:raise ValueError("The keytab has a principal LOYA cannot read.")
        realm=_text(_decode(_counted(entry,False)))
        parts=[_decode(_counted(entry,False)) for _ in range(count)]
        if version==2:entry.u32()
        stamp=entry.u32();kvno=entry.u8()
        etype=entry.u16();_counted(entry,False)
        if entry.left()>=4:kvno=entry.u32() or kvno
        principal=_text("/".join(parts))
        key=(principal,realm,etype,kvno)
        if key in seen:continue
        seen.add(key)
        out.append({"format":"keytab","client":principal,"client_realm":realm,"service":"","service_realm":"","etype":etype,"start":_stamp(stamp),"end":None,"renew":None,"kvno":kvno})
    if not out:raise ValueError("The keytab holds no keys.")
    return out
def from_bytes(kind,raw):
    try:
        if kind=="kirbi":return _kirbi(raw)
        if kind=="ccache":return _ccache(raw)
        if kind=="keytab":return _keytab(raw)
    except (struct.error,IndexError,OverflowError) as error:raise ValueError("The Kerberos file could not be read (%s)."%str(error)[:120]) from None
    raise ValueError("This is not a .kirbi ticket, ccache file or keytab.")
def text_blocks(text):
    lines=text[:8*1024*1024].splitlines()
    blocks=[];index=0
    while index<len(lines) and len(blocks)<BLOCKS_MAX:
        if _MARKER_RX.search(lines[index]):
            tail=lines[index].split(":",1)[1].strip() if ":" in lines[index] else ""
            parts=[tail] if tail else [];index+=1
            while index<len(lines) and (not lines[index].strip() and not parts or _BASE64_LINE_RX.match(lines[index].strip())):
                if lines[index].strip():parts.append(lines[index].strip())
                index+=1
            if parts:blocks.append("".join(parts))
            continue
        index+=1
    if not blocks:
        bare=_BARE_RX.match(text) if len(text)<=BARE_MAX else None
        if bare:blocks=[re.sub(r"\s+","",bare.group(1))]
    out=[]
    for block in blocks:
        try:out.append(base64.b64decode(block,validate=True))
        except (binascii.Error,ValueError):continue
    return out
def looks_like_text(head):return bool(_MARKER_RX.search(head) or _BARE_RX.match(head[:20000]))
def _when(value):return value.strftime("%Y-%m-%d %H:%M UTC") if value else ""
def _full(name,realm):return "%s@%s"%(name,realm) if name and realm else name or realm
def _kind(ticket):
    if ticket["format"]=="keytab":return "Keytab key"
    return "TGT" if ticket["service"].lower().startswith("krbtgt/") else "Service ticket"
def _record(ticket):
    client=_full(ticket["client"],ticket["client_realm"])
    service=_full(ticket["service"],ticket["service_realm"])
    kind=_kind(ticket)
    title=_text("%s to %s"%(client,service) if service else "%s (%s)"%(client,kind),300)
    fields={"ticket_name":title,"client_principal":client,"realm":ticket["client_realm"] or ticket["service_realm"],"ticket_type":kind,"source_format":FORMAT_WORDS[ticket["format"]]}
    if service:fields["service_principal"]=service
    if ticket.get("etype") is not None:fields["encryption_type"]=ENCTYPES.get(ticket["etype"],"etype %s"%ticket["etype"])
    if ticket.get("start"):fields["valid_from"]=ticket["start"].date().isoformat()
    if ticket.get("end"):
        fields["valid_until"]=ticket["end"].date().isoformat();fields["expires_at"]=_when(ticket["end"])
    if ticket.get("renew"):fields["renew_until"]=ticket["renew"].date().isoformat()
    if ticket.get("kvno") is not None:fields["key_version"]=str(ticket["kvno"])
    return {"match":{"ticket_name":title},"fields":fields}
def _loot(ticket):
    client=_full(ticket["client"],ticket["client_realm"])
    service=_full(ticket["service"],ticket["service_realm"])
    kind=_kind(ticket)
    label="TGT" if kind=="TGT" else "keytab" if kind=="Keytab key" else "for "+(ticket["service"] or service)
    parts=["Kerberos %s"%kind.lower() if kind!="TGT" else "Kerberos TGT"]
    if service:parts.append("service "+service)
    if ticket.get("etype") is not None:parts.append(ENCTYPES.get(ticket["etype"],"etype %s"%ticket["etype"]))
    if ticket.get("end"):parts.append("valid until "+_when(ticket["end"]))
    if ticket.get("kvno") is not None:parts.append("key version %s"%ticket["kvno"])
    parts.append("from a "+FORMAT_WORDS[ticket["format"]]+". Metadata only: LOYA did not keep the ticket or key bytes")
    return {"kind":"other","username":_text("%s (%s)"%(client,label),500),"secret":"","note":", ".join(parts)+".","source":SOURCE}
def parse(text,collector,options=None,unpack=None):
    found=unpack(text) if unpack else None
    if found is not None:
        kind,raw=found
        if kind=="zip":raise ValueError("This is a zip file, not a Kerberos ticket.")
        tickets=from_bytes(kind,raw)
    else:
        blocks=text_blocks(text)
        if not blocks:raise ValueError("This is not a .kirbi ticket, ccache file, keytab or Rubeus base64 ticket.")
        tickets=[]
        for block in blocks:tickets.extend(from_bytes("kirbi",block))
    tickets=tickets[:TICKETS_MAX]
    records=[];seen=set();loot=[]
    for ticket in tickets:
        record=_record(ticket)
        if record["match"]["ticket_name"].lower() in seen:continue
        seen.add(record["match"]["ticket_name"].lower())
        records.append(record);loot.append(_loot(ticket))
    return {"records":{"kerberos_tickets":records},"fields":{},"warnings":[],"held":[],"credentials":[],"loot":loot}
