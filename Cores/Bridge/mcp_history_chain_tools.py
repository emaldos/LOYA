from Cores.Services import ai_service as _ai
from Cores.Services import history_chain as _history_chain
HISTORY_PAGE_MAX=100
_EXTRA_TOOLS={"terminal_read":["terminal_history_list"],"chain_diagrams_add":["chain_from_history"]}
def register_permissions():
    for key,tools in _EXTRA_TOOLS.items():
        if key not in _ai.PERMISSION_TOOL_MAP:continue
        for tool in tools:
            if _ai.permission_key(tool) is None:_ai.PERMISSION_TOOL_MAP[key].append(tool)
def all_tool_names():
    return [tool for tools in _EXTRA_TOOLS.values() for tool in tools]
register_permissions()
def _history_row(item):
    return {"job_key":item["job_key"],"command":item["command"],"state":item["state"],"exit_code":item["exit_code"],"started_at":item["started_at"],"source":item["source"],"target":item["target_name"],"project_uid":item["project_uid"],"held_secret":item["needs_secret"]}
def register(server,check):
    @server.tool(description="List finished commands from the terminal history, newest first, so you can pick the ones that worked for chain_from_history: job_key, command (secrets already replaced by {Placeholders} or [redacted]), state, exit_code, start time, source, target and project. "
                 "success_only (default true) keeps commands that ended with exit code 0. Filter by project_uid, target_id, session_id, a time range (ISO 8601, date_from and date_to) and words in query. Paged with offset and limit (at most 100). Nothing is run.")
    def terminal_history_list(project_uid: str="",target_id: str="",session_id: str="",date_from: str="",date_to: str="",query: str="",success_only: bool=True,offset: int=0,limit: int=50) -> dict:
        check("terminal_history_list",{"project_uid":project_uid,"target_id":target_id,"session_id":session_id,"date_from":date_from,"date_to":date_to,"query":query,"success_only":success_only})
        try:size=max(1,min(HISTORY_PAGE_MAX,int(limit)))
        except (TypeError,ValueError):size=50
        page=_history_chain.list_history({"project_uid":project_uid,"target_id":target_id,"session_id":session_id,"date_from":date_from,"date_to":date_to,"query":query,"success_only":success_only is not False,"offset":offset,"limit":size})
        return {"items":[_history_row(item) for item in page["items"]],"total":page["total"],"offset":page["offset"],"limit":page["limit"]}
    @server.tool(description="Propose a reusable Chain Diagram from terminal history: job_keys (from terminal_history_list, in the order the steps should run, at most 60) become one command node each, in a straight line. "
                 "Values of the target (target_id, or the live target when empty) are swapped back for their {Placeholders}, for example 10.0.0.5 becomes {IPv4}, and every secret is replaced by its placeholder such as {Password}: no secret is stored in the chain. "
                 "stop_on_fail=false lets the chain go on after a failed step. tags and project_uid (links the chain to that project) are optional. No command is run. "
                 "The chain is marked AI-made and unreviewed: the operator has to review and approve it before its first run, so tell them to open it in the diagram editor. Returns playbook_id, the final step texts and which steps held a secret.")
    def chain_from_history(name: str,job_keys: list,target_id: str="",stop_on_fail: bool=True,tags: list|None=None,project_uid: str="") -> dict:
        check("chain_from_history",{"name":name,"steps":len(job_keys) if isinstance(job_keys,list) else 0,"target_id":target_id,"stop_on_fail":stop_on_fail,"tags":list(tags)[:20] if isinstance(tags,list) else [],"project_uid":project_uid})
        out=_history_chain.build({"name":name,"kind":"diagram","job_keys":job_keys,"target_id":target_id,"project_uid":project_uid,"link_project":bool(str(project_uid or "").strip()),"stop_on_fail":stop_on_fail is not False,"tags":tags or []},ai_client=_ai.client_label())
        return dict(out,steps=[{"text":step["text"],"held_secret":step["flagged"]} for step in out["steps"]])
    return server
