from Cores.Services import flow_demos as _flow_demos
from Cores.Services import report_templates as _report_templates
from Cores.Services.ai_futures import models as _models
from Cores.Services.ai_futures.adapters import base as _base
from Cores.Services.ai_futures.adapters import chains as _chains
from Cores.Services.ai_futures.adapters import reports as _reports
TEMPLATES_KEY="builtin:report_templates.BUILTIN"
LIBRARY_KEY="builtin:report_templates.LIBRARY"
DEMOS_KEY="builtin:flow_demos.DEMOS"
class BuiltinAdapter(_base.BaseAdapter):
    def entries(self):return []
    def count_records(self,context):
        self.check_access(context)
        return len(self.entries()) if any(context.selected(key) for key in self.source_keys) else 0
class BuiltinReportTemplatesAdapter(BuiltinAdapter):
    source_keys=(TEMPLATES_KEY,)
    record_types=("report_template",)
    def entries(self):return list(_report_templates.BUILTIN)
    def records_for(self,key,context):
        for item in self.entries():
            context.check_cancelled()
            fields=self.project(key,item)
            if not _base.text(fields.get("id")).strip():
                self.skip("missing_id");continue
            attributes=_reports.template_attributes(fields.get("sections"),fields.get("meta"),_reports.TEMPLATE_META_FIELDS)
            if _base.text(fields.get("description")).strip():attributes["description"]=_base.clip(fields.get("description"),2000)
            yield self.emit("report_template",key,fields["id"],fields,fields.get("name") or fields["id"],_reports.template_content(fields.get("sections")),"html",attributes=attributes)
class BuiltinFindingLibraryAdapter(BuiltinAdapter):
    source_keys=(LIBRARY_KEY,)
    record_types=("finding_template",)
    def entries(self):return list(_report_templates.LIBRARY)
    def records_for(self,key,context):
        for item in self.entries():
            context.check_cancelled()
            fields=self.project(key,item)
            uid=_base.text(fields.get("uid")).strip()
            if not uid:
                self.skip("missing_id");continue
            data=dict(fields,source=None)
            relationships,references,scores=_reports.finding_parts(fields,data,context)
            yield self.emit("finding_template",key,uid,fields,fields.get("title") or uid,_reports.finding_content(fields),"html",category_path=_base.category_path(fields.get("category")),tags=_base.split_tags(fields.get("tags") or []),references=references.items,relationships=relationships.items,severity=_reports.severity(fields.get("severity")),scores=scores,attributes=_reports.finding_attributes(fields,data))
class FlowDemosAdapter(BuiltinAdapter):
    source_keys=(DEMOS_KEY,)
    record_types=("chain",)
    def entries(self):return list(_flow_demos.DEMOS)
    def records_for(self,key,context):
        for item in self.entries():
            context.check_cancelled()
            fields=self.project(key,item)
            demo_id=_base.text(fields.get("id")).strip()
            if not demo_id:
                self.skip("missing_id");continue
            graph=_chains.declarative_graph(fields.get("graph"))
            relationships=_base.Relationships()
            _chains.graph_relationships(relationships,graph,context)
            tags=_base.split_tags(fields.get("tags") or [])
            body={"name":_base.text(fields.get("name")),"description":_base.text(fields.get("description")),"graph":graph}
            attributes=_chains.graph_attributes(graph)
            attributes.update({"demo":True,"steps":[],"graph":graph})
            if body["description"]:attributes["description"]=body["description"]
            yield self.emit("chain",key,demo_id,fields,fields.get("name") or demo_id,_models.canonical_json(body),"json",tags=tags,relationships=relationships.items,attributes=attributes)
