import json,math,time
from collections import namedtuple
from datetime import datetime,timezone
ITEM_KEY="__item__"
DEFAULT_PROFILE_ID="default"
STORE_LOCK_ID=4250031
REMAINDER_PREFIX="doc:"
INTEGER_LIMIT=2**63
NUMBER_LIMIT=2**53
Field=namedtuple("Field","key column kind minimum maximum choices unique")
class StoreMissing(Exception):pass
def field(key,column=None,kind="text",minimum=None,maximum=None,choices=None,unique=False):
    return Field(key,column or key,kind,minimum,maximum,frozenset(choices) if choices else None,unique)
def now_text():
    return datetime.now(timezone.utc).isoformat()
def strip_nul(value):
    if isinstance(value,str):return value.replace("\x00","")
    if isinstance(value,dict):return {strip_nul(key):strip_nul(item) for key,item in value.items()}
    if isinstance(value,list):return [strip_nul(item) for item in value]
    return value
def json_text(value):
    return json.dumps(strip_nul(value),ensure_ascii=False,allow_nan=False)
def is_integer(value):
    return isinstance(value,int) and not isinstance(value,bool) and -INTEGER_LIMIT<=value<INTEGER_LIMIT
def is_number(value):
    if isinstance(value,bool):return False
    if isinstance(value,float):return True
    return isinstance(value,int) and abs(value)<=NUMBER_LIMIT
def is_valid(spec,value):
    if value is None:return False
    if spec.kind=="text":valid=isinstance(value,str)
    elif spec.kind=="integer":valid=is_integer(value)
    elif spec.kind=="number":valid=is_number(value)
    elif spec.kind=="flag":valid=isinstance(value,bool)
    elif spec.kind=="float_list":valid=isinstance(value,list) and all(is_number(item) and math.isfinite(float(item)) for item in value)
    elif spec.kind=="json":
        try:
            json_text(value)
            valid=True
        except (TypeError,ValueError):
            valid=False
    else:valid=False
    if not valid:return False
    if spec.choices is not None and value not in spec.choices:return False
    if spec.minimum is not None and value<spec.minimum:return False
    if spec.maximum is not None and value>spec.maximum:return False
    return True
def to_column(spec,value):
    if spec.kind=="flag":return 1 if value else 0
    if spec.kind=="json":return json_text(value)
    if spec.kind=="float_list":return [float(item) for item in value]
    if spec.kind=="number":return float(value)
    return value
def from_column(spec,value):
    if spec.kind=="flag":return bool(value)
    if spec.kind=="number":return float(value)
    if spec.kind=="integer":return int(value)
    if spec.kind=="float_list":return [float(item) for item in value]
    return value
def placeholder(kind):
    if kind=="json":return "?::jsonb"
    if kind=="float_list":return "?::double precision[]"
    return "?"
class Codec:
    def __init__(self,*fields):
        self.fields=fields
        self.columns=[spec.column for spec in fields]
        self.kinds={spec.column:spec.kind for spec in fields}
    def encode(self,item,seen=None,rejected=None):
        values={spec.column:None for spec in self.fields}
        if not isinstance(item,dict):return values,{ITEM_KEY:item}
        extra={}
        known=set()
        for spec in self.fields:
            known.add(spec.key)
            if spec.key not in item:continue
            value=item[spec.key]
            if is_valid(spec,value) and not (rejected and rejected(spec,value)):
                if spec.unique and seen is not None:
                    taken=seen.setdefault(spec.column,set())
                    if value in taken:
                        extra[spec.key]=value
                        continue
                    taken.add(value)
                values[spec.column]=to_column(spec,value)
            else:
                extra[spec.key]=value
        for key,value in item.items():
            if key not in known:extra[key]=value
        return values,extra
    def decode(self,row,extra):
        if isinstance(extra,dict) and ITEM_KEY in extra:return extra[ITEM_KEY]
        item={}
        for spec in self.fields:
            value=row.get(spec.column)
            if value is not None:item[spec.key]=from_column(spec,value)
        for key,value in (extra or {}).items():item[key]=value
        return item
def extra_text(extra):
    return json_text(extra) if extra else None
def select_rows(con,sql,parameters=()):
    cursor=con.execute(sql,parameters)
    names=[column[0] for column in cursor.description or ()]
    return [dict(zip(names,row)) for row in cursor.fetchall()]
def insert_sql(table,columns,kinds,conflict=None,update_columns=None):
    marks=",".join(placeholder(kinds.get(column,"text")) for column in columns)
    sql="INSERT INTO %s(%s) VALUES(%s)"%(table,",".join(columns),marks)
    if conflict:
        updates=update_columns if update_columns is not None else [column for column in columns if column not in conflict]
        sql+=" ON CONFLICT(%s) "%",".join(conflict)+("DO UPDATE SET "+",".join("%s=excluded.%s"%(column,column) for column in updates) if updates else "DO NOTHING")
    return sql
