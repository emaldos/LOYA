#!/usr/bin/env python3
import argparse,datetime,json,math,os,re,sys,time,urllib.error,urllib.parse,urllib.request
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SBOM_PATH=os.path.join(ROOT,"Docs","SBOM.json")
ACCEPTED_PATH=os.path.join(ROOT,"Docs","ACCEPTED-RISKS.json")
OSV_BATCH_URL="https://api.osv.dev/v1/querybatch"
OSV_VULN_URL="https://api.osv.dev/v1/vulns/"
NVD_URL="https://services.nvd.nist.gov/rest/json/cves/2.0"
USER_AGENT="loya-vuln-scan"
BATCH_SIZE=500
SEVERITY_RANK={"none":0,"low":1,"medium":2,"high":3,"critical":4,"unknown":3}
SEVERITY_LABELS={"low":"low","moderate":"medium","medium":"medium","high":"high","critical":"critical"}
GATED_SEVERITIES={"high","critical","unknown"}
DECISIONS={"not reachable","mitigated","accepted"}
ECOSYSTEMS={"pypi":"PyPI","npm":"npm","maven":"Maven"}
CVSS3_WEIGHTS={"AV":{"N":0.85,"A":0.62,"L":0.55,"P":0.2},"AC":{"L":0.77,"H":0.44},"UI":{"N":0.85,"R":0.62},"C":{"H":0.56,"L":0.22,"N":0.0},"I":{"H":0.56,"L":0.22,"N":0.0},"A":{"H":0.56,"L":0.22,"N":0.0}}
CVSS3_PRIVILEGES={"U":{"N":0.85,"L":0.62,"H":0.27},"C":{"N":0.85,"L":0.68,"H":0.5}}
def normalize_name(name):
    return re.sub(r"[-_.]+","-",str(name or "")).lower()
def cvss3_round_up(value):
    integer=round(value*100000)
    if integer%10000==0:return integer/100000.0
    return (math.floor(integer/10000)+1)/10.0
def cvss3_base_score(vector):
    metrics=dict(part.split(":",1) for part in str(vector or "").split("/")[1:] if ":" in part)
    try:
        scope=metrics["S"]
        confidentiality,integrity,availability=(CVSS3_WEIGHTS[key][metrics[key]] for key in ("C","I","A"))
        exploitability=8.22*CVSS3_WEIGHTS["AV"][metrics["AV"]]*CVSS3_WEIGHTS["AC"][metrics["AC"]]*CVSS3_PRIVILEGES[scope][metrics["PR"]]*CVSS3_WEIGHTS["UI"][metrics["UI"]]
    except KeyError:return None
    impact_subscore=1-(1-confidentiality)*(1-integrity)*(1-availability)
    impact=7.52*(impact_subscore-0.029)-3.25*(impact_subscore-0.02)**15 if scope=="C" else 6.42*impact_subscore
    if impact<=0:return 0.0
    total=1.08*(impact+exploitability) if scope=="C" else impact+exploitability
    return cvss3_round_up(min(total,10.0))
def severity_from_score(score):
    if score is None:return "unknown"
    if score==0:return "none"
    if score<4:return "low"
    if score<7:return "medium"
    if score<9:return "high"
    return "critical"
def advisory_severity(vulnerability):
    label=str((vulnerability.get("database_specific") or {}).get("severity") or "").lower()
    if label in SEVERITY_LABELS:return SEVERITY_LABELS[label]
    for affected in vulnerability.get("affected") or []:
        label=str((affected.get("ecosystem_specific") or {}).get("severity") or "").lower()
        if label in SEVERITY_LABELS:return SEVERITY_LABELS[label]
    scores=[cvss3_base_score(entry.get("score")) for entry in vulnerability.get("severity") or [] if str(entry.get("type",""))=="CVSS_V3"]
    scores=[score for score in scores if score is not None]
    return severity_from_score(max(scores)) if scores else "unknown"
def purl_package(purl):
    match=re.match(r"^pkg:(pypi|npm|maven)/(.+)@([^@/?#]+)$",str(purl or ""))
    if not match:return None
    kind,path,version=match.groups()
    path=urllib.parse.unquote(path)
    name=path.replace("/",":",1) if kind=="maven" else path
    return {"ecosystem":ECOSYSTEMS[kind],"name":name,"version":version}
