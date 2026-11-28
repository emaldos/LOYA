import math,re
from Cores.Services.ai_futures import contracts,models,profiles
from Cores.Services.ai_futures.converters import technical
from Cores.Services.ai_futures.converters import tool as _tool
INDEX_JSON=technical.primary_file(profiles.METHODOLOGY,0)
DECLARATIVE_KEYS=("trigger","mode","stop_on_fail","timeout","language","network","source","tool","var","flags","pattern","item_var","index_var","items","split","max_items","seconds","action","severity","status","message","format","method","follow_redirects","verify_tls","ci","default","collect","decimals","op","field","numeric","order","limit","match","separator","drop_empty","trim","group","indent","level","label","key","create_missing","else")
TRANSFORMED_KEYS=("branches","conditions","cases")
CONDITION_KEYS=("source","field","op","value","ci")
INPUT_TYPES=("input_target","input_text","input_file","live_target")
ID_PATTERN=re.compile(r"^[A-Za-z0-9_-]{1,40}$")
COMMAND_SOURCES={"Commands":"db:Commands","CommandsNotes":"db:CommandsNotes"}
def scalar(value):
    if isinstance(value,float) and not math.isfinite(value):return None
    if isinstance(value,(bool,int,float)):return value
    if isinstance(value,str):
        text=models.normalize_text(value)
        return None if technical.real_values(text) else text
    return None
def condition(item):
    if not isinstance(item,dict):return None
    out={key:scalar(item.get(key)) for key in CONDITION_KEYS if scalar(item.get(key)) is not None}
    return out or None
def conditions(items):return [item for item in (condition(entry) for entry in items or [] if isinstance(items,list)) if item]
def graph_of(record):
    graph=technical.parse_json(technical.attribute(record,"graph"))
    if not isinstance(graph,dict) and record.content_format=="json":graph=technical.parse_json(record.content)
    if isinstance(graph,dict) and isinstance(graph.get("graph"),dict):graph=graph["graph"]
    return graph if isinstance(graph,dict) and isinstance(graph.get("nodes"),list) and graph["nodes"] else None