def remainder_key(name):
    return REMAINDER_PREFIX+name
def read_remainder(con,name):
    row=con.execute("SELECT value FROM ui_state WHERE key=?",(remainder_key(name),)).fetchone()
    return row[0] if row and isinstance(row[0],dict) else {}
def write_remainder(con,name,remainder):
    if remainder:con.execute("INSERT INTO ui_state(key,value,updated_at) VALUES(?,?::jsonb,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value,updated_at=excluded.updated_at",(remainder_key(name),json_text(remainder),now_text()))
    else:con.execute("DELETE FROM ui_state WHERE key=?",(remainder_key(name),))
def existing_note_ids(con,candidates):
    wanted=sorted({value for value in candidates if is_integer(value)})
    found=set()
    for start in range(0,len(wanted),500):
        chunk=wanted[start:start+500]
        found.update(int(row[0]) for row in con.execute("SELECT id FROM Notes WHERE id IN (%s)"%",".join("?"*len(chunk)),chunk).fetchall())
    return found
def is_nonempty_list(value):
    return isinstance(value,list) and len(value)>0
def is_nonempty_dict(value):
    return isinstance(value,dict) and len(value)>0
class ListSection:
    def __init__(self,table,codec,scope_columns=(),derived=None,check_notes=False):
        self.table=table
        self.codec=codec
        self.scope_columns=tuple(scope_columns)
        self.derived=derived or {}
        self.check_notes=check_notes
    def scope_clause(self):
        return " WHERE "+" AND ".join("%s=?"%column for column in self.scope_columns) if self.scope_columns else ""
    def clear(self,con,scope=()):
        con.execute("DELETE FROM %s%s"%(self.table,self.scope_clause()),tuple(scope))
    def write(self,con,items,scope=()):
        self.clear(con,scope)
        if not items:return
        rejected=None
        if self.check_notes:
            present=existing_note_ids(con,[item.get("note_id") for item in items if isinstance(item,dict)])
            rejected=lambda spec,value:spec.column=="note_id" and value not in present
        seen={}
        derived_seen={column:set() for column in self.derived}
        columns=list(self.scope_columns)+["position"]+self.codec.columns+list(self.derived)+["extra"]
        kinds=dict(self.codec.kinds,extra="json")
        rows=[]
        for position,item in enumerate(items):
            values,extra=self.codec.encode(item,seen,rejected)
            derived_values=[]
            for column,make in self.derived.items():
                key=make(values)
                if key is None or key in derived_seen[column]:key=None
                else:derived_seen[column].add(key)
                derived_values.append(key)
            rows.append(tuple(scope)+(position,)+tuple(values[column] for column in self.codec.columns)+tuple(derived_values)+(extra_text(extra),))
        con.executemany(insert_sql(self.table,columns,kinds),rows)
    def read(self,con,scope=()):
        rows=select_rows(con,"SELECT * FROM %s%s ORDER BY position"%(self.table,self.scope_clause()),tuple(scope))
        return [self.codec.decode(row,row.get("extra")) for row in rows]
def lower_text(column):
    return lambda values:values[column].lower() if isinstance(values.get(column),str) and values[column] else None
class DocumentSections:
    def __init__(self,sections):
        self.sections=sections
    def write(self,con,name,document):
        if not isinstance(document,dict):raise ValueError("%s must hold a JSON object"%name)
        remainder={}
        for key,value in document.items():
            section=self.sections.get(key)
            if section is not None and is_nonempty_list(value):section.write(con,value)
            else:remainder[key]=value
        for key,section in self.sections.items():
            if not is_nonempty_list(document.get(key)):section.clear(con)
        write_remainder(con,name,remainder)
    def read(self,con,name):
        document={}
        for key,section in self.sections.items():
            items=section.read(con)
            if items:document[key]=items
        document.update(read_remainder(con,name))
        return document
    def clear(self,con,name):
        for section in self.sections.values():section.clear(con)
        write_remainder(con,name,{})
def ensure_profile(con,profile_id):
    con.execute("INSERT INTO target_profiles(id,listed,position) VALUES(?,0,0) ON CONFLICT(id) DO NOTHING",(profile_id,))
def profile_store_names(profile_id):
    if profile_id==DEFAULT_PROFILE_ID:return ["Targets.json","Targes.json","target_values.json"]
    return ["Profiles/%s/Targets.json"%profile_id,"Profiles/%s/target_values.json"%profile_id]
def unique_ids(items,what):
    ids=[]
    for item in items:
        identifier=item.get("id") if isinstance(item,dict) else None
        if not isinstance(identifier,str) or not identifier:raise ValueError("every %s needs a text id"%what)
        ids.append(identifier)
    if len(set(ids))!=len(ids):raise ValueError("%s ids must be unique"%what)
    return ids