def all_components(document):
    stack=list(document.get("components",[]))
    while stack:
        component=stack.pop(0)
        yield component
        stack.extend(component.get("components",[]))
def scan_targets(document):
    targets={}
    for component in all_components(document):
        package=purl_package(component.get("purl",""))
        if package is None:continue
        key=(package["ecosystem"],package["name"],package["version"])
        entry=targets.setdefault(key,dict(package,references=[],scopes=set()))
        entry["references"].append(component.get("bom-ref",""))
        entry["scopes"].add(component.get("scope","required"))
    return [targets[key] for key in sorted(targets)]
def unscanned_components(document):
    return sorted(component.get("bom-ref","") for component in all_components(document) if component.get("type")!="file" and purl_package(component.get("purl","")) is None)
class Transport:
    def __init__(self,timeout=60,attempts=3):
        self.timeout=timeout
        self.attempts=attempts
    def request(self,url,body=None):
        data=None if body is None else json.dumps(body).encode("utf-8")
        headers={"User-Agent":USER_AGENT,"Accept":"application/json"}
        if data is not None:headers["Content-Type"]="application/json"
        last_error=None
        for attempt in range(self.attempts):
            try:
                with urllib.request.urlopen(urllib.request.Request(url,data=data,headers=headers,method="POST" if data is not None else "GET"),timeout=self.timeout) as response:return json.loads(response.read().decode("utf-8"))
            except urllib.error.HTTPError as error:
                last_error=error
                if error.code not in (429,500,502,503,504):raise
            except (urllib.error.URLError,TimeoutError,ConnectionError) as error:last_error=error
            time.sleep(2*(attempt+1))
        raise last_error
    def post_json(self,url,body):
        return self.request(url,body)
    def get_json(self,url):
        return self.request(url)
def osv_query(package):
    return {"package":{"name":package["name"],"ecosystem":package["ecosystem"]},"version":package["version"]}
def query_osv(targets,transport):
    found={}
    for start in range(0,len(targets),BATCH_SIZE):
        chunk=targets[start:start+BATCH_SIZE]
        answer=transport.post_json(OSV_BATCH_URL,{"queries":[osv_query(target) for target in chunk]})
        results=answer.get("results",[])
        for target,result in zip(chunk,results):
            identifiers=[vulnerability["id"] for vulnerability in result.get("vulns",[]) or []]
            token=result.get("next_page_token")
            while token:
                page=transport.post_json(OSV_BATCH_URL,{"queries":[dict(osv_query(target),page_token=token)]}).get("results",[{}])[0]
                identifiers.extend(vulnerability["id"] for vulnerability in page.get("vulns",[]) or [])
                token=page.get("next_page_token")
            if identifiers:found[(target["ecosystem"],target["name"],target["version"])]=sorted(set(identifiers))
    return found
def affected_summary(vulnerability,package):
    ranges=[]
    fixed=[]
    for affected in vulnerability.get("affected") or []:
        entry=affected.get("package") or {}
        if normalize_name(entry.get("name"))!=normalize_name(package["name"]) or str(entry.get("ecosystem",""))!=package["ecosystem"]:continue
        for range_entry in affected.get("ranges") or []:
            low=""
            for event in range_entry.get("events") or []:
                if "introduced" in event:low=event["introduced"]
                elif "fixed" in event:
                    ranges.append((">="+low+", " if low and low!="0" else "")+"<"+event["fixed"])
                    fixed.append(event["fixed"])
                    low=""
                elif "last_affected" in event:
                    ranges.append((">="+low+", " if low and low!="0" else "")+"<="+event["last_affected"])
                    low=""
            if low:ranges.append(">="+low)
        if not affected.get("ranges") and affected.get("versions"):ranges.append("listed versions: "+", ".join(affected["versions"][:6])+(" and more" if len(affected["versions"])>6 else ""))
    return "; ".join(dict.fromkeys(ranges)),sorted(set(fixed))
def group_advisories(identifiers,details):
    groups=[]
    for identifier in identifiers:
        names={identifier}|set(details.get(identifier,{}).get("aliases") or [])
        merged=[group for group in groups if group&names]
        for group in merged:
            groups.remove(group)
            names|=group
        groups.append(names)
    return groups
def primary_identifier(names,identifiers):
    known=[name for name in sorted(names) if name in identifiers]
    for prefix in ("GHSA-","CVE-","PYSEC-"):
        for name in known:
            if name.startswith(prefix):return name
    return known[0] if known else sorted(names)[0]
