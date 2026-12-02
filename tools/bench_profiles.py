import argparse,json,os,shutil,sys,tempfile,time
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:sys.path.insert(0,ROOT)
from Cores import common_db
EPIN="482193"
FAST_KDF={"name":"scrypt","n":2**14,"r":8,"p":1}
STAMP="2026-12-01T00:00:00+00:00"
def isolate(folder):
    from Cores.Update import health_check
    from Cores.Theme import tokens
    data=os.path.join(folder,"Data")
    for name in ("Data","Logs","Backups"):os.makedirs(os.path.join(folder,name),exist_ok=True)
    common_db.data_dir=lambda:data
    common_db.backups_dir=lambda:os.path.join(folder,"Backups")
    common_db.logs_dir=lambda:os.path.join(folder,"Logs")
    health_check.data_dir=lambda:data
    health_check.settings_path=lambda:os.path.join(data,"settings.json")
    health_check.logs_dir=lambda:os.path.join(folder,"Logs")
    tokens.SETTINGS_PATH=os.path.join(data,"settings.json")
    common_db.set_session_key(None)
    common_db.set_locked(False)
    with common_db.connection() as con:common_db.ensure_schema(con)
    return data
def encrypt():
    from Cores.Services import security_service
    security_service._KDF=FAST_KDF
    ok,message=security_service.set_encryption(True,new_pin=EPIN)
    if not ok:raise SystemExit("Encryption at rest could not be switched on: "+message)
def port_entry(index,number,host_id=""):
    return {"id":"p_%012x"%(index*64+number%64),"port":number,"protocol":"tcp","service":"svc%d"%number,"product":"","version":"","status":"open","host_id":host_id,"host_address":"","source":"nmap","seen_by":["nmap"],"added_at":STAMP,"last_seen_at":STAMP,"status_changed_at":STAMP,"import_id":"","note":"","manual_fields":[]}
