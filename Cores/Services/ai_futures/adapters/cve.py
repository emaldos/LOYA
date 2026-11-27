import json,os
from Cores.Services import attack_index as _attack_index
from Cores.Services import cve_index as _cve_index
from Cores.Services.ai_futures import models as _models
from Cores.Services.ai_futures import registry as _registry
from Cores.Services.ai_futures.adapters import base as _base
RECORDS_KEY="db:CveRecords"
KEV_KEY="db:CveKev"
INDEX_KEY="cveindex:cve"
ATTACK_KEY="asset:attack/attack-enterprise.json"
INDEX_VERSIONS={20:"2.0",30:"3.0",31:"3.1",40:"4.0"}
ATTACK_FILE_LIMIT=8*1024*1024
KEV_FIELDS=("date_added","due_date","required_action","ransomware","name","notes")
def as_dict(value):return value if isinstance(value,dict) else {}
def as_list(value):return value if isinstance(value,list) else []
def cve_url(cve):return "https://www.cve.org/CVERecord?id="+cve
def record_licenses(sources,kev,epss):
    licenses=["cve-terms"]
    if any("NVD" in _base.text(source).upper() for source in sources):licenses.append("nvd-terms")
    if kev:licenses.append("cisa-kev")
    if epss is not None:licenses.append("first-epss")
    return licenses
class CveRecordsAdapter(_base.BaseAdapter):
    source_keys=(RECORDS_KEY,KEV_KEY)
    record_types=("cve",)
    def records_for(self,key,context):
        kev_entries={}
        if context.selected(KEV_KEY):
            for row in _base.read_table(context,KEV_KEY):
                fields=self.project(KEV_KEY,row)
                cve=_base.text(fields.get("cve_id")).strip().upper()
                if cve:kev_entries[cve]=dict(as_dict(_base.parse_json(fields.get("data"),{})),date_added=fields.get("date_added"))
        for row in _base.read_table(context,key):
            context.check_cancelled()
            fields=self.project(key,row)
            cve=_base.text(fields.get("cve_id")).strip().upper()
            target=_base.entity("cve",cve)
            if not target:
                self.skip("invalid_cve_id");continue
            data=as_dict(_base.parse_json(fields.get("data"),{}))
            references=_base.References()
            for item in as_list(data.get("references")):
                item=as_dict(item) if not isinstance(item,str) else {"url":item}
                references.add(_base.url_reference(item.get("url") or item.get("plain")))
            for item in as_list(data.get("cwes")):
                cwe=_base.text(as_dict(item).get("id") if isinstance(item,dict) else item).strip().upper()
                if _base.entity("cwe",cwe):references.add_kind("cwe",cwe,url="https://cwe.mitre.org/data/definitions/"+cwe.split("-",1)[1]+".html",title=as_dict(item).get("name"))
            cvss=[]
            for name in ("v40","v31","v2"):
                metric=as_dict(as_dict(data.get("cvss")).get(name))
                entry=_base.cvss_score_entry(metric.get("version"),metric.get("vector"),metric.get("score"),metric.get("severity"))
                if entry:cvss.append(entry)
            epss=_base.number(fields.get("epss"),0,1)
            if epss is None:epss=_base.number(as_dict(data.get("epss")).get("score"),0,1)
            kev_entry=kev_entries.get(cve) or as_dict(data.get("kev"))
            kev=bool(fields.get("kev")) or bool(kev_entry.get("in_kev")) or cve in kev_entries
            scores={"kev":kev}
            if cvss:scores["cvss"]=cvss
            if epss is not None:scores["epss"]=_models.epss_entry(epss,[cve],"cve")
            attributes={}
            affected=[{name:_base.clip(as_dict(item).get(name),120) for name in ("vendor","product","versions") if _base.text(as_dict(item).get(name)).strip()} for item in as_list(data.get("affected"))]
            if any(affected):attributes["affected"]=[item for item in affected if item]
            products=_base.unique_strings([" ".join(part for part in (item.get("vendor",""),item.get("product","")) if part) for item in affected if item])
            if products:attributes["products"]=products
            for name in ("published","modified"):
                if _base.text(fields.get(name) or data.get(name)).strip():attributes[name]=_base.clip(fields.get(name) or data.get(name),40)
            if _base.text(data.get("status")).strip():attributes["status"]=_base.clip(data.get("status"),60)
            kev_details={name:_base.clip(kev_entry.get(name),2000) for name in KEV_FIELDS if _base.text(kev_entry.get(name)).strip()}
            if kev_details:attributes["kev"]=kev_details
            sources=_base.unique_strings(as_list(data.get("sources"))+[fields.get("source")])
            if sources:attributes["sources"]=sources
            yield self.emit("cve",key,cve,fields,_base.text(data.get("title")).strip() or cve,_base.text(data.get("description")),"text",entity_id=target,references=references.items,severity=_base.text(fields.get("severity")).lower() if _base.text(fields.get("severity")).lower() in _models.SEVERITIES else None,scores=scores,attributes=attributes,licenses=record_licenses(sources,kev,epss),url=cve_url(cve),created_at=fields.get("published") or data.get("published"),updated_at=fields.get("modified") or data.get("modified"))
