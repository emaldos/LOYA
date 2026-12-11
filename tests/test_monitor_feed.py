import json,os,shutil,subprocess,sys,unittest
from unittest import mock
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _osint_fixture import OsintCase
from Cores import common_db
from Cores.Services import flow_store,monitor_feed,run_schedules,targets_service
from Cores.Services.osint import actions,model
from Cores.Services.projects import store as projects_store
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILES=("Cores/Services/monitor_feed.py","Cores/Bridge/monitor_api.py","Cores/Bridge/mcp_monitor_tools.py","UI/js/components/monitor-feed-core.js","UI/js/components/monitor-feed.js","UI/css/monitor-feed.css","tests/test_monitor_feed.py","tests/js/monitor_feed.js")
PERSONAL=("jane.doe@example.com","Jane Doe","jdoe","bob.smith@example.com")
class MonitorFeedCase(OsintCase):
    def setUp(self):
        super().setUp()
        monitor_feed.forget_summary()
        projects_store.link(self.project["id"],[{"kind":"target","ref":self.target_id}],"user")
    def add(self,*lines):
        for line in lines:self.assertTrue(actions.quick_add(self.store(),self.target_id,line)["saved"],line)
    def add_run(self,run_id,parsed,project_uid="",target_id=None,mode="run",started="2026-12-09T10:00:00+00:00",node="n1"):
        status={"run_id":run_id,"name":"Recon watch","mode":mode,"state":"done","target_id":self.target_id if target_id is None else target_id,"project_uid":project_uid,"node_titles":{node:"Compare subdomains"},"nodes":{node:{"state":"done","ended_at":started,"output":{"parsed":parsed}}}}
        con=flow_store._con()
        try:
            con.execute("INSERT INTO ChainRuns(run_id,playbook_id,chain_name,mode,state,source,target,started_at,ended_at,data) VALUES(?,?,?,?,?,?,?,?,?,?)",(run_id,None,"Recon watch",mode,"done","manual","Example Corp",started,started,json.dumps(status,ensure_ascii=False,separators=(",",":"))))
            con.commit()
        finally:con.close()
    def add_schedule(self,summary,project_uid="",ended="2026-12-08T06:00:00+00:00"):
        stamp="2026-12-01T00:00:00+00:00"
        with run_schedules.connection() as con:
            cur=con.execute("INSERT INTO RunSchedules(uid,name,kind,chain_id,command_id,project_uid,workspace_id,target_ids,spec,enabled,approval,state,last_run_at,next_run_at,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",("rs_"+os.urandom(6).hex(),"Nightly ports","command",None,None,project_uid,self.workspace_id,json.dumps([self.target_id]),"{}",1,"{}","ok","","",stamp,stamp))
            schedule_id=int(cur.lastrowid)
        run_schedules.add_log(schedule_id,ended,"done","done",summary,ended,ended,"job1")
        return schedule_id
    def add_ports(self,*ports):
        from Cores.Services.profiles import model as profile_model
        ok,message,_result=self.store().mutate(self.target_id,lambda work:profile_model.merge_ports(work,[{"port":port,"protocol":"tcp","status":"open","host_address":"203.0.113.9","service":service} for port,service in ports],"nmap"),"nmap")
        self.assertTrue(ok,message)
    def diff(self,added=(),removed=(),changes=(),compare="lines",first=False):return {"changed":bool(added or removed or changes),"added":list(added),"removed":list(removed),"changes":list(changes),"unchanged":0,"count":len(added)+len(removed)+len(changes),"summary":"x","compare":compare,"first_run":first}