class ProfilesStore:
    codec=Codec(field("name"),field("created_at"),field("active","is_active","flag"),field("archived_at"),field("archived_reason"),field("last_used_at"))
    def write(self,con,scope,document):
        if not isinstance(document,list):raise ValueError("profiles.json must hold a JSON list")
        ids=unique_ids(document,"profile")
        con.execute("UPDATE target_profiles SET is_active=NULL,name_key=NULL")
        con.execute("UPDATE target_profiles SET listed=0 WHERE listed=1")
        active_seen=False
        names_seen=set()
        sql=insert_sql("target_profiles",["id","position","listed","name_key"]+self.codec.columns+["extra"],dict(self.codec.kinds,extra="json"),["id"])
        rows=[]
        for position,(identifier,item) in enumerate(zip(ids,document)):
            body={key:value for key,value in item.items() if key!="id"}
            def rejected(spec,value):
                return spec.column=="is_active" and value is True and active_seen
            values,extra=self.codec.encode(body,None,rejected)
            if values["is_active"]==1:active_seen=True
            name=values["name"]
            name_key=name.lower() if isinstance(name,str) and name and name.lower() not in names_seen else None
            if name_key:names_seen.add(name_key)
            rows.append((identifier,position,1,name_key)+tuple(values[column] for column in self.codec.columns)+(extra_text(extra),))
        con.executemany(sql,rows)
        return []
    def read(self,con,scope):
        rows=select_rows(con,"SELECT * FROM target_profiles WHERE listed=1 ORDER BY position")
        return [dict({"id":row["id"]},**self.codec.decode(row,row.get("extra"))) for row in rows]
    def clear(self,con,scope):
        con.execute("UPDATE target_profiles SET listed=0,is_active=NULL WHERE listed=1")
        return []
SERVICE_CODEC=Codec(field("port",kind="integer",minimum=0,maximum=65535),field("proto"),field("service"),field("version"))
def values_mapping(values):
    if not is_nonempty_dict(values):return None
    keys=set()
    for key,value in values.items():
        if not isinstance(key,str) or not key or not isinstance(value,str):return None
        if key.lower() in keys:return None
        keys.add(key.lower())
    return values
def services_list(services):
    return services if is_nonempty_list(services) else None
class TargetsStore:
    codec=Codec(field("name"),field("status",choices=("live","not_used")),field("engagement_status",choices=("not_started","in_progress","compromised","reported")),field("created","created_at"),field("updated","updated_at"),field("archived",kind="flag"),field("archived_at"),field("archived_reason"),field("last_used_at"))
    def write(self,con,profile_id,document):
        if not isinstance(document,list):raise ValueError("Targets.json must hold a JSON list")
        ids=unique_ids(document,"target")
        ensure_profile(con,profile_id)
        con.execute("UPDATE targets SET name_key=NULL,status=CASE WHEN status='live' THEN 'not_used' ELSE status END WHERE profile_id=?",(profile_id,))
        present={row[0] for row in con.execute("SELECT id FROM targets WHERE profile_id=?",(profile_id,)).fetchall()}
        removed=sorted(present-set(ids))
        if removed:con.executemany("DELETE FROM targets WHERE profile_id=? AND id=?",[(profile_id,identifier) for identifier in removed])
        con.execute("DELETE FROM target_element_values WHERE profile_id=?",(profile_id,))
        con.execute("DELETE FROM target_services WHERE profile_id=?",(profile_id,))
        live_seen=False
        names_seen=set()
        target_rows=[]
        value_rows=[]
        element_rows={}
        service_rows=[]
        for position,(identifier,item) in enumerate(zip(ids,document)):
            body={key:value for key,value in item.items() if key not in ("id","values","services")}
            def rejected(spec,value):
                return spec.column=="status" and value=="live" and live_seen
            values,extra=self.codec.encode(body,None,rejected)
            if values["status"]=="live":live_seen=True
            name=values["name"]
            name_key=name.lower() if isinstance(name,str) and name and name.lower() not in names_seen else None
            if name_key:names_seen.add(name_key)
            mapping=values_mapping(item.get("values"))
            if "values" in item and mapping is None:extra["values"]=item["values"]
            for value_position,(element_name,value) in enumerate((mapping or {}).items()):
                element_rows.setdefault(element_name.lower(),(profile_id,element_name.lower(),element_name,len(element_rows)))
                value_rows.append((profile_id,identifier,element_name.lower(),element_name,value,value_position))
            services=services_list(item.get("services"))
            if "services" in item and services is None:extra["services"]=item["services"]
            for service_position,service in enumerate(services or []):
                service_values,service_extra=SERVICE_CODEC.encode(service)
                service_rows.append((profile_id,identifier,service_position)+tuple(service_values[column] for column in SERVICE_CODEC.columns)+(extra_text(service_extra),))
            target_rows.append((profile_id,identifier,position,name_key)+tuple(values[column] for column in self.codec.columns)+(extra_text(extra),))
        columns=["profile_id","id","position","name_key"]+self.codec.columns+["extra"]
        if target_rows:con.executemany(insert_sql("targets",columns,dict(self.codec.kinds,extra="json"),["profile_id","id"]),target_rows)
        if element_rows:con.executemany("INSERT INTO target_elements(profile_id,name_key,name,position,listed) VALUES(?,?,?,?,0) ON CONFLICT(profile_id,name_key) DO NOTHING",list(element_rows.values()))
        if value_rows:con.executemany("INSERT INTO target_element_values(profile_id,target_id,element_key,element_name,value,position) VALUES(?,?,?,?,?,?)",value_rows)
        if service_rows:con.executemany(insert_sql("target_services",["profile_id","target_id","position"]+SERVICE_CODEC.columns+["extra"],dict(SERVICE_CODEC.kinds,extra="json")),service_rows)
        con.execute("DELETE FROM target_elements WHERE profile_id=? AND listed=0 AND NOT EXISTS(SELECT 1 FROM target_element_values v WHERE v.profile_id=target_elements.profile_id AND v.element_key=target_elements.name_key)",(profile_id,))
        return []
    def read(self,con,profile_id):
        targets=select_rows(con,"SELECT * FROM targets WHERE profile_id=? ORDER BY position",(profile_id,))
        values={}
        for row in con.execute("SELECT target_id,element_name,value FROM target_element_values WHERE profile_id=? ORDER BY target_id,position",(profile_id,)).fetchall():values.setdefault(row[0],{})[row[1]]=row[2]
        services={}
        for row in select_rows(con,"SELECT * FROM target_services WHERE profile_id=? ORDER BY target_id,position",(profile_id,)):services.setdefault(row["target_id"],[]).append(SERVICE_CODEC.decode(row,row.get("extra")))
        document=[]
        for row in targets:
            item={"id":row["id"]}
            decoded=self.codec.decode(row,None)
            item.update(decoded)
            if row["id"] in values:item["values"]=values[row["id"]]
            if row["id"] in services:item["services"]=services[row["id"]]
            item.update(row.get("extra") or {})
            document.append(item)
        return document
    def clear(self,con,profile_id):
        con.execute("DELETE FROM targets WHERE profile_id=?",(profile_id,))
        con.execute("DELETE FROM target_elements WHERE profile_id=? AND listed=0",(profile_id,))
        return []
