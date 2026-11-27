import re
from Cores.Services.ai_futures import contracts,models,profiles
from Cores.Services.ai_futures.converters import technical
TOOLS_JSONL=technical.primary_file(profiles.TOOL,0)
TOOLS_JSON=technical.primary_file(profiles.TOOL,1)
TOOL_NAME_PATTERN=re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+-]{0,63}$")
ASSIGNMENT_PATTERN=re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
WRAPPER_COMMANDS=("sudo","doas","env","time","timeout","nohup","nice","proxychains","proxychains4","torsocks","stdbuf","runas","exec","command","builtin")
ELEVATED_COMMANDS=("sudo","doas","runas")
NOISE_LIMITATIONS={"noisy":"Generates noticeable traffic or log entries, so it is likely to be detected.","destructive":"Can change or damage the target system or its data; needs explicit authorization."}
WITHHELD_SYNTAX="syntax_withheld_real_value"
def tool_name(syntax):
    for line in str(syntax or "").split("\n"):
        tokens=line.strip().split()
        while tokens and (tokens[0].lower() in WRAPPER_COMMANDS or ASSIGNMENT_PATTERN.match(tokens[0]) or tokens[0].startswith("-") or tokens[0].isdigit()):tokens.pop(0)
        if not tokens:continue
        name=re.split(r"[\\/]",tokens[0].strip("\"'"))[-1]
        return name if TOOL_NAME_PATTERN.match(name) and not technical.placeholders(name) else None
    return None
