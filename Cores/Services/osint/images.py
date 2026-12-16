import base64,hashlib,io,os
from Cores.Services.osint import model as _model
THUMB_MAX=256
IMAGE_MAX_BYTES=10*1024*1024
PIXELS_MAX=80*1000*1000
NAME_MAX=120
GPS_TAG=0x8825
EXIF_TAGS=((271,"Camera maker"),(272,"Camera model"),(305,"Software"),(306,"Taken"),(315,"Artist"))
UNAVAILABLE="Images cannot be read on this install."
def _pillow():
    try:
        from PIL import Image
        return Image
    except Exception:raise ValueError(UNAVAILABLE) from None
def clean_name(name):
    base=os.path.basename(str(name or "").replace("\\","/")).replace("\x00","")
    return _model.text(base,NAME_MAX) or "image"
def _mime(raw):
    from Cores.Services import evidence_service as _evidence
    return _evidence.image_mime(raw)
def _ratio(value):
    try:return float(value)
    except (TypeError,ValueError,ZeroDivisionError):return None
def _degrees(parts,direction):
    if not isinstance(parts,(list,tuple)) or len(parts)!=3:return None
    numbers=[_ratio(part) for part in parts]
    if any(number is None for number in numbers):return None
    value=numbers[0]+numbers[1]/60+numbers[2]/3600
    if str(direction or "").strip().upper()[:1] in ("S","W"):value=-value
    return value
def read_meta(image):
    out={"fields":{},"gps":"","has_gps":False}
    try:exif=image.getexif()
    except Exception:return out
    for tag,label in EXIF_TAGS:
        value=exif.get(tag)
        if isinstance(value,bytes):value=value.decode("utf-8","replace")
        value=_model.text(value,200) if value is not None else ""
        if value:out["fields"][label]=value
    try:gps=exif.get_ifd(GPS_TAG)
    except Exception:gps={}
    if gps:
        out["has_gps"]=True
        latitude=_degrees(gps.get(2),gps.get(1));longitude=_degrees(gps.get(4),gps.get(3))
        if latitude is not None and longitude is not None and abs(latitude)<=90 and abs(longitude)<=180:out["gps"]="%.6f, %.6f"%(latitude,longitude)
    return out
def strip_gps(image,raw,mime):
    formats={"image/jpeg":"JPEG","image/png":"PNG","image/webp":"WEBP"}
    if mime not in formats:return raw
    exif=image.getexif()
    if GPS_TAG in exif:del exif[GPS_TAG]
    buffer=io.BytesIO()
    options={"exif":exif.tobytes()}
    if mime=="image/jpeg":options.update(quality=95,subsampling="keep") if image.format=="JPEG" else options.update(quality=95)
    try:image.save(buffer,format=formats[mime],**options)
    except Exception:
        buffer=io.BytesIO()
        image.save(buffer,format=formats[mime])
    return buffer.getvalue()
def make_thumbnail(image):
    from PIL import ImageOps
    try:work=ImageOps.exif_transpose(image)
    except Exception:work=image
    work=work.copy()
    work.thumbnail((THUMB_MAX,THUMB_MAX))
    alpha=work.mode in ("RGBA","LA") or (work.mode=="P" and "transparency" in work.info)
    buffer=io.BytesIO()
    if alpha:
        work.convert("RGBA").save(buffer,format="PNG",optimize=True)
        return "image/png",buffer.getvalue()
    work.convert("RGB").save(buffer,format="JPEG",quality=82)
    return "image/jpeg",buffer.getvalue()
