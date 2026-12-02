import asyncio,json,math,struct
from Cores.Services.sync import crypto as sync_crypto
from Cores.Services.teamchat import limits
MAGIC=b"LC"
VERSION=1
HEADER=struct.Struct(">2sBBHHQ")
HEADER_SIZE=HEADER.size
TAG_SIZE=16
LENGTH_SIZE=4
FLAG_CRITICAL=1
PING=0x10
PONG=0x11
MSG=0x20
ACK=0x21
READ=0x22
ROOM_STATE=0x30
ROOM_LEAVE=0x31
REVOKE_NOTICE=0x32
SHARE_OFFER=0x40
SHARE_REQUEST=0x41
SHARE_CHUNK=0x42
FILE_OFFER=0x50
FILE_REQUEST=0x51
FILE_CHUNK=0x52
FILE_DONE=0x53
FILE_CANCEL=0x54
PRESENCE=0x60
CLOSE=0x7D
REKEY=0x7E
REKEY_ACK=0x7F
NAMES={PING:"PING",PONG:"PONG",MSG:"MSG",ACK:"ACK",READ:"READ",ROOM_STATE:"ROOM_STATE",ROOM_LEAVE:"ROOM_LEAVE",REVOKE_NOTICE:"REVOKE_NOTICE",SHARE_OFFER:"SHARE_OFFER",SHARE_REQUEST:"SHARE_REQUEST",SHARE_CHUNK:"SHARE_CHUNK",FILE_OFFER:"FILE_OFFER",FILE_REQUEST:"FILE_REQUEST",FILE_CHUNK:"FILE_CHUNK",FILE_DONE:"FILE_DONE",FILE_CANCEL:"FILE_CANCEL",PRESENCE:"PRESENCE",CLOSE:"CLOSE",REKEY:"REKEY",REKEY_ACK:"REKEY_ACK"}
KNOWN=frozenset(NAMES)
BINARY_TYPES=frozenset((SHARE_CHUNK,FILE_CHUNK))
CRITICAL_TYPES=frozenset((REKEY,REKEY_ACK))
CHUNK_PREFIX=struct.Struct(">16sI")
class FrameError(Exception):
    def __init__(self,reason):
        super().__init__(reason)
        self.reason=reason
class FrameClosed(FrameError):pass
async def read_frame(reader,limit,minimum=1):
    try:prefix=await reader.readexactly(LENGTH_SIZE)
    except (asyncio.IncompleteReadError,ConnectionError,OSError):raise FrameClosed("closed") from None
    length=int.from_bytes(prefix,"big")
    if length>limit:raise FrameError("oversize")
    if length<minimum:raise FrameError("undersize")
    try:return await reader.readexactly(length)
    except (asyncio.IncompleteReadError,ConnectionError,OSError):raise FrameClosed("closed") from None
def length_prefix(length):return int(length).to_bytes(LENGTH_SIZE,"big")
async def write_frame(writer,data):
    writer.write(length_prefix(len(data))+bytes(data))
    try:await writer.drain()
    except (ConnectionError,OSError):raise FrameClosed("closed") from None
def pack_header(frame_type,sequence,flags=0):return HEADER.pack(MAGIC,VERSION,int(frame_type),int(flags),0,int(sequence))
def unpack_header(data):
    if len(data)<HEADER_SIZE:raise FrameError("undersize")
    magic,version,frame_type,flags,reserved,sequence=HEADER.unpack_from(data)
    if magic!=MAGIC:raise FrameError("magic")
    if version!=VERSION:raise FrameError("version")
    if reserved!=0:raise FrameError("reserved")
    return frame_type,flags,sequence
def _no_constant(value):raise ValueError("constant")
def json_shape_ok(value,depth_max=limits.JSON_DEPTH_MAX,nodes_max=limits.JSON_NODES_MAX):
    stack=[(value,1)]
    nodes=0
    while stack:
        item,depth=stack.pop()
        nodes+=1
        if nodes>nodes_max or depth>depth_max:return False
        if isinstance(item,dict):stack.extend((child,depth+1) for child in item.values())
        elif isinstance(item,list):stack.extend((child,depth+1) for child in item)
        elif isinstance(item,float) and not math.isfinite(item):return False
    return True
def encode_json(value,limit=limits.JSON_BODY_MAX):
    if not isinstance(value,dict):raise FrameError("shape")
    data=sync_crypto.canonical(value)
    if len(data)>limit:raise FrameError("oversize")
    return data
def decode_json(data,limit=limits.JSON_BODY_MAX):
    if len(data)>limit:raise FrameError("oversize")
    try:value=json.loads(bytes(data).decode("utf-8"),parse_constant=_no_constant)
    except (UnicodeDecodeError,ValueError,RecursionError):raise FrameError("json") from None
    if not isinstance(value,dict) or not json_shape_ok(value):raise FrameError("shape")
    return value
def body_limit(frame_type):
    if frame_type in BINARY_TYPES:return CHUNK_PREFIX.size+limits.CHUNK_MAX
    if frame_type==MSG:return limits.MSG_BODY_MAX
    return limits.JSON_BODY_MAX
def pack_chunk(uid,index,data):
    uid=bytes.fromhex(uid) if isinstance(uid,str) else bytes(uid)
    if len(uid)!=16:raise FrameError("shape")
    if len(data)>limits.CHUNK_MAX:raise FrameError("oversize")
    if index<0 or index>0xFFFFFFFF:raise FrameError("shape")
    return CHUNK_PREFIX.pack(uid,int(index))+bytes(data)
def unpack_chunk(body):
    if len(body)<CHUNK_PREFIX.size:raise FrameError("undersize")
    if len(body)>CHUNK_PREFIX.size+limits.CHUNK_MAX:raise FrameError("oversize")
    uid,index=CHUNK_PREFIX.unpack_from(body)
    return {"uid":uid.hex(),"index":index,"data":bytes(body[CHUNK_PREFIX.size:])}
async def send_json(writer,value,limit):
    data=encode_json(value,limit)
    await write_frame(writer,data)
async def receive_json(reader,limit):return decode_json(await read_frame(reader,limit),limit)