class ElementsStore:
    codec=Codec(field("priority",kind="integer",minimum=0,maximum=65535),field("manual",kind="flag"))
    def write(self,con,profile_id,document):
        if not isinstance(document,dict):raise ValueError("target_values.json must hold a JSON object")
        keys=[]
        for name in document:
            if not isinstance(name,str) or not name:raise ValueError("element names must be text")
            keys.append(name.lower())
        if len(set(keys))!=len(keys):raise ValueError("element names must be unique ignoring case")
        ensure_profile(con,profile_id)
        present={row[0] for row in con.execute("SELECT name_key FROM target_elements WHERE profile_id=? AND listed=1",(profile_id,)).fetchall()}
        removed=sorted(present-set(keys))
        affected=[]
        if removed:
            con.executemany("DELETE FROM target_elements WHERE profile_id=? AND name_key=?",[(profile_id,key) for key in removed])
            affected=[name for name in profile_store_names(profile_id) if not name.endswith("target_values.json")]
        rows=[]
        for position,(name,item) in enumerate(document.items()):
            values,extra=self.codec.encode(item)
            rows.append((profile_id,name.lower(),name,position,1)+tuple(values[column] for column in self.codec.columns)+(extra_text(extra),))
        if rows:con.executemany(insert_sql("target_elements",["profile_id","name_key","name","position","listed"]+self.codec.columns+["extra"],dict(self.codec.kinds,extra="json"),["profile_id","name_key"]),rows)
        return affected
    def read(self,con,profile_id):
        rows=select_rows(con,"SELECT * FROM target_elements WHERE profile_id=? AND listed=1 ORDER BY position",(profile_id,))
        return {row["name"]:self.codec.decode(row,row.get("extra")) for row in rows}
    def clear(self,con,profile_id):
        con.execute("DELETE FROM target_elements WHERE profile_id=? AND listed=1",(profile_id,))
        return [name for name in profile_store_names(profile_id) if not name.endswith("target_values.json")]
