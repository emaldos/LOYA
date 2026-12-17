import argparse,cProfile,datetime,io,json,logging,os,platform,pstats,shutil,statistics,subprocess,sys,tempfile,time
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS=os.path.join(ROOT,"tools")
for folder in (ROOT,TOOLS):
    if folder not in sys.path:sys.path.insert(0,folder)
DEFAULT_OUTPUT=os.path.join(ROOT,"Docs","Internal Documents","Tracking","perf-budgets.json")
WORKLOAD={"notes":10000,"hosts":50000,"findings":5000,"held":3000}
EXTRAS={"reports":50,"projects":30,"tasks_per_project":40,"commands":400,"loot":2000,"terminal_jobs":2000,"chain_runs":1000}
BUDGET_FACTOR=1.5
BUDGET_FLOOR_MS=50
STAMP="2026-12-01T00:00:00+00:00"
FORMAT_VERSION=1
PROFILE_LINES=30
SCRUB_SAMPLES=(4,8)
PROFILES=[]
PAGES=("dashboard","notes","targets","targets_loot","findings","osint","projects","intel","terminal_history")
class PerfError(Exception):pass
def real_data_dir():return os.path.realpath(os.path.join(ROOT,"Data"))
def isolate(folder):
    import bench_profiles
    from Cores import common_db
    data=bench_profiles.isolate(folder)
    if os.path.normcase(os.path.realpath(common_db.data_dir()))==os.path.normcase(real_data_dir()) or os.path.normcase(os.path.realpath(data)).startswith(os.path.normcase(os.path.realpath(ROOT))+os.sep):raise PerfError("refusing to run: the data folder "+data+" is inside the app")
    from Cores.Theme import tokens
    theme=os.path.join(folder,"Theme")
    os.makedirs(theme,exist_ok=True)
    for attribute in ("CSS_PATH","JSON_PATH","BOOT_JS_PATH"):
        source=getattr(tokens,attribute,None)
        if not source:continue
        target=os.path.join(theme,os.path.basename(source))
        if os.path.exists(source):shutil.copyfile(source,target)
        setattr(tokens,attribute,target)
    from Cores.Services import cve_index
    cve_index.seed_dir=lambda:os.path.join(folder,"no_cve_seed")
    cve_index._state["checked"]=None
    return data
