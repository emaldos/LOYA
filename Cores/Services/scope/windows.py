import re
from datetime import date,datetime,timedelta,timezone
DAYS=("mon","tue","wed","thu","fri","sat","sun")
DAY_ALIASES={"monday":"mon","tuesday":"tue","tues":"tue","wednesday":"wed","thursday":"thu","thur":"thu","thurs":"thu","friday":"fri","saturday":"sat","sunday":"sun"}
DAY_GROUPS={"daily":DAYS,"everyday":DAYS,"all":DAYS,"weekdays":DAYS[:5],"workdays":DAYS[:5],"weekends":DAYS[5:],"weekend":DAYS[5:]}
WINDOWS_MAX=50
NOTE_MAX=300
_TIME=re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)$")
_TIME_RANGE=re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)-([01]?\d|2[0-4]):([0-5]\d)$")
_OFFSET=re.compile(r"^(?:utc|gmt)?([+-])(\d{1,2})(?::?(\d{2}))?$")
_DATE=re.compile(r"^\d{4}-\d{2}-\d{2}$")
_LONE_TIME=re.compile(r"^\d{1,2}:\d{2}$")
RANGE_WORDS=("to","until","till","through","thru","-")
TIME_RANGE_WORDS=RANGE_WORDS+("and",)
FILLER_WORDS=("from","between","at")
TIME_HINT="Times look like 09:00-18:00."
RANGE_HINT="A range needs a day or a time on both sides, like mon to fri or 09:00 to 18:00."
UNKNOWN_ZONE="Time zone {name} is not supported: LOYA uses local time and fixed offsets like +02:00 only, so this window uses local time."
def _day(word):
    word=str(word or "").strip().lower()
    word=DAY_ALIASES.get(word,word)
    return word if word in DAYS else None
def parse_days(text):
    text=str(text or "").strip().lower()
    if not text:return list(DAYS),True
    if text in DAY_GROUPS:return list(DAY_GROUPS[text]),True
    found=[]
    for part in text.split(","):
        part=part.strip()
        if not part:continue
        if part in DAY_GROUPS:
            found+=DAY_GROUPS[part]
            continue
        if "-" in part:
            first,_dash,last=part.partition("-")
            start,end=_day(first),_day(last)
            if start is None or end is None:return [],False
            index=DAYS.index(start)
            while True:
                found.append(DAYS[index])
                if DAYS[index]==end:break
                index=(index+1)%7
            continue
        day=_day(part)
        if day is None:return [],False
        found.append(day)
    return [day for day in DAYS if day in found],bool(found)
def clean_time(value):
    text=str(value or "").strip()
    if not text:return ""
    if text=="24:00":return "24:00"
    match=_TIME.match(text)
    return "%02d:%s"%(int(match.group(1)),match.group(2)) if match else None
def zone(name):
    text=str(name or "").strip()
    lowered=text.lower()
    if lowered in ("","local"):return None,"local",""
    if lowered in ("utc","gmt","z"):return timezone.utc,"+00:00",""
    match=_OFFSET.match(lowered)
    if match:
        hours,minutes=int(match.group(2)),int(match.group(3) or 0)
        if hours>14 or minutes>59:return None,"local",UNKNOWN_ZONE.format(name=text)
        sign=-1 if match.group(1)=="-" else 1
        return timezone(sign*timedelta(hours=hours,minutes=minutes)),"%s%02d:%02d"%(match.group(1),hours,minutes),""
    return None,"local",UNKNOWN_ZONE.format(name=text)
def _clean_date(value):
    text=str(value or "").strip()
    if not text:return ""
    if not _DATE.match(text):return None
    try:date.fromisoformat(text)
    except ValueError:return None
    return text
def normalize(raw):
    raw=raw if isinstance(raw,dict) else {}
    warnings=[];errors=[]
    days=raw.get("days")
    if isinstance(days,str):days,ok=parse_days(days)
    elif isinstance(days,(list,tuple)):
        picked=[_day(day) for day in days]
        ok=all(picked)
        days=[day for day in DAYS if day in picked]
    else:days,ok=list(DAYS),True
    if not ok:errors.append("Days are mon to sun, a range like mon-fri, or daily.")
    start,end=clean_time(raw.get("start_time")),clean_time(raw.get("end_time"))
    if start is None or end is None or start=="24:00":errors.append("Times look like 09:00 and 18:00.")
    _tz,tz_name,warning=zone(raw.get("tz"))
    if warning:warnings.append(warning)
    valid_from,valid_to=_clean_date(raw.get("valid_from")),_clean_date(raw.get("valid_to"))
    if valid_from is None or valid_to is None:errors.append("Dates look like 2026-12-31.")
    elif valid_from and valid_to and valid_to<valid_from:errors.append("The window ends before it starts.")
    clean={"days":days or list(DAYS),"start_time":start or "","end_time":end or "","tz":tz_name if not warning else "local","valid_from":valid_from or "","valid_to":valid_to or "","note":str(raw.get("note") or "").replace("\x00","").strip()[:NOTE_MAX]}
    return clean,errors,warnings