class FeedSourcesTest(MonitorFeedCase):
    def test_osint_history_becomes_masked_items_with_a_severity(self):
        self.add("domain example.com","email jane.doe@example.com",'person "Jane Doe"',"account github:jdoe","host 203.0.113.9")
        feed=monitor_feed.feed(None,None)
        kinds={item["kind"]:item for item in feed["items"]}
        self.assertEqual({"domain","email","person","account","host"},set(kinds))
        self.assertEqual("j***@example.com",kinds["email"]["label"])
        self.assertEqual("J. D.",kinds["person"]["label"])
        self.assertEqual("j*** on GitHub",kinds["account"]["label"])
        self.assertEqual("example.com",kinds["domain"]["label"])
        self.assertTrue(kinds["email"]["masked"] and kinds["person"]["masked"] and not kinds["domain"]["masked"])
        self.assertEqual({"medium"},{item["severity"] for item in feed["items"]})
        self.assertEqual({"added"},{item["change"] for item in feed["items"]})
        self.assertEqual("Example Corp",kinds["domain"]["target_name"])
        text=json.dumps(feed)
        for value in PERSONAL:self.assertNotIn(value,text)
        self.assertTrue(feed["masked"])
        self.assertEqual(5,feed["total"])
        self.assertEqual(5,feed["counts"]["source"]["osint"])
    def test_a_removed_value_is_low_and_a_changed_one_keeps_both_sides_masked(self):
        from Cores.Services.osint import history
        with model.connection() as con:
            history.record(self.workspace_id,self.target_id,[{"ref":"val:network.subdomains:v_000000000001","path":"network.subdomains","change":"removed","old_value":"old.example.com","new_value":""},{"ref":"val:network.subdomains:v_000000000002","path":"network.subdomains","change":"stale","old_value":"gone.example.com","new_value":""},{"ref":"rec:employees:r_000000000001","path":"employees.work_emails","change":"changed","old_value":"bob.smith@example.com","new_value":"jane.doe@example.com"},{"ref":"rec:breaches:r_000000000001","path":"breaches","change":"added","old_value":"","new_value":"Example2024"}],"theharvester","imp1","import",con)
        items=monitor_feed.feed(None,None)["items"]
        by_label={item["label"]:item for item in items}
        self.assertEqual(("subdomain","removed","low"),tuple(by_label["old.example.com"][key] for key in ("kind","change","severity")))
        self.assertEqual("removed",by_label["gone.example.com"]["change"])
        self.assertIn("no longer seen",by_label["gone.example.com"]["detail"])
        changed=by_label["j***@example.com"]
        self.assertEqual(("email","changed","low","b***@example.com"),(changed["kind"],changed["change"],changed["severity"],changed["old_value"]))
        self.assertEqual(("leak","added","high"),tuple(by_label["Example2024"][key] for key in ("kind","change","severity")))
        self.assertEqual("theharvester",by_label["Example2024"]["origin"])
    def test_chain_diff_results_of_real_runs_are_read_and_first_runs_are_not(self):
        self.add_run("run_a",self.diff(["new.example.com","203.0.113.50:8443/tcp","contact bob.smith@example.com"],["old.example.com"]),self.project["uid"])
        self.add_run("run_b",self.diff(["baseline.example.com"],first=True),self.project["uid"],started="2026-12-09T11:00:00+00:00")
        self.add_run("run_c",self.diff(["dry.example.com"]),self.project["uid"],mode="dry",started="2026-12-09T12:00:00+00:00")
        items=[item for item in monitor_feed.feed(None,{"sources":["chain"]})["items"]]
        labels={item["label"]:item for item in items}
        self.assertEqual({"new.example.com","203.0.113.50:8443/tcp","contact b***@example.com","old.example.com"},set(labels))
        self.assertEqual(("subdomain","added","medium"),tuple(labels["new.example.com"][key] for key in ("kind","change","severity")))
        self.assertEqual(("port","added","high"),tuple(labels["203.0.113.50:8443/tcp"][key] for key in ("kind","change","severity")))
        self.assertEqual(("removed","low"),(labels["old.example.com"]["change"],labels["old.example.com"]["severity"]))
        self.assertTrue(labels["contact b***@example.com"]["masked"])
        self.assertEqual(("Recon watch","Compare subdomains","run_a"),(labels["new.example.com"]["origin"],labels["new.example.com"]["detail"],labels["new.example.com"]["ref"]))
    def test_entity_and_field_diffs_map_to_kinds_and_mask_people(self):
        entities=self.diff([{"type":"employee","key":"employee:jane doe","label":"Jane Doe"},{"type":"subdomain","key":"subdomain:vpn.example.com","label":"vpn.example.com"},{"type":"port","key":"port:203.0.113.9:22/tcp","label":"203.0.113.9:22/tcp"}],[{"type":"account","key":"account:jdoe","label":"jdoe"}],compare="entities")
        self.add_run("run_e",entities)
        fields=self.diff([{"field":"X-Powered-By","value":"PHP/8.3"}],[],[{"field":"Server","before":"nginx/1.24","after":"nginx/1.27"}],compare="fields")
        self.add_run("run_f",fields,started="2026-12-09T13:00:00+00:00",node="n2")
        items=monitor_feed.feed(None,{"sources":"chain"})["items"]
        found={(item["kind"],item["change"]):item for item in items}
        self.assertEqual("J. D.",found[("person","added")]["label"])
        self.assertEqual("j***",found[("account","removed")]["label"])
        self.assertEqual("high",found[("port","added")]["severity"])
        self.assertEqual("vpn.example.com",found[("subdomain","added")]["label"])
        header=found[("header","changed")]
        self.assertEqual(("Server","nginx/1.24","nginx/1.27","medium"),(header["label"],header["old_value"],header["new_value"],header["severity"]))
        self.assertEqual("X-Powered-By: PHP/8.3",found[("header","added")]["label"])
        text=json.dumps(items)
        for value in ("Jane Doe","jdoe"):self.assertNotIn(value,text)
    def test_schedule_summaries_give_port_lines_and_entity_counts(self):
        self.add_schedule({"trigger":"schedule","diff":[{"new":1,"closed":1,"changed":1,"lines":["+ 203.0.113.9 8080/tcp http","- 203.0.113.9 21/tcp ftp","~ 203.0.113.9 22/tcp OpenSSH 8 -> OpenSSH 9"],"target_id":self.target_id,"name":"Example Corp"}],"entity_diff":[{"new":{"subdomain":3},"removed":{"account":1},"changed":{},"total":4,"target_id":self.target_id,"name":"Example Corp"}]},self.project["uid"])
        items=monitor_feed.feed(None,{"sources":["schedule"]})["items"]
        labels={item["label"]:item for item in items}
        self.assertEqual(("port","added","high"),tuple(labels["203.0.113.9 8080/tcp http"][key] for key in ("kind","change","severity")))
        self.assertEqual(("removed","low"),(labels["203.0.113.9 21/tcp ftp"]["change"],labels["203.0.113.9 21/tcp ftp"]["severity"]))
        changed=labels["203.0.113.9 22/tcp OpenSSH 8"]
        self.assertEqual(("changed","OpenSSH 9","medium"),(changed["change"],changed["new_value"],changed["severity"]))
        self.assertEqual((3,"subdomain","medium"),(labels["3 new subdomain items"]["count"],labels["3 new subdomain items"]["kind"],labels["3 new subdomain items"]["severity"]))
        self.assertEqual(("account","removed"),(labels["1 removed account item"]["kind"],labels["1 removed account item"]["change"]))
        self.assertEqual({"Nightly ports"},{item["origin"] for item in items})
    def test_profile_ports_are_a_source_and_a_schedule_line_of_the_same_port_wins(self):
        self.add_ports((443,"https"),(22,"ssh"))
        items=monitor_feed.feed(None,{"sources":["profile"]})["items"]
        self.assertEqual({"203.0.113.9 443/tcp https","203.0.113.9 22/tcp ssh"},{item["label"] for item in items})
        self.assertEqual({("port","added","high")},{(item["kind"],item["change"],item["severity"]) for item in items})
        day=monitor_feed._day(items[0]["at"])
        self.add_schedule({"diff":[{"new":1,"closed":0,"changed":0,"lines":["+ 203.0.113.9 443/tcp https"],"target_id":self.target_id,"name":"Example Corp"}]},ended=day+"T23:00:00+00:00")
        both=monitor_feed.feed(None,None)["items"]
        same=[item for item in both if item["label"].startswith("203.0.113.9 443/tcp")]
        self.assertEqual(["schedule"],[item["source"] for item in same])
        self.assertEqual(["profile"],[item["source"] for item in both if item["label"].startswith("203.0.113.9 22/tcp")])
    def test_without_encryption_the_history_is_left_out_with_a_note(self):
        self.add("domain example.com")
        with mock.patch.object(model,"encryption_ready",lambda:False):feed=monitor_feed.feed(None,None)
        self.assertEqual(0,feed["counts"]["source"]["osint"])
        self.assertTrue(any("encryption" in note for note in feed["notes"]))
