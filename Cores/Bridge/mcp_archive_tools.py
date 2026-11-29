from Cores.Services import archive_service as _archive
AREA_TOOLS=("notes","commands","reports","targets","chains")
def all_tool_names():
    return [name for area in AREA_TOOLS for name in (f"{area}_archive",f"{area}_unarchive",f"{area}_archived_list")]
def _notify(kind):
    try:
        from Cores.Bridge import mcp_app_tools as _app_tools
        _app_tools.notify_ui(kind)
    except Exception:
        pass
def _listed(rows):return [{key:row[key] for key in ("id","src","title","detail","archived_at","archived_reason","last_used_at","profile_id") if key in row} for row in rows]
def _commands_with_source(items,archived):
    from Cores.Services import ai_element_store as _store
    from Cores.Services import commands_service as _commands
    out=[];rows=None
    for item in _archive._items(items):
        given=item.get("src") or item.get("source") if isinstance(item,dict) else ""
        identifier=item.get("id") if isinstance(item,dict) else item
        if not given and ":" in str(identifier):given,_,identifier=str(identifier).partition(":")
        if not given:
            if rows is None:rows=[row for row in _commands._load_cmds(True)[1] if bool(row.get("own_archived",row.get("archived")) if archived else row.get("archived"))==archived]
            given=_store.pick(rows,identifier)["src"]
        out.append({"id":identifier,"src":given})
    return out
def register(server,check):
    @server.tool(description="Archive notes by id. An archived note is never deleted: it leaves note lists, search, pickers, the dashboard and AI context, and notes_unarchive brings it back. Needs Notes > Edit.")
    def notes_archive(note_ids: list) -> dict:
        check("notes_archive",{"note_ids":note_ids})
        out=_archive.archive("notes",note_ids,"manual");_notify("notes");return out
    @server.tool(description="Bring archived notes back into the everyday lists, by id. Needs Notes > Edit.")
    def notes_unarchive(note_ids: list) -> dict:
        check("notes_unarchive",{"note_ids":note_ids})
        out=_archive.unarchive("notes",note_ids);_notify("notes");return out
    @server.tool(description="List the archived notes: id, title, group, when and why they were archived and when they were last used. notes_get refuses an archived note until notes_unarchive brings it back.")
    def notes_archived_list() -> list:
        check("notes_archived_list",{})
        return _listed(_archive.list_archived("notes"))
    @server.tool(description='Archive commands. Each item is {"id": 12, "src": "CommandsNotes"} for a standalone command or {"id": 7, "src": "Commands"} for a command inside a note (src as commands_list returns it). src can be left out when only one command has that id. Archived commands leave lists, Quick Run, search and AI context and are never deleted. Needs Commands > Edit.')
    def commands_archive(commands: list) -> dict:
        check("commands_archive",{"commands":commands})
        out=_archive.archive("commands",_commands_with_source(commands,False),"manual");_notify("commands");return out
    @server.tool(description='Bring archived commands back, same items as commands_archive ({"id", "src"}). Needs Commands > Edit.')
    def commands_unarchive(commands: list) -> dict:
        check("commands_unarchive",{"commands":commands})
        out=_archive.unarchive("commands",_commands_with_source(commands,True));_notify("commands");return out
    @server.tool(description="List the archived commands with id, src, title, the first line of the command, and when they were archived and last used.")
    def commands_archived_list() -> list:
        check("commands_archived_list",{})
        return _listed(_archive.list_archived("commands"))
    @server.tool(description="Archive reports by id. An archived report is kept with its sections and findings, leaves the report list and the dashboard and comes back with reports_unarchive. reports_get still reads it. Needs Reports > Edit.")
    def reports_archive(report_ids: list) -> dict:
        check("reports_archive",{"report_ids":report_ids})
        out=_archive.archive("reports",report_ids,"manual");_notify("reports");return out
    @server.tool(description="Bring archived reports back into the report list, by id. Needs Reports > Edit.")
    def reports_unarchive(report_ids: list) -> dict:
        check("reports_unarchive",{"report_ids":report_ids})
        out=_archive.unarchive("reports",report_ids);_notify("reports");return out
    @server.tool(description="List the archived reports: id, title, status, when they were archived and last used.")
    def reports_archived_list() -> list:
        check("reports_archived_list",{})
        return _listed(_archive.list_archived("reports"))
    @server.tool(description="Archive targets of the active profile by id. An archived target is never the live target and leaves target lists, pickers and search. with_notes_and_reports=true also archives the notes tied to it and the reports that list it in their scope. Needs Targets > Edit.")
    def targets_archive(target_ids: list,with_notes_and_reports: bool=False) -> dict:
        check("targets_archive",{"target_ids":target_ids,"with_notes_and_reports":with_notes_and_reports})
        out=_archive.archive("targets",target_ids,"manual",bool(with_notes_and_reports));_notify("targets");return out
    @server.tool(description="Bring archived targets of the active profile back, by id. with_notes_and_reports=true also brings back their archived notes and reports. Needs Targets > Edit.")
    def targets_unarchive(target_ids: list,with_notes_and_reports: bool=False) -> dict:
        check("targets_unarchive",{"target_ids":target_ids,"with_notes_and_reports":with_notes_and_reports})
        out=_archive.unarchive("targets",target_ids,bool(with_notes_and_reports));_notify("targets");return out
    @server.tool(description="List the archived targets of every profile with id, name, profile and when they were archived. Values are not included.")
    def targets_archived_list() -> list:
        check("targets_archived_list",{})
        return _listed(_archive.list_archived("targets"))
    @server.tool(description="Archive Action Chains (linear chains and chain diagrams) by id. An archived chain leaves chains_list and the / suggestions and is never deleted. Needs Chain Diagrams > Edit.")
    def chains_archive(chain_ids: list) -> dict:
        check("chains_archive",{"chain_ids":chain_ids})
        out=_archive.archive("chains",chain_ids,"manual");_notify("chains");return out
    @server.tool(description="Bring archived Action Chains back, by id. Needs Chain Diagrams > Edit.")
    def chains_unarchive(chain_ids: list) -> dict:
        check("chains_unarchive",{"chain_ids":chain_ids})
        out=_archive.unarchive("chains",chain_ids);_notify("chains");return out
    @server.tool(description="List the archived Action Chains with id, name, caller, when they were archived and last used.")
    def chains_archived_list() -> list:
        check("chains_archived_list",{})
        return _listed(_archive.list_archived("chains"))
