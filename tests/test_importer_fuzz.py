import faulthandler,importlib,json,os,pkgutil,random,re,shutil,sys,tempfile,threading,time,traceback,unittest
from pathlib import Path
from _isolate import IsolatedData,ROOT
from Cores.Services import flow_nodes,flow_rules,report_autogen,report_import,scan_import
from Cores.Services.osint import quick
from Cores.Services.profiles import transfer
from Cores.Services.profiles.importers import csv_records
from Cores.Services.tools import detect as tool_detect
from Cores.Services.tools import integrations as integration_package
from Cores.Services.tools import registry as tool_registry
FIXTURES=os.path.join(ROOT,"tests","fixtures")
DEFAULT_SEED=20261216
SEED=int(os.environ.get("LOYA_FUZZ_SEED") or DEFAULT_SEED)
STRICT=os.environ.get("LOYA_FUZZ_STRICT","")=="1"
ROUNDS=max(1,int(os.environ.get("LOYA_FUZZ_ROUNDS") or 1))
ONLY=os.environ.get("LOYA_FUZZ_ONLY","")
CASE_SECONDS=float(os.environ.get("LOYA_FUZZ_CASE_SECONDS") or 10)
HARD_CASE_SECONDS=120
GROWTH_LIMIT=256*1024
FAILURES_SHOWN=25
HANDLED=(ValueError,)
CANARY="LOYA_FUZZ_CANARY_7f3a9c"
KNOWN_CRASHES=set()
FUZZ_GROUPS=("test_flow_parsers_and_tool_integrations","test_host_command_output_readers","test_osint_quick_add_lines","test_profile_and_record_imports","test_report_import_files","test_scan_import_formats")
SCAN_FIXTURES={"scans/ffuf.json":"ffuf","scans/masscan.json":"masscan_json","scans/masscan.xml":"masscan_xml","scans/masscan_list.txt":"masscan_list","scans/nmap.xml":"nmap_xml","scans/nmap_grep.gnmap":"nmap_grep","scans/nmap_normal.txt":"nmap","scans/nuclei.jsonl":"nuclei","parsers/burp.xml":"burp","parsers/feroxbuster.json":"feroxbuster","parsers/feroxbuster.txt":"feroxbuster","parsers/gobuster_dir.txt":"gobuster","parsers/gobuster_dns.txt":"gobuster","parsers/gobuster_paths.txt":"gobuster","parsers/nikto.json":"nikto","parsers/nikto.xml":"nikto","parsers/nmap_nse.xml":"nmap_xml","parsers/openvas.xml":"openvas","parsers/sample.nessus":"nessus","parsers/sslscan.xml":"sslscan","parsers/testssl.json":"testssl","parsers/testssl_pretty.json":"testssl","parsers/zap.json":"zap","parsers/zap.xml":"zap","importers/amass.json":"amass","importers/amass_graph.txt":"amass","importers/crtsh.json":"crtsh","importers/dnsx.jsonl":"dnsx","importers/holehe.csv":"holehe","importers/httpx.jsonl":"httpx","importers/naabu.jsonl":"naabu","importers/nmap_rescan.xml":"nmap_xml","importers/nmap_rich.xml":"nmap_xml","importers/subfinder.jsonl":"subfinder","importers/subfinder.txt":"assetfinder","importers/theharvester.json":"theharvester","importers/osint/asnmap.jsonl":"asnmap","importers/osint/dnsrecon.json":"dnsrecon","importers/osint/exiftool.json":"exiftool","importers/osint/h8mail.csv":"h8mail","importers/osint/h8mail.json":"h8mail","importers/osint/holehe.txt":"holehe_text","importers/osint/maigret.json":"maigret","importers/osint/metagoofil.txt":"metagoofil","importers/osint/recon_ng.json":"recon_ng","importers/osint/sherlock.csv":"sherlock","importers/osint/sherlock.txt":"sherlock","importers/osint/spiderfoot.csv":"spiderfoot","importers/osint/spiderfoot.json":"spiderfoot","importers/osint/theharvester.txt":"theharvester_text","importers/osint/theharvester.xml":"theharvester_xml","importers/osint/theharvester_411.txt":"theharvester_text","importers/osint/whois.txt":"whois","importers/osint/aquatone/aquatone_session.json":"aquatone","importers/osint/gowitness/gowitness.jsonl":"gowitness","importers/osint/eyewitness/report.html":"eyewitness","importers/ad/bloodhound.zip":"bloodhound","importers/ad/bloodhound_users.json":"bloodhound","importers/ad/alice_tgt.kirbi":"kerberos","importers/ad/bob.ccache":"kerberos","importers/ad/svc_sql.keytab":"kerberos","importers/ad/metasploit.xml":"metasploit","importers/wide/prowler_ocsf.json":"prowler","importers/wide/scoutsuite_results_demo.js":"scoutsuite","importers/wide/mobsf_report.json":"mobsf","importers/wide/airodump-01.csv":"airodump","importers/wide/kismet.netxml":"kismet","importers/wide/kismet_devices.json":"kismet","importers/wide/demo.har":"har"}
SCAN_OPTIONS={"parsers/gobuster_paths.txt":{"url":"https://www.example.com/"},"importers/holehe.csv":{"email":"jane@example.com"}}
RECORDS_MAPPING={"Name":"host_name","IP":"ipv4_addresses","OS":"operating_system"}
INVALID_UTF8=(b"\xff",b"\xfe\xff",b"\xc3\x28",b"\xa0\xa1",b"\xe2\x28\xa1",b"\xed\xa0\x80",b"\xf0\x28\x8c\x28",b"\xf8\xa1\xa1\xa1\xa1",b"\xc0\xaf",b"\x80")
HUGE_NUMBERS=(b"9"*400,b"-"+b"9"*400,b"9"*5000,b"1e999999",b"-1e999999",b"NaN",b"Infinity",b"18446744073709551617",b"0x"+b"f"*64,b"-0",b"1."+b"0"*800+b"1",b"99999999999999999999999999999999.5")
EMPTY_INPUTS=(b"",b" ",b"\n\n\n",b"\xef\xbb\xbf",b"\xff\xfe",b"\x00",b"\x00"*64,b"{}",b"[]",b"null",b"<a/>",b"<?xml version=\"1.0\"?>",b"\"\"",b",,,\n,,,")
def read_fixture(relative):
    with open(os.path.join(FIXTURES,*relative.split("/")),"rb") as handle:return handle.read()
