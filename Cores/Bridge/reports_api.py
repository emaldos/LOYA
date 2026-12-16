"""Bridge module api.reports - report model, sections, findings, templates, library (see the reporting contract)."""
from Cores.Services import reports_service as _svc
from Cores.Services import report_profile_fill as _fill
from Cores.Services import report_schedule as _schedule
from Cores.Services import attack_index as _attack
from Cores.Services import archive_service as _archive
from Cores.Services import report_board as _board
from Cores.Services import report_dedupe as _dedupe
from Cores.Services import compliance_map as _compliance
from Cores.Services import report_retest_runner as _retest_runner
class ReportsAPI:
    def __init__(self):self._window=None
    def bind(self,window):self._window=window
    def list(self,include_archived=False):return _svc.list_reports(bool(include_archived))
    def compliance_preview(self,report_id,frameworks=None):return _compliance.preview(report_id,frameworks)
    def get(self,report_id):
        report=_svc.get_report(report_id)
        _archive.touch("reports",report["id"])
        return report
    def create(self,payload=None):return _svc.create_report(payload)
    def update(self,report_id,patch):
        report=_svc.update_report(report_id,patch)
        if isinstance(report,dict) and report.get("id"):_archive.touch("reports",report["id"])
        return report
    def duplicate(self,report_id):return _svc.duplicate_report(report_id)
    def start_retest(self,report_id,options=None):return _svc.start_retest(report_id,options)
    def retest_plan(self,report_id,finding_ids=None):return _retest_runner.plan(report_id,finding_ids)
    def retest_start(self,finding_id,confirmed=False):return _retest_runner.start(finding_id,confirmed is True)
    def retest_chain_request(self,finding_id,confirmed=False):return _retest_runner.chain_request(finding_id,confirmed is True)
    def retest_chain_started(self,finding_id,run_id):return _retest_runner.chain_started(finding_id,run_id)
    def retest_status(self,run_key):return _retest_runner.status(run_key)
    def retest_collect(self,run_key):return _retest_runner.collect(run_key)
    def retest_confirm(self,finding_id,result,run_key=""):return _retest_runner.confirm(finding_id,result,run_key)
    def delete(self,report_id):return _svc.delete_report(report_id)
    def section_add(self,report_id,fields=None):return _svc.add_section(report_id,fields)
    def section_update(self,section_id,patch):return _svc.update_section(section_id,patch)
    def section_delete(self,section_id):return _svc.delete_section(section_id)
    def sections_reorder(self,report_id,ids):return _svc.reorder_sections(report_id,ids)
    def section_boilerplate(self,kind,report_id=None):return _svc.section_boilerplate(kind,report_id)
    def schedule_get(self,report_id):return _svc.get_report(report_id)["meta"].get("schedule") or {"milestones":[]}
    def schedule_set(self,report_id,schedule):
        _svc.update_report(report_id,{"meta":{"schedule":_schedule.normalize(schedule)}})
        return self.schedule_get(report_id)
    def reminders_due(self):return _schedule.due_reminders(None,"app")
    def upcoming(self,limit=20):return _schedule.upcoming(limit)
    def deadlines(self):return _schedule.deadlines()
    def finding_add(self,report_id,fields=None):return _svc.add_finding(report_id,fields)
    def finding_get(self,finding_id):return _svc.get_finding(finding_id)
    def finding_update(self,finding_id,patch):return _svc.update_finding(finding_id,patch)
    def finding_delete(self,finding_id):return _svc.delete_finding(finding_id)
    def findings_reorder(self,report_id,ids):return _svc.reorder_findings(report_id,ids)
    def findings_sort(self,report_id,by="severity"):return _svc.sort_findings(report_id,by)
    def findings_epss_refresh(self,report_id,finding_ids=None):return _svc.refresh_epss(report_id,finding_ids)
    def findings_bulk(self,report_id,ids,patch):return _svc.findings_bulk(report_id,ids,patch)
    def findings_bulk_revert(self,report_id,changes):return _svc.findings_bulk_revert(report_id,changes)
    def board(self,filters=None):return _board.board(filters)
    def board_move(self,finding_ids,column,options=None):return _board.move(finding_ids,column,options)
    def board_history(self,finding_id):return _board.history(finding_id)
    def duplicates(self,scope=None):return _dedupe.duplicates(scope)
    def merge_findings(self,keep_id,merge_ids,choices=None,options=None):return _dedupe.merge(keep_id,merge_ids,choices,options)
    def library_list(self):return _svc.library_list()
    def library_get(self,library_id):return _svc.library_get(library_id)
    def library_save(self,entry):return _svc.library_save(entry)
    def library_save_from_finding(self,finding_id,category=""):return _svc.library_save_from_finding(finding_id,category)
    def library_delete(self,library_id):return _svc.library_delete(library_id)
    def finding_from_library(self,report_id,library_id):return _svc.finding_from_library(report_id,library_id)
    def templates(self):return _svc.templates()
    def template_get(self,template_id):return _svc.template_get(template_id)
    def template_save_from_report(self,report_id,name,description=""):return _svc.template_save_from_report(report_id,name,description)
    def template_save(self,template):return _svc.template_save(template)
    def template_delete(self,template_id):return _svc.template_delete(template_id)
    def placeholders(self):return _svc.placeholders()
    def versions(self,report_id):return _svc.versions(report_id)
    def version_create(self,report_id,label=""):return _svc.version_create(report_id,label)
    def version_restore(self,report_id,version_id):return _svc.version_restore(report_id,version_id)
    def version_delete(self,version_id):return _svc.version_delete(version_id)
    def version_compare(self,report_id,left,right):return _svc.version_compare(report_id,left,right)
    def cvss_calc(self,vector):return _svc.cvss_calc(vector)
    def attack_search(self,query="",limit=30):return _attack.search(query,limit)
    def attack_status(self):return _attack.status()
    def sanitize(self,text):return _svc.sanitize_html(text)
    def asset_add(self,name,data_b64):return _svc.asset_add(name,data_b64)
    def asset_get(self,uid):return _svc.asset_get(uid)
    def sources(self,profile_id=None):return _svc.sources(profile_id)
    # Report scope from Targets (optional): links keep a snapshot; secret values only after target_allow_secret.
    def targets_available(self,query=None):return _svc.targets_available(query)
    def targets_list(self,report_id):return _svc.targets_list(report_id)
    def target_link(self,report_id,items):return _svc.target_link(report_id,items)
    def target_unlink(self,report_id,uid):return _svc.target_unlink(report_id,uid)
    def target_update(self,report_id,uid=None):return _svc.target_update(report_id,uid)
    def target_allow_secret(self,report_id,uid,key,allow=True):return _svc.target_allow_secret(report_id,uid,key,allow)
    def targets_reorder(self,report_id,uids):return _svc.targets_reorder(report_id,uids)
    def targets_state(self,report_id):return _svc.targets_state(report_id)
    def targets_restore(self,report_id,state):return _svc.targets_restore(report_id,state)
    def finding_targets_set(self,finding_id,targets):return _svc.finding_targets_set(finding_id,targets)
    def profile_fill_preview(self,report_id,target_id):return _fill.fill_preview(report_id,str(target_id or ""))
    def profile_fill_apply(self,report_id,target_id,keys):
        report=_fill.fill_apply(report_id,str(target_id or ""),keys if isinstance(keys,(list,tuple)) else [])
        if isinstance(report,dict) and report.get("id"):_archive.touch("reports",report["id"])
        return report
    def profile_findings(self,report_id):return _fill.profile_findings(report_id)
    def profile_findings_import(self,report_id,items,write_back=False):return _fill.import_profile_findings(report_id,items if isinstance(items,(list,tuple)) else [],bool(write_back))
    def note_content(self,note_id):return _svc.note_content(note_id)
    def note_findings(self,note_ids):return _svc.note_findings(note_ids)
    def defaults_get(self):return _svc.defaults_get()
    def defaults_set(self,patch):return _svc.defaults_set(patch)
    def stats(self):return _svc.stats()