class FeedFiltersTest(MonitorFeedCase):
    def fill(self):
        self.add("domain example.com","email jane.doe@example.com")
        self.add_run("run_a",self.diff(["new.example.com","203.0.113.50:8443/tcp"],["old.example.com"]),self.project["uid"])
        self.add_ports((443,"https"))
    def test_filters_by_kind_source_severity_change_profile_and_date(self):
        self.fill()
        everything=monitor_feed.feed(None,None)
        self.assertEqual(6,everything["total"])
        self.assertEqual(["port","port"],[item["kind"] for item in monitor_feed.feed(None,{"kinds":["port"]})["items"]])
        self.assertEqual({"chain"},{item["source"] for item in monitor_feed.feed(None,{"sources":["chain"]})["items"]})
        self.assertEqual({"high"},{item["severity"] for item in monitor_feed.feed(None,{"severities":"high"})["items"]})
        self.assertEqual(["old.example.com"],[item["label"] for item in monitor_feed.feed(None,{"changes":["removed"]})["items"]])
        self.assertEqual(6,monitor_feed.feed(None,{"target_id":self.target_id})["total"])
        self.assertEqual(0,monitor_feed.feed(None,{"target_id":"missing"})["total"])
        self.assertEqual({"run_a"},{item["ref"] for item in monitor_feed.feed(None,{"until":"2026-12-09","sources":["chain"]})["items"]})
        self.assertEqual(0,monitor_feed.feed(None,{"since":"2026-12-10","sources":["chain"]})["total"])
        self.assertEqual(["new.example.com"],[item["label"] for item in monitor_feed.feed(None,{"query":"NEW.example"})["items"]])
        self.assertEqual([self.target_id],[target["id"] for target in everything["targets"]])
    def test_bad_filters_are_refused(self):
        for filters in ({"kinds":["nope"]},{"sources":"web"},{"severities":["critical"]},{"changes":["x"]},{"since":"yesterday"},{"since":"2026-13-40"},{"since":"2026-12-10","until":"2026-12-01"},{"target_id":"../x"},{"limit":"many"},{"offset":True},{"unknown":1},{"kinds":["port"]*40}):
            with self.assertRaises(ValueError,msg=str(filters)):monitor_feed.feed(None,filters)
    def test_paging_walks_the_whole_feed_newest_first(self):
        self.add_run("run_p",self.diff(["h%02d.example.com"%number for number in range(30)]),self.project["uid"])
        first=monitor_feed.feed(None,{"limit":12})
        second=monitor_feed.feed(None,{"limit":12,"offset":12})
        third=monitor_feed.feed(None,{"limit":12,"offset":24})
        self.assertEqual((30,12,True),(first["total"],len(first["items"]),first["more"]))
        self.assertEqual((12,True,6,False),(len(second["items"]),second["more"],len(third["items"]),third["more"]))
        ids=[item["id"] for page in (first,second,third) for item in page["items"]]
        self.assertEqual(30,len(set(ids)))
        self.assertEqual(monitor_feed.PAGE_MAX,monitor_feed.clean_filters({"limit":99999})["limit"])
        stamps=[monitor_feed._stamp_key(item["at"]) for item in monitor_feed.feed(None,{"limit":200})["items"]]
        self.assertEqual(sorted(stamps,reverse=True),stamps)
    def test_a_project_shows_only_its_profiles_runs_and_schedules(self):
        self.fill()
        ok,message,other=targets_service.Store().create_profile_target("Other Corp","organization")
        self.assertTrue(ok,message)
        second=projects_store.create({"name":"Second"})
        projects_store.link(second["id"],[{"kind":"target","ref":other["id"]}],"user")
        self.add_run("run_other",self.diff(["other.example.org"]),second["uid"],target_id=other["id"],started="2026-12-09T14:00:00+00:00")
        self.add_schedule({"diff":[{"new":1,"closed":0,"changed":0,"lines":["+ 198.51.100.7 25/tcp smtp"],"target_id":other["id"],"name":"Other Corp"}]},second["uid"])
        mine=monitor_feed.feed(self.project["id"],None)
        self.assertEqual(6,mine["total"])
        self.assertEqual({"id":self.project["id"],"uid":self.project["uid"],"name":"Atlas"},mine["project"])
        self.assertNotIn("other.example.org",[item["label"] for item in mine["items"]])
        theirs=monitor_feed.feed(second["id"],None)
        self.assertEqual({"other.example.org","198.51.100.7 25/tcp smtp"},{item["label"] for item in theirs["items"]})
        self.assertEqual([other["id"]],[target["id"] for target in theirs["targets"]])
        self.assertEqual(8,monitor_feed.feed(None,None)["total"])
        with self.assertRaises(ValueError):monitor_feed.feed(987654,None)
    def test_severity_rules(self):
        self.assertEqual(["high","high","medium","medium","low","low"],[monitor_feed.severity(kind,"added") for kind in ("port","leak","subdomain","certificate","document","other")])
        self.assertEqual({"low"},{monitor_feed.severity(kind,"removed") for kind in monitor_feed.KINDS})
        self.assertEqual(["medium","medium","low"],[monitor_feed.severity(kind,"changed") for kind in ("header","port","domain")])
        self.assertEqual(["port","email","host","domain","subdomain","header","other"],[monitor_feed.kind_of_text(text) for text in ("10.0.0.5:443/tcp","a@example.com","10.0.0.5","example.com","a.b.example.com","Server: nginx","hello world")])
    def test_summary_counts_the_last_days_and_the_dashboard_has_the_card(self):
        from Cores.Services import dashboard_service
        self.add("domain example.com")
        self.add_ports((443,"https"))
        self.add_run("run_old",self.diff(["old-news.example.com"]),self.project["uid"],started="2026-01-05T10:00:00+00:00")
        summary=monitor_feed.summary(None)
        self.assertEqual((2,7,1,1,0,1),(summary["total"],summary["days"],summary["severity"]["high"],summary["severity"]["medium"],summary["severity"]["low"],summary["profiles"]))
        self.assertEqual(2,len(summary["items"]))
        widget=[item for item in dashboard_service.WIDGET_CATALOG if item["id"]=="monitor_changes"]
        self.assertEqual(("monitor","1x1.5"),(widget[0]["kind"],widget[0]["default_size"]))
        monitor_feed.forget_summary()
        stats=dashboard_service.get_stats()
        self.assertNotIn("monitor_changes",stats["errors"])
        self.assertEqual(2,stats["monitor_changes"]["total"])
        self.add_ports((8443,"https-alt"))
        self.assertEqual(2,dashboard_service.get_stats()["monitor_changes"]["total"])
        monitor_feed.forget_summary()
        self.assertEqual(3,dashboard_service.get_stats()["monitor_changes"]["total"])
