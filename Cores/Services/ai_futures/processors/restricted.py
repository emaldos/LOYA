import json,os,re
from Cores import common_db as _common_db
LOOT_VALUE="loot_value_present"
TARGET_VALUE="target_value_present"
TARGET_NAME="target_name_present"
PROFILE_NAME="profile_name_present"
REASONS=(LOOT_VALUE,TARGET_VALUE,TARGET_NAME,PROFILE_NAME)
MIN_LENGTH=4
MIN_DIGITS_LENGTH=6
LINE_MIN_LENGTH=16
ANCHOR_LENGTH=8
WORD_RX=re.compile(r"[A-Za-z0-9]+")
GENERIC_VALUES=frozenset(("admin","administrator","root","guest","user","users","test","tests","default","none","null","true","false","http","https","tcp","udp","icmp","open","closed","filtered","localhost","127.0.0.1","0.0.0.0","::1","windows","linux","domain","local","public","private","server","client","host","target","targets","password","username","example","example.com","redacted","[redacted]","hidden","unknown","service","services","live","not_used","pending","info","www","mail","ftp","ssh","smb","ldap","kerberos","mysql","postgres","oracle","apache","nginx"))
PLACEHOLDER_RX=re.compile(r"^(?:\{[^{}]*\}|<[^<>]*>|\$\{?\w+\}?|%\w+%|\*+|x{3,}|\.{3,})$",re.I)
def candidates(value):
    if isinstance(value,(int,float)) and not isinstance(value,bool):value=str(value)
    if not isinstance(value,str):return []
    text=value.replace("\r\n","\n").replace("\r","\n").strip()
    out=[]
    if "\n" in text:
        for line in text.split("\n"):
            line=line.strip()
            if len(line)>=LINE_MIN_LENGTH:out.append(line)
    elif text:out.append(text)
    return [item for item in out if keep(item)]
def keep(text):
    if len(text)<MIN_LENGTH:return False
    if text.isdigit() and len(text)<MIN_DIGITS_LENGTH:return False
    if text.lower() in GENERIC_VALUES or PLACEHOLDER_RX.match(text):return False
    return True
def pattern_for(value):
    head=r"(?<![A-Za-z0-9])" if value[0].isalnum() else ""
    tail=r"(?![A-Za-z0-9])" if value[-1].isalnum() else ""
    return head+re.escape(value)+tail
def leaves(value):
    if isinstance(value,dict):
        for item in value.values():yield from leaves(item)
    elif isinstance(value,(list,tuple)):
        for item in value:yield from leaves(item)
    elif isinstance(value,(str,int,float)) and not isinstance(value,bool):yield value
def parsed(value):
    if isinstance(value,(bytes,bytearray)):value=value.decode("utf-8","replace")
    if isinstance(value,str):
        try:return json.loads(value)
        except ValueError:return None
    return value