def parse_date(text):
    try:return datetime.date.fromisoformat(str(text or ""))
    except ValueError:return None
def load_accepted(path=ACCEPTED_PATH):
    if not os.path.exists(path):return {"risks":[]}
    with open(path,"r",encoding="utf-8") as handle:return json.load(handle)
def accepted_problems(accepted):
    problems=[]
    for number,entry in enumerate(accepted.get("risks",[]),1):
        label="entry "+str(number)+" ("+str(entry.get("package",""))+")"
        if not entry.get("package"):problems.append(label+": no package")
        advisories=entry.get("advisories")
        if not isinstance(advisories,list) or not advisories:problems.append(label+": no advisories")
        if entry.get("decision") not in DECISIONS:problems.append(label+": decision must be one of "+", ".join(sorted(DECISIONS)))
        if not str(entry.get("reason","")).strip():problems.append(label+": no reason")
        if parse_date(entry.get("expires")) is None:problems.append(label+": expires must be a YYYY-MM-DD date")
    return problems
def matching_entry(accepted,package_name,names):
    for entry in accepted.get("risks",[]):
        if normalize_name(entry.get("package"))!=normalize_name(package_name):continue
        if set(entry.get("advisories") or [])&names:return entry
    return None
def evaluate(document,accepted,transport,today):
    targets=scan_targets(document)
    found=query_osv(targets,transport)
    details={}
    for identifiers in found.values():
        for identifier in identifiers:
            if identifier not in details:details[identifier]=transport.get_json(OSV_VULN_URL+urllib.parse.quote(identifier))
    hits=[]
    used_entries=set()
    for target in targets:
        key=(target["ecosystem"],target["name"],target["version"])
        identifiers=found.get(key,[])
        for names in group_advisories(identifiers,details):
            members=[details[name] for name in sorted(names) if name in details]
            severities=[advisory_severity(member) for member in members]
            known=[severity for severity in severities if severity!="unknown"]
            severity=max(known,key=lambda value:SEVERITY_RANK[value]) if known else "unknown"
            ranges,fixed=affected_summary(members[0],target) if members else ("",[])
            for member in members[1:]:
                if not ranges:ranges,fixed=affected_summary(member,target)
            entry=matching_entry(accepted,target["name"],names)
            if entry is None:status="untriaged"
            else:
                used_entries.add(id(entry))
                expires=parse_date(entry.get("expires"))
                if not str(entry.get("reason","")).strip() or entry.get("decision") not in DECISIONS or expires is None:status="invalid entry"
                elif expires<today:status="expired"
                else:status=entry["decision"]
            blocking=severity in GATED_SEVERITIES and status in ("untriaged","expired","invalid entry")
            summary=next((member.get("summary") for member in members if member.get("summary")),"")
            hits.append({"ecosystem":target["ecosystem"],"package":target["name"],"version":target["version"],"scopes":sorted(target["scopes"]),"advisory":primary_identifier(names,identifiers),"ids":sorted(name for name in names if name in identifiers),"aliases":sorted(names),"severity":severity,"summary":summary,"affected":ranges,"fixed":fixed,"status":status,"finding":(entry or {}).get("finding",""),"blocking":blocking})
    stale=[entry for entry in accepted.get("risks",[]) if id(entry) not in used_entries]
    return {"targets":targets,"hits":hits,"stale":stale,"unscanned":unscanned_components(document)}
def query_nvd(document,transport,delay_seconds=6):
    results=[]
    seen=set()
    for component in all_components(document):
        cpe=component.get("cpe","")
        if not cpe or cpe in seen or ":*:*:*:*:*:*:*" not in cpe or cpe.split(":")[5] in ("*",""):continue
        seen.add(cpe)
        if results:time.sleep(delay_seconds)
        try:answer=transport.get_json(NVD_URL+"?"+urllib.parse.urlencode({"cpeName":cpe}))
        except (urllib.error.URLError,TimeoutError,ConnectionError,ValueError) as error:
            results.append({"component":component.get("bom-ref",""),"cpe":cpe,"cves":[],"error":str(error)[:200]})
            continue
        cves=[]
        for item in answer.get("vulnerabilities",[]):
            record=item.get("cve",{})
            metrics=record.get("metrics",{})
            severity=""
            for key in ("cvssMetricV40","cvssMetricV31","cvssMetricV30","cvssMetricV2"):
                if metrics.get(key):
                    severity=str(metrics[key][0].get("cvssData",{}).get("baseSeverity") or metrics[key][0].get("baseSeverity") or "").lower()
                    break
            description=next((entry.get("value","") for entry in record.get("descriptions",[]) if entry.get("lang")=="en"),"")
            cves.append({"id":record.get("id",""),"published":record.get("published","")[:10],"severity":severity or "unknown","summary":description[:300]})
        results.append({"component":component.get("bom-ref",""),"cpe":cpe,"cves":sorted(cves,key=lambda entry:entry["id"])})
    return results
