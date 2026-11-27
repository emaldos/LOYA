import dataclasses,importlib,importlib.util
from Cores.Services.ai_futures import layout as _layout
from Cores.Services.ai_futures import models as _models
CONVERTER_PACKAGE="Cores.Services.ai_futures.converters"
RAG="rag"
SFT="sft"
CPT="cpt"
DPO="dpo"
TOOL="tool"
EVIDENCE="evidence"
METHODOLOGY="methodology"
VULNERABILITY="vulnerability"
REPORTING="reporting"
EVALUATION="evaluation"
COMPLETE="complete"
PROFILE_IDS=(RAG,SFT,CPT,DPO,TOOL,EVIDENCE,METHODOLOGY,VULNERABILITY,REPORTING,EVALUATION,COMPLETE)
@dataclasses.dataclass(frozen=True)
class Profile:
    id:str
    label:str
    folder:str
    formats:tuple
    optional_formats:tuple
    record_types:tuple
    converter:str
    session:str
    primary_files:tuple
    needs_expected_answers:bool=False
def _converter(module,class_name):return CONVERTER_PACKAGE+"."+module+":"+class_name
PROFILES=(
    Profile(RAG,"RAG knowledge",_layout.KNOWLEDGE_DIR,("md","json","jsonl"),(),("note","note_revision","note_template","command","quick_space_item","finding_template","report_template","cve","attack_technique","target_element","attachment_derivative"),_converter("rag","RagConverter"),"S30",("knowledge/documents.jsonl","knowledge/chunks.jsonl","knowledge/index.json","knowledge/documents/*.md")),
    Profile(SFT,"Supervised fine tuning",_layout.TRAINING_DIR+"/sft",("jsonl",),(),("note","command","finding","finding_template","evidence","report_section","ai_chat","generated_example"),_converter("sft","SftConverter"),"S31",("training/sft/train.jsonl","training/sft/validation.jsonl","training/sft/test.jsonl"),True),
    Profile(CPT,"Continued pretraining",_layout.TRAINING_DIR+"/cpt",("jsonl","txt"),("parquet",),("note","note_template","command","finding_template","report_section","report_template","cve","attack_technique"),_converter("cpt","CptConverter"),"S31",("training/cpt/train.jsonl","training/cpt/validation.jsonl","training/cpt/test.jsonl","training/cpt/corpus.txt","training/cpt/train.parquet")),
    Profile(DPO,"Preference pairs",_layout.TRAINING_DIR+"/dpo",("jsonl",),(),("generated_example","finding","note_revision","report_revision"),_converter("dpo","DpoConverter"),"S31",("training/dpo/train.jsonl","training/dpo/validation.jsonl","training/dpo/test.jsonl"),True),
    Profile(TOOL,"Tool intelligence",_layout.TOOLS_DIR,("jsonl","json"),(),("command","command_revision","target_element","note"),_converter("tool","ToolConverter"),"S32",("tools/tools.jsonl","tools/tools.json")),
    Profile(EVIDENCE,"Evidence analysis",_layout.EVIDENCE_DIR,("jsonl",),(),("evidence","evidence_asset","target_observation","finding"),_converter("evidence","EvidenceConverter"),"S32",("evidence/evidence.jsonl",)),
    Profile(METHODOLOGY,"Methodology intelligence",_layout.METHODOLOGY_DIR,("json",),("yaml",),("chain","note","report_template"),_converter("methodology","MethodologyConverter"),"S32",("methodology/index.json","methodology/workflows/*.json","methodology/workflows/*.yaml")),
    Profile(VULNERABILITY,"Vulnerability knowledge",_layout.VULNERABILITIES_DIR,("jsonl",),("parquet",),("cve","finding","finding_template","attack_technique"),_converter("vulnerability","VulnerabilityConverter"),"S32",("vulnerabilities/vulnerabilities.jsonl","vulnerabilities/vulnerabilities.parquet")),
    Profile(REPORTING,"Reporting intelligence",_layout.REPORTING_DIR,("md","jsonl"),(),("report","report_section","report_revision","report_template","finding","finding_template"),_converter("reporting","ReportingConverter"),"S32",("reporting/findings.jsonl","reporting/sections.jsonl","reporting/reports/*.md")),
    Profile(EVALUATION,"Evaluation",_layout.EVALUATION_DIR,("jsonl",),(),("generated_example","finding","evidence","note","cve"),_converter("evaluation","EvaluationConverter"),"S33",("evaluation/benchmark.jsonl",),True),
    Profile(COMPLETE,"Complete dataset","",("jsonl","json","md","txt"),("parquet","yaml"),_models.RECORD_TYPES,"","S34",()),
)
BY_ID={profile.id:profile for profile in PROFILES}
def get(profile_id):
    if profile_id not in BY_ID:raise ValueError(f"Unknown export profile {profile_id!r}.")
    return BY_ID[profile_id]
def expand(profile_ids):
    chosen=[]
    for profile_id in profile_ids or ():
        for item in ([p.id for p in PROFILES if p.id!=COMPLETE] if get(profile_id).id==COMPLETE else [profile_id]):
            if item not in chosen:chosen.append(item)
    return tuple(chosen)
def profiles_for_record_type(record_type):return tuple(profile.id for profile in PROFILES if profile.id!=COMPLETE and record_type in profile.record_types)
def optional_format_available(file_format):
    module=_layout.OPTIONAL_FORMAT_MODULES.get(file_format)
    return module is None or importlib.util.find_spec(module) is not None
def load_component(path):
    if not path or ":" not in path:return None
    module_name,_,class_name=path.partition(":")
    try:
        if importlib.util.find_spec(module_name) is None:return None
    except ModuleNotFoundError:return None
    return getattr(importlib.import_module(module_name),class_name,None)
def converter_class(profile_id):return load_component(get(profile_id).converter)
