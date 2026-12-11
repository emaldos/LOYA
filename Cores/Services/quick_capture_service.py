import base64,html,io,os,sys,threading,time,uuid
from datetime import datetime
from Cores import common_db as _common_db
from Cores import global_hotkey as _global_hotkey
from Cores import settings_lock as _settings_lock
from Cores.Services import quick_space_service as _quick_space
SETTINGS_KEY="quick_capture"
INBOX_GROUP="Inbox"
INBOX_PREFIX="Inbox - "
NOTE_NAME_MAX=120
TEXT_MAX=100000
PREVIEW_EDGE=1600
PREVIEW_QUALITY=82
CROP_MIN_PIXELS=8
PENDING_SECONDS=900
CLIPBOARD_TEXT_FORMAT=13
CLIPBOARD_RETRIES=5
GTK_TIMEOUT_SECONDS=3.0
KIND_LABELS={"note":"Quick capture","clipboard":"Clipboard"}
IMAGE_LABELS={"screenshot":"Screenshot","clipboard":"Clipboard image"}
_PENDING={}
_PENDING_LOCK=threading.Lock()
def _text(value):return str(value if value is not None else "").replace("\x00","").strip()
def _settings_path():return os.path.join(_common_db.data_dir(),"settings.json")
def _security():
    from Cores.Services import security_service
    return security_service
def _projects():
    from Cores.Services.projects import store
    return store
def _project_time():
    from Cores.Services.projects import time_store
    return time_store
def _evidence():
    from Cores.Services import evidence_service
    return evidence_service
def _notes():
    from Cores.Services import notes_service
    return notes_service
def audit(event,detail,success=True):
    try:_security().log_audit_event(event,detail,success)
    except Exception:pass
def get_settings():
    try:stored=_settings_lock.read_settings(_settings_path())
    except Exception:stored={}
    raw=stored.get(SETTINGS_KEY) if isinstance(stored,dict) else None
    raw=raw if isinstance(raw,dict) else {}
    try:hotkey=_global_hotkey.normalize_hotkey(raw.get("hotkey") or _global_hotkey.DEFAULT_HOTKEY)
    except _global_hotkey.HotkeyError:hotkey=_global_hotkey.DEFAULT_HOTKEY
    inbox=raw.get("inbox_notes") if isinstance(raw.get("inbox_notes"),dict) else {}
    return {"enabled":raw.get("enabled") is True,"hotkey":hotkey,"last_project_uid":_text(raw.get("last_project_uid")),"inbox_notes":{_text(uid):int(note_id) for uid,note_id in inbox.items() if _text(uid) and str(note_id).isdigit()}}
def _store(patch):
    def mutate(stored):
        current=stored.get(SETTINGS_KEY) if isinstance(stored.get(SETTINGS_KEY),dict) else {}
        current.update(patch)
        stored[SETTINGS_KEY]=current
    if not _settings_lock.update_json(_settings_path(),mutate):raise ValueError("The settings could not be saved.")
    return get_settings()
def update_settings(patch):
    patch=patch if isinstance(patch,dict) else {}
    clean={}
    if "enabled" in patch:clean["enabled"]=patch.get("enabled") is True
    if "hotkey" in patch:clean["hotkey"]=_global_hotkey.normalize_hotkey(patch.get("hotkey"))
    if not clean:return get_settings()
    return _store(clean)
def project_choices():
    try:rows=_projects().list_projects()
    except Exception:rows=[]
    return [{"uid":row["uid"],"name":row["name"],"color":row.get("color","blue"),"status":row.get("status","active")} for row in rows if not row.get("archived")]
def default_project_uid(choices=None):
    choices=project_choices() if choices is None else choices
    known=[choice["uid"] for choice in choices]
    try:running=_project_time().running()
    except Exception:running=None
    if running and running.get("project_uid") in known:return running["project_uid"]
    last=get_settings()["last_project_uid"]
    if last in known:return last
    active=[choice["uid"] for choice in choices if choice.get("status")=="active"]
    return active[0] if active else ""