NOTE_REFERENCE=Codec(field("note_id",kind="integer",unique=True),field("note_name"))
class ScalarSection:
    def __init__(self,table,value_column,key_column):
        self.table=table
        self.value_column=value_column
        self.key_column=key_column
    def clear(self,con,scope=()):
        con.execute("DELETE FROM %s"%self.table)
    def write(self,con,items,scope=()):
        self.clear(con)
        seen=set()
        rows=[]
        for position,item in enumerate(items):
            if isinstance(item,str):
                key=item.lower() if item and item.lower() not in seen else None
                if key:seen.add(key)
                rows.append((position,item,key,None))
            else:
                rows.append((position,None,None,json_text({ITEM_KEY:item})))
        if rows:con.executemany("INSERT INTO %s(position,%s,%s,extra) VALUES(?,?,?,?::jsonb)"%(self.table,self.value_column,self.key_column),rows)
    def read(self,con,scope=()):
        out=[]
        for row in con.execute("SELECT %s,extra FROM %s ORDER BY position"%(self.value_column,self.table)).fetchall():
            extra=row[1]
            out.append(extra[ITEM_KEY] if isinstance(extra,dict) and ITEM_KEY in extra else row[0])
        return out
class GroupSection(ScalarSection):
    def __init__(self):
        super().__init__("note_groups","name","name_key")
class NoteTemplatesStore:
    section=ListSection("note_templates",Codec(field("id",unique=True),field("name"),field("content_html"),field("created_at"),field("updated_at")),derived={"name_key":lower_text("name")})
    def write(self,con,scope,document):
        if not isinstance(document,list):raise ValueError("notes_templates.json must hold a JSON list")
        self.section.write(con,document)
        return []
    def read(self,con,scope):
        return self.section.read(con)
    def clear(self,con,scope):
        self.section.clear(con)
        return []
class SingleRowStore:
    def __init__(self,table,codec,check_notes=False,stamp_column=None):
        self.table=table
        self.codec=codec
        self.check_notes=check_notes
        self.stamp_column=stamp_column
    def write(self,con,scope,document):
        if not isinstance(document,dict):raise ValueError("%s must hold a JSON object"%self.table)
        rejected=None
        if self.check_notes:
            present=existing_note_ids(con,[document.get("note_id")])
            rejected=lambda spec,value:spec.column=="note_id" and value not in present
        values,extra=self.codec.encode(document,None,rejected)
        columns=["slot"]+self.codec.columns+["extra"]
        row=("main",)+tuple(values[column] for column in self.codec.columns)+(extra_text(extra),)
        if self.stamp_column:
            columns.append(self.stamp_column)
            row+=(now_text(),)
        con.execute(insert_sql(self.table,columns,dict(self.codec.kinds,extra="json"),["slot"]),row)
        return []
    def read(self,con,scope):
        rows=select_rows(con,"SELECT * FROM %s WHERE slot='main'"%self.table)
        if not rows:raise StoreMissing()
        return self.codec.decode(rows[0],rows[0].get("extra"))
    def clear(self,con,scope):
        con.execute("DELETE FROM %s"%self.table)
        return []
TERMINAL_SAVED=Codec(field("id",unique=True),field("name"),field("shell_id"),field("profile_id","terminal_profile_id"),field("cwd"),field("startup"),field("scrollback"),field("created","created_at"),field("updated","updated_at"))
TERMINAL_CLOSED=Codec(field("id",unique=True),field("name"),field("shell_id"),field("profile_id","terminal_profile_id"),field("cwd"),field("scrollback"),field("closed_at"))
class SectionedStore:
    def __init__(self,name,sections):
        self.name=name
        self.document=DocumentSections(sections)
    def write(self,con,scope,document):
        self.document.write(con,self.name,document)
        return []
    def read(self,con,scope):
        return self.document.read(con,self.name)
    def clear(self,con,scope):
        self.document.clear(con,self.name)
        return []
AI_HEADER=Codec(field("title"),field("provider_kind"),field("created_at"),field("updated_at"))
AI_MESSAGE=Codec(field("role",choices=("user","assistant","tool","system")),field("content"),field("display"),field("tool_call_id"),field("tool_name"),field("tool_calls",kind="json"),field("attachments",kind="json"))
def delete_unused_sessions(con):
    con.execute("DELETE FROM ai_sessions WHERE listed=0 AND saved=0")
class AiSessionIndexStore:
    def write(self,con,scope,document):
        if not isinstance(document,list):raise ValueError("ai_sessions/index.json must hold a JSON list")
        ids=unique_ids(document,"AI session")
        con.execute("UPDATE ai_sessions SET listed=0,index_extra=NULL WHERE listed=1")
        rows=[]
        for position,(identifier,item) in enumerate(zip(ids,document)):
            values,extra=AI_HEADER.encode({key:value for key,value in item.items() if key!="id"})
            rows.append((identifier,position,1)+tuple(values[column] for column in AI_HEADER.columns)+(extra_text(extra),))
        if rows:con.executemany(insert_sql("ai_sessions",["id","position","listed"]+AI_HEADER.columns+["index_extra"],dict(AI_HEADER.kinds,index_extra="json"),["id"]),rows)
        delete_unused_sessions(con)
        return ["external_agents/sessions.json"]
    def read(self,con,scope):
        rows=select_rows(con,"SELECT * FROM ai_sessions WHERE listed=1 ORDER BY position")
        return [dict({"id":row["id"]},**AI_HEADER.decode(row,row.get("index_extra"))) for row in rows]
    def clear(self,con,scope):
        con.execute("UPDATE ai_sessions SET listed=0,index_extra=NULL WHERE listed=1")
        delete_unused_sessions(con)
        return ["external_agents/sessions.json"]