class FeedBridgeTest(MonitorFeedCase):
    def test_the_bridge_and_the_mcp_tool_return_the_masked_feed(self):
        from Cores.Bridge import mcp_monitor_tools as tools
        from Cores.Bridge.monitor_api import MonitorAPI
        from Cores.Services import ai_service
        self.add("email jane.doe@example.com","domain example.com")
        api=MonitorAPI()
        self.assertEqual(2,api.feed(None,{"limit":10})["total"])
        self.assertEqual(2,api.feed(self.project["id"],"not a dict")["total"])
        self.assertEqual(2,api.summary()["total"])
        self.assertEqual(list(monitor_feed.KINDS),[kind["id"] for kind in api.meta()["kinds"]])
        self.assertEqual(["monitor_changes"],tools.all_tool_names())
        self.assertIn("monitor_changes",ai_service.PERMISSION_TOOL_MAP["projects_read"])
        self.assertEqual(1,len([key for key,names in ai_service.PERMISSION_TOOL_MAP.items() if "monitor_changes" in names]))
        tools.register_permissions()
        self.assertEqual(1,ai_service.PERMISSION_TOOL_MAP["projects_read"].count("monitor_changes"))
        class Server:
            def __init__(self):self.tools={}
            def tool(self,description=""):
                def wrap(function):
                    self.tools[function.__name__]=(function,description)
                    return function
                return wrap
        server=Server();seen=[]
        tools.register(server,lambda name,arguments:seen.append((name,arguments["project_id"])))
        self.assertEqual(["monitor_changes"],list(server.tools))
        self.assertIn("Read only",server.tools["monitor_changes"][1])
        self.assertIn("masked",server.tools["monitor_changes"][1])
        result=server.tools["monitor_changes"][0](project_id=self.project["id"],kind="email,domain",limit=5)
        self.assertEqual([("monitor_changes",self.project["id"])],seen)
        self.assertEqual(2,result["total"])
        self.assertNotIn("jane.doe",json.dumps(result))
        self.assertEqual(1,server.tools["monitor_changes"][0](kind="email")["total"])
        with self.assertRaises(ValueError):server.tools["monitor_changes"][0](kind="nope")
        self.assertEqual(tools.LIMIT_MAX,tools._filters("","","","","","",5000,0)["limit"])
    def test_a_denied_check_stops_the_tool_before_any_read(self):
        from Cores.Bridge import mcp_monitor_tools as tools
        class Server:
            def __init__(self):self.tools={}
            def tool(self,description=""):
                def wrap(function):
                    self.tools[function.__name__]=function
                    return function
                return wrap
        def deny(name,arguments):raise PermissionError("denied")
        server=Server()
        tools.register(server,deny)
        with self.assertRaises(PermissionError):server.tools["monitor_changes"]()
