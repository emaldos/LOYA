import asyncio,collections,hashlib,hmac,ipaddress,os,secrets,socket,struct,time
from Cores.Services.sync import crypto as sync_crypto
from Cores.Services.teamchat import limits,netpolicy,pairing
PAIRED_MAGIC=b"LTCB"
PAIRING_MAGIC=b"LTCP"
VERSION=1
TAG_LABEL=b"loya-chat/1 beacon"
PAIRED_LAYOUT=struct.Struct(">4sBBH16sQ32s")
PAIRED_SIZE=PAIRED_LAYOUT.size
PAIRING_HEAD=struct.Struct(">4sBBH")
LABEL_BYTES_MAX=200
FINGERPRINT_BYTES_MAX=24
REPLAY_SECONDS=4*limits.BEACON_SLOT_SECONDS
REPLAY_ENTRIES_MAX=4096
CANDIDATE_SECONDS=300
RANDOM_OFFSET=8
RANDOM_LENGTH=16
def time_slot(now):return int(now//limits.BEACON_SLOT_SECONDS)
def beacon_tag(key,random_part,slot,port):return hmac.new(bytes(key),TAG_LABEL+bytes(random_part)+int(slot).to_bytes(8,"big")+int(port).to_bytes(2,"big"),hashlib.sha256).digest()
def _key_bytes(key):
    if isinstance(key,(bytes,bytearray)):return bytes(key)
    try:return sync_crypto.unb64(key,32)
    except sync_crypto.SyncCryptoError:return b""
def _truncate_utf8(text,limit):
    data=str(text or "").encode("utf-8")[:limit]
    return data.decode("utf-8","ignore").encode("utf-8")
def parse_pairing(packet):
    packet=bytes(packet)
    if len(packet)>limits.BEACON_MAX_BYTES or len(packet)<PAIRING_HEAD.size+2:return None
    magic,version,reserved,port=PAIRING_HEAD.unpack_from(packet)
    if magic!=PAIRING_MAGIC or version!=VERSION or reserved!=0 or not port:return None
    offset=PAIRING_HEAD.size
    label_length=packet[offset]
    offset+=1
    if label_length>LABEL_BYTES_MAX or offset+label_length+1>len(packet):return None
    label=packet[offset:offset+label_length]
    offset+=label_length
    fingerprint_length=packet[offset]
    offset+=1
    if fingerprint_length>FINGERPRINT_BYTES_MAX or offset+fingerprint_length!=len(packet):return None
    fingerprint=packet[offset:offset+fingerprint_length]
    try:label_text,fingerprint_text=label.decode("utf-8"),fingerprint.decode("ascii")
    except UnicodeDecodeError:return None
    if any(character not in "0123456789abcdef " for character in fingerprint_text):return None
    return {"kind":"pairing","port":port,"label":pairing.clean_label(label_text),"short_fingerprint":fingerprint_text}
class Beacon:
    def __init__(self,identity_beacon_key,port,clock=time.time,pair_port=None,window=None):
        self.key=_key_bytes(identity_beacon_key)
        if len(self.key)!=32:raise ValueError("beacon key")
        self.port=int(port)
        self.pair_port=int(pair_port if pair_port is not None else self.port+limits.PAIR_PORT_OFFSET)
        self.clock=clock
        self.window=window
    def paired_packet(self,now=None):
        now=self.clock() if now is None else now
        random_part=secrets.token_bytes(16)
        slot=time_slot(now)
        return PAIRED_LAYOUT.pack(PAIRED_MAGIC,VERSION,0,self.port,random_part,slot,beacon_tag(self.key,random_part,slot,self.port))
    def pairing_packet(self,label,short_fingerprint,now=None):
        if self.window is None or not self.window.is_open():return None
        label_bytes=_truncate_utf8(pairing.clean_label(label),LABEL_BYTES_MAX)
        fingerprint_bytes=str(short_fingerprint or "")[:FINGERPRINT_BYTES_MAX].encode("ascii","ignore")
        packet=PAIRING_HEAD.pack(PAIRING_MAGIC,VERSION,0,self.pair_port)+bytes([len(label_bytes)])+label_bytes+bytes([len(fingerprint_bytes)])+fingerprint_bytes
        return packet if len(packet)<=limits.BEACON_MAX_BYTES else None
    def match(self,packet,peer_keys,now=None):
        packet=bytes(packet)
        if len(packet)!=PAIRED_SIZE:return None
        magic,version,reserved,port,random_part,slot,tag=PAIRED_LAYOUT.unpack(packet)
        if magic!=PAIRED_MAGIC or version!=VERSION or reserved!=0 or not port:return None
        now=self.clock() if now is None else now
        if abs(slot-time_slot(now))>1:return None
        keys=peer_keys() if callable(peer_keys) else peer_keys
        found=None
        for device_id,key in list((keys or {}).items())[:limits.PEERS_MAX]:
            key=_key_bytes(key)
            if len(key)==32 and hmac.compare_digest(beacon_tag(key,random_part,slot,port),tag) and found is None:found=device_id
        return {"kind":"paired","device_id":found,"port":port} if found else None
class Receiver:
    def __init__(self,beacon,bound,peer_keys,same_subnet=True,allow_cgnat=False,accept_announces=False,own_short_fingerprint="",clock=time.monotonic):
        self.beacon=beacon
        self.bound=bound
        self.peer_keys=peer_keys
        self.same_subnet=same_subnet
        self.allow_cgnat=allow_cgnat
        self.accept_announces=accept_announces
        self.own_short_fingerprint=own_short_fingerprint
        self.bucket=netpolicy.TokenBucket(limits.BEACON_PER_SECOND,limits.BEACON_PER_SECOND,clock)
        self.clock=clock
        self.seen=collections.OrderedDict()
        self.dropped=0
        self.replayed=0
    def _fresh(self,random_part,source):
        now=self.clock()
        while self.seen and now-next(iter(self.seen.values()))[1]>REPLAY_SECONDS:self.seen.popitem(last=False)
        entry=self.seen.get(random_part)
        if entry is not None:return entry[0]==source
        self.seen[random_part]=(source,now)
        while len(self.seen)>REPLAY_ENTRIES_MAX:self.seen.popitem(last=False)
        return True
    def handle(self,data,address):
        source=address[0] if isinstance(address,tuple) else address
        if len(data)>limits.BEACON_MAX_BYTES or not self.bucket.try_take():
            self.dropped+=1
            return None
        if not netpolicy.allowed(source,self.bound,self.same_subnet,self.allow_cgnat):
            self.dropped+=1
            return None
        magic=bytes(data[:4])
        result=None
        if magic==PAIRED_MAGIC:
            result=self.beacon.match(data,self.peer_keys)
            if result and not self._fresh(bytes(data[RANDOM_OFFSET:RANDOM_OFFSET+RANDOM_LENGTH]),netpolicy.address_key(source)):
                self.replayed+=1
                result=None
        elif magic==PAIRING_MAGIC and self.accept_announces:
            result=parse_pairing(data)
            if result and self.own_short_fingerprint and result["short_fingerprint"]==self.own_short_fingerprint:result=None
        if result is None:
            self.dropped+=1
            return None
        result["address"]=netpolicy.address_key(source)
        return result
class AddressCandidates:
    def __init__(self,clock=time.monotonic,seconds=CANDIDATE_SECONDS,maximum=limits.PEERS_MAX):
        self.clock=clock
        self.seconds=seconds
        self.maximum=maximum
        self.pending=collections.OrderedDict()
    def _expire(self):
        now=self.clock()
        for device_id in [device_id for device_id,entry in self.pending.items() if now-entry["seen"]>self.seconds]:del self.pending[device_id]
    def offer(self,device_id,address,port,stored=None):
        address=netpolicy.address_key(address)
        port=int(port or 0)
        stored=stored or {}
        if not device_id or not address or not port:return False
        if netpolicy.address_key(stored.get("address",""))==address and int(stored.get("port") or 0)==port:
            self.pending.pop(device_id,None)
            return False
        self._expire()
        self.pending.pop(device_id,None)
        self.pending[device_id]={"address":address,"port":port,"seen":self.clock()}
        while len(self.pending)>self.maximum:self.pending.popitem(last=False)
        return True
    def candidate(self,device_id):
        self._expire()
        entry=self.pending.get(device_id)
        return {"address":entry["address"],"port":entry["port"]} if entry else None
    def confirm(self,device_id,session,address,port):
        self._expire()
        entry=self.pending.get(device_id)
        if entry is None or session is None or getattr(session,"closed",True) or str(getattr(session,"peer_device","") or "")!=str(device_id):return None
        address=netpolicy.address_key(address)
        if entry["address"]!=address or entry["port"]!=int(port or 0) or netpolicy.address_key(getattr(session,"peer_address","") or "")!=address:return None
        del self.pending[device_id]
        return {"address":address,"port":entry["port"]}
    def reject(self,device_id,address=None,port=None):
        entry=self.pending.get(device_id)
        if entry is None:return
        if address is None or (entry["address"]==netpolicy.address_key(address) and (port is None or entry["port"]==int(port))):del self.pending[device_id]
def broadcast_targets(bound,port,scope_id=0):
    interface,scope=netpolicy.bound_interface(bound)
    if interface is None:return []
    if interface.version==4:
        if interface.network.prefixlen>=31:return []
        return [(str(interface.network.broadcast_address),int(port))]
    return [("ff02::1",int(port),0,int(scope_id or (scope if str(scope).isdigit() else 0)))]
class _Protocol(asyncio.DatagramProtocol):
    def __init__(self,owner):self.owner=owner
    def datagram_received(self,data,address):self.owner._received(data,address)
    def error_received(self,error):pass
class Discovery:
    def __init__(self,beacon,receiver,bound,port,on_found,targets=None,announce=None,scope_id=0,interval=limits.BEACON_INTERVAL_SECONDS):
        self.beacon=beacon
        self.receiver=receiver
        self.bound=bound
        self.port=int(port)
        self.on_found=on_found
        self.targets=targets
        self.announce=announce
        self.scope_id=int(scope_id or 0)
        self.interval=interval
        self.transports=[]
        self.task=None
    def _socket(self,address,family,broadcast):
        sock=socket.socket(family,socket.SOCK_DGRAM)
        try:
            if os.name!="nt":sock.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
            if broadcast:sock.setsockopt(socket.SOL_SOCKET,socket.SO_BROADCAST,1)
            sock.bind(address)
            sock.setblocking(False)
            return sock
        except Exception:
            sock.close()
            raise
    async def start(self):
        loop=asyncio.get_running_loop()
        interface,_=netpolicy.bound_interface(self.bound)
        address=str(interface.ip)
        if interface.version==4:
            sockets=[self._socket((address,self.port),socket.AF_INET,True)]
            if os.name!="nt" and interface.network.prefixlen<31:sockets.append(self._socket((str(interface.network.broadcast_address),self.port),socket.AF_INET,False))
        else:
            sockets=[self._socket((address,self.port,0,self.scope_id),socket.AF_INET6,False)]
            try:
                group=ipaddress.IPv6Address("ff02::1").packed+struct.pack("@I",self.scope_id)
                sockets[0].setsockopt(socket.IPPROTO_IPV6,socket.IPV6_JOIN_GROUP,group)
            except OSError:pass
        for sock in sockets:
            transport,_=await loop.create_datagram_endpoint(lambda:_Protocol(self),sock=sock)
            self.transports.append(transport)
        self.task=loop.create_task(self._send_loop())
    def _received(self,data,address):
        result=self.receiver.handle(data,address)
        if result and self.on_found:
            try:self.on_found(result)
            except Exception:pass
    def _send_once(self):
        if not self.transports:return
        targets=self.targets if self.targets is not None else broadcast_targets(self.bound,self.port,self.scope_id)
        packets=[self.beacon.paired_packet()]
        if self.announce:
            details=self.announce()
            if details:
                packet=self.beacon.pairing_packet(*details)
                if packet:packets.append(packet)
        for target in targets:
            for packet in packets:
                try:self.transports[0].sendto(packet,target)
                except OSError:pass
    async def _send_loop(self):
        while True:
            self._send_once()
            await asyncio.sleep(self.interval)
    def stop(self):
        if self.task is not None:self.task.cancel()
        self.task=None
        for transport in self.transports:
            try:transport.abort()
            except Exception:pass
        self.transports=[]
