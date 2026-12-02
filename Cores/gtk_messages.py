import os,re,threading
from datetime import datetime
DOMAINS=("Gtk","Gdk","GLib","GLib-GObject","WebKit")
LEVELS=("CRITICAL","WARNING")
MAX_LINES_PER_RUN=200
ROTATE_BYTES=1024*1024
LINE_MAX=1000
FILE_NAME="gtk_messages.log"
DOMAIN_PATTERN=re.compile(r"(?:^|[\s(:])((?:GLib-GObject|GLib|Gtk|Gdk|WebKit)[\w.-]*?)-(CRITICAL|WARNING)\b")
HEADER_PREFIX="=== pid "
def _domain_wanted(domain):
    text=str(domain or "")
    return text in DOMAINS or text.startswith("WebKit")
def _clean(text):
    flat=" ".join(str(text or "").replace("\x1b","").split())
    return flat[:LINE_MAX]
class Capture:
    def __init__(self,path,scrub=None,pid=None,limit=MAX_LINES_PER_RUN,clock=None):
        self.path=path
        self.scrub=scrub
        self.pid=os.getpid() if pid is None else pid
        self.limit=limit
        self.clock=clock or datetime.now
        self.written=0
        self.capped=False
        self.started=False
        self.last=None
        self.repeats=0
        self.lock=threading.Lock()
    def _write(self,text):
        try:
            folder=os.path.dirname(self.path)
            if folder:os.makedirs(folder,exist_ok=True)
            if not self.started:
                try:
                    if os.path.getsize(self.path)>ROTATE_BYTES:os.replace(self.path,self.path+".1")
                except OSError:pass
                self.started=True
                with open(self.path,"a",encoding="utf-8") as handle:handle.write(HEADER_PREFIX+str(self.pid)+" "+self.clock().strftime("%Y-%m-%d %H:%M:%S")+" ===\n")
            with open(self.path,"a",encoding="utf-8") as handle:handle.write(text+"\n")
        except OSError:pass
    def _flush_repeats(self):
        if self.repeats:
            self._write("(the line above repeated "+str(self.repeats)+" more time"+("" if self.repeats==1 else "s")+")")
            self.repeats=0
    def record(self,level,domain,message):
        if level not in LEVELS or not _domain_wanted(domain):return False
        text=_clean(message)
        if self.scrub is not None:
            try:text=self.scrub(text)
            except Exception:pass
        line=self.clock().strftime("%H:%M:%S")+" "+level+" "+str(domain)+": "+text
        body=level+" "+str(domain)+": "+text
        with self.lock:
            if body==self.last:
                self.repeats+=1
                return False
            self._flush_repeats()
            self.last=body
            if self.written>=self.limit:
                if not self.capped:
                    self.capped=True
                    self._write("(more GTK messages in this run are not logged)")
                return False
            self.written+=1
            self._write(line)
        return True
    def flush(self):
        with self.lock:self._flush_repeats()
def level_name(glib,log_level):
    flags=getattr(glib,"LogLevelFlags",None)
    try:value=int(log_level)
    except (TypeError,ValueError):return ""
    critical=int(getattr(flags,"LEVEL_CRITICAL",8)) if flags is not None else 8
    warning=int(getattr(flags,"LEVEL_WARNING",16)) if flags is not None else 16
    if value&critical:return "CRITICAL"
    if value&warning:return "WARNING"
    return ""
def domain_of(text):
    match=DOMAIN_PATTERN.search(str(text or ""))
    return (match.group(1),match.group(2)) if match else ("","")
def make_writer(glib,capture):
    def writer(log_level,fields,*rest):
        user_data=rest[-1] if rest else None
        try:
            level=level_name(glib,log_level)
            if level:
                text=glib.log_writer_format_fields(log_level,fields,False)
                domain,_found=domain_of(text)
                if domain:capture.record(level,domain,text)
        except Exception:pass
        try:return glib.log_writer_default(log_level,fields,user_data)
        except Exception:
            try:return glib.LogWriterOutput.UNHANDLED
            except Exception:return 0
    return writer
def install(directory,scrub=None,glib=None,pid=None):
    if glib is None:
        from gi.repository import GLib as glib
    capture=Capture(os.path.join(directory,FILE_NAME),scrub,pid)
    glib.log_set_writer_func(make_writer(glib,capture),None)
    return capture
def tail_for_pid(path,pid,limit=20):
    try:
        with open(path,"r",encoding="utf-8",errors="replace") as handle:lines=handle.read().splitlines()
    except OSError:return []
    marker=HEADER_PREFIX+str(pid)+" "
    start=None
    for index,line in enumerate(lines):
        if line.startswith(marker):start=index+1
    if start is None:return []
    out=[]
    for line in lines[start:]:
        if line.startswith(HEADER_PREFIX):break
        out.append(line)
    return out[-limit:]
