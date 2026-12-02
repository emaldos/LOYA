from Cores.Services import archive_service as _archive
DELETE_SKIP={"chains":"Chains are not kept in the Recycle Bin. Unarchive the chain and delete it on the Chains page.","profiles":"Profiles are not kept in the Recycle Bin. Unarchive the profile and delete it on the Targets page."}
class ArchiveAPI:
    def list(self,area=None):return _archive.list_archived(area)
    def counts(self):return _archive.counts()
    def archive(self,area,items,reason="manual",cascade=False,profile_id=None):return _archive.archive(area,items,reason,bool(cascade),profile_id)
    def unarchive(self,area,items,cascade=False,profile_id=None):return _archive.unarchive(area,items,bool(cascade),profile_id)
    def status(self,area,item,profile_id=None):return {"archived":_archive.is_archived(area,item,profile_id)}
    def ties(self,target_id,profile_id=None):return _archive.target_ties(target_id,profile_id)
    def settings(self):return _archive.get_settings()
    def set_settings(self,suggest_enabled=None,suggest_days=None):return _archive.set_settings(suggest_enabled,suggest_days)
    def suggestions(self,limit=_archive.SUGGEST_LIMIT):return _archive.suggestions(limit)
    def dismiss(self,keys):return _archive.dismiss(keys)
    def _delete_one(self,item):
        from Cores.Bridge import api as _api
        from Cores.Services import reports_service as _reports
        from Cores.Services import targets_service as _targets
        area=_archive._area(item.get("area"))
        if area in DELETE_SKIP:raise ValueError(DELETE_SKIP[area])
        if area=="notes":return _api.NotesAPI().delete(item.get("id"))
        if area=="commands":
            source,identifier=_archive.command_ref(item)
            if source=="Commands":raise ValueError("A command inside a note is removed from the note itself.")
            return _api.CommandsAPI().delete(identifier,source)
        if area=="reports":return _reports.delete_report(item.get("id"))
        if area=="projects":
            from Cores.Services.projects import store as _project_store
            return _project_store.delete(item.get("id"))
        ok,message=_targets.Store(item.get("profile_id") or None).delete_target(str(item.get("id") or ""))
        if not ok:raise ValueError(message)
        return True
    def delete(self,items):
        deleted=0;skipped=[]
        for item in items if isinstance(items,list) else []:
            if not isinstance(item,dict):continue
            try:
                self._delete_one(item);deleted+=1
            except ValueError as error:
                skipped.append({"key":str(item.get("key") or item.get("id")),"title":str(item.get("title") or ""),"reason":str(error)})
        return {"deleted":deleted,"skipped":skipped}
