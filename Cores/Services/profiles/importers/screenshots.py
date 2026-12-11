import hashlib,json,os,re,sqlite3,stat
from html.parser import HTMLParser
from pathlib import Path,PureWindowsPath
from urllib.parse import quote
from Cores.Services.profiles.importers import recon as _recon
SCREENSHOT_MAX=8*1024*1024
SCREENSHOTS_MAX=2000
ROWS_MAX=5000
DATABASE_MAX=512*1024*1024
REPORT_PAGES_MAX=50
TECH_MAX=50
URLS_MAX=50
PNG_MAGIC=b"\x89PNG\r\n\x1a\n"
JPEG_MAGIC=b"\xff\xd8\xff"
FORMATS=("gowitness","aquatone","eyewitness")
REPORT_FILES=(("aquatone","aquatone_session.json"),("gowitness","gowitness.jsonl"),("gowitness","gowitness.json"),("gowitness","gowitness.sqlite3"),("gowitness","gowitness.db"),("eyewitness","report.html"))
SCREENSHOT_FOLDERS=("screenshots","screens")
GOWITNESS_TABLES=(("results","result_id","file_name"),("urls","url_id","filename"))
NO_FOLDER_REASON="Choose the report folder to attach the screenshots"
_EYEWITNESS_RX=re.compile(r"eyewitness",re.I)
_STATUS_RX=re.compile(r"^\s*(\d{3})\b")
def _scan():
    from Cores.Services import scan_import
    return scan_import
def _text(value,limit=300):return _recon._text(value,limit)
def _list(value):return value if isinstance(value,list) else []
def _dict(value):return value if isinstance(value,dict) else {}
def _entry(url,final_url="",status="",title="",server="",tech=(),addresses=(),screenshot=""):
    return {"url":_text(url,2048),"final_url":_text(final_url,2048),"status":_text(status,10),"title":_text(title,200),"server":_text(server,120),"tech":[_text(item,100) for item in tech if _text(item,100)][:TECH_MAX],"addresses":[_text(item,60) for item in addresses if _text(item,60)][:20],"screenshot":str(screenshot or "")[:1000]}
def _header_value(headers,name,key_name="key"):
    for header in _list(headers):
        header=_dict(header)
        if _text(header.get(key_name),100).lower()==name:return _text(header.get("value"),120)
    return ""
def _gowitness_entry(item):
    if item.get("failed") is True:return None
    tech=[value if isinstance(value,str) else _dict(value).get("value") for value in _list(item.get("technologies"))]
    addresses=[_dict(row).get("remote_ip") or _dict(row).get("ip") for row in _list(item.get("network"))]
    return _entry(item.get("url"),item.get("final_url"),item.get("response_code"),item.get("title"),_header_value(item.get("headers"),"server"),tech,addresses+[item.get("ip")],item.get("file_name") or item.get("filename"))
def looks_gowitness(item):return isinstance(item,dict) and "url" in item and ("file_name" in item or "filename" in item) and any(key in item for key in ("response_code","probed_at","perception_hash"))
def looks_aquatone(item):
    pages=_dict(item).get("pages") if isinstance(item,dict) else None
    return isinstance(pages,dict) and any(isinstance(page,dict) and "url" in page and ("screenshotPath" in page or "pageTitle" in page or "hasScreenshot" in page) for page in list(pages.values())[:20])
def looks_eyewitness(head):
    lowered=head[:20000].lower()
    return ("<html" in lowered or "<!doctype html" in lowered) and bool(_EYEWITNESS_RX.search(head[:20000]))
def detect(head,text):
    stripped=head.lstrip(chr(0xfeff)+" \t\r\n")
    if stripped[:1] in ("[","{"):
        items=[item for item in _scan()._json_objects(text)[:50] if isinstance(item,dict)]
        if items and looks_aquatone(items[0]):return "aquatone"
        if items and looks_gowitness(items[0]):return "gowitness"
        return ""
    return "eyewitness" if looks_eyewitness(stripped) else ""
def _gowitness_text(text):
    items=[item for item in _scan()._json_objects(text)[:ROWS_MAX] if looks_gowitness(item)]
    if not items:raise ValueError("This is not gowitness JSON output.")
    return [entry for entry in (_gowitness_entry(item) for item in items) if entry]
def _aquatone_text(text):
    data=next((item for item in _scan()._json_objects(text) if looks_aquatone(item)),None)
    if data is None:raise ValueError("This is not an aquatone session file (aquatone_session.json).")
    entries=[]
    for page in list(data["pages"].values())[:ROWS_MAX]:
        page=_dict(page)
        if not page.get("url"):continue
        status=_STATUS_RX.match(str(page.get("status") or ""))
        tech=[_dict(tag).get("text") for tag in _list(page.get("tags"))]
        screenshot=page.get("screenshotPath") if page.get("hasScreenshot") is not False else ""
        entries.append(_entry(page.get("url"),"",status.group(1) if status else "",page.get("pageTitle"),_header_value(page.get("headers"),"server","name"),tech,_list(page.get("addrs")),screenshot))
    return entries