class FeedFilesTest(unittest.TestCase):
    def test_files_follow_the_house_style(self):
        for relative in FILES:
            with open(os.path.join(ROOT,*relative.split("/")),"rb") as handle:data=handle.read()
            self.assertTrue(data,relative)
            self.assertNotIn(b"\r",data,relative)
            text=data.decode("utf-8")
            self.assertNotIn(chr(0x2014),text,relative)
            self.assertNotIn(chr(0x2013),text,relative)
            self.assertNotIn("\n\n",text,relative)
            self.assertNotIn("sty"+"le=",text,relative)
    def test_the_panel_never_builds_html_from_data(self):
        with open(os.path.join(ROOT,"UI","js","components","monitor-feed.js"),encoding="utf-8") as handle:text=handle.read()
        for word in ("innerHTML","outerHTML","insertAdjacentHTML","document.write"):self.assertNotIn(word,text)
        with open(os.path.join(ROOT,"UI","css","monitor-feed.css"),encoding="utf-8") as handle:css=handle.read()
        self.assertNotIn("http",css)
        for line in css.strip().split("\n"):self.assertTrue(line.endswith("}") and line.count("{")==1,line)
    def test_the_feed_never_writes(self):
        with open(os.path.join(ROOT,"Cores","Services","monitor_feed.py"),encoding="utf-8") as handle:text=handle.read()
        for word in ("INSERT ","UPDATE ","DELETE ",".mutate(","save_"):self.assertNotIn(word,text)
    @unittest.skipUnless(shutil.which("node"),"needs node")
    def test_the_js_runner_passes(self):
        done=subprocess.run(["node",os.path.join(ROOT,"tests","js","monitor_feed.js")],cwd=ROOT,capture_output=True,text=True,encoding="utf-8",timeout=120)
        self.assertEqual(done.returncode,0,done.stdout+done.stderr)
        self.assertIn(", 0 failed",done.stdout)
if __name__=="__main__":unittest.main()
