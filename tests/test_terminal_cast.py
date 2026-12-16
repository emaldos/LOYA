import os,sqlite3,sys,time,unittest
from datetime import date,timedelta
from unittest import mock
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData
from Cores import common_db
from Cores.Bridge import api as bridge_api
from Cores.Services import security_service as security
from Cores.Services import targets_service
from Cores.Services import terminal_cast as cast
from Cores.Services import terminal_service as terminal
from Cores.Services.osint import policy
from Cores.Services.profiles import import_log
from Cores.Services.projects import store as projects_store
from Cores.Services.scope import store as scope_store
NMAP_SCREEN="""Starting Nmap 7.94 ( https://nmap.org ) at 2026-12-17 01:00 +04
Nmap scan report for 10.0.0.5
Host is up (0.0010s latency).
PORT   STATE SERVICE VERSION
22/tcp open  ssh     OpenSSH 9.2
80/tcp open  http    nginx 1.24
Nmap done: 1 IP address (1 host up) scanned in 31.10 seconds
"""
NMAP_TWO_HOSTS=NMAP_SCREEN.replace("Nmap done","Nmap scan report for 192.168.9.9\nHost is up (0.0010s latency).\nPORT   STATE SERVICE VERSION\n25/tcp open  smtp    Postfix\nNmap done")
NMAP_XML="""<?xml version="1.0"?>
<nmaprun scanner="nmap" args="nmap -oX out.xml 10.0.0.5" start="1" version="7.94">
<host><status state="up"/><address addr="10.0.0.5" addrtype="ipv4"/>
<ports><port protocol="tcp" portid="8443"><state state="open"/><service name="https" product="nginx" version="1.24"/></port></ports>
</host>
</nmaprun>
"""
def future(days):return (date.today()+timedelta(days=days)).isoformat()
class CastCase(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        con=sqlite3.connect(common_db.db_path());common_db.ensure_schema(con);con.close()
        patch=mock.patch.object(common_db,"encryption_configured",lambda:False);patch.start();self.addCleanup(patch.stop)
        ok,message,row=targets_service.Store().create_profile_target("Example Corp","organization")
        self.assertTrue(ok,message)
        self.target_id=row["id"];self.workspace=targets_service.Store().profile_id
        self.project=projects_store.create({"name":"Atlas","end_date":future(60)})
        self.folder=os.path.join(self.dir,"jobs");os.makedirs(self.folder)
        self.counter=0
        with cast._done_lock:cast._done.clear()
    def tearDown(self):
        common_db.set_locked(False)
        self.iso.stop()
    def authorize(self):policy.authorize(self.workspace,self.target_id,self.project["uid"],"SOW-2026-014",future(30))
    def job(self,command,bound=True,exit_code=0,state="",project_uid=""):
        self.counter+=1
        key="job%d"%self.counter
        binding={"project_uid":project_uid,"target_id":self.target_id if bound else "","target_name":"Example Corp" if bound else ""}
        with mock.patch.object(terminal,"session_binding",lambda session_id:binding),mock.patch.object(terminal,"_note_job_folder",lambda session_id:None):terminal.start_job(key,"s1",command)
        terminal.finish_job(key,exit_code,self.folder,10,state)
        return key
    def profile(self):return targets_service.Store().get_target(self.target_id)["profile"]
    def ports(self):return self.profile()["ports"]
    def audit(self,event):return [entry for entry in security.list_audit_events(500) if entry.get("event")==event]
class ParsingTests(unittest.TestCase):
    def test_known_tool_is_found_behind_wrappers_and_pipes(self):
        self.assertEqual("nmap",cast.tool_of("sudo nmap -sV 10.0.0.5"))
        self.assertEqual("nmap",cast.tool_of("C:\\Tools\\nmap.exe -p 1 x"))
        self.assertEqual("httpx",cast.tool_of("cat hosts.txt | httpx -json -o h.json"))
        self.assertEqual("nuclei",cast.tool_of("HTTP_PROXY=http://127.0.0.1:8080 proxychains4 -q nuclei -l urls.txt"))
        self.assertEqual("",cast.tool_of("cd scans && ls"))
        self.assertEqual("",cast.tool_of("nmap a; masscan b"))
        self.assertEqual("",cast.tool_of("echo nmap"))
    def test_output_files_come_from_the_known_flags_only(self):
        self.assertEqual(["scans/all.xml","scans/all.gnmap","my g.gnmap","scans/all.nmap","x.txt"],cast.output_files('sudo nmap -sV -oA scans/all -oG "my g.gnmap" 10.0.0.1 > x.txt'))
        self.assertEqual(["h.json"],cast.output_files("cat a | httpx -json -o h.json"))
        self.assertEqual(["n.json"],cast.output_files("nuclei -l x -je=n.json; echo hi"))
        self.assertEqual(["m.json"],cast.output_files("masscan -p1-100 10.0.0.0/24 -oJ m.json"))
        self.assertEqual([],cast.output_files("nmap -iL hosts.txt --script-args userdb=users.txt 10.0.0.1"))
        self.assertEqual([],cast.output_files("nmap -oX /home/kali/.ssh/id_rsa 10.0.0.1"))
        self.assertEqual([],cast.output_files("cat secret.json | grep -o x.json"))
    def test_paths_stay_inside_the_job_folder_unless_absolute(self):
        folder=os.path.realpath(os.path.dirname(os.path.abspath(__file__)))
        self.assertEqual(os.path.join(folder,"out.xml"),cast.resolve("out.xml",folder))
        self.assertIsNone(cast.resolve(os.path.join("..","out.xml"),folder))
        self.assertIsNone(cast.resolve("out.xml",""))
        self.assertIsNone(cast.resolve("id_rsa",folder))
        self.assertIsNone(cast.resolve("notes.md",folder))
        absolute=os.path.join(folder,"deep","scan.json")
        self.assertEqual(absolute,cast.resolve(absolute,"C:\\other" if os.name=="nt" else "/other"))
    @unittest.skipUnless(os.name=="nt","WSL paths are mapped on Windows only")
    def test_wsl_paths_map_to_the_distro_share(self):
        self.assertEqual("\\\\wsl.localhost\\kali-linux\\home\\k\\a\\b.json",cast.resolve("a/b.json","/home/k","wsl:kali-linux"))
        self.assertEqual("C:\\x\\b.json",cast.resolve("/mnt/c/x/b.json","/home/k","wsl:kali-linux"))
        self.assertIsNone(cast.resolve("../b.json","/home/k","wsl:kali-linux"))
        self.assertIsNone(cast.resolve("~/b.json","/home/k","wsl:kali-linux"))
        self.assertIsNone(cast.resolve("b.json","/home/k","wsl:bad name"))
    def test_summary_text_reads_like_the_chip(self):
        self.assertEqual("12 ports added, review",cast.summary_text({"ports_new":12},0,True))
        self.assertEqual("1 port added, 2 ports updated, 3 held",cast.summary_text({"ports_new":1,"ports_updated":2},3,False))
        self.assertEqual("nothing new",cast.summary_text({},0,True))
        self.assertEqual("1 value added, 2 out of scope left out",cast.summary_text({"values_new":1},0,False,2))
class FileRuleTests(CastCase):
    def write(self,name,text,folder=None):
        path=os.path.join(folder or self.folder,name)
        with open(path,"w",encoding="utf-8") as handle:handle.write(text)
        return path
    def test_fresh_result_file_is_read_and_stale_large_or_linked_ones_are_not(self):
        path=self.write("out.xml",NMAP_XML)
        self.assertIn("<nmaprun",cast.read_result(path,time.time()))
        self.assertIsNone(cast.read_result(path,time.time()+3600))
        self.assertIsNone(cast.read_result(os.path.join(self.folder,"missing.xml"),None))
        self.assertIsNone(cast.read_result(self.folder,None))
        empty=self.write("empty.xml","")
        self.assertIsNone(cast.read_result(empty,None))
        with mock.patch.object(cast,"FILE_MAX",20):self.assertIsNone(cast.read_result(path,None))
        binary=os.path.join(self.folder,"blob.json")
        with open(binary,"wb") as handle:handle.write(b"{\x00\x00\x01")
        self.assertIsNone(cast.read_result(binary,None))
        link=os.path.join(self.folder,"link.xml")
        try:os.symlink(path,link)
        except (OSError,NotImplementedError,AttributeError):return
        self.assertIsNone(cast.read_result(link,None))
    def test_a_file_that_is_not_output_of_the_tool_is_not_used(self):
        self.write("out.json",'{"password":"hunter2"}')
        parsed,text,source=cast.collect("nmap -oX out.json 10.0.0.5","nmap",NMAP_SCREEN,self.folder)
        self.assertEqual("screen",source["kind"])
        self.assertNotIn("hunter2",text)
    def test_the_file_wins_over_the_screen_text(self):
        self.authorize()
        self.write("out.xml",NMAP_XML)
        result=cast.cast_job(self.job("nmap -sV -oX out.xml 10.0.0.5"),NMAP_SCREEN,self.folder)
        self.assertTrue(result["cast"],result)
        self.assertEqual({"kind":"file","name":"out.xml"},result["source"])
        self.assertEqual(["8443"],[str(port["port"]) for port in self.ports()])
    def test_a_file_outside_the_folder_by_a_relative_path_falls_back_to_the_screen(self):
        self.authorize()
        outside=os.path.join(self.dir,"elsewhere");os.makedirs(outside)
        self.write("out.xml",NMAP_XML,outside)
        result=cast.cast_job(self.job("nmap -sV -oX ../elsewhere/out.xml 10.0.0.5"),NMAP_SCREEN,self.folder)
        self.assertEqual("screen",result["source"]["kind"])
        self.assertEqual(["22","80"],sorted(str(port["port"]) for port in self.ports()))
    def test_an_absolute_path_named_in_the_command_is_read(self):
        self.authorize()
        outside=os.path.join(self.dir,"elsewhere");os.makedirs(outside)
        path=self.write("out.xml",NMAP_XML,outside)
        result=cast.cast_job(self.job('nmap -sV -oX "%s" 10.0.0.5'%path),"",self.folder)
        self.assertEqual("file",result["source"]["kind"])
class CastTests(CastCase):
    def test_review_is_the_default_and_lands_unchecked_with_undo(self):
        self.authorize()
        self.assertEqual("review",cast.get_settings()["modes"]["nmap"])
        key=self.job("sudo nmap -sV 10.0.0.5")
        result=cast.cast_job(key,NMAP_SCREEN,self.folder)
        self.assertTrue(result["cast"],result)
        self.assertEqual(("nmap","review",self.target_id,"Example Corp",True),(result["tool"],result["mode"],result["target_id"],result["target_name"],result["unchecked"]))
        self.assertEqual("2 ports added, 1 record added, review" if result["counts"]["records_new"] else "2 ports added, review",result["text"])
        self.assertEqual(["22","80"],sorted(str(port["port"]) for port in self.ports()))
        meta=self.profile()["imports"][-1]
        self.assertEqual((result["import_id"],"operator"),(meta["id"],meta["by"]))
        self.assertTrue(meta["label"].startswith("Live cast: Nmap"))
        hosts=self.profile()["records"].get("hosts") or []
        self.assertTrue(hosts and all(record.get("unchecked") for record in hosts))
        self.assertTrue(any("review into profile" in entry["detail"] for entry in self.audit("terminal_cast")))
        self.assertEqual("already",cast.cast_job(key,NMAP_SCREEN,self.folder)["reason"])
        ok,message,undone=targets_service.Store().mutate(self.target_id,lambda work:import_log.undo(work,result["import_id"]))
        self.assertTrue(ok,message)
        self.assertEqual([],self.ports())
    def test_apply_commits_scan_results_as_checked(self):
        self.authorize()
        self.assertEqual("apply",cast.set_mode("nmap","apply")["modes"]["nmap"])
        result=cast.cast_job(self.job("nmap -sV 10.0.0.5"),NMAP_SCREEN,self.folder)
        self.assertTrue(result["cast"],result)
        self.assertFalse(result["unchecked"])
        self.assertNotIn("review",result["text"])
        self.assertFalse(any(record.get("unchecked") for record in self.profile()["records"].get("hosts") or []))
    def test_off_does_nothing(self):
        self.authorize()
        cast.set_mode("nmap","off")
        result=cast.cast_job(self.job("nmap -sV 10.0.0.5"),NMAP_SCREEN,self.folder)
        self.assertEqual((False,"off"),(result["cast"],result["reason"]))
        self.assertEqual([],self.ports())
    def test_a_tab_without_a_profile_never_casts(self):
        self.authorize()
        ok,message,row=targets_service.Store().create_profile_target("Live one","organization")
        result=cast.cast_job(self.job("nmap -sV 10.0.0.5",bound=False),NMAP_SCREEN,self.folder)
        self.assertEqual((False,"no_profile"),(result["cast"],result["reason"]))
        self.assertEqual([],self.ports())
    def test_a_project_tab_without_a_target_uses_the_live_target_of_that_project_only(self):
        from Cores.Services.projects import binding
        self.authorize()
        targets_service.Store().set_live_target(self.target_id)
        uid=self.project["uid"]
        linked={"state":"ok","project":{"uid":uid},"target":None,"targets":[{"target_id":self.target_id,"name":"Example Corp"}],"report":None}
        with mock.patch.object(binding,"binding_state",lambda project_uid,target_id="":dict(linked,targets=[{"target_id":"other","name":"Other"}])):
            self.assertEqual("no_profile",cast.cast_job(self.job("nmap -sV 10.0.0.5",bound=False,project_uid=uid),NMAP_SCREEN,self.folder)["reason"])
        with mock.patch.object(binding,"binding_state",lambda project_uid,target_id="":dict(linked,state="archived")):
            self.assertEqual("no_profile",cast.cast_job(self.job("nmap -sV 10.0.0.5",bound=False,project_uid=uid),NMAP_SCREEN,self.folder)["reason"])
        self.assertEqual([],self.ports())
        with mock.patch.object(binding,"binding_state",lambda project_uid,target_id="":linked):
            result=cast.cast_job(self.job("nmap -sV 10.0.0.5",bound=False,project_uid=uid),NMAP_SCREEN,self.folder)
        self.assertTrue(result["cast"],result)
        self.assertEqual(self.target_id,result["target_id"])
    def test_missing_authorization_blocks_the_cast_and_is_audited(self):
        key=self.job("nmap -sV 10.0.0.5")
        result=cast.cast_job(key,NMAP_SCREEN,self.folder)
        self.assertEqual((False,"blocked"),(result["cast"],result["reason"]))
        self.assertIn("authoriz",result["message"].lower())
        self.assertEqual([],self.ports())
        self.assertTrue(any(not entry["success"] for entry in self.audit("terminal_cast")))
        self.authorize()
        self.assertTrue(cast.cast_job(key,NMAP_SCREEN,self.folder)["cast"])
    def test_only_finished_jobs_of_known_tools_cast(self):
        self.authorize()
        self.assertEqual("not_done",cast.cast_job(self.job("nmap -sV 10.0.0.5",exit_code=1),NMAP_SCREEN,self.folder)["reason"])
        self.assertEqual("not_done",cast.cast_job(self.job("nmap -sV 10.0.0.5",exit_code=130,state="killed"),NMAP_SCREEN,self.folder)["reason"])
        self.assertEqual("unknown_tool",cast.cast_job(self.job("cat scan.txt"),NMAP_SCREEN,self.folder)["reason"])
        self.assertEqual("no_results",cast.cast_job(self.job("nmap -sV 10.0.0.5"),"nmap: command not found",self.folder)["reason"])
        self.assertEqual("no_results",cast.cast_job(self.job("nuclei -u http://10.0.0.5"),NMAP_SCREEN,self.folder)["reason"])
        self.assertEqual("no_job",cast.cast_job("nope",NMAP_SCREEN,self.folder)["reason"])
        self.assertEqual([],self.ports())
    def test_hosts_outside_the_project_scope_are_left_out(self):
        self.authorize()
        scope_store.set_rules("project",self.project["uid"],[{"mode":"include","type":"cidr","value":"10.0.0.0/24","note":""}])
        result=cast.cast_job(self.job("nmap -sV 10.0.0.5 192.168.9.9",project_uid=self.project["uid"]),NMAP_TWO_HOSTS,self.folder)
        self.assertTrue(result["cast"],result)
        self.assertEqual(1,result["skipped_scope"])
        self.assertIn("1 out of scope left out",result["text"])
        self.assertEqual(["22","80"],sorted(str(port["port"]) for port in self.ports()))
    def test_modes_are_validated_and_kept(self):
        with self.assertRaises(ValueError):cast.set_mode("nmap","always")
        with self.assertRaises(ValueError):cast.set_mode("sqlmap","apply")
        cast.set_mode("ffuf","off")
        settings=cast.get_settings()
        self.assertEqual(("off","review"),(settings["modes"]["ffuf"],settings["modes"]["nmap"]))
        self.assertEqual(sorted(cast.TOOLS),sorted(tool["id"] for tool in settings["tools"]))
        self.assertEqual(["off","review","apply"],[choice["id"] for choice in settings["choices"]])
class BridgeTests(CastCase):
    def test_bridge_methods_exist_and_are_refused_while_locked(self):
        bridge=bridge_api.Api()
        self.assertEqual("review",bridge.terminal.cast_settings()["modes"]["nmap"])
        self.assertEqual("no_job",bridge.terminal.cast_job("nope","text")["reason"])
        self.assertTrue(bridge.terminal.cast_undone("job1",self.target_id,"i1")["undone"])
        self.assertTrue(self.audit("terminal_cast_undo"))
        common_db.set_locked(True)
        for name,arguments in (("cast_settings",()),("cast_set_mode",("nmap","off")),("cast_job",("job1",)),("cast_undone",("job1","t","i")),("job_done_notify",("job1",)),("done_notify_settings",()),("done_notify_save",({},)),("session_tag",("s1","client"))):
            with self.subTest(method=name):
                with self.assertRaises(ValueError) as error:getattr(bridge.terminal,name)(*arguments)
                self.assertIn("locked",str(error.exception))
if __name__=="__main__":unittest.main()