class AiSessionStore:
    messages=ListSection("ai_messages",AI_MESSAGE)
    def write(self,con,session_id,document):
        if not isinstance(document,dict):raise ValueError("an AI session must hold a JSON object")
        body={key:value for key,value in document.items() if not (key=="id" and value==session_id)}
        messages=body.pop("messages",None) if is_nonempty_list(body.get("messages")) else None
        values,extra=AI_HEADER.encode(body)
        con.execute(insert_sql("ai_sessions",["id","saved"]+AI_HEADER.columns+["extra"],dict(AI_HEADER.kinds,extra="json"),["id"]),(session_id,1)+tuple(values[column] for column in AI_HEADER.columns)+(extra_text(extra),))
        self.write_messages(con,session_id,messages or [])
        return []
    def write_messages(self,con,session_id,messages):
        con.execute("DELETE FROM ai_messages WHERE session_id=?",(session_id,))
        rows=[]
        for sequence,message in enumerate(messages):
            values,extra=AI_MESSAGE.encode(message)
            rows.append((session_id,sequence)+tuple(values[column] for column in AI_MESSAGE.columns)+(extra_text(extra),))
        if rows:con.executemany(insert_sql("ai_messages",["session_id","seq"]+AI_MESSAGE.columns+["extra"],dict(AI_MESSAGE.kinds,extra="json")),rows)
    def read(self,con,session_id):
        rows=select_rows(con,"SELECT * FROM ai_sessions WHERE id=? AND saved=1",(session_id,))
        if not rows:raise StoreMissing()
        row=rows[0]
        document={"id":session_id}
        extra=dict(row.get("extra") or {})
        document.update(AI_HEADER.decode(row,None))
        messages=[]
        for message in select_rows(con,"SELECT * FROM ai_messages WHERE session_id=? ORDER BY seq",(session_id,)):messages.append(AI_MESSAGE.decode(message,message.get("extra")))
        if messages:document["messages"]=messages
        document.update(extra)
        return document
    def clear(self,con,session_id):
        con.execute("DELETE FROM ai_messages WHERE session_id=?",(session_id,))
        con.execute("UPDATE ai_sessions SET saved=0,extra=NULL WHERE id=?",(session_id,))
        delete_unused_sessions(con)
        return ["external_agents/sessions.json"]
class AgentSessionsStore:
    name="external_agents/sessions.json"
    def write(self,con,scope,document):
        if not isinstance(document,dict):raise ValueError("%s must hold a JSON object"%self.name)
        known={row[0] for row in con.execute("SELECT id FROM ai_sessions").fetchall()}
        con.execute("DELETE FROM ai_agent_sessions")
        remainder={}
        rows=[]
        for position,(session_id,providers) in enumerate(document.items()):
            simple=session_id in known and is_nonempty_dict(providers) and all(isinstance(provider,str) and isinstance(agent,str) and agent for provider,agent in providers.items())
            if not simple:
                remainder[session_id]=providers
                continue
            for provider,agent in providers.items():rows.append((session_id,provider,agent,position))
        if rows:con.executemany("INSERT INTO ai_agent_sessions(ai_session_id,provider,agent_session_id,position) VALUES(?,?,?,?)",rows)
        write_remainder(con,self.name,remainder)
        return []
    def read(self,con,scope):
        document={}
        for session_id,provider,agent in con.execute("SELECT ai_session_id,provider,agent_session_id FROM ai_agent_sessions ORDER BY position,provider").fetchall():document.setdefault(session_id,{})[provider]=agent
        document.update(read_remainder(con,self.name))
        return document
    def clear(self,con,scope):
        con.execute("DELETE FROM ai_agent_sessions")
        write_remainder(con,self.name,{})
        return []
USAGE=Codec(field("requests",kind="integer"),field("tokens",kind="integer"),field("cost_usd",kind="number"))
class AgentUsageStore:
    name="external_agents/usage.json"
    def write(self,con,scope,document):
        if not isinstance(document,dict):raise ValueError("%s must hold a JSON object"%self.name)
        con.execute("DELETE FROM agent_usage")
        remainder={}
        rows=[]
        position=0
        for day,providers in document.items():
            if not is_nonempty_dict(providers):
                remainder[day]=providers
                continue
            for provider,usage in providers.items():
                values,extra=USAGE.encode(usage)
                rows.append((day,provider,position)+tuple(values[column] for column in USAGE.columns)+(extra_text(extra),))
                position+=1
        if rows:con.executemany(insert_sql("agent_usage",["day","provider","position"]+USAGE.columns+["extra"],dict(USAGE.kinds,extra="json")),rows)
        write_remainder(con,self.name,remainder)
        return []
    def read(self,con,scope):
        document={}
        for row in select_rows(con,"SELECT * FROM agent_usage ORDER BY position"):document.setdefault(row["day"],{})[row["provider"]]=USAGE.decode(row,row.get("extra"))
        document.update(read_remainder(con,self.name))
        return document
    def clear(self,con,scope):
        con.execute("DELETE FROM agent_usage")
        write_remainder(con,self.name,{})
        return []
