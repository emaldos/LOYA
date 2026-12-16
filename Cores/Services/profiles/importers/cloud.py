import json,re
from Cores.Services.parsers import common as _common
RESOURCES_MAX=2000
FINDINGS_MAX=2000
FINDING_RESOURCES_MAX=200
PATH_PARTS_MAX=40
PROVIDERS={"aws":"AWS","azure":"Azure","gcp":"Google Cloud","google":"Google Cloud","oci":"Oracle Cloud","oracle":"Oracle Cloud","ibm":"IBM Cloud","alibaba":"Alibaba Cloud","aliyun":"Alibaba Cloud","m365":"Microsoft 365","microsoft365":"Microsoft 365","googleworkspace":"Google Workspace","kubernetes":"Other","github":"Other"}
OCSF_SEVERITY={"informational":"Informational","info":"Informational","low":"Low","medium":"Medium","high":"High","critical":"Critical","fatal":"Critical"}
SCOUT_SEVERITY={"danger":"High","warning":"Medium","info":"Informational"}
SERVICE_TYPES=(("Storage",("s3","storage","blob","bucket","efs","glacier","backup","gcs","objectstorage")),("Database",("rds","dynamodb","sql","database","redshift","cosmos","elasticache","documentdb","bigquery","spanner","neptune")),("Managed identity",("iam","identity","entra","aad","ad","sts","kms","keyvault","secretsmanager","organizations","cognito","rbac")),("Compute",("ec2","lambda","vm","compute","ecs","eks","aks","gke","functions","appservice","container","autoscaling","elb","elbv2","cloudfront","apigateway")),("Collaboration",("teams","sharepoint","exchange","onedrive","drive","gmail","defender","purview")))
_SCOUT_PREFIX_RX=re.compile(r"^\s*scoutsuite_results\s*=\s*",re.I)
def _text(value,limit=300):return _common.plain(value,limit)
def _dict(value):return value if isinstance(value,dict) else {}
def _list(value):return value if isinstance(value,list) else []
def provider_label(value):
    key=re.sub(r"[^a-z0-9]","",str(value or "").lower())
    if not key:return ""
    return PROVIDERS.get(key,"Other")
def service_type(*names):
    words=" ".join(str(name or "").lower() for name in names)
    tokens=set(re.split(r"[^a-z0-9]+",words))
    for label,keys in SERVICE_TYPES:
        if tokens.intersection(keys):return label
    return "Other"
def looks_like_prowler(head):
    lowered=head[:_common.HEAD_MAX].lower()
    return lowered.lstrip("﻿ \t\r\n")[:1] in ("[","{") and "\"finding_info\"" in lowered and "prowler" in lowered
def looks_like_scoutsuite(head):
    stripped=head.lstrip("﻿ \t\r\n")
    if _SCOUT_PREFIX_RX.match(stripped):return True
    lowered=stripped[:_common.HEAD_MAX].lower()
    return lowered[:1]=="{" and "\"provider_code\"" in lowered and ("\"last_run\"" in lowered or "\"services\"" in lowered)
class _Records:
    def __init__(self):
        self.resources={};self.findings={};self.warnings=[];self.dropped=0
    def resource(self,identifier,name,provider,account,region,kind):
        identifier=_text(identifier,1000);name=_text(name,300) or identifier
        if not identifier and not name:return None
        key=(identifier or name).lower()
        record=self.resources.get(key)
        if record is None:
            if len(self.resources)>=RESOURCES_MAX:
                self.dropped+=1;return None
            fields={"resource_name":name}
            if identifier:fields["resource_identifier"]=identifier
            if provider:fields["provider"]=provider
            if account:fields["tenant_id"]=_text(account,200)
            fields["service_type"]=service_type(kind,identifier)
            record=self.resources[key]={"match":{"resource_identifier":identifier} if identifier else {"resource_name":name},"fields":fields}
        region=_text(region,80)
        if region:
            regions=record["fields"].setdefault("regions",[])
            if region not in regions and len(regions)<50:regions.append(region)
        return record
    def finding(self,title,severity,description,remediation,reference,resource):
        title=_common.clean_line(title,200)
        if not title:return
        key=title.lower()
        record=self.findings.get(key)
        if record is None:
            if len(self.findings)>=FINDINGS_MAX:
                self.dropped+=1;return
            fields={"title":title,"status":"New","verification":"Observed","category":"Configuration","affected_cloud_resources":[]}
            if severity:fields["severity"]=severity
            body=_common.join_text(_common.clean_text(description),("Source: "+_text(reference,300)) if reference else "")
            if body:fields["business_impact"]=body[:4000]
            if remediation:fields["corrective_action"]=_common.clean_text(remediation)
            record=self.findings[key]={"match":{"title":title},"fields":fields}
        links=record["fields"]["affected_cloud_resources"]
        if resource is not None and len(links)<FINDING_RESOURCES_MAX:
            link={"match":dict(resource["match"])}
            if link not in links:links.append(link)
    def result(self,label):
        findings=[]
        for record in self.findings.values():
            if not record["fields"]["affected_cloud_resources"]:record["fields"].pop("affected_cloud_resources")
            findings.append(record)
        if self.dropped:self.warnings.append({"path":label,"value":"%d items"%self.dropped,"reason":"More cloud resources or findings than LOYA takes from one report: the rest was skipped"})
        if not self.resources and not findings:self.warnings.append({"path":label,"value":"","reason":"The report holds no cloud resources or failed checks"})
        return _common.extras({"cloud":list(self.resources.values()),"findings":findings},None,self.warnings)
