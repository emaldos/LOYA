from Cores import doc_store as _doc_store
from Cores.Services import ai_element_rules as _element_rules
from Cores.Services import targets_service as _targets_service
from Cores.Services.ai_futures import models as _models
from Cores.Services.ai_futures.adapters import base as _base
DEFAULT_PROFILE_ID="default"
ROOT_VALUES_KEY="doc:target_values.json"
PROFILE_VALUES_KEY="doc:Profiles/*/target_values.json"
ROOT_SERVICES_KEY="derived:Targets.json#services"
OLD_SERVICES_KEY="derived:Targes.json#services"
PROFILE_SERVICES_KEY="derived:Profiles/*/Targets.json#services"
MEANINGS_KEY="builtin:ai_element_rules.ELEMENT_MEANINGS"
def key_document(key):return key.split(":",1)[1].split("#",1)[0]
def key_profile(key):
    document=key_document(key)
    return document.split("/")[1] if document.startswith("Profiles/") else DEFAULT_PROFILE_ID
def element_rows(document):
    rows=[]
    if isinstance(document,dict):
        for name,value in document.items():
            value=value if isinstance(value,dict) else {"priority":value if isinstance(value,int) else 0}
            rows.append({"key":name,"priority":value.get("priority",value.get("value",0)),"manual":value.get("manual",False)})
    elif isinstance(document,list):
        for item in document:
            if isinstance(item,str):rows.append({"key":item,"priority":0,"manual":False})
            elif isinstance(item,dict):rows.append({"key":item.get("key") if "key" in item else item.get("name"),"priority":item.get("priority",item.get("value",0)),"manual":item.get("manual",False)})
    return rows
def element_title(name):return "{"+name+"}"
class TargetElementsAdapter(_base.BaseAdapter):
    source_keys=(ROOT_VALUES_KEY,PROFILE_VALUES_KEY)
    record_types=("target_element",)
    def concrete_keys(self,context):return (ROOT_VALUES_KEY,)+tuple(_base.doc_key(name) for name in _base.doc_names("Profiles/*/target_values.json"))
    def count_records(self,context):return None
    def records_for(self,key,context):
        seen=set()
        for row in element_rows(_base.read_doc(context,key,key_document(key))):
            context.check_cancelled()
            fields=self.project(key,row)
            name=_base.text(fields.get("key")).strip()
            if not name or not isinstance(fields.get("key"),str) or name.lower() in seen:
                self.skip("malformed_row");continue
            seen.add(name.lower())
            meaning=_element_rules.element_meaning(name)
            priority=fields.get("priority") if isinstance(fields.get("priority"),int) and not isinstance(fields.get("priority"),bool) else 0
            attributes={"element":name,"placeholder":element_title(name),"priority":priority,"manual":fields.get("manual") is True}
            if meaning:attributes["meaning"]=meaning
            content=element_title(name)+(" is the "+meaning+" element." if meaning else " is a target element placeholder.")
            yield self.emit("target_element",key,name,fields,element_title(name),content,"text",attributes=attributes)
class TargetObservationsAdapter(_base.BaseAdapter):
    source_keys=(ROOT_SERVICES_KEY,OLD_SERVICES_KEY,PROFILE_SERVICES_KEY)
    record_types=("target_observation",)
    def concrete_keys(self,context):return (ROOT_SERVICES_KEY,OLD_SERVICES_KEY)+tuple("derived:"+name+"#services" for name in _base.doc_names("Profiles/*/Targets.json"))
    def count_records(self,context):return None
    def records_for(self,key,context):
        if key==OLD_SERVICES_KEY and _doc_store.exists(_base.data_path("Targets.json")):return
        profile_id=key_profile(key)
        document=_base.read_doc(context,key,key_document(key))
        for target in document if isinstance(document,list) else []:
            context.check_cancelled()
            if not isinstance(target,dict):
                self.skip("malformed_row");continue
            fields=self.project(key,target)
            pseudonym=_base.target_pseudonym(context,profile_id,self.pseudonym_inputs(key,target).get("id"))
            services=_targets_service.norm_services(fields.get("services"))
            if not pseudonym:
                self.skip("missing_target_id");continue
            if not services:continue
            fields["services"]=services
            observations=[]
            lines=[]
            for service in services:
                line=(str(service["port"])+"/"+service["proto"]+" "+service["service"]+" "+service["version"]).strip()
                lines.append(line)
                observations.append(_models.observation("service",line,state="observed",**{name:value for name,value in (("port",service["port"]),("protocol",service["proto"]),("service",service["service"]),("version",service["version"])) if value not in ("",None)}))
            relationships=_base.Relationships();relationships.add("observed_on",pseudonym)
            label=pseudonym.split(":",1)[1]
            yield self.emit("target_observation",key,pseudonym,fields,"Services observed on "+label,"\n".join(lines),"text",observations=observations,assessment="observed",relationships=relationships.items,attributes={"service_count":len(services)})
class ElementMeaningsAdapter(_base.BaseAdapter):
    source_keys=(MEANINGS_KEY,)
    record_types=("target_element",)
    def count_records(self,context):
        self.check_access(context)
        return len(_element_rules.ELEMENT_MEANINGS) if context.selected(MEANINGS_KEY) else 0
    def records_for(self,key,context):
        for meaning,element,aliases in _element_rules.ELEMENT_MEANINGS:
            context.check_cancelled()
            fields=self.project(key,{"meaning":meaning,"element":element,"aliases":list(aliases)})
            alias_list=_base.unique_strings(fields.get("aliases") or [])
            content=element_title(fields["element"])+": "+fields["meaning"]+"."+(" Common aliases: "+", ".join(alias_list)+"." if alias_list else "")
            yield self.emit("target_element",key,fields["element"],fields,element_title(fields["element"]),content,"text",attributes={"element":fields["element"],"placeholder":element_title(fields["element"]),"meaning":fields["meaning"],"aliases":alias_list})