SEARCH_DOCUMENT=Codec(field("title"),field("snippet"),field("vector",kind="float_list"),field("tokens",kind="json"),field("length",kind="integer"))
def split_document_key(key):
    kind,_,item=str(key).partition(":")
    try:return kind,int(item)
    except ValueError:return kind or None,None
class SearchIndexStore:
    name="search_index/index.json"
    def write(self,con,scope,document):
        if not isinstance(document,dict):raise ValueError("%s must hold a JSON object"%self.name)
        con.execute("DELETE FROM search_index_docs")
        remainder={key:value for key,value in document.items() if key!="docs" or not is_nonempty_dict(value)}
        rows=[]
        for position,(key,entry) in enumerate((document.get("docs") if is_nonempty_dict(document.get("docs")) else {}).items()):
            values,extra=SEARCH_DOCUMENT.encode(entry)
            kind,item_id=split_document_key(key)
            rows.append((key,kind,item_id if item_id is None or is_integer(item_id) else None,position)+tuple(values[column] for column in SEARCH_DOCUMENT.columns)+(extra_text(extra),))
        if rows:con.executemany(insert_sql("search_index_docs",["doc_key","kind","item_id","position"]+SEARCH_DOCUMENT.columns+["extra"],dict(SEARCH_DOCUMENT.kinds,extra="json")),rows)
        write_remainder(con,self.name,remainder)
        return []
    def read(self,con,scope):
        remainder=read_remainder(con,self.name)
        rows=select_rows(con,"SELECT * FROM search_index_docs ORDER BY position")
        document={}
        for key,value in remainder.items():document[key]=value
        if rows:document["docs"]={row["doc_key"]:SEARCH_DOCUMENT.decode(row,row.get("extra")) for row in rows}
        return document
    def clear(self,con,scope):
        con.execute("DELETE FROM search_index_docs")
        write_remainder(con,self.name,{})
        return []
class ScalarListStore:
    def __init__(self,name,section):
        self.name=name
        self.section=section
    def write(self,con,scope,document):
        if not isinstance(document,list):raise ValueError("%s must hold a JSON list"%self.name)
        self.section.write(con,document)
        return []
    def read(self,con,scope):
        return self.section.read(con)
    def clear(self,con,scope):
        self.section.clear(con)
        return []
TAG_COLOR=Codec(field("tag"),field("color"))
class TagColorsStore:
    def write(self,con,scope,document):
        if not isinstance(document,dict):raise ValueError("tag_colors.json must hold a JSON object")
        con.execute("DELETE FROM tag_colors")
        rows=[]
        for position,(key,entry) in enumerate(document.items()):
            values,extra=TAG_COLOR.encode(entry)
            rows.append((str(key),position)+tuple(values[column] for column in TAG_COLOR.columns)+(extra_text(extra),))
        if rows:con.executemany(insert_sql("tag_colors",["tag_key","position"]+TAG_COLOR.columns+["extra"],dict(TAG_COLOR.kinds,extra="json")),rows)
        return []
    def read(self,con,scope):
        return {row["tag_key"]:TAG_COLOR.decode(row,row.get("extra")) for row in select_rows(con,"SELECT * FROM tag_colors ORDER BY position")}
    def clear(self,con,scope):
        con.execute("DELETE FROM tag_colors")
        return []
class AppDocsStore:
    def write(self,con,name,document):
        text=json.dumps(strip_nul(document),ensure_ascii=False,indent=2)
        con.execute("INSERT INTO AppDocs(name,data,mtime,size) VALUES(?,?,?,?) ON CONFLICT(name) DO UPDATE SET data=excluded.data,mtime=excluded.mtime,size=excluded.size",(name,text,time.time(),len(text.encode("utf-8"))))
        return []
    def read(self,con,name):
        row=con.execute("SELECT data FROM AppDocs WHERE name=?",(name,)).fetchone()
        if row is None:raise StoreMissing()
        return json.loads(row[0])
    def clear(self,con,name):
        con.execute("DELETE FROM AppDocs WHERE name=?",(name,))
        return []
