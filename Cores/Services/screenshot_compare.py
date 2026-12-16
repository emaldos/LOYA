import io,json,os
from datetime import datetime,timezone
from Cores import common_db
from Cores import settings_lock as _settings_lock
HASH_SIZE=8
GRID=16
SAMPLE=64
CELL_DELTA=24
THRESHOLD_DEFAULT=0.1
THRESHOLD_MIN=0.01
THRESHOLD_MAX=0.9
PREVIOUS_SCAN=2000
FEED_MAX=500
URL_MAX=2048
SETTINGS_KEY="screenshot_compare"
def _now():return datetime.now(timezone.utc).isoformat(timespec="seconds")
def _meta(text):
    try:data=json.loads(text or "{}")
    except (TypeError,ValueError):return {}
    return data if isinstance(data,dict) else {}
def clean_url(url):return " ".join(str(url or "").replace("\x00","").split()).split("#",1)[0][:URL_MAX]
def clean_settings(raw):
    raw=raw if isinstance(raw,dict) else {}
    try:threshold=float(raw.get("threshold",THRESHOLD_DEFAULT))
    except (TypeError,ValueError):threshold=THRESHOLD_DEFAULT
    if threshold!=threshold:threshold=THRESHOLD_DEFAULT
    return {"enabled":raw.get("enabled") is not False,"threshold":round(max(THRESHOLD_MIN,min(THRESHOLD_MAX,threshold)),4)}
def settings():
    try:data=_settings_lock.read_json(os.path.join(common_db.data_dir(),"settings.json"),{})
    except Exception:data={}
    return clean_settings(data.get(SETTINGS_KEY) if isinstance(data,dict) else None)
def fingerprint(raw):
    from PIL import Image
    with Image.open(io.BytesIO(raw)) as image:
        width,height=image.size
        image.draft("L",(SAMPLE*4,SAMPLE*4))
        sample=image.convert("L").resize((SAMPLE,SAMPLE),Image.Resampling.BOX)
    small=sample.resize((HASH_SIZE+1,HASH_SIZE),Image.Resampling.BOX)
    pixels=list(small.tobytes())
    bits="".join("1" if pixels[row*(HASH_SIZE+1)+column]>pixels[row*(HASH_SIZE+1)+column+1] else "0" for row in range(HASH_SIZE) for column in range(HASH_SIZE))
    cells=list(sample.resize((GRID,GRID),Image.Resampling.BOX).tobytes())
    return {"dhash":"%016x"%int(bits,2),"grid":cells,"grid_size":GRID,"width":int(width),"height":int(height)}
def _valid(found):return isinstance(found,dict) and isinstance(found.get("dhash"),str) and isinstance(found.get("grid"),list) and len(found["grid"])==GRID*GRID and found.get("grid_size")==GRID
def compare(old,new,threshold=THRESHOLD_DEFAULT):
    if not _valid(old) or not _valid(new):raise ValueError("Both screenshots need a fingerprint.")
    distance=bin(int(old["dhash"],16)^int(new["dhash"],16)).count("1")
    cells=[index for index,(before,after) in enumerate(zip(old["grid"],new["grid"])) if abs(int(before)-int(after))>CELL_DELTA]
    ratio=round(len(cells)/float(GRID*GRID),4)
    size_changed=(old.get("width"),old.get("height"))!=(new.get("width"),new.get("height"))
    return {"ratio":ratio,"distance":distance,"cells":cells,"grid":GRID,"size_changed":size_changed,"threshold":threshold,"flagged":ratio>=threshold}
def _previous(cur,uid,url,project_uid):
    rows=cur.execute("SELECT uid,meta,project_uid FROM ReportEvidence WHERE kind='image' AND uid<>? AND meta LIKE ? ORDER BY id DESC LIMIT ?",(uid,'%"screenshot_url"%',PREVIOUS_SCAN)).fetchall()
    for found_uid,meta_text,found_project in rows:
        meta=_meta(meta_text)
        if meta.get("screenshot_url")==url and str(found_project or "")==project_uid and _valid(meta.get("screenshot_fingerprint")):return str(found_uid),meta["screenshot_fingerprint"]
    return "",None
def record(evidence,url,raw):
    evidence=evidence if isinstance(evidence,dict) else {}
    uid=str(evidence.get("uid") or "");url=clean_url(url)
    if not uid or not url or not raw:return None
    try:found=fingerprint(raw)
    except Exception:return None
    options=settings()
    from Cores.Services import evidence_service as _evidence
    con=_evidence._con()
    try:
        cur=con.cursor()
        row=cur.execute("SELECT meta,project_uid FROM ReportEvidence WHERE uid=?",(uid,)).fetchone()
        if not row:return None
        meta=_meta(row[0]);project_uid=str(row[1] or "")
        result=None
        if options["enabled"]:
            previous_uid,previous=_previous(cur,uid,url,project_uid)
            if previous is not None:
                result=dict(compare(previous,found,options["threshold"]),previous_uid=previous_uid,current_uid=uid,url=url,at=_now())
                meta["screenshot_compare"]={key:value for key,value in result.items() if key not in ("current_uid","url")}
        meta["screenshot_url"]=url;meta["screenshot_fingerprint"]=found
        cur.execute("UPDATE ReportEvidence SET meta=? WHERE uid=?",(json.dumps(meta,ensure_ascii=False),uid))
        con.commit()
        return result
    finally:con.close()
def record_safely(evidence,url,raw):
    try:return record(evidence,url,raw)
    except Exception:return None
def changed_screenshots(project_uid=None,project_uids=None,limit=FEED_MAX):
    from Cores.Services import evidence_service as _evidence
    if common_db.db_locked():return []
    con=_evidence._con()
    try:rows=con.execute("SELECT uid,meta,project_uid,created_at FROM ReportEvidence WHERE kind='image' AND meta LIKE ? ORDER BY id DESC LIMIT ?",('%"screenshot_compare"%',limit)).fetchall()
    finally:con.close()
    allowed=set(project_uids or ())
    out=[]
    for uid,meta_text,found_project,created_at in rows:
        found_project=str(found_project or "")
        if project_uid is not None and found_project!=project_uid:continue
        if project_uid is None and found_project and found_project not in allowed:continue
        meta=_meta(meta_text);result=meta.get("screenshot_compare")
        if not isinstance(result,dict) or result.get("flagged") is not True:continue
        cells=[int(cell) for cell in result.get("cells") or [] if isinstance(cell,int) and not isinstance(cell,bool) and 0<=cell<GRID*GRID]
        out.append({"current_uid":str(uid),"previous_uid":str(result.get("previous_uid") or ""),"url":clean_url(meta.get("screenshot_url")),"at":str(result.get("at") or created_at or ""),"ratio":float(result.get("ratio") or 0),"distance":int(result.get("distance") or 0),"grid":GRID,"cells":cells,"size_changed":bool(result.get("size_changed"))})
    return out
