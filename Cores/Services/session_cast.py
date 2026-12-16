import json,re
from datetime import datetime,timezone
from Cores.Services import evidence_service as _evidence
CAST_VERSION=2
DEFAULT_WIDTH=120
DEFAULT_HEIGHT=30
MIN_WIDTH=80
MAX_WIDTH=240
FRAME_KINDS=("cmd","out","exit","mark")
NOT_RECORDING="This evidence item is not a recording."
STILL_RECORDING="Stop the recording first: it is sealed and can be replayed or exported after it stops."
EMPTY_RECORDING="This recording has nothing to replay."
_UNSAFE_NAME_RE=re.compile(r"[^A-Za-z0-9._ -]+")
def _epoch(text):
    try:
        parsed=datetime.fromisoformat(str(text or "").strip().replace("Z","+00:00"))
    except Exception:
        return None
    if parsed.tzinfo is None:parsed=parsed.replace(tzinfo=timezone.utc)
    return parsed.timestamp()
def _exit_info(data):
    try:value=json.loads(data)
    except Exception:value={}
    if not isinstance(value,dict):value={}
    code=value.get("code")
    if isinstance(code,bool) or not isinstance(code,int):code=None
    duration=value.get("duration")
    if isinstance(duration,bool) or not isinstance(duration,(int,float)):duration=None
    return code,duration
def _exit_text(code,duration):
    took=_evidence._duration_text(duration) if duration is not None else ""
    return "["+("exit "+str(code) if code is not None else "no exit code")+(", "+took if took else "")+"]\n"
def _offsets(events,started_at):
    start=_epoch(started_at)
    raw=[]
    last=0.0
    for event in events:
        stamp=_epoch(event.get("ts"))
        if start is None and stamp is not None:start=stamp
        value=last if stamp is None or start is None else max(last,stamp-start)
        raw.append(value)
        last=value
    out=[]
    index=0
    while index<len(raw):
        end=index
        while end+1<len(raw) and raw[end+1]==raw[index]:end+=1
        count=end-index+1
        room=min(1.0,raw[end+1]-raw[index]) if end+1<len(raw) else 1.0
        for position in range(count):out.append(round(raw[index]+room*position/count,3))
        index=end+1
    return out
def frames(evidence,events):
    events=[event for event in events or [] if isinstance(event,dict) and event.get("kind") in FRAME_KINDS]
    times=_offsets(events,evidence.get("started_at"))
    out=[]
    markers=[]
    pending_command=None
    open_marker=None
    for event,time in zip(events,times):
        kind=event.get("kind")
        data=str(event.get("data") or "")
        if kind=="cmd":
            text="$ "+data+"\n"
            pending_command=data
            open_marker={"time":time,"end":None,"command":data,"code":None,"frame":len(out)}
            markers.append(open_marker)
        elif kind=="out":
            text=data
            if pending_command:
                text=_evidence._strip_echo(text,pending_command)
                pending_command=None
            text=_evidence._strip_prompt_tail(text).rstrip("\n")
            if not text:continue
            text+="\n"
        elif kind=="exit":
            pending_command=None
            code,duration=_exit_info(data)
            text=_exit_text(code,duration)
            if open_marker is not None:
                open_marker["end"]=time
                open_marker["code"]=code
                open_marker=None
        else:
            text="-- "+data+" --\n"
        out.append({"time":time,"kind":kind,"text":text})
    return out,markers
def _safe(text,do_redact):
    if not do_redact or not text:return text
    return _evidence.redact(text)[0]
def _must_redact(evidence):
    meta=evidence.get("meta") or {}
    return bool(meta.get("redact",True)) or _evidence.redact_enabled()
def _width(frame_list):
    longest=0
    for frame in frame_list:
        for line in frame["text"].split("\n"):longest=max(longest,len(line))
    return max(MIN_WIDTH,min(MAX_WIDTH,longest)) if longest>DEFAULT_WIDTH else DEFAULT_WIDTH
def build(evidence,events=None,do_redact=None):
    if not isinstance(evidence,dict) or evidence.get("kind")!="recording":raise ValueError(NOT_RECORDING)
    meta=evidence.get("meta") or {}
    if meta.get("state")=="recording":raise ValueError(STILL_RECORDING)
    do_redact=_must_redact(evidence) if do_redact is None else bool(do_redact)
    frame_list,markers=frames(evidence,evidence.get("events") if events is None else events)
    for frame in frame_list:frame["text"]=_safe(frame["text"],do_redact)
    for marker in markers:marker["command"]=_safe(marker["command"],do_redact)
    duration=frame_list[-1]["time"] if frame_list else 0.0
    return {"id":evidence.get("id"),"uid":evidence.get("uid") or "","title":_safe(str(evidence.get("title") or "Session recording"),do_redact),"started_at":evidence.get("started_at") or "","ended_at":evidence.get("ended_at") or "","shell":str(meta.get("shell") or ""),"target":evidence.get("target") or "","width":_width(frame_list),"height":DEFAULT_HEIGHT,"duration":duration,"redacted":do_redact,"frames":frame_list,"markers":markers}
def cast_lines(evidence,events=None,do_redact=None):
    replay=build(evidence,events,do_redact)
    if not replay["frames"]:raise ValueError(EMPTY_RECORDING)
    header={"version":CAST_VERSION,"width":replay["width"],"height":replay["height"],"timestamp":int(_epoch(replay["started_at"]) or 0),"duration":replay["duration"],"title":replay["title"],"env":{"TERM":"xterm-256color","SHELL":replay["shell"] or "shell"}}
    lines=[json.dumps(header,ensure_ascii=False)]
    starts={marker["frame"]:marker for marker in replay["markers"]}
    for index,frame in enumerate(replay["frames"]):
        if index in starts:lines.append(json.dumps([frame["time"],"m",starts[index]["command"][:200]],ensure_ascii=False))
        lines.append(json.dumps([frame["time"],"o",frame["text"].replace("\r\n","\n").replace("\n","\r\n")],ensure_ascii=False))
    return lines
def cast_text(evidence,events=None,do_redact=None):
    return "\n".join(cast_lines(evidence,events,do_redact))+"\n"
def default_filename(evidence):
    name=_UNSAFE_NAME_RE.sub("-",str(evidence.get("title") or "")).strip(" .-")[:80] or "session-recording"
    return name+".cast"
def replay(ident):
    return build(_evidence.get(ident))
def export(ident):
    evidence=_evidence.get(ident)
    lines=cast_lines(evidence)
    return {"filename":default_filename(evidence),"content":"\n".join(lines)+"\n","count":len(lines)-1}
