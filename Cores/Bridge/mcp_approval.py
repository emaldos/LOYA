import re
from Cores import common_db as _common_db
from Cores.Services import ai_elements as _ai_elements
from Cores.Services import ai_service as _ai
from Cores.Services import notes_service as _notes
CHANGED="It changed meanwhile, while the approval was open, so nothing was saved. Read it again and repeat the call."
IMAGE_DATA_RX=re.compile(r"data:image/[\w.+-]+;base64,[A-Za-z0-9+/=\s]{200,}")
def locked():
    if _common_db.db_locked():raise ValueError("LOYA NG is locked. Unlock the app before using its tools.")
def confirmed(check,tools,arguments,build,needs=()):
    locked()
    tools=[tools] if isinstance(tools,str) else list(tools)
    for name in tools+list(needs):
        if _ai.tool_decision(name)=="deny":check(name,arguments)
    plan=build()
    asks=any(_ai.tool_decision(name)=="ask" for name in tools)
    arguments=dict(plan.get("named") or {},**arguments)
    for name in tools:check(name,arguments,shown=plan["shown"])
    if not asks:return plan
    for name in tools+list(needs):_ai.ensure_still_allowed(name)
    try:again=build()
    except ValueError:raise ValueError(CHANGED)
    if again["final"]!=plan["final"] or again["shown"]!=plan["shown"]:raise ValueError(CHANGED)
    return again
def before_after(before,after):return [("Before",before),("After",after)]
def readable(content):
    out=[];last=0
    for unit in _ai_elements._units(content):
        data=unit["data"]
        fields=" | ".join(str(data.get(name) or "") for name in ("cmd_note_title","category","sub_category","tags","description","command_type") if data.get(name))
        out+=[content[last:unit["start"]],"\n[Command block: "+fields+"]\n"+_ai_elements.command_of(unit)+"\n[End of the command block]\n"];last=unit["end"]
    text="".join(out)+content[last:]
    return IMAGE_DATA_RX.sub(lambda match:f"[image data, {len(match.group(0))} characters]",text)
def note_text(name,group,tags,content):return f"Name: {name}\nGroup: {group}\nTags: {tags}\n\n"+readable(content)
