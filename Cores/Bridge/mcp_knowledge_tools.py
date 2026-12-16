from Cores.Services import ai_service as _ai
from Cores.Services import knowledge_service as _knowledge
PERMISSION_KEY="knowledge_read"
TOOL_NAMES=("knowledge_search",)
RESULTS_MAX=50
def register_permissions():
    tools=_ai.PERMISSION_TOOL_MAP.get(PERMISSION_KEY)
    if tools is None:
        _ai.register_permission(PERMISSION_KEY,"Knowledge","Read",list(TOOL_NAMES),default="allow")
        return
    for name in TOOL_NAMES:
        if name not in tools:tools.append(name)
def all_tool_names():return list(TOOL_NAMES)
register_permissions()
def search_result(query="",pack="",limit=20):
    try:size=max(1,min(RESULTS_MAX,int(limit)))
    except (TypeError,ValueError):size=20
    if str(pack or "").strip():
        found=_knowledge.pack(pack,query,None,0,size)
        return {"query":str(query or ""),"pack":found["pack"],"items":[{"pack":found["pack"],"pack_title":found["title"],"item":item} for item in found["items"]],"total":found["total"],"note":"Offline reference data from the Cyber Epistemology site bundled with LOYA NG. Read only."}
    found=_knowledge.search(query,size)
    return dict(found,packs=[{"pack":entry["pack"],"title":entry["title"],"count":entry["count"]} for entry in _knowledge.packs()],note="Offline reference data from the Cyber Epistemology site bundled with LOYA NG. Read only.")
def register(server,check):
    @server.tool(description="Search LOYA NG's offline security knowledge packs (bundled, no network): security websites, OS security paths with risk and ATT&CK ids, triage commands, hardening checks, Bash, PowerShell, CMD and macOS cheat sheets, Windows Event IDs, Wireshark, BPF and tshark filters, cloud CLI commands, cloud misconfigurations and log sources, the Kali tools A to Z index, AI security (OWASP LLM Top 10 mapped to ATLAS, checklists), incident response playbooks, the glossary and ports with defender notes. "
                 "Every word of query must match. pack limits the search to one pack (resources, os_paths, os_triage, os_hardening, os_artifact_map, cheatsheets, three_shell, event_ids, filters, cloud, cloud_misconfig, cloud_logs, tools_index, ai_security, playbooks, glossary, ports); with a pack an empty query lists its first items. limit is at most 50. Read only: nothing is run or changed.")
    def knowledge_search(query: str="",pack: str="",limit: int=20) -> dict:
        check("knowledge_search",{"query":query,"pack":pack,"limit":limit})
        return search_result(query,pack,limit)