class _EyeWitnessReport(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows=[];self.row=None
    def handle_starttag(self,tag,attrs):
        attributes=dict(attrs)
        if tag=="tr":self.row={"links":[],"texts":[],"images":[]}
        if self.row is None:return
        if tag=="a" and attributes.get("href"):self.row["links"].append(str(attributes["href"])[:2048])
        if tag=="img" and attributes.get("src"):self.row["images"].append(str(attributes["src"])[:1000])
    def handle_endtag(self,tag):
        if tag=="tr" and self.row is not None:
            if len(self.rows)<ROWS_MAX:self.rows.append(self.row)
            self.row=None
    def handle_data(self,data):
        if self.row is not None and data.strip() and len(self.row["texts"])<500:self.row["texts"].append(" ".join(data.split())[:500])
def _after(texts,label):
    for position,text in enumerate(texts):
        if text.lower().startswith(label):
            rest=text[len(label):].strip()
            if rest:return rest
            if position+1<len(texts):return texts[position+1]
    return ""
def _eyewitness_text(text,marker=True):
    if marker and not looks_eyewitness(text):raise ValueError("This is not an EyeWitness HTML report.")
    parser=_EyeWitnessReport()
    try:
        parser.feed(text);parser.close()
    except (ValueError,AssertionError) as error:raise ValueError("The EyeWitness report could not be read (%s)."%str(error)[:200]) from None
    entries=[]
    for row in parser.rows:
        url=next((link for link in row["links"] if link.lower().startswith(("http://","https://"))),"")
        if not url:continue
        image=next((source for source in row["images"] if not source.lower().startswith(("http:","https:","data:"))),"")
        status=_STATUS_RX.match(_after(row["texts"],"response code:"))
        entries.append(_entry(url,"",status.group(1) if status else "",_after(row["texts"],"page title:"),_after(row["texts"],"server:"),(),[_after(row["texts"],"resolved to:")],image))
    return entries
def _within(root,path):
    root=os.path.normcase(root);path=os.path.normcase(path)
    return path==root or path.startswith(root.rstrip("\\/")+os.sep)
def _has_link(root,path):
    current=root
    for part in os.path.relpath(path,root).split(os.sep):
        current=os.path.join(current,part)
        if os.path.islink(current) or (hasattr(os.path,"isjunction") and os.path.isjunction(current)):return True
    return False
def _root(folder):
    folder=str(folder or "").strip()
    if not folder:return ""
    if "\x00" in folder or not os.path.isabs(folder):raise ValueError("The report folder must be a full path.")
    if os.path.islink(folder) or not os.path.isdir(folder):raise ValueError("The report folder does not exist or is a link.")
    return os.path.realpath(folder)
def _image_type(head):
    if head.startswith(PNG_MAGIC):return "png"
    if head.startswith(JPEG_MAGIC):return "jpg"
    return ""
def _read_image(path):
    flags=os.O_RDONLY|getattr(os,"O_BINARY",0)|getattr(os,"O_NOFOLLOW",0)
    handle=os.open(path,flags)
    try:
        info=os.fstat(handle)
        if not stat.S_ISREG(info.st_mode):return None,"Not a regular file"
        if info.st_size>SCREENSHOT_MAX:return None,"Larger than %d MB"%(SCREENSHOT_MAX//(1024*1024))
        digest=hashlib.sha256();size=0;head=b""
        while True:
            chunk=os.read(handle,65536)
            if not chunk:break
            if not head:head=chunk[:16]
            size+=len(chunk)
            if size>SCREENSHOT_MAX:return None,"Larger than %d MB"%(SCREENSHOT_MAX//(1024*1024))
            digest.update(chunk)
    finally:os.close(handle)
    kind=_image_type(head)
    if not kind:return None,"Not a PNG or JPEG image"
    return {"sha256":digest.hexdigest(),"size":size,"type":kind},""
def resolve_screenshot(root,relative):
    relative=str(relative or "").strip().replace("\\","/")
    if not root or not relative:return None,""
    if "\x00" in relative or relative.lower().startswith(("http:","https:","data:","file:")):return None,"Not a file in the report folder"
    if os.path.isabs(relative) or re.match(r"^[A-Za-z]:",relative):candidates=[relative]
    elif "/" in relative:candidates=[relative,relative.rpartition("/")[2]]+[folder+"/"+relative.rpartition("/")[2] for folder in SCREENSHOT_FOLDERS]
    else:candidates=[relative]+[folder+"/"+relative for folder in SCREENSHOT_FOLDERS]
    for candidate in candidates:
        path=os.path.normpath(candidate if os.path.isabs(candidate) or re.match(r"^[A-Za-z]:",candidate) else os.path.join(root,candidate))
        if not _within(root,path):return None,"Outside the report folder"
        if not os.path.lexists(path):continue
        if _has_link(root,path):return None,"A link, not a file"
        if not _within(root,os.path.realpath(path)):return None,"Outside the report folder"
        try:found,reason=_read_image(path)
        except OSError:return None,"Could not be read"
        if found is None:return None,reason
        found["path"]=os.path.realpath(path)
        return found,""
    return None,"File not found"
def _screenshots(entries,options,warnings):
    options=options if isinstance(options,dict) else {}
    try:root=_root(options.get("folder"))
    except ValueError as error:
        warnings.append({"path":"screenshots","value":"","reason":str(error)});return []
    wanted=[entry for entry in entries if entry["screenshot"]]
    if not root:
        if wanted:warnings.append({"path":"screenshots","value":"%d files"%len(wanted),"reason":NO_FOLDER_REASON})
        return []
    out=[];seen=set()
    for entry in wanted:
        if len(out)>=SCREENSHOTS_MAX:break
        found,reason=resolve_screenshot(root,entry["screenshot"])
        if found is None:
            if reason and len(warnings)<500:warnings.append({"path":"screenshots","value":os.path.basename(entry["screenshot"].replace("\\","/"))[:200],"reason":reason})
            continue
        if found["path"] in seen:continue
        seen.add(found["path"])
        out.append({"url":entry["final_url"] or entry["url"],"path":found["path"],"sha256":found["sha256"],"size":found["size"],"type":found["type"]})
    return out
def _emit(entries,collector,options):
    scan=_scan()
    applications={};warnings=[]
    for entry in entries:
        url=entry["final_url"] or entry["url"]
        parts=scan._url_parts(url) or scan._url_parts(entry["url"])
        if not parts:continue
        ip=next((scan._ip_or_empty(address) for address in entry["addresses"] if scan._ip_or_empty(address)),"")
        hostname="" if scan._ip_or_empty(parts["host"]) else parts["host"]
        host=collector.host(ip or parts["host"],hostname)
        if host is None:continue
        collector.add_url(host,parts["base"])
        collector.add_port(host,scan._port(parts["port"],"tcp","open",parts["scheme"],"",entry["server"]))
        record=applications.get(parts["base"])
        if record is None:
            name="%s (%s)"%(entry["title"],parts["base"]) if entry["title"] else parts["base"]
            record=applications[parts["base"]]={"match":{"urls":parts["base"]},"fields":{"application_name":name[:300],"application_type":"Website","urls":[parts["base"]],"hosting_host":{"match":scan._host_match(host)},"technology_stack":[],"extra":[]}}
        fields=record["fields"]
        full=url.split("#",1)[0][:2048]
        if full!=parts["base"] and full not in fields["urls"] and len(fields["urls"])<URLS_MAX:fields["urls"].append(full)
        for technology in entry["tech"]+[entry["server"]]:
            if technology and technology.lower() not in {item.lower() for item in fields["technology_stack"]} and len(fields["technology_stack"])<TECH_MAX:fields["technology_stack"].append(technology)
        for label,value in (("HTTP status","%s %s"%(entry["status"],full) if entry["status"].isdigit() else ""),("Server",entry["server"])):
            extra={"label":label,"value":value}
            if value and extra not in fields["extra"] and len(fields["extra"])<URLS_MAX:fields["extra"].append(extra)
    for record in applications.values():
        for key in ("technology_stack","extra"):
            if not record["fields"][key]:record["fields"].pop(key)
    screenshots=_screenshots(entries,options,warnings)
    out=_recon._extras({"applications":list(applications.values())},None,warnings)
    out["screenshots"]=screenshots
    return out
def gowitness(text,collector,options=None):return _emit(_gowitness_text(text),collector,options)
def aquatone(text,collector,options=None):return _emit(_aquatone_text(text),collector,options)
def eyewitness(text,collector,options=None):return _emit(_eyewitness_text(text),collector,options)
def _columns(con,table):return {row[1] for row in con.execute("SELECT * FROM pragma_table_info(?)",(table,)).fetchall()}
def _sqlite_uri(path,windows=None):
    windows=os.name=="nt" if windows is None else windows
    text=str(path)
    if windows and text.startswith("\\\\?\\"):text="\\\\"+text[8:] if text[4:8].upper()=="UNC\\" else text[4:]
    if windows and text.startswith(("\\\\","//")):return "file://"+quote(PureWindowsPath(text).as_posix(),safe="/:$")+"?mode=ro&immutable=1"
    return Path(path).resolve().as_uri()+"?mode=ro&immutable=1"
def _gowitness_database(path):
    if os.path.getsize(path)>DATABASE_MAX:raise ValueError("The gowitness database is larger than %d MB."%(DATABASE_MAX//(1024*1024)))
    shared=str(path).startswith(("\\\\","//"))
    try:
        con=sqlite3.connect(_sqlite_uri(path),uri=True,timeout=2)
        con.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchall()
    except sqlite3.Error as error:raise ValueError("The gowitness database could not be opened (%s).%s"%(str(error)[:200]," It is in a WSL or network folder: copy the report folder to this computer and choose the copy." if shared else "")) from None
    try:
        con.execute("PRAGMA query_only=ON")
        con.execute("PRAGMA trusted_schema=OFF")
        tables={row[0] for row in con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        found=next(((table,link,file_column) for table,link,file_column in GOWITNESS_TABLES if table in tables),None)
        if found is None:raise ValueError("This database has no gowitness results table.")
        table,link,file_column=found
        columns=_columns(con,table)
        wanted=[name for name in ("id","url","final_url","response_code","title",file_column,"failed") if name in columns]
        if "url" not in wanted or "id" not in wanted:raise ValueError("This database has no gowitness results table.")
        rows=[dict(zip(wanted,row)) for row in con.execute("SELECT %s FROM %s ORDER BY id LIMIT ?"%(",".join(wanted),table),(ROWS_MAX,)).fetchall()]
        extras={row["id"]:{"headers":[],"technologies":[]} for row in rows}
        if "headers" in tables and {link,"key","value"}<=_columns(con,"headers"):
            for owner,key,value in con.execute("SELECT %s,key,value FROM headers WHERE lower(key)='server' LIMIT ?"%link,(ROWS_MAX*4,)).fetchall():
                if owner in extras:extras[owner]["headers"].append({"key":key,"value":value})
        if "technologies" in tables and {link,"value"}<=_columns(con,"technologies"):
            for owner,value in con.execute("SELECT %s,value FROM technologies LIMIT ?"%link,(ROWS_MAX*TECH_MAX,)).fetchall():
                if owner in extras and len(extras[owner]["technologies"])<TECH_MAX:extras[owner]["technologies"].append(value)
    except sqlite3.Error as error:raise ValueError("The gowitness database could not be read (%s)."%str(error)[:200]) from None
    finally:con.close()
    entries=[]
    for row in rows:
        if row.get("failed") in (1,True):continue
        item=dict(row,file_name=row.get(file_column),**extras[row["id"]])
        entries.append(_gowitness_entry(item))
    return [entry for entry in entries if entry]
def _read_text(path):
    if os.path.islink(path) or not os.path.isfile(path):raise ValueError("The report file is missing or is a link.")
    return _scan().read_file(path).replace("\r\n","\n")
def find_report(folder,fmt="auto"):
    root=_root(folder)
    if not root:raise ValueError("Choose the report folder.")
    for found,name in REPORT_FILES:
        if fmt not in ("auto","",None) and fmt!=found:continue
        path=os.path.join(root,name)
        if os.path.isfile(path) and not os.path.islink(path):return found,path
    if fmt in ("auto","","gowitness",None):
        for name in sorted(os.listdir(root))[:5000]:
            path=os.path.join(root,name)
            if name.lower().endswith(".jsonl") and os.path.isfile(path) and not os.path.islink(path):return "gowitness",path
    raise ValueError("No gowitness, aquatone or EyeWitness report was found in this folder.")
def parse_folder(folder,collector,fmt="auto",options=None):
    found,path=find_report(folder,fmt)
    options=dict(options if isinstance(options,dict) else {},folder=folder)
    if found=="gowitness" and path.lower().endswith((".sqlite3",".db")):return found,_emit(_gowitness_database(path),collector,options)
    if found=="eyewitness":
        root=os.path.dirname(path)
        pages=[os.path.join(root,name) for name in sorted(os.listdir(root)) if re.fullmatch(r"report(?:_page\d{1,4})?\.html",name,re.I)][:REPORT_PAGES_MAX]
        entries=[]
        for position,page in enumerate(pages):
            if len(entries)>=ROWS_MAX:break
            entries.extend(_eyewitness_text(_read_text(page),position==0))
        return found,_emit(entries[:ROWS_MAX],collector,options)
    return found,PARSERS[found](_read_text(path),collector,options)
PARSERS={"gowitness":gowitness,"aquatone":aquatone,"eyewitness":eyewitness}
def parse(fmt,text,collector,options=None):return PARSERS[fmt](text,collector,options)