def mutate_cut(rng,data,corpus):return data[:rng.randrange(len(data)+1)]
def mutate_cut_middle(rng,data,corpus):
    if not data:return data
    start=rng.randrange(len(data));end=min(len(data),start+1+rng.randrange(max(1,len(data)//2)))
    return data[:start]+data[end:]
def mutate_repeat(rng,data,corpus):
    if not data:return data*2
    start=rng.randrange(len(data));chunk=data[start:start+1+rng.randrange(min(4096,len(data)-start))]
    times=max(2,min(rng.choice((2,10,1000,100000)),GROWTH_LIMIT//max(1,len(chunk))))
    where=rng.randrange(len(data)+1)
    return data[:where]+chunk*times+data[where:]
def mutate_flip(rng,data,corpus):
    if not data:return bytes([rng.randrange(256)])
    out=bytearray(data)
    for _ in range(1+rng.randrange(max(1,len(out)//40))):
        position=rng.randrange(len(out));out[position]^=1+rng.randrange(255)
    return bytes(out)
def mutate_invalid_utf8(rng,data,corpus):
    out=data
    for _ in range(1+rng.randrange(8)):
        where=rng.randrange(len(out)+1);out=out[:where]+rng.choice(INVALID_UTF8)+out[where:]
    return out
def mutate_huge_numbers(rng,data,corpus):
    replaced=re.sub(rb"\d+",lambda match:rng.choice(HUGE_NUMBERS) if rng.random()<0.4 else match.group(0),data)
    return replaced if replaced!=data else data+rng.choice(HUGE_NUMBERS)
def mutate_deep_json(rng,data,corpus):
    depth=rng.choice((2000,50000,200000))
    shape=rng.randrange(3)
    if shape==0:nested=b"["*depth+b"1"+b"]"*depth
    elif shape==1:nested=b"{\"a\":"*depth+b"1"+b"}"*depth
    else:nested=b"["*depth
    if not data or rng.random()<0.3:return nested
    where=rng.randrange(len(data)+1)
    return data[:where]+nested+data[where:]
def mutate_deep_xml(rng,data,corpus):
    depth=rng.choice((2000,50000,200000))
    nested=b"<a>"*depth+(b"</a>"*depth if rng.random()<0.7 else b"")
    match=re.search(rb"<[A-Za-z][^<>]*>",data)
    if match and rng.random()<0.8:return data[:match.end()]+nested+data[match.end():]
    return nested
def mutate_xml_entities(rng,data,corpus):
    canary=Path(corpus["canary"]).as_uri().encode("utf-8")
    laughs=b"<!ENTITY lol \"lol\">"+b"".join(b"<!ENTITY lol%d \"%s\">"%(level,(b"&lol%d;"%(level-1) if level>1 else b"&lol;")*10) for level in range(1,10))
    declarations=rng.choice((laughs,b"<!ENTITY xxe SYSTEM \""+canary+b"\">",b"<!ENTITY % remote SYSTEM \""+canary+b"\"> %remote;"))
    reference=b"&lol9;" if declarations is laughs else b"&xxe;"
    match=re.search(rb"<([A-Za-z][\w:.-]*)",data[data.find(b"?>")+2 if b"?>" in data else 0:])
    root=match.group(1) if match else b"nmaprun"
    body=re.sub(rb"(<[A-Za-z][^<>/]*>)",lambda found:found.group(1)+reference if rng.random()<0.2 else found.group(0),data,count=40)
    if not re.search(rb"<[A-Za-z]",data):body=b"<"+root+b">"+reference+b"</"+root+b">"
    body=re.sub(rb"<\?xml[^>]*\?>",b"",body,count=1)
    return b"<?xml version=\"1.0\"?><!DOCTYPE "+root+b" ["+declarations+b"]>"+body
def mutate_empty(rng,data,corpus):return rng.choice(EMPTY_INPUTS)
def mutate_binary(rng,data,corpus):
    head=rng.choice((b"",b"\x89PNG\r\n\x1a\n",b"PK\x03\x04",b"\x1f\x8b\x08",b"SQLite format 3\x00",b"%PDF-1.7\n"))
    return head+bytes(rng.randrange(256) for _ in range(rng.choice((16,512,8192))))
def mutate_splice(rng,data,corpus):
    other=corpus["all"][rng.randrange(len(corpus["all"]))]
    return data[:rng.randrange(len(data)+1)]+other[rng.randrange(len(other)+1):]
def mutate_line_endings(rng,data,corpus):
    choice=rng.randrange(3)
    if choice==0:return data.replace(b"\n",b"\r\n")
    if choice==1:return data.replace(b"\n",b"\r")
    return data.replace(b"\n",b"\x00\n")
MUTATIONS={"cut":mutate_cut,"cut_middle":mutate_cut_middle,"repeat":mutate_repeat,"flip":mutate_flip,"invalid_utf8":mutate_invalid_utf8,"huge_numbers":mutate_huge_numbers,"deep_json":mutate_deep_json,"deep_xml":mutate_deep_xml,"xml_entities":mutate_xml_entities,"empty":mutate_empty,"binary":mutate_binary,"splice":mutate_splice,"line_endings":mutate_line_endings}
def case_random(*parts):return random.Random(":".join(str(part) for part in (SEED,)+parts))
def recipe(target,fixture,mutation,round_number,extra=""):
    return "LOYA_FUZZ_SEED=%d LOYA_FUZZ_ONLY=%s:%s round %d target %s%s"%(SEED,fixture,mutation,round_number,target,(" "+extra) if extra else "")
def run_bounded(call):
    outcome={}
    def work():
        try:outcome["value"]=call()
        except BaseException as error:outcome["error"]=error
    worker=threading.Thread(target=work,daemon=True)
    started=time.perf_counter()
    faulthandler.dump_traceback_later(HARD_CASE_SECONDS,exit=True)
    try:
        worker.start();worker.join(CASE_SECONDS)
    finally:faulthandler.cancel_dump_traceback_later()
    return worker.is_alive(),time.perf_counter()-started,outcome
def crash_site(error):
    frames=[frame for frame in traceback.extract_tb(error.__traceback__) if os.path.normcase(os.path.abspath(frame.filename)).startswith(os.path.normcase(os.path.join(ROOT,"Cores"))+os.sep)]
    if not frames:return (type(error).__name__,"","")
    return (type(error).__name__,os.path.relpath(frames[-1].filename,ROOT).replace(os.sep,"/"),frames[-1].name)
def crash_line(error):
    frames=[frame for frame in traceback.extract_tb(error.__traceback__) if "Cores" in frame.filename]
    return "%s:%d"%(os.path.relpath(frames[-1].filename,ROOT).replace(os.sep,"/"),frames[-1].lineno) if frames else "outside Cores"
def json_problem(value):
    try:text=json.dumps(value)
    except (TypeError,ValueError,RecursionError) as error:return "the result is not JSON (%s: %s)"%(type(error).__name__,str(error)[:120])
    if CANARY in text:return "the result holds the content of a local file read through an XML external entity"
    return ""
class ImporterFuzzTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.iso=IsolatedData();cls.iso.start()
        cls.folder=tempfile.mkdtemp(prefix="loya_fuzz_")
        canary=os.path.join(cls.folder,"canary.txt")
        with open(canary,"w",encoding="utf-8") as handle:handle.write(CANARY)
        cls.corpus={"canary":canary,"all":[read_fixture(relative) for relative in SCAN_FIXTURES]}
        cls.integrations=[];cls.known_seen=set();cls.groups_run=set()
        for module_info in pkgutil.iter_modules(integration_package.__path__):
            spec=getattr(importlib.import_module(integration_package.__name__+"."+module_info.name),"INTEGRATION",None)
            if isinstance(spec,dict) and callable(spec.get("parse_output")):cls.integrations.append(spec)
    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.folder,ignore_errors=True)
        cls.iso.stop()
        if STRICT or SEED!=DEFAULT_SEED or ONLY or cls.groups_run!=set(FUZZ_GROUPS):return
        fixed=sorted(KNOWN_CRASHES-cls.known_seen)
        if fixed:raise AssertionError("These known crashes no longer happen with the default seed. Remove them from KNOWN_CRASHES so they stay fixed: %r"%fixed)
    def setUp(self):
        self.failures=[];self.cases=0;self.slowest=(0.0,"")
    def cases_for(self,fixture,data):
        for round_number in range(ROUNDS):
            for name,mutation in MUTATIONS.items():
                if ONLY and ONLY!=fixture+":"+name:continue
                rng=case_random(fixture,name,round_number)
                yield name,round_number,rng,mutation(rng,data,self.corpus)
    def check(self,target,fixture,mutation,round_number,call,extra=""):
        self.cases+=1
        hung,elapsed,outcome=run_bounded(call)
        where=recipe(target,fixture,mutation,round_number,extra)
        if elapsed>self.slowest[0]:self.slowest=(elapsed,where)
        if hung:
            self.failures.append("hang: no answer in %.0f s: %s"%(CASE_SECONDS,where))
            self.fail("A parser did not return, so the rest of this group cannot run safely.\n"+"\n".join(self.failures[:FAILURES_SHOWN]))
        error=outcome.get("error")
        if error is not None:
            if not isinstance(error,HANDLED):
                site=crash_site(error)
                if site in KNOWN_CRASHES and not STRICT:type(self).known_seen.add(site)
                else:self.failures.append("crash: %s: %s at %s: %s"%(type(error).__name__,str(error)[:160],crash_line(error),where))
            elif not str(error).strip():self.failures.append("an error without a message (%s): %s"%(type(error).__name__,where))
            return None
        problem=json_problem(outcome.get("value"))
        if problem:self.failures.append(problem+": "+where)
        return outcome.get("value")
    def finish(self):
        type(self).groups_run.add(self._testMethodName)
        self.assertGreater(self.cases,0)
        self.assertEqual([],self.failures[:FAILURES_SHOWN],"%d of %d fuzz cases failed (slowest case %.2f s: %s)"%(len(self.failures),self.cases,self.slowest[0],self.slowest[1]))
    def test_scan_import_formats(self):
        for fixture,fmt in SCAN_FIXTURES.items():
            options=SCAN_OPTIONS.get(fixture)
            for name,round_number,rng,data in self.cases_for(fixture,read_fixture(fixture)):
                text=scan_import.decode_import(data)
                parsed=self.check("scan_import.parse",fixture,name,round_number,lambda:scan_import.parse(text,fmt,options),fmt)
                if parsed is not None:self.check("scan_import.profile_batch",fixture,name,round_number,lambda:scan_import.profile_batch(parsed,None,fixture))
                self.check("scan_import.parse",fixture,name,round_number,lambda:scan_import.parse(text,"auto",options),"auto")
                other=rng.choice(scan_import.FORMATS)
                self.check("scan_import.parse",fixture,name,round_number,lambda:scan_import.parse(text,other,options),other)
        self.finish()
    def test_flow_parsers_and_tool_integrations(self):
        for fixture,fmt in SCAN_FIXTURES.items():
            specs=[spec for spec in self.integrations if fmt in spec.get("formats",())]
            for name,round_number,rng,data in self.cases_for(fixture,read_fixture(fixture)):
                text=scan_import.decode_text(data)
                self.check("flow_nodes.parse_tool_output",fixture,name,round_number,lambda:flow_nodes.parse_tool_output(text))
                if fmt.startswith("nmap"):self.check("flow_nodes.parse_scan",fixture,name,round_number,lambda:flow_nodes.parse_scan(text))
                tool=rng.choice(sorted(flow_rules.PARSERS))
                self.check("flow_rules.parse_tool_output",fixture,name,round_number,lambda:flow_rules.parse_tool_output(tool,text),tool)
                for spec in specs:
                    hook=spec["parse_output"]
                    call=(lambda:hook(text,{},dict(SCAN_OPTIONS.get(fixture) or {}))) if tool_registry._takes_options(hook) else (lambda:hook(text,{}))
                    self.check("integration "+spec["key"],fixture,name,round_number,call)
        self.finish()
    def test_report_import_files(self):
        for fixture,suffix in (("fuzz/findings.csv",".csv"),("fuzz/report.json",".json")):
            for name,round_number,rng,data in self.cases_for(fixture,read_fixture(fixture)):
                path=os.path.join(self.folder,"case"+suffix)
                with open(path,"wb") as handle:handle.write(data)
                self.check("report_import.sniff",fixture,name,round_number,lambda:report_import.sniff(path))
                if suffix==".csv":self.check("report_import.parse_findings_csv",fixture,name,round_number,lambda:report_import.parse_findings_csv(path,"case.csv"))
                else:self.check("report_import.unpack_reports",fixture,name,round_number,lambda:[report_import.classify(document) for document in [report_import._read_json(path)]]+list(report_import.unpack_reports(report_import._read_json(path))))
        self.finish()
    def test_profile_and_record_imports(self):
        for fixture,is_csv in (("fuzz/profiles.json",False),("fuzz/profiles.csv",True)):
            for name,round_number,rng,data in self.cases_for(fixture,read_fixture(fixture)):
                text=data.decode("utf-8-sig","replace")
                self.check("profiles.transfer.parse_text",fixture,name,round_number,lambda:transfer.parse_text(text,is_csv))
        fixture="importers/records.csv"
        for name,round_number,rng,data in self.cases_for(fixture,read_fixture(fixture)):
            text=data.decode("utf-8-sig","replace")
            self.check("csv_records.columns",fixture,name,round_number,lambda:csv_records.columns(text))
            self.check("csv_records.records",fixture,name,round_number,lambda:csv_records.records(text,RECORDS_MAPPING,"hosts"))
        self.finish()
    def test_osint_quick_add_lines(self):
        fixture="fuzz/quick.txt"
        for name,round_number,rng,data in self.cases_for(fixture,read_fixture(fixture)):
            text=data.decode("utf-8","replace")
            for line in text.split("\n")[:50]+[text]:self.check("osint.quick.parse",fixture,name,round_number,lambda:quick.parse(line))
        self.finish()
    def test_host_command_output_readers(self):
        readers=(("fuzz/ss.txt",report_autogen.parse_ss),("fuzz/ss.txt",report_autogen.parse_listeners),("fuzz/netstat.txt",report_autogen.parse_netstat),("fuzz/netstat.txt",report_autogen.parse_listeners),("scans/nmap_normal.txt",report_autogen.parse_nmap),("fuzz/tools_detect.txt",tool_detect.parse_output))
        for fixture,reader in readers:
            for name,round_number,rng,data in self.cases_for(fixture,read_fixture(fixture)):
                text=data.decode("utf-8","replace")
                self.check(reader.__module__.rsplit(".",1)[-1]+"."+reader.__name__,fixture,name,round_number,lambda:reader(text))
        self.finish()
    def test_mutations_are_seeded_and_change_the_input(self):
        data=read_fixture("scans/nmap.xml")
        for name,mutation in MUTATIONS.items():
            first=mutation(case_random("check",name),data,self.corpus)
            self.assertEqual(first,mutation(case_random("check",name),data,self.corpus),name)
            self.assertIsInstance(first,bytes,name)
        self.assertTrue(any(mutation(case_random("check",name),data,self.corpus)!=data for name,mutation in MUTATIONS.items()))
    def test_the_harness_reports_crashes_hangs_and_leaks(self):
        self.check("demo","none","none",0,lambda:int("x"))
        self.assertEqual([],self.failures)
        self.check("demo","none","none",0,lambda:{}["missing"])
        self.assertIn("crash: KeyError",self.failures[-1])
        self.check("demo","none","none",0,lambda:{"value":b"raw"})
        self.assertIn("not JSON",self.failures[-1])
        self.check("demo","none","none",0,lambda:{"value":CANARY})
        self.assertIn("external entity",self.failures[-1])
        self.assertIn("LOYA_FUZZ_SEED=%d"%SEED,self.failures[-1])
        saved=sys.modules[__name__].CASE_SECONDS
        sys.modules[__name__].CASE_SECONDS=0.2
        release=threading.Event()
        try:
            with self.assertRaises(AssertionError):self.check("demo","none","none",0,lambda:release.wait(5))
        finally:
            release.set();sys.modules[__name__].CASE_SECONDS=saved
        self.assertIn("hang",self.failures[-1])
if __name__=="__main__":unittest.main()
