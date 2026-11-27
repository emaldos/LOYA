#!/usr/bin/env python3
import argparse,json,os,re,sys,urllib.request
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUNDLE_URL="https://raw.githubusercontent.com/mitre-attack/attack-stix-data/master/enterprise-attack/enterprise-attack.json"
DEFAULT_OUT=os.path.join(ROOT,"Assets","attack","attack-enterprise.json")
USER_AGENT="LOYA-NG ATT&CK index build"
MIN_TECHNIQUES=400
MAX_BUNDLE_BYTES=400*1024*1024
TECHNIQUE_ID_RX=re.compile(r"^T\d{4}(?:\.\d{3})?$")
NOTICE="(c) The MITRE Corporation. This work is reproduced and distributed with the permission of The MITRE Corporation. ATT&CK is a registered trademark of The MITRE Corporation. See Assets/attack/LICENSE.txt for the terms of use."
def download(url):
    request=urllib.request.Request(url,headers={"User-Agent":USER_AGENT,"Accept":"application/json"})
    with urllib.request.urlopen(request,timeout=300) as response:
        data=response.read(MAX_BUNDLE_BYTES+1)
    if len(data)>MAX_BUNDLE_BYTES:raise ValueError("The ATT&CK bundle is larger than expected.")
    return json.loads(data.decode("utf-8"))
def load_bundle(path):
    if os.path.getsize(path)>MAX_BUNDLE_BYTES:raise ValueError("The ATT&CK bundle is larger than expected.")
    with open(path,encoding="utf-8") as handle:return json.load(handle)
def _mitre_reference(obj):
    for ref in obj.get("external_references") or []:
        if isinstance(ref,dict) and ref.get("source_name")=="mitre-attack":return str(ref.get("external_id") or ""),str(ref.get("url") or "")
    return "",""
def _active(obj):return not obj.get("revoked") and not obj.get("x_mitre_deprecated")
def build_index(bundle):
    if not isinstance(bundle,dict) or bundle.get("type")!="bundle" or not isinstance(bundle.get("objects"),list):raise ValueError("This is not a STIX bundle.")
    objects=[o for o in bundle["objects"] if isinstance(o,dict)]
    tactic_names={}
    for o in objects:
        if o.get("type")=="x-mitre-tactic" and _active(o) and o.get("x_mitre_shortname"):tactic_names[str(o["x_mitre_shortname"])]=str(o.get("name") or o["x_mitre_shortname"])
    tactic_order={}
    for o in objects:
        if o.get("type")=="x-mitre-matrix" and _active(o):
            refs={x.get("id"):x for x in objects if x.get("type")=="x-mitre-tactic"}
            for index,ref in enumerate(o.get("tactic_refs") or []):
                tactic=refs.get(ref)
                if tactic and tactic.get("x_mitre_shortname"):tactic_order.setdefault(str(tactic["x_mitre_shortname"]),index)
    techniques={}
    for o in objects:
        if o.get("type")!="attack-pattern" or not _active(o):continue
        technique_id,url=_mitre_reference(o)
        if not TECHNIQUE_ID_RX.match(technique_id):continue
        if not url.startswith("https://attack.mitre.org/"):url="https://attack.mitre.org/techniques/"+technique_id.replace(".","/")
        phases=[str(p.get("phase_name")) for p in o.get("kill_chain_phases") or [] if isinstance(p,dict) and p.get("kill_chain_name")=="mitre-attack" and p.get("phase_name")]
        phases.sort(key=lambda p:(tactic_order.get(p,999),p))
        techniques[technique_id]={"id":technique_id,"name":re.sub(r"\s+"," ",str(o.get("name") or "")).strip(),"tactics":[tactic_names.get(p,p.replace("-"," ").title()) for p in phases],"url":url}
    collection=next((o for o in objects if o.get("type")=="x-mitre-collection"),{})
    return {"name":"MITRE ATT&CK Enterprise techniques","attack_version":str(collection.get("x_mitre_version") or ""),"modified":str(collection.get("modified") or ""),"source":BUNDLE_URL,"notice":NOTICE,"techniques":[techniques[k] for k in sorted(techniques,key=lambda t:(int(t[1:5]),t))]}
def write_index(index,out_path):
    lines=["{"]
    for key in ("name","attack_version","modified","source","notice"):lines.append(" "+json.dumps(key)+": "+json.dumps(index[key],ensure_ascii=True)+",")
    lines.append(" \"techniques\": [")
    rows=[json.dumps(t,ensure_ascii=True,separators=(",",":")) for t in index["techniques"]]
    lines.extend(row+("," if i<len(rows)-1 else "") for i,row in enumerate(rows))
    lines.append(" ]")
    lines.append("}")
    os.makedirs(os.path.dirname(os.path.abspath(out_path)),exist_ok=True)
    temp_path=out_path+".part"
    with open(temp_path,"w",encoding="utf-8",newline="\n") as handle:handle.write("\n".join(lines)+"\n")
    os.replace(temp_path,out_path)
    return out_path
def main(argv=None):
    parser=argparse.ArgumentParser(description="Build Assets/attack/attack-enterprise.json from MITRE's Enterprise ATT&CK STIX bundle.")
    parser.add_argument("--bundle",help="Read a local enterprise-attack.json instead of downloading it.")
    parser.add_argument("--url",default=BUNDLE_URL,help="Where to download the STIX bundle from.")
    parser.add_argument("--out",default=DEFAULT_OUT,help="Output JSON file.")
    parser.add_argument("--min-techniques",type=int,default=MIN_TECHNIQUES,help="Refuse a result with fewer techniques than this.")
    args=parser.parse_args(argv)
    bundle=load_bundle(args.bundle) if args.bundle else download(args.url)
    index=build_index(bundle)
    if len(index["techniques"])<args.min_techniques:
        print(f"Only {len(index['techniques'])} techniques found; refusing to write a truncated index.",file=sys.stderr)
        return 1
    write_index(index,args.out)
    print(f"Wrote {len(index['techniques'])} techniques (ATT&CK {index['attack_version']}) to {args.out}")
    return 0
if __name__=="__main__":raise SystemExit(main())