def elevated(syntax):return any(line.strip().split()[:1] and line.strip().split()[0].lower() in ELEVATED_COMMANDS for line in str(syntax or "").split("\n"))
class ToolConverter(contracts.Converter):
    profile_id=profiles.TOOL
    def __init__(self):
        self.catalog={};self.parameters={};self.guides={}
    def convert(self,record,context):
        if not self.accepts(record):return
        if record.record_type in ("command","command_revision"):yield from self.convert_command(record)
        elif record.record_type=="target_element":yield from self.convert_element(record)
        elif record.record_type=="note":yield from self.convert_note(record)
    def command_syntax(self,record):
        value=technical.attribute(record,"command","syntax")
        return models.normalize_text(value if isinstance(value,str) else record.content or "").strip()
    def limitations(self,record,syntax,parameters):
        explicit=[{"code":"documented","text":text} for text in technical.text_list(technical.attribute(record,"limitations"))]
        derived=[]
        noise=str(technical.attribute(record,"noise_level",default="") or "").strip().lower()
        if noise in NOISE_LIMITATIONS:derived.append({"code":"noise_"+noise,"text":NOISE_LIMITATIONS[noise]})
        if elevated(syntax):derived.append({"code":"needs_elevated_privileges","text":"Runs with elevated privileges."})
        if len(record.platform or [])==1:derived.append({"code":"platform_specific","text":"Documented for "+record.platform[0]+" only."})
        if parameters:derived.append({"code":"needs_parameters","text":"Needs values for "+", ".join(parameters)+" at run time; the dataset keeps them as generic parameters."})
        return explicit+derived
    def capabilities(self,record):
        explicit=technical.text_list(technical.attribute(record,"capabilities"))
        if explicit:return explicit
        path=[part for part in record.category_path or [] if part]
        return [" / ".join(path)] if path else []
    def convert_command(self,record):
        syntax=self.command_syntax(record)
        parameters=technical.placeholders(syntax)
        withheld=technical.real_values(syntax)
        name=tool_name(syntax)
        description=technical.prose(technical.attribute(record,"description")) or (technical.prose(record.content,record.content_format) if models.normalize_text(record.content or "").strip()!=syntax else "") or (record.title if record.title!=syntax else "")
        revision_of=technical.related(record,"revision_of")
        payload=technical.compact({"schema":technical.schema_name(self.profile_id),"id":record.id,"kind":"command_revision" if record.record_type=="command_revision" else "command","tool":name,"title":record.title,"description":description,"syntax":None if withheld else syntax,"syntax_review":"approved" if not withheld else None,"syntax_status":WITHHELD_SYNTAX if withheld else "generic","parameters":[{"name":parameter,"kind":"element_placeholder"} for parameter in parameters],"command_type":technical.attribute(record,"command_type"),"noise_level":technical.attribute(record,"noise_level"),"category":list(record.category_path or []),"capabilities":self.capabilities(record),"limitations":self.limitations(record,syntax,parameters),"platform":list(record.platform or []),"technology":list(record.technology or []),"tags":list(record.tags or []),"references":technical.urls(record),"related_notes":technical.related(record,"part_of"),"revision_of":revision_of,"provenance":technical.provenance(record)})
        if name:
            entry=self.catalog.setdefault(name,{"commands":set(),"parameters":set(),"platform":set(),"categories":set(),"noise_levels":set()})
            entry["commands"].add(record.id);entry["parameters"].update(parameters);entry["platform"].update(record.platform or [])
            if record.category_path:entry["categories"].add(" / ".join(record.category_path))
            if payload.get("noise_level"):entry["noise_levels"].add(str(payload["noise_level"]))
        yield technical.output_row(self.profile_id,TOOLS_JSONL,"jsonl",payload,(record.id,),revision_of[0] if revision_of else record.id,"\n".join(filter(None,(record.title,description,payload.get("syntax")))))
    def convert_element(self,record):
        element=technical.attribute(record,"element","key",default=record.title)
        names=technical.placeholders("{"+str(element).strip("{} ")+"}")
        if not names:return
        aliases=technical.text_list(technical.attribute(record,"aliases"))
        meaning=technical.attribute(record,"meaning",default="") or technical.plain_text(record.content,record.content_format)
        payload=technical.compact({"schema":technical.schema_name(self.profile_id),"id":record.id,"kind":"parameter","parameter":names[0],"meaning":meaning,"aliases":aliases,"priority":technical.attribute(record,"priority"),"value_policy":"generic_placeholder_only","provenance":technical.provenance(record)})
        self.parameters.setdefault(names[0],set()).add(record.id)
        yield technical.output_row(self.profile_id,TOOLS_JSONL,"jsonl",payload,(record.id,),record.id,names[0]+" "+str(meaning))
    def convert_note(self,record):
        commands=technical.related(record,"uses_command")
        if not commands:return
        summary=technical.first_paragraph(record.content,record.content_format)
        payload=technical.compact({"schema":technical.schema_name(self.profile_id),"id":record.id,"kind":"tool_guide","title":record.title,"summary":summary,"commands":commands,"category":list(record.category_path or []),"platform":list(record.platform or []),"tags":list(record.tags or []),"provenance":technical.provenance(record)})
        self.guides[record.id]=commands
        yield technical.output_row(self.profile_id,TOOLS_JSONL,"jsonl",payload,(record.id,),record.id,record.title+"\n"+summary)
    def finish(self,context):
        if not (self.catalog or self.parameters):return
        tools=[{"tool":name,"commands":sorted(entry["commands"]),"parameters":sorted(entry["parameters"]),"platform":sorted(entry["platform"]),"categories":sorted(entry["categories"]),"noise_levels":sorted(entry["noise_levels"])} for name,entry in sorted(self.catalog.items())]
        parameters=[{"parameter":name,"definitions":sorted(ids)} for name,ids in sorted(self.parameters.items())]
        guides=[{"note":note,"commands":commands} for note,commands in sorted(self.guides.items())]
        payload={"schema":technical.schema_name(self.profile_id)+".catalog","tools":tools,"parameters":parameters,"guides":guides}
        record_ids=[item for entry in self.catalog.values() for item in entry["commands"]]+[item for ids in self.parameters.values() for item in ids]+list(self.guides)
        yield technical.output_row(self.profile_id,TOOLS_JSON,"json",payload,record_ids,"tools-catalog")