def note_content(index,hosts):
    host="host%05d.corp.example"%(index*7%max(hosts,1))
    paragraph="<p>Checked "+host+" and 10.0.%d.%d. Ports 22, 80 and 445 answer. Next: enumerate shares, check signing, collect users.</p>"%(index//256%256,index%256)
    return "<h2>Note %d</h2>"%index+paragraph*6+"<pre><code>nmap -sV -p- "+host+"</code></pre><ul><li>finding one</li><li>finding two</li></ul>"
def seed_notes(count,hosts):
    from Cores import common_db
    rows=[("Note %05d"%index,"Group %02d"%(index%40),"demo,perf",note_content(index,hosts),STAMP,STAMP) for index in range(count)]
    with common_db.connection() as con:
        con.executemany("INSERT INTO Notes(note_name,group_name,tags,content,created_at,updated_at) VALUES(?,?,?,?,?,?)",rows)
        con.executemany("INSERT INTO NotesHistory(note_id,note_name,group_name,content,action,action_at) VALUES(?,?,?,?,?,?)",[(index+1,"Note %05d"%index,"Group","","edit",STAMP) for index in range(min(count,500))])
        con.commit()
def seed_commands(count):
    from Cores import common_db
    rows=[("Perf commands","Recon","Sub %02d"%(index%10),"nmap -sV -p {Ports} {IPv4} --script smb-%d"%index if index%2 else "curl -sk https://{Host}/%d"%index,"perf","Command %d"%index,"other","normal",STAMP,STAMP) for index in range(count)]
    with common_db.connection() as con:
        con.executemany("INSERT INTO CommandsNotes(note_name,category,sub_category,command,tags,description,command_type,noise_level,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)",rows)
        con.commit()
def seed_hosts(data,count):
    import bench_profiles
    from Cores import doc_store
    doc_store.write_json(os.path.join(data,"Targets.json"),[bench_profiles.host_row(index) for index in range(count)])
def seed_organization():
    from Cores.Services import targets_service
    ok,message,made=targets_service.Store().create_profile_target("ACME Perf Corp","organization")
    if not ok:raise PerfError("could not create the OSINT target: "+str(message))
    return made["id"]
def seed_held(workspace,target_id,count):
    from Cores.Services.osint import held
    items=[{"reason":("personal","out_of_scope","low_confidence","conflict")[index%4],"kind":"value","label":"person%05d@acme-perf.example"%index,"type":"email","detail":"Found by the perf run","batch":{"fields":{"identity.emails":["person%05d@acme-perf.example"%index]}}} for index in range(count)]
    done=0
    for start in range(0,count,1000):done+=held.add_many(workspace,target_id,items[start:start+1000],"theharvester","perf")["held"]
    return done
def seed_reports(reports,findings):
    from Cores import common_db
    from Cores.Services import reports_service
    made=[reports_service.create_report({"title":"Perf report %02d"%index,"template_id":"blank"}) for index in range(reports)]
    report_ids=[int(item["id"]) if isinstance(item,dict) and "id" in item else int(item) for item in made]
    reports_service.add_finding(report_ids[0],{"title":"Template finding","severity":"high","description":"<p>SMB signing is not required on the domain controllers.</p>"})
    with common_db.connection() as con:
        template=con.execute("SELECT data FROM ReportFindings WHERE report_id=? ORDER BY id DESC LIMIT 1",(report_ids[0],)).fetchone()[0]
        severities=("critical","high","medium","low","info")
        rows=[(report_ids[index%len(report_ids)],"pf%011x"%index,index//len(report_ids),"Perf finding %05d"%index,severities[index%5],None,None,"open",template,STAMP,STAMP) for index in range(max(0,findings-1))]
        con.executemany("INSERT INTO ReportFindings(report_id,uid,position,title,severity,cvss_vector,cvss_score,status,data,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",rows)
        con.commit()
    return report_ids
def seed_projects(count,tasks_per_project,host_ids,org_id):
    from Cores.Services.projects import store
    projects=[]
    for index in range(count):
        project=store.create({"name":"Perf project %02d"%index,"client":"Client %d"%(index%5)})
        projects.append(project)
        links=[{"kind":"target","ref":host_ids[(index*17+offset)%len(host_ids)]} for offset in range(5)]+([{"kind":"target","ref":org_id}] if index==0 else [])
        store.link(project["id"],links)
    with store.connection() as con:
        rows=[(project["id"],"Task %d of %s"%(number,project["name"]),1 if number%3==0 else 0,"",number,STAMP,"","recon") for project in projects for number in range(tasks_per_project)]
        con.executemany("INSERT INTO ProjectTasks(project_id,title,done,due,position,created_at,done_at,phase) VALUES(?,?,?,?,?,?,?,?)",rows)
        con.commit()
    return projects
def seed_loot(count,host_ids,workspace):
    from Cores.Services import loot_service
    per=max(1,count//20)
    for group in range(20):
        items=[{"kind":"password" if index%2 else "hash","username":"CORP\\user%05d"%(group*per+index),"secret":"Perf-%05d!"%(group*per+index) if index%2 else "%032x"%(group*per+index),"note":"perf"} for index in range(per)]
        loot_service.add_bulk(items,host_ids[group],"perf",workspace)
def seed_terminal(jobs,runs):
    from Cores import common_db
    with common_db.connection() as con:
        con.executemany("INSERT INTO TerminalJobs(job_key,session_id,label,command,source,state,exit_code,started_at,ended_at,cwd,bytes_out) VALUES(?,?,?,?,?,?,?,?,?,?,?)",[("perf-%06d"%index,"s%03d"%(index%50),"Job %d"%index,"nmap -sV 10.0.%d.%d"%(index//256%256,index%256),"terminal","done",0,STAMP,STAMP,"",4096) for index in range(jobs)])
        con.executemany("INSERT INTO ChainRuns(run_id,playbook_id,chain_name,mode,state,source,target,started_at,ended_at,data) VALUES(?,?,?,?,?,?,?,?,?,?)",[("perfrun-%06d"%index,None,"Perf chain %d"%(index%20),"run","done","terminal","host%05d.corp.example"%index,STAMP,STAMP,json.dumps({"steps":[{"label":"step","command":"echo %d"%index,"state":"done","exit_code":0}]})) for index in range(runs)])
        con.commit()
def build_workspace(data,workload,extras,progress):
    from Cores.Services import targets_service
    started=time.perf_counter()
    progress("hosts: %d"%workload["hosts"]);seed_hosts(data,workload["hosts"])
    progress("OSINT target and %d held items"%workload["held"])
    org_id=seed_organization()
    workspace=targets_service.Store().profile_id
    held=seed_held(workspace,org_id,workload["held"])
    host_ids=["h%015x"%index for index in range(min(workload["hosts"],2000))] or [org_id]
    progress("notes: %d"%workload["notes"]);seed_notes(workload["notes"],workload["hosts"])
    progress("commands: %d"%extras["commands"]);seed_commands(extras["commands"])
    progress("reports %d and findings %d"%(extras["reports"],workload["findings"]));report_ids=seed_reports(extras["reports"],workload["findings"])
    progress("projects: %d"%extras["projects"]);projects=seed_projects(extras["projects"],extras["tasks_per_project"],host_ids,org_id)
    progress("loot: %d"%extras["loot"]);seed_loot(extras["loot"],host_ids,workspace)
    progress("terminal jobs %d and chain runs %d"%(extras["terminal_jobs"],extras["chain_runs"]));seed_terminal(extras["terminal_jobs"],extras["chain_runs"])
    return {"workspace":workspace,"org_id":org_id,"held":held,"report_ids":report_ids,"project":projects[0],"seconds":round(time.perf_counter()-started,1)}
def move_jobs(con,source,target,limit=None):
    con.execute("INSERT INTO "+target+" SELECT * FROM "+source+" ORDER BY id"+(" LIMIT %d"%int(limit) if limit is not None else ""))
def measure_job_scrub(total,progress):
    from Cores import common_db
    from Cores.Services import terminal_service
    timings={}
    with common_db.connection() as con:
        con.execute("DROP TABLE IF EXISTS PerfParkedJobs")
        con.execute("CREATE TABLE PerfParkedJobs AS SELECT * FROM TerminalJobs WHERE 0")
        move_jobs(con,"TerminalJobs","PerfParkedJobs")
        con.execute("DELETE FROM TerminalJobs")
        con.commit()
    try:
        for size in SCRUB_SAMPLES:
            progress("startup job scrub with %d jobs"%size)
            with common_db.connection() as con:
                con.execute("DELETE FROM TerminalJobs")
                move_jobs(con,"PerfParkedJobs","TerminalJobs",size)
                con.commit()
            started=time.perf_counter()
            terminal_service.scrub_stored_jobs()
            timings[size]=(time.perf_counter()-started)*1000
    finally:
        with common_db.connection() as con:
            con.execute("DELETE FROM TerminalJobs")
            move_jobs(con,"PerfParkedJobs","TerminalJobs")
            con.execute("DROP TABLE PerfParkedJobs")
            con.commit()
        terminal_service._jobs_scrubbed.add(common_db.db_path())
    small,large=SCRUB_SAMPLES
    per_job=max(0.0,(timings[large]-timings[small])/(large-small))
    return {"jobs":total,"sample_ms":{str(size):round(value,1) for size,value in timings.items()},"per_job_ms":round(per_job,1),"estimated_ms":round(timings[small]+per_job*max(0,total-small),1),"note":"scrub_stored_jobs runs on the first jobs list of each app start: timed on %d and %d jobs and extrapolated to every stored job"%SCRUB_SAMPLES}
def resolve(api,path):
    target=api
    for part in path.split("."):target=getattr(target,part)
    return target
def ids_of(items,key="id"):return [item.get(key) for item in items or [] if isinstance(item,dict) and item.get(key) is not None]
def page_calls(page,api,context):
    if page=="dashboard":return [("dashboard.catalog",[]),("dashboard.get_layout",[]),("dashboard.layouts",[]),("dashboard.stats",[])]
    if page=="notes":
        sidebar=lambda:api.notes.sidebar(False)
        return [("notes.editor_prefs",[]),("notes.sidebar",[False]),("tags.colors",[]),("projects.chips_for",lambda:["note",note_ids(sidebar())]),("notes.draft_get",[])]
    if page=="targets":
        profile_ids=lambda:ids_of(api.profiles.list(False))
        return [("targets.list_workspaces",[]),("targets.get_page_sizes",[]),("targets.key_pattern",[]),("profiles.list",[False]),("profiles.catalog",[]),("tags.of",lambda:["profile",profile_ids()]),("projects.chips_for",lambda:["target",profile_ids()]),("targets.keys",[]),("targets.adopt_suggestions",[]),("profiles.upgrade_notice",[])]
    if page=="targets_loot":return [("loot.list",[{}]),("tags.of",lambda:["loot",ids_of(loot_items(api.loot.list({})))[:50]])]
    if page=="findings":return [("reports.deadlines",[]),("reports.list",[False]),("tags.of",lambda:["report",ids_of(api.reports.list(False),"uid")]),("reports.reminders_due",[]),("reports.board",[None])]
    if page=="osint":
        target=context["org_id"]
        return [("profiles.get",[target]),("osint.view",[target,{}]),("osint.target_graph",[target,{"reveal":False,"max_nodes":1500}]),("osint.target_graph",[target,{"max_nodes":1}]),("loot.list",[{"target_id":target}]),("loot.matrix",[{"focus_target_id":target}]),("osint.held_list",[target]),("osint.overview",[])]
    if page=="projects":
        project=context["project"]
        return [("targets.list_workspaces",[]),("projects.list",[True,True]),("search.live_target",[]),("tags.of",lambda:["project",ids_of(api.projects.list(True,True),"uid")]),("projects.get",[project["id"]]),("projects.overview",[project["id"]]),("pivot.get",[project["uid"]])]
    if page=="intel":return [("cve.status",[]),("cve.get_settings",[]),("cve.get_page_size",[]),("cve.search",["",30]),("knowledge.pack",[{"pack":"tools_index","offset":0,"limit":500}]),("knowledge.pack",[{"pack":"tools_index","offset":500,"limit":500}])]
    if page=="terminal_history":return [("terminal.jobs_list",[None,200]),("profiles.list",[True]),("chainHistory.facets",[]),("chainHistory.list",[{"query":"","state":"","offset":0,"limit":50,"date_from":"","date_to":""}])]
    raise PerfError("unknown page "+page)
def note_ids(sidebar):
    found=[]
    def walk(value):
        if isinstance(value,dict):
            if "id" in value and ("note_name" in value or "name" in value) and isinstance(value.get("id"),int):found.append(value["id"])
            for item in value.values():walk(item)
        elif isinstance(value,list):
            for item in value:walk(item)
    walk(sidebar)
    return list(dict.fromkeys(found))
def loot_items(value):
    if isinstance(value,dict):
        for key in ("items","rows","loot"):
            if isinstance(value.get(key),list):return value[key]
    return value if isinstance(value,list) else []
def size_of(value):
    try:return len(json.dumps(value,default=str))
    except (TypeError,ValueError):return -1
def profiled(function,values,lines=PROFILE_LINES):
    profiler=cProfile.Profile()
    try:return profiler.runcall(function,*values)
    finally:
        buffer=io.StringIO()
        pstats.Stats(profiler,stream=buffer).sort_stats("cumulative").print_stats(lines)
        PROFILES.append(buffer.getvalue())
def time_call(api,path,arguments,repeat,profile=False):
    function=resolve(api,path)
    runs=[];size=0;error=""
    for round_number in range(repeat):
        values=arguments() if callable(arguments) else arguments
        started=time.perf_counter()
        try:result=profiled(function,values) if profile and round_number==0 else function(*values)
        except Exception as caught:
            runs.append((time.perf_counter()-started)*1000)
            error=(type(caught).__name__+": "+str(caught))[:300]
            break
        runs.append((time.perf_counter()-started)*1000)
        size=size_of(result)
    warm=runs[1:] or runs
    return {"first_ms":round(runs[0],1),"warm_ms":round(statistics.median(warm),1),"bytes":size,**({"error":error} if error else {})}
def measure(api,context,pages,repeat,progress,profile_paths=()):
    out={}
    for page in pages:
        progress("timing "+page)
        calls={}
        for index,(path,arguments) in enumerate(page_calls(page,api,context)):
            key=path if path not in calls else path+" #"+str(index+1)
            calls[key]=time_call(api,path,arguments,repeat,path in profile_paths)
            if path in profile_paths and PROFILES:progress("profile of the first "+path+" call:\n"+PROFILES[-1])
        out[page]={"first_ms":round(sum(item["first_ms"] for item in calls.values()),1),"warm_ms":round(sum(item["warm_ms"] for item in calls.values()),1),"calls":calls}
    return out
def git_commit():
    try:return subprocess.run(["git","-C",ROOT,"rev-parse","--short=12","HEAD"],capture_output=True,text=True,check=True,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0)).stdout.strip()
    except (OSError,subprocess.CalledProcessError):return ""
def app_version():
    try:
        with open(os.path.join(ROOT,"Cores","Update","CurrentVersion.info"),encoding="utf-8") as handle:return handle.read().strip()
    except OSError:return ""
def platform_key():return "windows" if os.name=="nt" else "linux" if sys.platform.startswith("linux") else sys.platform
def round_budget(value):
    value=max(BUDGET_FLOOR_MS,value*BUDGET_FACTOR)
    step=10 if value<200 else 50 if value<2000 else 250
    return int(-(-value//step)*step)
def budgets_from(pages):return {"pages":{page:round_budget(data["first_ms"]) for page,data in pages.items()},"calls":{page+" "+path:round_budget(call["warm_ms"]) for page,data in pages.items() for path,call in data["calls"].items()}}
def over_budget(pages,budgets):
    found=[]
    for page,data in pages.items():
        limit=(budgets.get("pages") or {}).get(page)
        if limit is not None and data["first_ms"]>limit:found.append({"what":page,"kind":"page","ms":data["first_ms"],"budget":limit})
        for path,call in data["calls"].items():
            limit=(budgets.get("calls") or {}).get(page+" "+path)
            if limit is not None and call["warm_ms"]>limit:found.append({"what":page+" "+path,"kind":"call","ms":call["warm_ms"],"budget":limit})
            if call.get("error"):found.append({"what":page+" "+path,"kind":"error","error":call["error"]})
    return found
def slowest(pages,count=10):
    rows=[(call["first_ms"],page+" "+path,call["warm_ms"],call["bytes"]) for page,data in pages.items() for path,call in data["calls"].items()]
    rows.sort(reverse=True)
    return [{"call":name,"first_ms":first,"warm_ms":warm,"bytes":size} for first,name,warm,size in rows[:count]]
def load_document(path):
    try:
        with open(path,"r",encoding="utf-8") as handle:document=json.load(handle)
    except (OSError,ValueError):document={}
    if not isinstance(document,dict):document={}
    document.setdefault("format",FORMAT_VERSION)
    document.setdefault("about","Page open times of LOYA NG on a big demo workspace, written by tools/perf_budget.py. Budgets are per platform: a page budget is for the sum of the first call times, a call budget is for the warm median.")
    document.setdefault("workload",{})
    document.setdefault("budgets",{})
    document.setdefault("history",[])
    return document
def record(document,entry,set_budgets):
    platform_name=entry["platform"]
    budgets=document["budgets"].get(platform_name)
    if set_budgets or not budgets:
        budgets=budgets_from(entry["pages"])
        budgets["set_at"]=entry["recorded_at"];budgets["set_by_milestone"]=entry["milestone"]
        document["budgets"][platform_name]=budgets
    entry["over_budget"]=over_budget(entry["pages"],budgets)
    document["workload"]=entry["workload"]
    document["history"]=[item for item in document["history"] if not (item.get("milestone")==entry["milestone"] and item.get("platform")==platform_name and item.get("encrypted")==entry["encrypted"])]+[entry]
    document["history"].sort(key=lambda item:(str(item.get("milestone")),str(item.get("platform")),bool(item.get("encrypted"))))
    return entry
def write_document(path,document):
    os.makedirs(os.path.dirname(os.path.abspath(path)),exist_ok=True)
    temporary=path+".tmp"
    with open(temporary,"w",encoding="utf-8",newline="\n") as handle:
        json.dump(document,handle,indent=1,sort_keys=False)
        handle.write("\n")
    os.replace(temporary,path)
def run(options,progress):
    workload={key:max(0,int(getattr(options,key))) for key in WORKLOAD}
    extras=dict(EXTRAS)
    if options.scale!=1:
        workload={key:max(1,int(value*options.scale)) for key,value in workload.items()}
        extras={key:max(1,int(value*options.scale)) if key!="tasks_per_project" else value for key,value in extras.items()}
    base=os.path.abspath(options.work) if options.work else tempfile.gettempdir()
    os.makedirs(base,exist_ok=True)
    folder=tempfile.mkdtemp(prefix="loya_perf_",dir=base)
    try:
        data=isolate(folder)
        if options.encrypted:
            import bench_profiles
            bench_profiles.encrypt()
        context=build_workspace(data,workload,extras,progress)
        progress("workspace built in %ss"%context["seconds"])
        startup={"terminal_job_scrub":measure_job_scrub(extras["terminal_jobs"],progress)}
        from Cores.Bridge import api as api_module
        api=api_module.Api()
        pages=measure(api,context,options.pages or PAGES,max(2,options.repeat),progress,set(options.profile or ()))
        return {"milestone":options.milestone,"platform":platform_key(),"machine":platform.machine(),"system":platform.system()+" "+platform.release(),"python":platform.python_version(),"app_version":app_version(),"commit":git_commit(),"encrypted":bool(options.encrypted),"recorded_at":datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),"workload":dict(workload,**extras),"seed_seconds":context["seconds"],"startup":startup,"repeat":max(2,options.repeat),"pages":pages,"slowest":slowest(pages)}
    finally:
        try:
            from Cores.Services import security_service
            security_service.clear_session_pin()
            from Cores import common_db
            common_db.set_session_key(None)
        except Exception:pass
        if not options.keep and not remove_folder(folder):progress("could not remove "+folder+" completely, delete it by hand")
        else:progress("kept the demo workspace in "+folder)
def release_logs(folder):
    prefix=os.path.normcase(os.path.realpath(folder))
    loggers=[logging.getLogger()]+[item for item in logging.Logger.manager.loggerDict.values() if isinstance(item,logging.Logger)]
    for logger in loggers:
        for handler in list(logger.handlers):
            name=getattr(handler,"baseFilename","")
            if name and os.path.normcase(os.path.realpath(name)).startswith(prefix):
                logger.removeHandler(handler)
                handler.close()
def remove_folder(folder):
    release_logs(folder)
    for _attempt in range(5):
        shutil.rmtree(folder,ignore_errors=True)
        if not os.path.exists(folder):return True
        time.sleep(0.5)
    return False
def print_entry(entry):
    print("LOYA NG %s on %s, python %s, commit %s, encryption %s"%(entry["app_version"],entry["platform"],entry["python"],entry["commit"],"on" if entry["encrypted"] else "off"))
    for page,data in entry["pages"].items():
        print("  %-17s first %8.1f ms   warm %8.1f ms"%(page,data["first_ms"],data["warm_ms"]))
    for name,item in (entry.get("startup") or {}).items():print("  startup %s: about %.0f ms for %d jobs (%.1f ms a job)"%(name,item["estimated_ms"],item["jobs"],item["per_job_ms"]))
    print("slowest calls (first run):")
    for item in entry["slowest"]:print("  %8.1f ms first, %8.1f ms warm, %9d bytes  %s"%(item["first_ms"],item["warm_ms"],item["bytes"],item["call"]))
    for item in entry.get("over_budget") or []:print("OVER  "+item["what"]+(" "+item["error"] if item.get("error") else " %.1f ms, budget %d ms"%(item["ms"],item["budget"])))
def parse_arguments(arguments):
    parser=argparse.ArgumentParser(description="Build a big demo workspace in a temporary data folder (never the real Data), time the Bridge calls each main page makes when it opens, and record them with budgets in "+DEFAULT_OUTPUT)
    parser.add_argument("--milestone",required=True,help="roadmap milestone this run belongs to, for example 3.9")
    for key,value in WORKLOAD.items():parser.add_argument("--"+key,type=int,default=value,help="demo %s (default %d)"%(key,value))
    parser.add_argument("--scale",type=float,default=1.0,help="multiply every count, for a quick smoke run (for example 0.05)")
    parser.add_argument("--pages",nargs="*",choices=PAGES,help="only these pages")
    parser.add_argument("--repeat",type=int,default=3,help="calls per page call, the first is the cold run (default 3)")
    parser.add_argument("--encrypted",action="store_true",help="switch on encryption at rest in the demo data first")
    parser.add_argument("--work",default="",help="parent folder for the temporary data folder (default the system temp folder)")
    parser.add_argument("--output",default=DEFAULT_OUTPUT,help="results file")
    parser.add_argument("--no-write",action="store_true",help="print only, do not change the results file")
    parser.add_argument("--set-budgets",action="store_true",help="set this platform's budgets from this run")
    parser.add_argument("--check",action="store_true",help="exit 1 when a page or call is over its budget")
    parser.add_argument("--keep",action="store_true",help="keep the demo workspace folder")
    parser.add_argument("--profile",nargs="*",help="Bridge calls to run under cProfile on their first run, for example dashboard.stats")
    parser.add_argument("--json",action="store_true",help="print the run as JSON")
    return parser.parse_args(arguments)
def main(arguments=None):
    options=parse_arguments(sys.argv[1:] if arguments is None else arguments)
    progress=(lambda text:print("... "+text,file=sys.stderr,flush=True))
    try:entry=run(options,progress)
    except PerfError as error:
        print("error: "+str(error),file=sys.stderr)
        return 2
    if options.no_write:entry["over_budget"]=over_budget(entry["pages"],load_document(options.output)["budgets"].get(entry["platform"]) or {})
    else:
        document=load_document(options.output)
        record(document,entry,options.set_budgets)
        write_document(options.output,document)
    if options.json:print(json.dumps(entry,indent=1))
    else:print_entry(entry)
    return 1 if options.check and entry["over_budget"] else 0
if __name__=="__main__":
    try:sys.exit(main())
    except KeyboardInterrupt:sys.exit(130)
