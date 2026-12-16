"""Bridge module api.evidence - evidence store, session recording, auto-generate (see the reporting contract)."""
from Cores.Services import evidence_service as _evidence
class EvidenceAPI:
    def __init__(self):self._window=None
    def bind(self,window):self._window=window
    def list(self,filter=None):
        return _evidence.list_evidence(filter)
    def get(self,evidence_id):
        return _evidence.get(evidence_id)
    def save_job(self,info):
        return _evidence.save_job(info)
    def save_text(self,info):
        return _evidence.save_text(info)
    def save_image(self,name,data_b64,title="",project_uid=""):
        return _evidence.save_image(name,data_b64,title,str(project_uid or ""))
    def image_data(self,evidence_id):
        return _evidence.asset_data_url(evidence_id)
    def update(self,evidence_id,patch):
        return _evidence.update(evidence_id,patch)
    def delete(self,evidence_id):
        return _evidence.delete(evidence_id)
    def delete_many(self,ids):
        return _evidence.delete_many(ids)
    def recording_start(self,info):
        return _evidence.recording_start(info)
    def recording_append(self,evidence_id,events):
        return _evidence.recording_append(evidence_id,events)
    def recording_stop(self,evidence_id):
        return _evidence.recording_stop(evidence_id)
    def recordings_active(self):
        return _evidence.recordings_active()
    def replay(self,evidence_id):
        from Cores.Services import session_cast as _session_cast
        return _session_cast.replay(evidence_id)
    def export_cast(self,evidence_id):
        from Cores.Services import session_cast as _session_cast
        from Cores.Bridge import api as _api
        from Cores import crypto_store as _crypto_store
        data=_session_cast.export(evidence_id)
        path=_api._save_dialog(self._window,"asciinema recording","cast",data["filename"])
        if not path:return None
        with _crypto_store.atomic_write(path) as handle:handle.write(data["content"].encode("utf-8"))
        return {"path":path,"count":data["count"]}
    def verify(self,evidence_id):
        return _evidence.verify(evidence_id)
    def findings(self,evidence_id):
        return _evidence.findings_for(evidence_id)
    def link_finding(self,evidence_id,finding_id,caption="",retest=False):
        return _evidence.link_finding(evidence_id,finding_id,str(caption or ""),bool(retest))
    def unlink_finding(self,evidence_id,finding_id,retest=False):
        return _evidence.unlink_finding(evidence_id,finding_id,bool(retest))
    def new_finding(self,evidence_id,report_id=None,fields=None):
        return _evidence.finding_from_evidence(evidence_id,report_id,fields if isinstance(fields,dict) else None)
    def default_report(self,evidence_id):
        return _evidence.default_report_for(_evidence.get(evidence_id))
    def redaction_enabled(self):
        return _evidence.redact_enabled()
    def autogen_preview(self,params):
        from Cores.Services import report_autogen as _autogen
        return _autogen.preview(_autogen_params(params))
    def autogen_create(self,params):
        from Cores.Services import report_autogen as _autogen
        return _autogen.create(_autogen_params(params))
def _autogen_params(params):
    params=dict(params) if isinstance(params,dict) else {}
    if params.get("project_id") in (None,"",0,"0"):params.pop("project_id",None)
    return params