PROFILES=ProfilesStore()
TARGETS=TargetsStore()
ELEMENTS=ElementsStore()
APP_DOCS=AppDocsStore()
AI_SESSION=AiSessionStore()
FIXED_STORES={
    "profiles.json":(PROFILES,None),
    "Targets.json":(TARGETS,DEFAULT_PROFILE_ID),
    "Targes.json":(TARGETS,DEFAULT_PROFILE_ID),
    "target_values.json":(ELEMENTS,DEFAULT_PROFILE_ID),
    "notes_meta.json":(SectionedStore("notes_meta.json",{"pinned":ListSection("note_pins",NOTE_REFERENCE,check_notes=True),"recent":ListSection("note_recent",NOTE_REFERENCE,check_notes=True),"groups":GroupSection()}),None),
    "notes_templates.json":(NoteTemplatesStore(),None),
    "note_draft_recovery.json":(SingleRowStore("note_drafts",Codec(field("note_id",kind="integer"),field("orig_name"),field("name"),field("group","group_name"),field("tags"),field("html"),field("cmd_cards",kind="json"),field("saved_at")),check_notes=True),None),
    "terminal_sessions.json":(SectionedStore("terminal_sessions.json",{"saved":ListSection("terminal_saved_sessions",TERMINAL_SAVED),"closed":ListSection("terminal_closed_sessions",TERMINAL_CLOSED)}),None),
    "QuicSpace.json":(SingleRowStore("quick_space",Codec(field("html"),field("text"),field("wrap",kind="flag")),stamp_column="updated_at"),None),
    "ai_sessions/index.json":(AiSessionIndexStore(),None),
    "search_index/index.json":(SearchIndexStore(),None),
    "palette_recent.json":(ScalarListStore("palette_recent.json",ScalarSection("palette_recent","query","query_key")),None),
    "tag_colors.json":(TagColorsStore(),None),
    "external_agents/usage.json":(AgentUsageStore(),None),
    "external_agents/sessions.json":(AgentSessionsStore(),None),
}
TABLE_STORES=tuple(sorted(FIXED_STORES))+("Profiles/*/Targets.json","Profiles/*/target_values.json","ai_sessions/*.json")
def resolve(name):
    if name in FIXED_STORES:return FIXED_STORES[name]
    parts=name.split("/")
    if len(parts)==3 and parts[0]=="Profiles" and parts[1]:
        if parts[2]=="Targets.json":return TARGETS,parts[1]
        if parts[2]=="target_values.json":return ELEMENTS,parts[1]
    if len(parts)==2 and parts[0]=="ai_sessions" and parts[1].endswith(".json") and len(parts[1])>5:return AI_SESSION,parts[1][:-5]
    return APP_DOCS,name
def lock_store(con,name):
    con.execute("SELECT pg_advisory_xact_lock(?::integer,hashtext(?))",(STORE_LOCK_ID,name))
def revision_row(con,name):
    return con.execute("SELECT revision,updated_at FROM store_revisions WHERE store=?",(name,)).fetchone()
def bump(con,name,create=True):
    stamp=time.time()
    if create:con.execute("INSERT INTO store_revisions(store,revision,updated_at) VALUES(?,1,?) ON CONFLICT(store) DO UPDATE SET revision=store_revisions.revision+1,updated_at=excluded.updated_at",(name,stamp))
    else:con.execute("UPDATE store_revisions SET revision=revision+1,updated_at=? WHERE store=?",(stamp,name))
def exists(con,name):
    return revision_row(con,name) is not None
def read(con,name,default=None):
    if revision_row(con,name) is None:return default
    store,scope=resolve(name)
    try:
        document=store.read(con,scope)
    except StoreMissing:
        return default
    return document if document is not None else default
def write(con,name,document):
    lock_store(con,name)
    store,scope=resolve(name)
    affected=store.write(con,scope,document)
    bump(con,name)
    for other in affected or []:
        if other!=name:bump(con,other,create=False)
def remove(con,name):
    lock_store(con,name)
    store,scope=resolve(name)
    affected=store.clear(con,scope)
    con.execute("DELETE FROM store_revisions WHERE store=?",(name,))
    for other in affected or []:
        if other!=name:bump(con,other,create=False)
def list_names(con,prefix=""):
    return [row[0] for row in con.execute("SELECT store FROM store_revisions ORDER BY store").fetchall() if row[0].startswith(prefix)]
def remove_prefix(con,prefix):
    for name in list_names(con,prefix):remove(con,name)
    parts=prefix.strip("/").split("/")
    if len(parts)==2 and parts[0]=="Profiles" and parts[1]:
        con.execute("DELETE FROM targets WHERE profile_id=?",(parts[1],))
        con.execute("DELETE FROM target_elements WHERE profile_id=?",(parts[1],))
        con.execute("DELETE FROM target_profiles WHERE id=? AND listed=0",(parts[1],))
def signature(con,name):
    row=revision_row(con,name)
    return (int(float(row[1])*1e9),int(row[0])) if row else None
def mtime(con,name):
    row=revision_row(con,name)
    return float(row[1]) if row else None