def alnum(character):return character.isascii() and character.isalnum()
class RestrictedValues:
    def __init__(self,loot=(),target_values=(),target_names=(),profile_names=()):
        self._index={}
        self._lengths=set()
        self._loose=[]
        self.count=0
        for reason,values in ((LOOT_VALUE,loot),(TARGET_VALUE,target_values),(TARGET_NAME,target_names),(PROFILE_NAME,profile_names)):
            cleaned=set()
            for value in values or ():cleaned.update(candidates(value))
            self.count+=len(cleaned)
            for item in sorted(cleaned):
                word=WORD_RX.search(item)
                if not word:
                    self._loose.append((reason,re.compile(pattern_for(item),re.I)));continue
                offset=word.start();lowered=item.lower()
                if len(lowered)!=len(item):
                    self._loose.append((reason,re.compile(pattern_for(item),re.I)));continue
                anchor=lowered[offset:offset+ANCHOR_LENGTH]
                self._lengths.add(len(anchor))
                self._index.setdefault(anchor,[]).append((offset,lowered,reason,alnum(item[0]),alnum(item[-1])))
    def __repr__(self):return f"RestrictedValues(count={self.count})"
    def __bool__(self):return self.count>0
    def find(self,text):
        found=[]
        if not text or not self.count:return found
        size=len(text)
        if self._index:
            lengths=sorted(self._lengths)
            for word in WORD_RX.finditer(text):
                position=word.start()
                for length in lengths:
                    if position+length>size:break
                    for offset,value,reason,head,tail in self._index.get(text[position:position+length].lower(),()):
                        start=position-offset;end=start+len(value)
                        if start<0 or end>size or text[start:end].lower()!=value:continue
                        if head and start>0 and alnum(text[start-1]):continue
                        if tail and end<size and alnum(text[end]):continue
                        found.append((start,end,reason))
        for reason,pattern in self._loose:
            for match in pattern.finditer(text):found.append((match.start(),match.end(),reason))
        return found
    def reasons(self,text):return {reason for _start,_end,reason in self.find(text)}
    @classmethod
    def from_stores(cls):
        from Cores import target_profiles as _profiles
        loot=[];values=[];names=[];profile_names=[]
        with _common_db.connection() as connection:
            tables={row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
            if "TargetLoot" in tables:
                for username,secret in connection.execute("SELECT username,secret FROM TargetLoot").fetchall():loot.extend((username,secret))
            if "ReportTargets" in tables:
                for name,snapshot in connection.execute("SELECT name,snapshot FROM ReportTargets").fetchall():
                    names.append(name)
                    data=parsed(snapshot)
                    if isinstance(data,dict):values.extend(leaves(data.get("values")))
            if "ReportFindings" in tables:
                for (data,) in connection.execute("SELECT data FROM ReportFindings").fetchall():
                    data=parsed(data)
                    affected=data.get("affected") if isinstance(data,dict) else None
                    for item in affected if isinstance(affected,list) else []:
                        if isinstance(item,dict):values.extend((item.get("name"),item.get("value")))
                        else:values.append(item)
        index=_profiles._read_json(_profiles._profiles_index_path(),None)
        profiles=[item for item in index if isinstance(item,dict) and str(item.get("id") or "").strip()] if isinstance(index,list) else []
        identifiers=[str(item["id"]).strip() for item in profiles]
        if _profiles.DEFAULT_PROFILE_ID not in identifiers:identifiers.append(_profiles.DEFAULT_PROFILE_ID)
        for item in profiles:
            if str(item.get("id"))!=_profiles.DEFAULT_PROFILE_ID:profile_names.append(item.get("name"))
        data_dir=_common_db.data_dir()
        for identifier in identifiers:
            if identifier==_profiles.DEFAULT_PROFILE_ID:paths=[os.path.join(data_dir,"Targets.json"),os.path.join(data_dir,"Targes.json")]
            elif "/" in identifier or "\\" in identifier or identifier in (".",".."):continue
            else:paths=[os.path.join(data_dir,"Profiles",identifier,"Targets.json")]
            for path in paths:
                targets=_profiles._read_json(path,[])
                for target in targets if isinstance(targets,list) else []:
                    if not isinstance(target,dict):continue
                    names.append(target.get("name"))
                    values.extend(leaves(target.get("values")))
        return cls(loot=loot,target_values=values,target_names=names,profile_names=profile_names)
class RestrictedSource:
    def __init__(self,restricted=None):
        self._fixed=restricted
        self._export_id=None
        self._loaded=None
    def get(self,context):
        if self._fixed is not None:return self._fixed
        if self._loaded is None or self._export_id!=context.export_id:
            self._loaded=RestrictedValues.from_stores();self._export_id=context.export_id
        return self._loaded
    def forget(self):
        self._loaded=None;self._export_id=None
def source(value=None):return value if isinstance(value,RestrictedSource) else RestrictedSource(value)