def _project(project_uid):
    uid=_text(project_uid)
    if not uid:return None
    project=_projects().by_uid(uid)
    if not project:raise ValueError("That project was not found.")
    if project.get("archived"):raise ValueError("That project is archived.")
    return project
def _remember_project(project_uid):
    try:_store({"last_project_uid":_text(project_uid)})
    except Exception:pass
def stamp(moment=None):return (moment or datetime.now()).strftime("%Y-%m-%d %H:%M")
def entry_html(text,kind="note",moment=None):
    lines=html.escape(text,quote=False).replace("\r\n","\n").replace("\r","\n").split("\n")
    return "<p><strong>"+KIND_LABELS.get(kind,KIND_LABELS["note"])+" "+stamp(moment)+"</strong></p><p>"+"<br>".join(lines)+"</p>"
def inbox_name(project_name):return (INBOX_PREFIX+_text(project_name))[:NOTE_NAME_MAX]
def _linked_note(project,note_id):
    try:return any(str(link.get("ref"))==str(note_id) for link in _projects().links(project["id"],"note"))
    except Exception:return False
def _inbox_note_id(project):
    notes=_notes()
    database=notes._db_path()
    known=get_settings()["inbox_notes"].get(project["uid"])
    if known and _linked_note(project,known):
        note=notes.note_by_id(known,database)
        if note and not note.get("archived"):return int(note["id"])
    wanted=inbox_name(project["name"])
    for note in notes._load_notes(database,True):
        if note.get("note_name")==wanted and not note.get("archived"):return int(note["id"])
    return None
def _remember_inbox(project_uid,note_id):
    inbox=dict(get_settings()["inbox_notes"])
    inbox[project_uid]=int(note_id)
    try:_store({"inbox_notes":inbox})
    except Exception:pass
def _append_to_inbox(project,content,notes_api):
    note_id=_inbox_note_id(project)
    if note_id is None:
        saved=notes_api.save(None,inbox_name(project["name"]),INBOX_GROUP,content,[],"inbox")
        note_id=int(saved["id"])
        try:_projects().link(project["id"],[{"kind":"note","ref":str(note_id)}],"user")
        except ValueError:pass
    else:
        notes_api.append(note_id,content)
    if get_settings()["inbox_notes"].get(project["uid"])!=note_id:_remember_inbox(project["uid"],note_id)
    return note_id
def _append_to_quick_space(text,content):
    path=_quick_space._quick_space_path()
    stored=_quick_space._read_json(path,{})
    stored=stored if isinstance(stored,dict) else {}
    plain=_text(stored.get("text"))
    data={"html":str(stored.get("html") or "")+content,"text":(plain+"\n" if plain else "")+text,"wrap":stored.get("wrap") is not False}
    if not _quick_space._write_json(path,data):raise ValueError("Quick Space could not be saved.")
    return True
def save_text(text,project_uid,notes_api,kind="note"):
    if _common_db.is_locked():raise ValueError(_common_db.LOCKED_MESSAGE)
    body=str(text or "").replace("\x00","").strip()
    if not body:raise ValueError("There is nothing to save.")
    if len(body)>TEXT_MAX:raise ValueError("The text is longer than "+str(TEXT_MAX)+" characters.")
    kind=kind if kind in KIND_LABELS else "note"
    project=_project(project_uid)
    content=entry_html(body,kind)
    event="quick_capture_clipboard" if kind=="clipboard" else "quick_capture_note"
    if project is None:
        _append_to_quick_space(body,content)
        audit(event,"place=quick_space; chars="+str(len(body)))
        return {"place":"quick_space","note_id":None,"project_uid":"","project_name":"","content":content}
    note_id=_append_to_inbox(project,content,notes_api)
    _remember_project(project["uid"])
    audit(event,"place=inbox; project="+project["uid"]+"; note="+str(note_id)+"; chars="+str(len(body)))
    return {"place":"inbox","note_id":note_id,"project_uid":project["uid"],"project_name":project["name"],"content":content}