def _prowler_items(text):
    data=_common.load_json(text,"Prowler report")
    if isinstance(data,dict):data=_list(data.get("findings")) or [data]
    return [item for item in _list(data) if isinstance(item,dict)]
def parse_prowler(text,collector,options=None):
    records=_Records()
    for item in _prowler_items(text):
        cloud=_dict(item.get("cloud"))
        provider=provider_label(cloud.get("provider") or _dict(_dict(item.get("metadata")).get("product")).get("vendor_name"))
        account=_dict(cloud.get("account")).get("uid") or _dict(cloud.get("account")).get("name") or ""
        info=_dict(item.get("finding_info"))
        failed=str(item.get("status_code") or item.get("status") or "").upper() in ("FAIL","FAILED","NEW")
        touched=[]
        for resource in _list(item.get("resources"))[:FINDING_RESOURCES_MAX]:
            resource=_dict(resource)
            kind=" ".join(str(part or "") for part in (_dict(resource.get("group")).get("name"),resource.get("type")))
            found=records.resource(resource.get("uid"),resource.get("name"),provider,account,resource.get("region") or cloud.get("region"),kind)
            if found is not None:touched.append(found)
        if not failed:continue
        severity=OCSF_SEVERITY.get(str(item.get("severity") or "").strip().lower(),"")
        remediation=_dict(item.get("remediation"))
        references=", ".join(_text(ref,200) for ref in _list(remediation.get("references"))[:5] if isinstance(ref,str))
        description=_common.join_text(_text(info.get("desc"),4000),_text(item.get("status_detail") or item.get("message"),1000))
        for resource in touched or [None]:records.finding(info.get("title") or item.get("message"),severity,description,remediation.get("desc"),references,resource)
    return records.result("prowler")
def _scout_data(text):
    body=_SCOUT_PREFIX_RX.sub("",text.lstrip("﻿"),count=1)
    try:data=json.loads(body)
    except (ValueError,RecursionError):raise ValueError("The ScoutSuite results could not be read. Use the scoutsuite_results file from the report folder.") from None
    if not isinstance(data,dict):raise ValueError("This is not a ScoutSuite results file.")
    return data
def _scout_resource(records,services,path,provider,account):
    parts=str(path or "").split(".")[:PATH_PARTS_MAX]
    node=services;region="";best=None;best_path=""
    for position,part in enumerate(parts):
        if not isinstance(node,dict) or part not in node:break
        if position>0 and parts[position-1]=="regions":region=part
        node=node[part]
        if isinstance(node,dict) and (node.get("arn") or node.get("name") or node.get("id")) and position>=2:best=node;best_path=".".join(parts[:position+1])
    if best is None:return None
    identifier=best.get("arn") or best.get("id") or best_path
    return records.resource(identifier,best.get("name") or best.get("id"),provider,account,region or best.get("region"),parts[0] if parts else "")
def parse_scoutsuite(text,collector,options=None):
    data=_scout_data(text)
    records=_Records()
    provider=provider_label(data.get("provider_code") or data.get("provider_name"))
    account=_text(data.get("account_id") or data.get("account_name"),200)
    services=_dict(data.get("services"))
    for service_name,service in services.items():
        for finding_id,finding in _dict(_dict(service).get("findings")).items():
            finding=_dict(finding)
            try:flagged=int(finding.get("flagged_items") or 0)
            except (TypeError,ValueError):flagged=0
            if flagged<=0:continue
            title=finding.get("description") or finding_id
            severity=SCOUT_SEVERITY.get(str(finding.get("level") or "").lower(),"")
            description=_common.join_text(_text(finding.get("rationale"),4000),"%d of %s items flagged in %s"%(flagged,finding.get("checked_items") or "?",_text(finding.get("service") or service_name,80)))
            touched=[]
            for path in _list(finding.get("items"))[:FINDING_RESOURCES_MAX]:
                found=_scout_resource(records,services,path,provider,account)
                if found is not None and found not in touched:touched.append(found)
            for resource in touched or [None]:records.finding(title,severity,description,finding.get("remediation"),_text(finding_id,120),resource)
    return records.result("scoutsuite")
