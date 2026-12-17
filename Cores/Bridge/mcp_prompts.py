import re
from mcp.shared.exceptions import MCPError
from mcp_types import INVALID_PARAMS
from Cores import common_db as _common_db
from Cores.Services import ai_service as _ai
from Cores.Services import ai_data_framing as _framing
from Cores.Services import ai_element_rules as _element_rules
from Cores.Services import ai_workspace_rules as _workspace_rules
TRIAGE_SCAN="loya-triage-scan"
DRAFT_FINDING="loya-draft-finding"
PLAN_NEXT_STEP="loya-plan-next-step"
PROMPT_TOOLS={TRIAGE_SCAN:"profile_get",DRAFT_FINDING:"findings_add",PLAN_NEXT_STEP:"profile_get"}
SCAN_CHARS=40000
EVIDENCE_CHARS=20000
SHORT_CHARS=200
TARGET_ID_RX=re.compile(r"^[A-Za-z0-9_.:-]{1,80}$")
REPORT_ID_RX=re.compile(r"^\d{1,12}$")
SEVERITIES=("critical","high","medium","low","info")
LOCKED_MESSAGE="LOYA NG is locked. Unlock the app before using its prompts."
def usable(name):
    tool=PROMPT_TOOLS.get(str(name))
    return tool is None or _ai.tool_decision(tool)!="deny"
def summary(arguments):
    shown={key:(value if len(str(value))<=60 else str(value)[:57]+"...") for key,value in (arguments or {}).items() if value not in (None,"")}
    return _ai.summarize_args(shown)
def gate(name,arguments=None):
    tool=PROMPT_TOOLS.get(str(name))
    if tool is None:return
    label=str(name)+" (prompt)"
    if _common_db.db_locked():
        _ai.log_activity(label,"refused - locked",summary(arguments),False)
        raise ValueError(LOCKED_MESSAGE)
    if _ai.tool_decision(tool)=="deny":
        entity,action=_ai.PERMISSION_LABELS.get(_ai.permission_key(tool),("",tool))
        _ai.log_activity(label,"denied by AI Roles",summary(arguments),False)
        raise PermissionError(f"This prompt needs AI permission {entity} > {action}, which is set to Deny. The operator can change it in Settings > AI > Roles.")
    _ai.log_activity(label,"served",summary(arguments),True)
def install_gate(server):
    if getattr(server,"_loya_prompt_gate",False):return server
    list_prompts=server.list_prompts
    get_prompt=server.get_prompt
    async def gated_list():return [prompt for prompt in await list_prompts() if usable(prompt.name)]
    async def gated_get(name,arguments=None,context=None,*more,**keywords):
        try:
            gate(name,arguments)
            return await get_prompt(name,arguments,context,*more,**keywords)
        except (PermissionError,ValueError) as error:raise MCPError(INVALID_PARAMS,str(error)) from None
    server.list_prompts=gated_list
    server.get_prompt=gated_get
    server._loya_prompt_gate=True
    return server
def clean_text(value,limit):return str(value if value is not None else "").replace("\x00","")[:limit]
def clean_target(value):
    text=str(value if value is not None else "").strip()
    if text and not TARGET_ID_RX.match(text):raise ValueError("target_id is a profile id from targets_list, or empty for the live target.")
    return text
def clean_report(value):
    text=str(value if value is not None else "").strip()
    if not REPORT_ID_RX.match(text):raise ValueError("report_id is the number of a report from reports_list.")
    return text
def clean_severity(value):
    text=str(value if value is not None else "").strip().lower()
    if text and text not in SEVERITIES:raise ValueError("severity is critical, high, medium, low or info, or empty to judge it from the evidence.")
    return text