class MethodologyConverter(contracts.Converter):
    profile_id=profiles.METHODOLOGY
    def __init__(self):
        self.entries={}
    def node_step(self,node,edges):
        node_type=str(node.get("type") or "")
        config=node.get("config") if isinstance(node.get("config"),dict) else {}
        step={"id":str(node.get("id")),"type":node_type,"title":scalar(node.get("title"))}
        settings={key:scalar(config[key]) for key in DECLARATIVE_KEYS if key in config and scalar(config[key]) is not None}
        omitted=sorted(str(key) for key in config if key not in settings and not (key in TRANSFORMED_KEYS and node_type in ("decision","filter","switch")))
        if node_type in ("command","script","http","file_write","math","template"):step["executes_at_run_time"]=True
        if node_type=="command":
            lines=[item.get("text") for item in config.get("commands") or [] if isinstance(item,dict) and isinstance(item.get("text"),str)]
            step["tools"]=sorted({name for name in (_tool.tool_name(line) for line in lines) if name})
            step["parameters"]=sorted({parameter for line in lines for parameter in technical.placeholders(line)})
            step["command_count"]=len(lines)
        if node_type=="script":step["executable_content"]="omitted"
        if node_type=="decision":step["branches"]=[technical.compact({"name":scalar(branch.get("name")),"match":scalar(branch.get("match")),"conditions":conditions(branch.get("conditions"))}) for branch in config.get("branches") or [] if isinstance(branch,dict)]
        if node_type=="filter":step["conditions"]=conditions(config.get("conditions"))
        if node_type=="switch":step["cases"]=[case for case in (technical.compact({key:scalar(item.get(key)) for key in ("name","op","value")}) for item in config.get("cases") or [] if isinstance(item,dict)) if case]
        if node_type in ("set","parse") and isinstance(config.get("assign"),list):step["sets"]=sorted({str(item.get("var")) for item in config["assign"] if isinstance(item,dict) and isinstance(item.get("var"),str)})
        if node_type=="subchain":step["subchain"]="referenced"
        if node_type=="comment":step["note"]=scalar(config.get("text"))
        step["settings"]=settings
        step["omitted_fields"]=omitted
        step["next"]=sorted(({"port":str(edge.get("port") or "out"),"to":str(edge.get("to"))} for edge in edges if edge.get("from")==node.get("id") and edge.get("to")),key=lambda item:(item["port"],item["to"]))
        return technical.compact(step)
    def graph_workflow(self,record,graph):
        nodes=[node for node in graph.get("nodes") or [] if isinstance(node,dict) and ID_PATTERN.match(str(node.get("id") or ""))]
        edges=[edge for edge in graph.get("edges") or [] if isinstance(edge,dict)]
        pairs=[(node,self.node_step(node,edges)) for node in nodes]
        notes=[step["note"] for node,step in pairs if step.get("type")=="comment" and step.get("note")]
        pairs=[(node,step) for node,step in pairs if step.get("type")!="comment"]
        steps=[step for node,step in pairs]
        targets={edge.get("to") for edge in edges}
        inputs=[technical.compact({"step":step["id"],"type":step["type"],"name":scalar((node.get("config") or {}).get("name")),"variable":(step.get("settings") or {}).get("var"),"format":(step.get("settings") or {}).get("format")}) for node,step in pairs if step["type"] in INPUT_TYPES]
        parameters=sorted({parameter for step in steps for parameter in step.get("parameters") or []})
        inputs+=[{"type":"element_placeholder","name":parameter} for parameter in parameters]
        return {"structure":"graph","entry_steps":sorted(step["id"] for step in steps if step["type"]=="start" or step["id"] not in targets),"inputs":inputs,"steps":steps,"notes":notes,"outcomes":[technical.compact({"step":step["id"],"status":(step.get("settings") or {}).get("status"),"message":(step.get("settings") or {}).get("message")}) for step in steps if step["type"]=="end"]}
    def linear_workflow(self,record):
        raw=technical.attribute(record,"steps")
        items=raw if isinstance(raw,list) else []
        steps=[]
        for position,item in enumerate(sorted((entry for entry in items if isinstance(entry,dict)),key=lambda entry:(entry.get("position") if isinstance(entry.get("position"),int) else 0))):
            source=COMMAND_SOURCES.get(str(item.get("command_src") or ""))
            command_id=item.get("command_id")
            reference=models.stable_id("command",source,str(command_id)) if source and command_id not in (None,"") else None
            steps.append(technical.compact({"id":"s"+str(position+1),"type":"command","position":position,"uses_command":reference,"executes_at_run_time":True}))
        if not steps:
            for position,item in enumerate(sorted(technical.relationships_of(record,"uses_command"),key=lambda entry:((entry.get("attributes") or {}).get("position",0),entry["target"]))):steps.append({"id":"s"+str(position+1),"type":"command","position":position,"uses_command":item["target"],"executes_at_run_time":True})
        for current,following in zip(steps,steps[1:]):current["next"]=[{"port":"out","to":following["id"]}]
        return {"structure":"linear","entry_steps":[steps[0]["id"]] if steps else [],"inputs":[],"steps":steps,"notes":[],"outcomes":[]}
    def note_workflow(self,record):
        markdown=technical.to_markdown(record.content,record.content_format)
        steps=[];phase=None
        for line in markdown.split("\n"):
            heading=re.match(r"^(#{1,6})\s+(.*)$",line.strip())
            item=re.match(r"^\s*(?:\d+[.)]|[-*])\s+(.*)$",line)
            if heading:phase=heading.group(2).strip();continue
            if item and item.group(1).strip():
                text=scalar(item.group(1).strip())
                if text is None:continue
                steps.append(technical.compact({"id":"s"+str(len(steps)+1),"type":"step","phase":phase,"instruction":text,"parameters":technical.placeholders(text)}))
        if len(steps)<2:return None
        for current,following in zip(steps,steps[1:]):current["next"]=[{"port":"out","to":following["id"]}]
        parameters=sorted({parameter for step in steps for parameter in step.get("parameters") or []})
        return {"structure":"procedure","entry_steps":["s1"],"inputs":[{"type":"element_placeholder","name":parameter} for parameter in parameters],"steps":steps,"notes":[],"outcomes":[]}
    def template_workflow(self,record):
        sections=technical.attribute(record,"sections")
        sections=technical.parse_json(sections) if not isinstance(sections,list) else sections
        steps=[]
        for item in sections or []:
            if not isinstance(item,dict):continue
            title=scalar(item.get("title")) or scalar(item.get("kind"))
            if not title:continue
            steps.append(technical.compact({"id":"s"+str(len(steps)+1),"type":"report_section","section_kind":scalar(item.get("kind")),"instruction":title}))
        if not steps:return None
        for current,following in zip(steps,steps[1:]):current["next"]=[{"port":"out","to":following["id"]}]
        return {"structure":"report_outline","entry_steps":["s1"],"inputs":[],"steps":steps,"notes":[],"outcomes":[],"methodology":scalar(technical.attribute(record,"methodology"))}
    def workflow(self,record):
        if record.record_type=="chain":
            graph=graph_of(record)
            return self.graph_workflow(record,graph) if graph else self.linear_workflow(record)
        if record.record_type=="note":return self.note_workflow(record)
        return self.template_workflow(record)
    def description(self,record):
        value=technical.attribute(record,"description")
        if isinstance(value,str):return technical.first_paragraph(value,technical.detected_format(value))
        if record.record_type=="chain" or record.content_format=="json":return ""
        return technical.first_paragraph(record.content,record.content_format)
    def convert(self,record,context):
        if not self.accepts(record):return
        body=self.workflow(record)
        if not body or not body["steps"]:return
        stem=technical.record_stem(record)
        payload=technical.compact({"schema":technical.schema_name(self.profile_id),"id":record.id,"kind":record.record_type,"name":record.title,"description":self.description(record),"declarative":True,"executable":False,"tags":list(record.tags or []),"category":list(record.category_path or []),"platform":list(record.platform or []),"uses_command":technical.related(record,"uses_command"),"provenance":technical.provenance(record),**body})
        json_path=technical.file_pattern_path(self.profile_id,1,stem)
        files=[json_path]
        yield technical.output_row(self.profile_id,json_path,"json",payload,(record.id,),record.id)
        if technical.optional_format_requested(context,self.profile_id,"yaml"):
            yaml_path=technical.file_pattern_path(self.profile_id,2,stem)
            files.append(yaml_path)
            yield technical.output_row(self.profile_id,yaml_path,"yaml",payload,(record.id,),record.id)
        self.entries[record.id]={"id":record.id,"kind":record.record_type,"name":record.title,"structure":payload["structure"],"steps":len(payload["steps"]),"files":files,"tags":list(record.tags or [])}
    def finish(self,context):
        if not self.entries:return
        workflows=[self.entries[key] for key in sorted(self.entries)]
        yield technical.output_row(self.profile_id,INDEX_JSON,"json",{"schema":technical.schema_name(self.profile_id)+".index","declarative":True,"executable":False,"workflows":workflows},list(self.entries),"methodology-index")