def print_report(result):
    for hit in result["hits"]:
        flag="BLOCKING" if hit["blocking"] else "ok"
        print("%s %s %s %s: %s [%s] %s%s"%(flag,hit["ecosystem"],hit["package"],hit["version"],hit["advisory"],hit["severity"],hit["status"],(" "+hit["finding"]) if hit["finding"] else ""))
        if hit["summary"]:print("    "+hit["summary"])
        if hit["affected"]:print("    affected: "+hit["affected"])
    for entry in result["stale"]:print("stale accepted risk (no current hit): "+str(entry.get("package"))+" "+", ".join(entry.get("advisories") or []))
    untriaged=[hit for hit in result["hits"] if hit["status"]=="untriaged" and not hit["blocking"]]
    blocking=[hit for hit in result["hits"] if hit["blocking"]]
    print("%d packages scanned, %d advisory groups, %d untriaged low or medium, %d blocking, %d components without a package id (runtimes, bundled native libraries and data, see --nvd)"%(len(result["targets"]),len(result["hits"]),len(untriaged),len(blocking),len(result["unscanned"])))
def main(argv=None,transport=None):
    parser=argparse.ArgumentParser(description="Scan the SBOM against OSV (PyPI, npm, Maven). Only public package names and versions are sent. Fails on a high, critical or unscored advisory that Docs/ACCEPTED-RISKS.json does not cover with a reason and an unexpired date.")
    parser.add_argument("--sbom",default=SBOM_PATH)
    parser.add_argument("--accepted",default=ACCEPTED_PATH)
    parser.add_argument("--report",default="",help="also write every hit as JSON to this path")
    parser.add_argument("--today",default="",help="YYYY-MM-DD used for expiry checks (default: today, UTC)")
    parser.add_argument("--nvd",action="store_true",help="also list NVD CVEs for the runtime CPEs (report only, NVD matching is broad)")
    arguments=parser.parse_args(sys.argv[1:] if argv is None else argv)
    accepted=load_accepted(arguments.accepted)
    problems=accepted_problems(accepted)
    for problem in problems:print("accepted risk file: "+problem)
    if problems:return 2
    today=parse_date(arguments.today) if arguments.today else datetime.datetime.now(datetime.timezone.utc).date()
    if today is None:
        print("--today must be YYYY-MM-DD")
        return 2
    with open(arguments.sbom,"r",encoding="utf-8") as handle:document=json.load(handle)
    transport=transport or Transport()
    try:result=evaluate(document,accepted,transport,today)
    except (urllib.error.URLError,TimeoutError,ConnectionError,ValueError,KeyError) as error:
        print("OSV lookup failed, nothing was checked: "+str(error)[:300])
        return 3
    print_report(result)
    if arguments.nvd:
        result["nvd"]=query_nvd(document,transport)
        for entry in result["nvd"]:
            print("NVD %s: %s (report only)"%(entry["cpe"],"lookup failed, "+entry["error"] if entry.get("error") else str(len(entry["cves"]))+" CVEs"))
            for cve in entry["cves"]:print("    %s [%s] %s"%(cve["id"],cve["severity"],re.sub(r"\s+"," ",cve["summary"])[:160]))
    if arguments.report:
        with open(arguments.report,"w",encoding="utf-8",newline="\n") as handle:
            json.dump({"hits":result["hits"],"stale":result["stale"],"unscanned":result["unscanned"],"nvd":result.get("nvd",[]),"targets":[{"ecosystem":target["ecosystem"],"name":target["name"],"version":target["version"]} for target in result["targets"]]},handle,indent=1)
            handle.write("\n")
    return 1 if any(hit["blocking"] for hit in result["hits"]) else 0
if __name__=="__main__":
    sys.exit(main())