class CveIndexAdapter(_base.BaseAdapter):
    source_keys=(INDEX_KEY,)
    record_types=("cve",)
    def count_records(self,context):
        self.check_access(context)
        if not context.selected(INDEX_KEY):return 0
        connection=_cve_index._open_ro()
        if connection is None:return 0
        try:return int(connection.execute("SELECT COUNT(*) FROM cve WHERE state=0").fetchone()[0] or 0)
        finally:connection.close()
    def records_for(self,key,context):
        source=_registry.require_readable(key,context.include_review)
        connection=_cve_index._open_ro()
        if connection is None:return
        try:
            cursor=connection.execute("SELECT "+",".join(source.allowed_fields)+" FROM cve WHERE state=0 ORDER BY id")
            while True:
                context.check_cancelled()
                batch=cursor.fetchmany(_base.BATCH_SIZE)
                if not batch:break
                for values in batch:yield self.index_record(key,self.project(key,dict(zip(source.allowed_fields,values))))
        finally:connection.close()
    def index_record(self,key,fields):
        try:cve=_cve_index.int_to_id(fields.get("id"))
        except (TypeError,ValueError):
            self.skip("invalid_cve_id");return None
        target=_base.entity("cve",cve)
        if not target:
            self.skip("invalid_cve_id");return None
        version=INDEX_VERSIONS.get(fields.get("ver"))
        vector=_base.text(fields.get("vec")).strip()
        scores={"kev":bool(fields.get("kev"))}
        if version and vector:
            entry=_base.cvss_score_entry(version,vector if version=="2.0" else "CVSS:"+version+"/"+vector,fields.get("score")/10.0 if isinstance(fields.get("score"),int) else None)
            if entry:scores["cvss"]=[entry]
        sev=fields.get("sev") if isinstance(fields.get("sev"),int) else 0
        references=_base.References()
        for number in _base.text(fields.get("cwe")).split(","):
            if number.strip().isdigit():references.add_kind("cwe","CWE-"+number.strip(),url="https://cwe.mitre.org/data/definitions/"+number.strip()+".html")
        title=_base.text(fields.get("title")).strip() or cve
        vendors=_base.text(fields.get("vp")).strip()
        content=title+("\nAffected products: "+vendors if vendors else "")
        attributes={"products":_base.unique_strings(vendors.split("; "))} if vendors else {}
        for name,value in (("published",_cve_index.day_text(fields.get("pub"))),("modified",_cve_index.day_text(fields.get("mod")))):
            if value:attributes[name]=value
        attributes["status"]="published"
        return self.emit("cve",key,cve,fields,title,content,"text",entity_id=target,references=references.items,severity=_cve_index.SEVERITIES[sev] if 0<=sev<len(_cve_index.SEVERITIES) else None,scores=scores,attributes=attributes,licenses=["cve-terms"],url=cve_url(cve),created_at=_cve_index.day_text(fields.get("pub")) or None,updated_at=_cve_index.day_text(fields.get("mod")) or None)
class AttackTechniquesAdapter(_base.BaseAdapter):
    source_keys=(ATTACK_KEY,)
    record_types=("attack_technique",)
    def load(self,context):
        _registry.require_readable(ATTACK_KEY,context.include_review)
        path=_attack_index.INDEX_PATH
        try:
            if os.path.getsize(path)>ATTACK_FILE_LIMIT:return {}
            with open(path,encoding="utf-8") as handle:raw=json.load(handle)
        except (OSError,ValueError):return {}
        return self.project(ATTACK_KEY,raw) if isinstance(raw,dict) else {}
    def count_records(self,context):
        self.check_access(context)
        return len(as_list(self.load(context).get("techniques"))) if context.selected(ATTACK_KEY) else 0
    def records_for(self,key,context):
        data=self.load(context)
        version=_base.clip(data.get("attack_version"),40) or None
        names={_base.text(item.get("id")).upper():_base.text(item.get("name")) for item in as_list(data.get("techniques")) if isinstance(item,dict)}
        for item in as_list(data.get("techniques")):
            context.check_cancelled()
            item=as_dict(item)
            technique_id=_base.text(item.get("id")).strip().upper()
            target=_base.entity("attack",technique_id)
            if not target:
                self.skip("invalid_technique_id");continue
            name=_base.clip(item.get("name"),200) or technique_id
            tactics=_base.unique_strings(as_list(item.get("tactics")))
            parent=technique_id.split(".")[0] if "." in technique_id else ""
            attributes={"technique_id":technique_id}
            if tactics:attributes["tactics"]=tactics
            if parent:attributes["parent"]={"id":parent,"name":names.get(parent,"")}
            content=technique_id+" "+name+(" (sub technique of "+parent+" "+names.get(parent,"")+")" if parent else "")+(". Tactics: "+", ".join(tactics)+"." if tactics else ".")
            url=_base.text(item.get("url")).strip() or _attack_index.technique_url(technique_id)
            references=_base.References();references.add_kind("attack",technique_id,url=url,title=name)
            yield self.emit("attack_technique",key,technique_id,item,name,content,"text",entity_id=target,category_path=_base.category_path(tactics[0]) if tactics else [],references=references.items,attributes=attributes,version=version,url=url,updated_at=data.get("modified"))