def data_uri(mime,data):return "data:"+mime+";base64,"+base64.b64encode(bytes(data)).decode("ascii")
def prepare(raw,keep_gps):
    if not isinstance(raw,(bytes,bytearray)) or not raw:raise ValueError("The image is empty.")
    raw=bytes(raw)
    if len(raw)>IMAGE_MAX_BYTES:raise ValueError("The image is larger than 10 MB.")
    Image=_pillow()
    if raw[:2]==b"BM":raw=_bmp_to_png(Image,raw)
    mime=_mime(raw)
    if not mime:raise ValueError("Only PNG, JPEG, GIF, WebP and BMP images can become an Image node.")
    try:
        image=Image.open(io.BytesIO(raw))
        if image.width*image.height>PIXELS_MAX:raise ValueError("The image has too many pixels.")
        image.load()
    except ValueError:raise
    except Exception:raise ValueError("The image could not be read.") from None
    meta=read_meta(image)
    stored=raw
    if meta["has_gps"] and not keep_gps:stored=strip_gps(image,raw,mime)
    thumb_mime,thumb=make_thumbnail(image)
    return {"mime":mime,"stored":stored,"width":int(image.width),"height":int(image.height),"meta":meta,"thumb_mime":thumb_mime,"thumb":thumb,"sha256":hashlib.sha256(stored).hexdigest(),"gps_removed":meta["has_gps"] and not keep_gps and stored is not raw}
def _bmp_to_png(Image,raw):
    try:
        image=Image.open(io.BytesIO(raw))
        if image.format!="BMP" or image.width*image.height>PIXELS_MAX:return raw
        buffer=io.BytesIO()
        image.convert("RGBA" if image.mode in ("RGBA","LA") else "RGB").save(buffer,format="PNG")
        return buffer.getvalue()
    except Exception:return raw
def save_thumb(workspace_id,target_id,ref,mime,data,evidence_uid,con):
    from Cores import db_driver as _db_driver
    con.execute("INSERT INTO OsintThumbs(workspace_id,target_id,ref,mime,data,evidence_uid,created_at) VALUES(?,?,?,?,?,?,?) ON CONFLICT(workspace_id,target_id,ref) DO UPDATE SET mime=excluded.mime,data=excluded.data,evidence_uid=excluded.evidence_uid,created_at=excluded.created_at",(workspace_id,target_id,ref,mime,_db_driver.Binary(data),evidence_uid,_model.now()))
def refs(workspace_id,target_id):
    if not _model.tables_ready():return set()
    with _model.connection() as con:return {row[0] for row in con.execute("SELECT ref FROM OsintThumbs WHERE workspace_id=? AND target_id=?",(workspace_id,target_id)).fetchall()}
def thumbnail(workspace_id,ref,target_id=""):
    ref=_model.clean_ref(ref)
    if not _model.tables_ready():return {"data_uri":""}
    sql="SELECT mime,data FROM OsintThumbs WHERE workspace_id=? AND ref=?";values=[workspace_id,ref]
    if target_id:
        sql+=" AND target_id=?";values.append(target_id)
    with _model.connection() as con:row=con.execute(sql+" LIMIT 1",values).fetchone()
    if not row or not row[1] or row[0] not in ("image/png","image/jpeg"):return {"data_uri":""}
    return {"data_uri":data_uri(row[0],row[1])}
def drop_refs(workspace_id,target_id,found,con):
    removed=0
    for ref in found:removed+=con.execute("DELETE FROM OsintThumbs WHERE workspace_id=? AND target_id=? AND ref=?",(workspace_id,target_id,ref)).rowcount
    return removed
def move_ref(workspace_id,target_id,old_ref,new_ref,con):
    row=con.execute("SELECT mime,data,evidence_uid FROM OsintThumbs WHERE workspace_id=? AND target_id=? AND ref=?",(workspace_id,target_id,old_ref)).fetchone()
    if not row:return False
    con.execute("DELETE FROM OsintThumbs WHERE workspace_id=? AND target_id=? AND ref=?",(workspace_id,target_id,old_ref))
    if not con.execute("SELECT 1 FROM OsintThumbs WHERE workspace_id=? AND target_id=? AND ref=?",(workspace_id,target_id,new_ref)).fetchone():save_thumb(workspace_id,target_id,new_ref,row[0],bytes(row[1]),row[2],con)
    return True
def delete_target(workspace_id,target_id,con):return con.execute("DELETE FROM OsintThumbs WHERE workspace_id=? AND target_id=?",(workspace_id,target_id)).rowcount