def _join_ranges(words):
    joined=[];errors=[];index=0
    while index<len(words):
        word=words[index];lowered=word.lower()
        before=joined[-1].lower() if joined else "";after=words[index+1].lower() if index+1<len(words) else ""
        if lowered in TIME_RANGE_WORDS and _LONE_TIME.match(before) and _LONE_TIME.match(after):
            joined[-1]=before+"-"+after;index+=2;continue
        if lowered in RANGE_WORDS and _day(before) and _day(after):
            joined[-1]=before+"-"+after;index+=2;continue
        if lowered in RANGE_WORDS:errors.append(RANGE_HINT)
        elif lowered not in FILLER_WORDS:joined.append(word)
        index+=1
    return joined,errors
def _once(messages):return list(dict.fromkeys(messages))
def parse_text(text):
    words=[word for word in re.split(r"\s+",str(text or "").replace("\u2013","-").replace("\u2014","-").strip()) if word]
    if not words:return None,["The test window is empty."],[]
    words,errors=_join_ranges(words)
    days=None;start="";end="";tz_word="local"
    for word in words:
        lowered=word.lower()
        time_range=_TIME_RANGE.match(lowered)
        if time_range:
            start="%02d:%s"%(int(time_range.group(1)),time_range.group(2))
            end="%02d:%s"%(int(time_range.group(3)),time_range.group(4))
            continue
        if re.match(r"^\d{1,2}:\d{2}(-\d{1,2}:\d{2})?$",lowered):
            errors.append(TIME_HINT)
            continue
        found,ok=parse_days(lowered)
        if ok and days is None and not _OFFSET.match(lowered) and lowered not in ("local","utc","gmt","z"):
            days=found
            continue
        tz_word=word
    if days is None:days=list(DAYS)
    clean,more_errors,warnings=normalize({"days":days,"start_time":start,"end_time":end,"tz":tz_word})
    errors=_once(errors+more_errors)
    return (clean if not errors else None),errors,_once(warnings)
def text_of(window):
    days=window.get("days") or list(DAYS)
    day_text="daily" if list(days)==list(DAYS) else ",".join(days)
    hours=(window.get("start_time") or "00:00")+"-"+(window.get("end_time") or "24:00")
    return day_text+" "+hours+" "+(window.get("tz") or "local")
def _minutes(text,default):
    if not text:return default
    hours,minutes=text.split(":")
    return int(hours)*60+int(minutes)
def _local(when,tz_name):
    tzinfo,_name,_warning=zone(tz_name)
    return when.astimezone(tzinfo) if tzinfo is not None else when.astimezone()
def as_datetime(when):
    if isinstance(when,datetime):return when if when.tzinfo else when.astimezone()
    if isinstance(when,str) and when.strip():
        try:
            parsed=datetime.fromisoformat(when.strip().replace("Z","+00:00"))
            return parsed if parsed.tzinfo else parsed.astimezone()
        except ValueError:pass
    return datetime.now(timezone.utc)
def in_window(window,when):
    moment=_local(as_datetime(when),window.get("tz"))
    today=moment.date().isoformat()
    if window.get("valid_from") and today<window["valid_from"]:return False
    if window.get("valid_to") and today>window["valid_to"]:return False
    days=set(window.get("days") or DAYS)
    start=_minutes(window.get("start_time"),0)
    end=_minutes(window.get("end_time"),1440)
    now=moment.hour*60+moment.minute
    weekday=DAYS[moment.weekday()]
    yesterday=DAYS[(moment.weekday()+6)%7]
    if start<end:return weekday in days and start<=now<end
    if start==end:return weekday in days
    return (weekday in days and now>=start) or (yesterday in days and now<end)
def in_dates(start,end,when):
    today=as_datetime(when).astimezone().date().isoformat()
    if start and today<start:return False
    if end and today>end:return False
    return True
def check(windows,date_ranges,when=None):
    windows=[window for window in windows or [] if isinstance(window,dict)]
    for start,end,label in date_ranges or []:
        if not in_dates(start,end,when):
            span=(start or "the start")+" to "+(end or "open end")
            return {"ok":False,"message":"Today is outside the dates of "+label+" ("+span+").","windows":len(windows)}
    if windows and not any(in_window(window,when) for window in windows):return {"ok":False,"message":"Now is outside every test window: "+"; ".join(text_of(window) for window in windows[:4])+".","windows":len(windows)}
    return {"ok":True,"message":"","windows":len(windows)}
