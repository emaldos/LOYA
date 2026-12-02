from Cores.Services import ai_service as _ai
from Cores.Services import tags_service as _tags
READ_TOOLS={"note":"notes_list","command":"commands_list","finding":"findings_list","profile":"targets_list","project":"projects_list","report":"reports_list","chain":"chains_list","loot":"loot_list"}
ITEM_KEYS=("kind","ref","title","subtitle","tags","archived")
ITEMS_SHOWN_MAX=500
_PERMISSIONS=(("tags_read","Tags","Read",["tags_list","tags_items"]),("tags_edit","Tags","Edit",["tags_set"]))
HIDDEN_KIND="Reading {label} needs AI Roles > {label} > Read."
def register_permissions():
    for key,entity,action,tools in _PERMISSIONS:
        if key not in _ai.PERMISSION_TOOL_MAP:
            _ai.register_permission(key,entity,action,tools)
            continue
        listed=_ai.PERMISSION_TOOL_MAP[key]
        for tool in tools:
            if tool not in listed:listed.append(tool)
def all_tool_names():return [tool for _key,_entity,_action,tools in _PERMISSIONS for tool in tools]
register_permissions()
def visible_kinds():return [kind for kind in _tags.KINDS if _ai.tool_decision(READ_TOOLS[kind])=="allow"]
def _scrub(value):
    from Cores.Services import mcp_local_service as _mcp_local
    from Cores.Bridge import mcp_app_tools as _app_tools
    return _mcp_local.mask_live_secrets(_app_tools._cap(value))
def catalog_view(entries,kinds):
    out=[]
    for entry in entries:
        counts={kind:int((entry.get("counts") or {}).get(kind,0)) for kind in kinds}
        total=sum(counts.values())
        if total==0 and int(entry.get("total") or 0)>0:continue
        out.append({"tag":entry["tag"],"color":entry.get("color",""),"description":entry.get("description",""),"counts":{kind:count for kind,count in counts.items() if count},"total":total})
    return out
def item_view(row):return {key:row.get(key) for key in ITEM_KEYS}
def _wanted_kinds(kinds,shown):
    if kinds in (None,"",[]):return list(shown)
    chosen=_tags._kinds(kinds)
    hidden=[kind for kind in chosen if kind not in shown]
    if hidden:raise ValueError(HIDDEN_KIND.format(label=_tags.KIND_LABELS[hidden[0]]))
    return chosen
def tags_list_result():
    shown=visible_kinds()
    return {"tags":catalog_view(_tags.catalog(),shown),"kinds":shown}
def tags_items_result(tag,kinds=None,match="any",include_archived=False):
    shown=visible_kinds()
    chosen=_wanted_kinds(kinds,shown)
    if not chosen:return {"items":[],"total":0,"kinds":[]}
    tags=_tags.clean_list(tag)
    if not tags:raise ValueError("Name a tag.")
    rows=_tags.items(tags,chosen,match,None,bool(include_archived))
    return {"items":[item_view(row) for row in rows[:ITEMS_SHOWN_MAX]],"total":len(rows),"kinds":chosen}
def tags_set_result(kind,ref,tags):
    chosen=_tags._kind(kind)
    if chosen not in visible_kinds():raise ValueError(HIDDEN_KIND.format(label=_tags.KIND_LABELS[chosen]))
    if str(ref if ref is not None else "").strip() not in _tags.tags_of(chosen,[ref]):raise ValueError("That item is not in the active workspace or does not exist.")
    return _tags.set_tags(chosen,ref,tags if isinstance(tags,(list,tuple)) else _tags.clean_list(tags))
def register(server,check):
    @server.tool(description="List the tags of every kind (notes, commands, report findings, profiles, projects, reports, chains, loot) with how often each kind uses them. Only kinds your AI Roles can read are counted.")
    def tags_list() -> dict:
        check("tags_list",{})
        return _scrub(tags_list_result())
    @server.tool(description="List the items that carry a tag, grouped by kind: {kind, ref, title, subtitle, tags, archived}. kinds narrows the kinds (note, command, finding, profile, project, report, chain, loot); kinds your AI Roles cannot read are left out. Several tags separated by commas match with match any or all. Loot rows never hold the secret.")
    def tags_items(tag: str,kinds: list|None=None,match: str="any",include_archived: bool=False) -> dict:
        check("tags_items",{"tag":tag,"kinds":kinds or [],"match":match,"include_archived":include_archived})
        return _scrub(tags_items_result(tag,kinds,match,include_archived))
    @server.tool(description="Set the full tag list of one item. kind is note, command, finding, profile, project, report, chain or loot; ref is the item ref from tags_items (a note, command, finding, chain or loot id, a profile id, a project or report uid). Tags are short labels, never secrets. Commands that live inside a note keep the tags of their note card.")
    def tags_set(kind: str,ref: str,tags: list) -> dict:
        check("tags_set",{"kind":kind,"ref":ref,"tags":tags})
        return _scrub(tags_set_result(kind,ref,tags))