def which_target(target_id):return f"the profile {target_id}" if target_id else "the live target (targets_live_get gives its target_id)"
def triage_text(scan_output,tool="",target_id=""):
    target=clean_target(target_id)
    return ("Triage the scan output in the scan data section for "+which_target(target)+".\n"
        "1. Read the profile with profile_get, or the resource loya://live/profile-summary, so you know what is already recorded.\n"
        "2. List the open services and notable results, most promising first, each with a one line reason. Mark what is new compared to the profile.\n"
        "3. Show what would be added with profile_ingest and preview_only=true. Add it only after the operator agrees.\n"
        "4. Check any host that may be out of scope with scope_check and say so.\n"
        "Nothing is run for this: do not call terminal_run, quickrun_run or chain tools. "+_framing.DATA_RULE+"\n\n"
        +(_framing.data_section("tool",clean_text(tool,SHORT_CHARS))+"\n" if str(tool or "").strip() else "")
        +_framing.data_section("scan",clean_text(scan_output,SCAN_CHARS)))
def draft_finding_text(report_id,title,evidence="",severity=""):
    report=clean_report(report_id)
    level=clean_severity(severity)
    return ("Draft one report finding in report "+report+" from the title and evidence in the data sections.\n"
        "1. Read the report with reports_get (or the resource loya://reports/"+report+"/outline) so you do not add a duplicate.\n"
        "2. Look for a matching entry with findings_library_search. When one fits, use findings_add_from_library and tailor it with findings_update.\n"
        "3. Otherwise call findings_add with title, severity"+(" ("+level+", as the operator chose)" if level else " (judge it from the evidence and say why)")+", description, impact, steps, remediation and references. Use only facts from the evidence and the report.\n"
        "4. Keep secrets out of the text: name the element ({Password}) instead of a value. Leave status open: the operator reviews the draft.\n"
        +_element_rules.ELEMENT_RULE_SHORT+" "+_framing.DATA_RULE+"\n\n"
        +_framing.data_section("title",clean_text(title,SHORT_CHARS))
        +("\n"+_framing.data_section("evidence",clean_text(evidence,EVIDENCE_CHARS)) if str(evidence or "").strip() else ""))
def plan_text(target_id=""):
    target=clean_target(target_id)
    return ("Plan the next step for "+which_target(target)+".\n"
        "1. Read the profile (profile_get, or the resource loya://live/profile-summary), its open findings (resource loya://live/findings) and its scope (scope_get, or the resource loya://live/scope).\n"
        "2. Suggest at most five next commands in order. For each give the reason, the elements it uses ({IPv4}, {Ports}) and which result would change the plan.\n"
        "3. Check every command with scope_check. Drop what is out of scope or mark it clearly.\n"
        "4. Nothing runs without the operator: when the operator picks a command, use quickrun_run or terminal_run, which ask for approval.\n"
        +_element_rules.ELEMENT_RULE_SHORT+" "+_workspace_rules.ORGANIZE_SHORT+" "+_framing.DATA_RULE
        +("\n\n"+_framing.data_section("target id",target) if target else ""))
def register(server,check):
    @server.prompt(name=TRIAGE_SCAN,description="Triage this scan: rank what a pasted scan found for the live target (or target_id), compare it with the profile and preview what would be added. Nothing is run. Needs Targets > Read in AI Roles.")
    def prompt_triage_scan(scan_output: str,tool: str="",target_id: str="") -> str:
        return triage_text(scan_output,tool,target_id)
    @server.prompt(name=DRAFT_FINDING,description="Draft this finding: one report finding from a title and evidence, without duplicates, for the operator to review. Needs Reports > Add in AI Roles.")
    def prompt_draft_finding(report_id: str,title: str,evidence: str="",severity: str="") -> str:
        return draft_finding_text(report_id,title,evidence,severity)
    @server.prompt(name=PLAN_NEXT_STEP,description="Plan the next step: up to five next commands for the live target (or target_id) with reasons, checked against the scope. Nothing runs without the operator. Needs Targets > Read in AI Roles.")
    def prompt_plan_next_step(target_id: str="") -> str:
        return plan_text(target_id)
    return install_gate(server)