def _windows_clipboard_text():
    import ctypes
    user32=ctypes.WinDLL("user32",use_last_error=True)
    kernel32=ctypes.WinDLL("kernel32",use_last_error=True)
    user32.OpenClipboard.argtypes=[ctypes.c_void_p]
    user32.GetClipboardData.argtypes=[ctypes.c_uint];user32.GetClipboardData.restype=ctypes.c_void_p
    kernel32.GlobalLock.argtypes=[ctypes.c_void_p];kernel32.GlobalLock.restype=ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes=[ctypes.c_void_p]
    for attempt in range(CLIPBOARD_RETRIES):
        if user32.OpenClipboard(None):break
        time.sleep(0.03)
    else:raise ValueError("The clipboard is in use by another program.")
    try:
        handle=user32.GetClipboardData(CLIPBOARD_TEXT_FORMAT)
        if not handle:return ""
        pointer=kernel32.GlobalLock(handle)
        if not pointer:return ""
        try:return ctypes.wstring_at(pointer)
        finally:kernel32.GlobalUnlock(handle)
    finally:
        user32.CloseClipboard()
def _windows_clipboard():
    from PIL import Image,ImageGrab
    try:grabbed=ImageGrab.grabclipboard()
    except Exception:grabbed=None
    if isinstance(grabbed,Image.Image):return "image",grabbed
    return "text",_windows_clipboard_text()
def _on_gtk_main(work):
    from gi.repository import GLib
    box={};done=threading.Event()
    def call():
        try:box["value"]=work()
        except Exception as error:box["error"]=error
        done.set()
        return False
    GLib.idle_add(call)
    if not done.wait(GTK_TIMEOUT_SECONDS):raise ValueError("The clipboard did not answer.")
    if "error" in box:raise ValueError("The clipboard could not be read.")
    return box["value"]
def _gtk_clipboard():
    def work():
        import gi
        gi.require_version("Gtk","3.0")
        from gi.repository import Gdk,Gtk
        board=Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        picture=board.wait_for_image()
        if picture is not None:
            saved,data=picture.save_to_bufferv("png",[],[])
            if saved:return "image",bytes(data)
        return "text",board.wait_for_text() or ""
    kind,value=_on_gtk_main(work)
    if kind=="image":
        from PIL import Image
        return "image",Image.open(io.BytesIO(value))
    return kind,value
def read_clipboard_raw():
    if sys.platform.startswith("win"):return _windows_clipboard()
    if sys.platform.startswith("linux"):return _gtk_clipboard()
    raise ValueError("The clipboard is not supported on this system.")
def read_clipboard(reader=None):
    if _common_db.is_locked():raise ValueError(_common_db.LOCKED_MESSAGE)
    kind,value=(reader or read_clipboard_raw)()
    if kind=="image":return dict(begin_image(value,"clipboard"),kind="image")
    text=str(value or "").replace("\x00","")
    if not text.strip():return {"kind":"empty","text":""}
    return {"kind":"text","text":text[:TEXT_MAX],"truncated":len(text)>TEXT_MAX}
def grab_screen():
    from PIL import ImageGrab
    try:
        if sys.platform.startswith("win"):return ImageGrab.grab(all_screens=True)
        return ImageGrab.grab()
    except Exception:
        raise ValueError("A screenshot could not be taken on this desktop.")
def _preview(image):
    small=image.convert("RGB")
    small.thumbnail((PREVIEW_EDGE,PREVIEW_EDGE))
    buffer=io.BytesIO()
    small.save(buffer,"JPEG",quality=PREVIEW_QUALITY)
    return "data:image/jpeg;base64,"+base64.b64encode(buffer.getvalue()).decode("ascii")
