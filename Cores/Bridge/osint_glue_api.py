from Cores.Services import osint_findings as _findings
from Cores.Services import osint_glue as _glue
from Cores.Services import osint_report as _report
from Cores.Services import targets_service as _targets_service
from Cores.Services.osint import model as _model
class OsintGlueAPI:
    def __init__(self,notes_api=None):self._notes=notes_api
    def _context(self,target_id):
        store=_targets_service.Store()
        return store,_model.clean_target_id(target_id)
    def preview(self,target_id,refs):
        store,target_id=self._context(target_id)
        return _glue.preview(store,target_id,refs)
    def finding_options(self,target_id,refs):
        store,target_id=self._context(target_id)
        return _findings.options(store,target_id,refs)
    def add_to_finding(self,target_id,refs,report_id,template_uid="",title=""):
        store,target_id=self._context(target_id)
        return _findings.add_to_finding(store,target_id,refs,report_id,template_uid,title)
    def note_options(self,target_id,refs):
        store,target_id=self._context(target_id)
        return _glue.note_options(store,target_id,refs)
    def add_to_note(self,target_id,refs,note_id):
        if self._notes is None:raise ValueError("Notes are not available in this window.")
        store,target_id=self._context(target_id)
        return _glue.add_to_note(self._notes,store,target_id,refs,note_id)
    def element_options(self,target_id,ref):
        store,target_id=self._context(target_id)
        return _glue.element_options(store,target_id,ref)
    def use_as_element(self,target_id,ref,element):
        store,target_id=self._context(target_id)
        return _glue.use_as_element(store,target_id,ref,element)
    def footprint(self,target_id):
        store,target_id=self._context(target_id)
        return _report.preview(store,target_id)
    def report_options(self,target_id):
        store,target_id=self._context(target_id)
        return {"reports":_findings.reports_for(store,target_id),"footprint":_report.preview(store,target_id)}
    def report_section_add(self,report_id,target_id="",after_id=None):
        pairs=None
        if target_id:
            store,target_id=self._context(target_id)
            if store.get_target(target_id) is None:raise ValueError("That profile is not in the active workspace.")
            pairs=[{"workspace_id":store.profile_id,"target_id":target_id}]
        return _report.section_add(report_id,pairs,after_id)
    def report_section_refresh(self,report_id,section_id):return _report.section_refresh(report_id,section_id)