def value_entry(identifier,value):return {"id":"v_%012x"%identifier,"value":value,"source":"nmap","seen_by":["nmap"],"added_at":STAMP,"last_seen_at":STAMP,"import_id":"","note":""}
def host_row(index):
    address="10.%d.%d.%d"%(index//65536%256,index//256%256,index%256)
    profile={"fields":{"network.ipv4_addresses":[value_entry(index*4,address)],"network.hostnames":[value_entry(index*4+1,"host%05d.corp.example"%index)]},"records":{},"ports":[port_entry(index,number) for number in (22,53,80,135,139,443,445,3389,5985,8080)],"element_values":{},"defaults":{},"extra":[],"imports":[]}
    return {"id":"h%015x"%index,"name":"host%05d.corp.example"%index,"status":"not_used","engagement_status":"in_progress","values":{},"created":STAMP,"updated":STAMP,"schema":2,"kind":"host","revision":1,"profile":profile}
def network_row(index,hosts,ports_per_host):
    from Cores.Services.profiles import model
    row={"id":"n%015x"%index,"name":"network-%d"%index,"status":"not_used","engagement_status":"in_progress","values":{},"created":STAMP,"updated":STAMP,"schema":2,"kind":"network","revision":1,"profile":model.empty_profile()}
    records=[]
    ports=[]
    for host in range(hosts):
        record_id="r_%012x"%(index*100000+host)
        records.append({"id":record_id,"fields":{"host_name":[value_entry(index*1000000+host*2,"n%d-h%05d"%(index,host))],"ipv4_addresses":[value_entry(index*1000000+host*2+1,"172.%d.%d.%d"%(16+index,host//256,host%256))]},"source":"nmap","seen_by":["nmap"],"added_at":STAMP,"last_seen_at":STAMP,"import_id":""})
        ports.extend(port_entry(index*100000+host,number,record_id) for number in (22,80,443,445,3389)[:ports_per_host])
    row["profile"]["records"]["hosts"]=records
    row["profile"]["ports"]=ports[:50000]
    return row
def seed(shape,count):
    if shape=="hosts":return [host_row(index) for index in range(count)]
    return [network_row(index,count,5) for index in range(4)]
def gnmap(count):
    lines=[]
    for index in range(count):
        lines.append("Host: 10.200.%d.%d (scan%04d.corp.example)\tPorts: 22/open/tcp//ssh//OpenSSH 9.6/, 80/open/tcp//http//nginx/, 443/open/tcp//https///"%(index//256,index%256,index))
    return "\n".join(lines)+"\n"
def timed(label,results,action,repeat=1):
    best=None
    for _round in range(repeat):
        start=time.perf_counter()
        value=action()
        took=time.perf_counter()-start
        best=took if best is None or took<best else best
    results[label]=round(best,3)
    return value
def run_case(shape,count,encrypted,split,work,import_hosts):
    folder=tempfile.mkdtemp(prefix="loya_bench_",dir=work)
    try:
        data=isolate(folder)
        if encrypted:encrypt()
        from Cores import doc_store
        from Cores.Services import scan_import
        from Cores.Services import targets_service
        from Cores.Services.profiles import resolve
        try:from Cores.Services.profiles import shards
        except ImportError:shards=None
        if shards is None and split:return None
        from Cores.Bridge import mcp_app_tools
        from Cores.Bridge import api
        if shards is not None:
            shards.SHARD_MIN_PROFILES=0 if split else 10**9
            shards.SHARD_MIN_BYTES=0 if split else 10**15
            shards.clear_cache()
        rows=seed(shape,count)
        path=os.path.join(data,"Targets.json")
        results={}
        timed("write whole workspace",results,lambda:doc_store.write_json(path,rows))
        if split:timed("switch on with parity check",results,lambda:shards.switch_on("default",path))
        results["stored bytes"]=shards.status("default")["bytes"] if shards is not None else (doc_store.signature(path) or (0,0))[1]
        def cold():
            if shards is not None:shards.clear_cache()
            return targets_service.Store()
        timed("Store load cold",results,cold)
        store=timed("Store load warm",results,targets_service.Store,3)
        target_id=rows[len(rows)//2]["id"]
        counter=[0]
        def one_change():
            counter[0]+=1
            return store.mutate(target_id,lambda work:work.__setitem__("engagement_status","compromised" if counter[0]%2 else "in_progress"))
        timed("save after one field change",results,one_change,3)
        timed("run_candidates with one element",results,lambda:resolve.run_candidates(["ping -c 1 {IPv4}"],target_id),3)
        targets_api=api.TargetsAPI()
        timed("MCP profiles list",results,lambda:mcp_app_tools.mask_targets(targets_api.targets(False)),3)
        timed("AI Futures adapter read",results,lambda:doc_store.read_json(path,None),3)
        text=gnmap(import_hosts)
        def nmap_import():
            current=targets_service.Store()
            preview=scan_import.preview(text,"auto",current)
            return scan_import.apply(preview["plan_id"],{},current)
        timed("%d host nmap import"%import_hosts,results,nmap_import)
        results["profiles after import"]=len(doc_store.read_json(path,[]))
        return results
    finally:
        from Cores.Services import security_service
        security_service.clear_session_pin()
        common_db.set_session_key(None)
        shutil.rmtree(folder,ignore_errors=True)
def main():
    parser=argparse.ArgumentParser(description="Measure the profile store on a seeded workspace, one document and split.")
    parser.add_argument("--hosts",type=int,default=20000)
    parser.add_argument("--network-hosts",type=int,default=5000)
    parser.add_argument("--shape",choices=("hosts","networks","both"),default="both")
    parser.add_argument("--storage",choices=("single","split","both"),default="both")
    parser.add_argument("--encryption",choices=("off","on","both"),default="both")
    parser.add_argument("--import-hosts",type=int,default=1000)
    parser.add_argument("--work",default=None)
    parser.add_argument("--json",action="store_true")
    options=parser.parse_args()
    shapes=("hosts","networks") if options.shape=="both" else (options.shape,)
    storages=(False,True) if options.storage=="both" else (options.storage=="split",)
    modes=(False,True) if options.encryption=="both" else (options.encryption=="on",)
    report=[]
    for shape in shapes:
        count=options.hosts if shape=="hosts" else options.network_hosts
        for encrypted in modes:
            for split in storages:
                results=run_case(shape,count,encrypted,split,options.work,options.import_hosts)
                if results is None:continue
                entry={"shape":shape,"count":count,"encryption":"on" if encrypted else "off","storage":"split" if split else "single","results":results}
                report.append(entry)
                if not options.json:
                    print("%s %d, encryption %s, %s"%(shape,count,entry["encryption"],entry["storage"]))
                    for label,value in results.items():print("  %-34s %s"%(label,value))
                sys.stdout.flush()
    if options.json:print(json.dumps(report,indent=2))
if __name__=="__main__":main()