def _forget_stale(now=None):
    now=time.time() if now is None else now
    for token in [token for token,item in _PENDING.items() if now-item["at"]>PENDING_SECONDS]:_PENDING.pop(token,None)
def begin_image(image,source):
    source=source if source in IMAGE_LABELS else "screenshot"
    token=uuid.uuid4().hex
    with _PENDING_LOCK:
        _PENDING.clear()
        _PENDING[token]={"image":image,"source":source,"at":time.time()}
    return {"token":token,"source":source,"width":int(image.width),"height":int(image.height),"preview":_preview(image)}
def begin_screenshot(grabber=None):
    if _common_db.is_locked():raise ValueError(_common_db.LOCKED_MESSAGE)
    return begin_image((grabber or grab_screen)(),"screenshot")
def discard(token=""):
    with _PENDING_LOCK:
        if _text(token):return _PENDING.pop(_text(token),None) is not None
        had=bool(_PENDING)
        _PENDING.clear()
        return had
def pending_count():
    with _PENDING_LOCK:return len(_PENDING)
def _fraction(value,default):
    try:number=float(value)
    except (TypeError,ValueError):return default
    return min(1.0,max(0.0,number))
def crop_box(width,height,area):
    if not isinstance(area,dict):return (0,0,int(width),int(height))
    left=_fraction(area.get("x"),0.0);top=_fraction(area.get("y"),0.0)
    right=min(1.0,left+_fraction(area.get("w"),1.0));bottom=min(1.0,top+_fraction(area.get("h"),1.0))
    box=(int(round(left*width)),int(round(top*height)),int(round(right*width)),int(round(bottom*height)))
    if box[2]-box[0]<CROP_MIN_PIXELS or box[3]-box[1]<CROP_MIN_PIXELS:raise ValueError("The selected area is too small.")
    return box
def _encode(image,limit):
    buffer=io.BytesIO()
    image.save(buffer,"PNG")
    if buffer.tell()<=limit:return buffer.getvalue(),"png"
    buffer=io.BytesIO()
    image.convert("RGB").save(buffer,"JPEG",quality=90)
    return buffer.getvalue(),"jpg"
def save_image(token,area=None,title="",project_uid=""):
    if _common_db.is_locked():raise ValueError(_common_db.LOCKED_MESSAGE)
    with _PENDING_LOCK:
        _forget_stale()
        item=_PENDING.get(_text(token))
    if item is None:raise ValueError("That capture is no longer available. Take it again.")
    project=_project(project_uid)
    image=item["image"]
    box=crop_box(image.width,image.height,area)
    cropped=image.crop(box) if box!=(0,0,image.width,image.height) else image
    evidence=_evidence()
    raw,extension=_encode(cropped,evidence.MAX_IMAGE_BYTES)
    moment=datetime.now()
    label=IMAGE_LABELS[item["source"]]
    name="capture-"+moment.strftime("%Y%m%d-%H%M%S")+"."+extension
    saved=evidence.save_image(name,base64.b64encode(raw).decode("ascii"),_text(title)[:200] or label+" "+moment.strftime("%Y-%m-%d %H:%M:%S"),project["uid"] if project else "")
    discard(token)
    if project:_remember_project(project["uid"])
    meta=saved.get("meta") if isinstance(saved.get("meta"),dict) else {}
    audit("quick_capture_screenshot" if item["source"]=="screenshot" else "quick_capture_clipboard","place=evidence; project="+(project["uid"] if project else "none")+"; evidence="+_text(saved.get("uid"))+"; width="+str(cropped.width)+"; height="+str(cropped.height)+"; bytes="+str(len(raw)))
    return {"place":"evidence","evidence_id":saved.get("id"),"evidence_uid":saved.get("uid"),"sealed":bool(meta.get("sha256")),"sha256":_text(meta.get("sha256")),"width":int(cropped.width),"height":int(cropped.height),"project_uid":project["uid"] if project else "","project_name":project["name"] if project else ""}
