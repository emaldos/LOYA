from Cores.Services import flow_schema as _flow_schema
from Cores.Services.ai_futures import models as _models
from Cores.Services.ai_futures.adapters import base as _base
from Cores.Services.ai_futures.adapters import commands as _commands
PLAYBOOKS_KEY="db:Playbooks"
STEPS_KEY="db:PlaybookSteps"
GRAPHS_KEY="db:ChainGraphs"
COMMAND_SOURCES={"Commands":_commands.COMMANDS_KEY,"CommandsNotes":_commands.LIBRARY_KEY}
DECLARATIVE_KEYS=("mode","stop_on_fail","language","severity","op","source","method","trigger","status","action","tool","format","level","match","split","order","numeric","ci","field","var","item_var","index_var","else","follow_redirects","verify_tls","flags","collect","drop_empty","decimals","limit","max_items","timeout","on_error")
NODE_TEXT_LIMIT=4000
def command_record_id(command_id,source,context):
    key=COMMAND_SOURCES.get(_base.text(source).strip())
    try:command_id=int(command_id)
    except (TypeError,ValueError):return None
    if key is None or not context.selected(key):return None
    return _base.record_key("command",key,str(command_id))
def declarative_node(node):
    node=node if isinstance(node,dict) else {}
    node_type=_base.clip(node.get("type"),40)
    spec=_flow_schema.NODE_TYPES.get(node_type,{})
    config=node.get("config") if isinstance(node.get("config"),dict) else {}
    out={"id":_base.clip(node.get("id"),40),"type":node_type,"title":_base.clip(node.get("title"),120)}
    if spec:out.update({"label":_base.text(spec.get("label")),"category":_base.text(spec.get("category"))})
    settings={name:config[name] for name in DECLARATIVE_KEYS if isinstance(config.get(name),(str,int,bool)) and not isinstance(config.get(name),float) and len(_base.text(config.get(name)))<=200}
    if settings:out["settings"]=settings
    if node_type=="comment" and _base.text(config.get("text")).strip():out["text"]=_base.clip(config.get("text"),NODE_TEXT_LIMIT)
    if node_type=="command":
        lines=[]
        for item in config.get("commands") if isinstance(config.get("commands"),list) else []:
            item=item if isinstance(item,dict) else {"text":item}
            line={"text":_base.clip(item.get("text"),NODE_TEXT_LIMIT)}
            if isinstance(item.get("command_id"),int) and not isinstance(item.get("command_id"),bool):line["command_id"]=item["command_id"];line["src"]=_base.clip(item.get("src"),40)
            if line["text"]:lines.append(line)
        out["commands"]=lines
    if node_type=="script":
        code=_base.text(config.get("code") or config.get("script"))
        out["script"]={"language":_base.clip(config.get("language"),20),"lines":len(code.splitlines()),"executable":False}
    return out
def declarative_graph(graph):
    graph=graph if isinstance(graph,dict) else _base.parse_json(graph,{})
    graph=graph if isinstance(graph,dict) else {}
    nodes=[declarative_node(node) for node in graph.get("nodes") if isinstance(node,dict)] if isinstance(graph.get("nodes"),list) else []
    edges=[{"from":_base.clip(edge.get("from"),40),"port":_base.clip(edge.get("port"),24),"to":_base.clip(edge.get("to"),40)} for edge in graph.get("edges") if isinstance(edge,dict)] if isinstance(graph.get("edges"),list) else []
    return {"nodes":nodes,"edges":edges}
def graph_relationships(relationships,graph,context,offset=0):
    position=offset
    for node in graph["nodes"]:
        for line in node.get("commands",[]):
            target=command_record_id(line.get("command_id"),line.get("src"),context)
            if target:
                relationships.add("uses_command",target,position=position);position+=1
    return position
def graph_attributes(graph):
    counts={}
    for node in graph["nodes"]:counts[node["type"] or "unknown"]=counts.get(node["type"] or "unknown",0)+1
    return {"node_types":counts,"node_count":len(graph["nodes"]),"edge_count":len(graph["edges"]),"executable":False}
class ChainsAdapter(_base.BaseAdapter):
    source_keys=(PLAYBOOKS_KEY,STEPS_KEY,GRAPHS_KEY)
    record_types=("chain",)
    def records_for(self,key,context):
        steps={}
        if context.selected(STEPS_KEY):
            for row in _base.read_table(context,STEPS_KEY,"position"):
                fields=self.project(STEPS_KEY,row)
                steps.setdefault(fields.get("playbook_id"),[]).append(fields)
        graphs={}
        if context.selected(GRAPHS_KEY):
            for row in _base.read_table(context,GRAPHS_KEY):
                fields=self.project(GRAPHS_KEY,row)
                graphs[fields.get("playbook_id")]=fields
        for row in _base.read_table(context,key,skip=self.skip):
            context.check_cancelled()
            fields=self.project(key,row)
            if fields.get("id") is None:
                self.skip("missing_id");continue
            chain_steps=sorted(steps.get(fields["id"],[]),key=lambda step:(step.get("position") if isinstance(step.get("position"),int) else 0,step.get("id") or 0))
            graph_fields=graphs.get(fields["id"],{})
            graph=declarative_graph(graph_fields.get("graph"))
            relationships=_base.Relationships()
            ordered=[]
            for position,step in enumerate(chain_steps):
                ordered.append({"position":position,"command_id":step.get("command_id"),"src":_base.clip(step.get("command_src"),40)})
                target=command_record_id(step.get("command_id"),step.get("command_src"),context)
                if target:relationships.add("uses_command",target,position=position)
            graph_relationships(relationships,graph,context,len(chain_steps))
            body={"name":_base.text(fields.get("name")),"steps":ordered,"graph":graph}
            if _base.text(fields.get("caller")).strip():body["caller"]=_base.clip(fields.get("caller"),80)
            attributes=graph_attributes(graph)
            attributes.update({"step_count":len(ordered),"steps":ordered,"graph":graph})
            for name in ("ai_made","ai_reviewed","schema_version"):
                if isinstance(graph_fields.get(name),int):attributes[name]=graph_fields[name]
            source_fields={"playbook":fields,"steps":chain_steps,"graph":graph_fields}
            yield self.emit("chain",key,str(fields["id"]),source_fields,fields.get("name") or "Chain",_models.canonical_json(body),"json",relationships=relationships.items,attributes=attributes,created_at=fields.get("created_at"),updated_at=graph_fields.get("updated_at") or fields.get("updated_at"))
