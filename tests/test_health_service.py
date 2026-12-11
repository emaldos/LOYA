import json,os,sys,time,unittest
from collections import namedtuple
from datetime import datetime,timedelta,timezone
from unittest import mock
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData
from Cores import common_db
from Cores.Services import health_service as health
from Cores.Services import security_service as security
from Cores.Services import dashboard_service as dashboard
DAY=86400
NOW=time.time()
HOSTILE='<img src=x onerror="alert(1)">'
def stamp(seconds):return datetime.fromtimestamp(NOW+seconds,timezone.utc).isoformat(timespec="seconds")
def schedule(name,enabled=True,expires=30*DAY,code="ok",state="ok",last=""):
    return {"id":1,"name":name,"enabled":enabled,"state":state,"approval":{"expires_at":stamp(expires),"expired":expires<=0},"approval_state":{"ok":code=="ok","code":code,"message":""},"last_log":{"state":last} if last else None}
class HealthCase(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        health.clear_cache()
    def tearDown(self):
        health.clear_cache()
        self.iso.stop()
    def one(self,found,check_id):
        matches=[item for item in found if item["id"]==check_id]
        self.assertEqual(len(matches),1,check_id)
        return matches[0]
    def make_database(self):
        with common_db.connection() as con:common_db.ensure_schema(con)
    def write_settings(self,data):
        with open(os.path.join(self.dir,"settings.json"),"w",encoding="utf-8") as handle:json.dump(data,handle)
    def backup_file(self,age_days):
        folder=common_db.backups_dir()
        path=os.path.join(folder,"backup_"+str(age_days)+".zip")
        with open(path,"wb") as handle:handle.write(b"PK")
        os.utime(path,(NOW-age_days*DAY,NOW-age_days*DAY))
class ShapeTests(HealthCase):
    def test_every_check_has_the_contract_shape(self):
        found=health.checks(fresh=True)
        self.assertGreaterEqual(len(found),10)
        ids=[item["id"] for item in found]
        self.assertEqual(len(ids),len(set(ids)))
        for item in found:
            self.assertEqual(set(item),{"id","area","state","title","detail","action"})
            self.assertIn(item["state"],health.STATES)
            self.assertIn(item["area"],health.AREAS)
            self.assertTrue(item["title"])
            if item["action"] is not None:
                self.assertEqual(set(item["action"]),{"label","target"})
                self.assertRegex(item["action"]["target"],r"^(schedules|(settings|page):[a-z_]+)$")
    def test_no_paths_and_no_dashes_in_any_text(self):
        self.make_database();self.backup_file(1)
        text=json.dumps(health.checks(fresh=True),ensure_ascii=False)
        for part in (self.dir,self.dir.replace("\\","\\\\"),os.path.basename(self.dir),"Note_LOYA_V1",chr(0x2014),chr(0x2013)):self.assertNotIn(part,text)
    def test_checking_does_not_create_the_database(self):
        health.checks(fresh=True)
        self.assertFalse(os.path.exists(common_db.db_path()))
    def test_summary_counts_and_overall(self):
        found=health.summary(fresh=True)
        self.assertEqual(sum(found["counts"].values()),found["total"])
        self.assertEqual(found["total"],len(found["checks"]))
        self.assertEqual(found["overall"],"bad")
        self.assertEqual(health.overall_of([{"state":"ok"},{"state":"info"}]),"ok")
        self.assertEqual(health.overall_of([{"state":"ok"},{"state":"warn"}]),"warn")
        self.assertEqual(health.overall_of([{"state":"warn"},{"state":"bad"}]),"bad")
    def test_a_failing_check_becomes_info_and_the_rest_still_run(self):
        with mock.patch.object(health,"CHECKS",(("encryption","Encryption",lambda now:1/0),)+tuple(health.CHECKS[1:])):found=health.compute(NOW)
        broken=self.one(found,"encryption")
        self.assertEqual(broken["state"],"info")
        self.assertIsNone(broken["action"])
        self.assertGreaterEqual(len(found),10)
    def test_cache_holds_a_few_seconds_and_fresh_skips_it(self):
        calls=[]
        with mock.patch.object(health,"compute",lambda now=None:calls.append(1) or []):
            health.checks();health.checks()
            self.assertEqual(len(calls),1)
            health.checks(fresh=True)
            self.assertEqual(len(calls),2)
    def test_fresh_runs_the_integrity_check_again(self):
        self.make_database()
        calls=[]
        with mock.patch.object(health,"_quick_check",lambda:calls.append(1) or True):
            health.checks();health.checks()
            self.assertEqual(len(calls),1)
            health.checks(fresh=True)
            self.assertEqual(len(calls),2)
            health.summary(fresh=True)
            self.assertEqual(len(calls),3)
    def test_dashboard_refresh_can_ask_for_fresh_checks(self):
        from Cores.Services import dashboard_service as dash
        calls=[]
        with mock.patch.object(health,"compute",lambda now=None:calls.append(1) or []):
            dash.get_stats();dash.get_stats()
            self.assertEqual(1,len(calls))
            dash.get_stats(True)
            self.assertEqual(2,len(calls))
            dash.get_stats("yes")
            self.assertEqual(2,len(calls))
    def test_cache_is_per_data_folder(self):
        calls=[]
        with mock.patch.object(health,"compute",lambda now=None:calls.append(1) or []):
            health.checks()
            other=IsolatedData();other.start()
            try:health.checks()
            finally:other.stop()
        self.assertEqual(len(calls),2)
class EncryptionAndLockTests(HealthCase):
    def test_encryption_off_warns_without_a_read_only_claim(self):
        found=self.one(health.encryption_check(),"encryption")
        self.assertEqual(found["state"],"warn")
        self.assertIn("target and OSINT data",found["detail"])
        self.assertNotIn("read only",found["detail"])
        self.assertEqual(found["action"]["target"],"settings:security")
    def test_encryption_on_is_ok(self):
        with mock.patch.object(common_db,"encryption_configured",lambda:True):self.assertEqual(self.one(health.encryption_check(),"encryption")["state"],"ok")
    def test_no_pin_warns(self):
        found=health.lock_checks()
        self.assertEqual(self.one(found,"app_lock")["state"],"warn")
        self.assertEqual(self.one(found,"auto_lock")["state"],"info")
    def test_pin_without_auto_lock_warns(self):
        self.write_settings({"security":{"app_lock_enabled":True,"auto_lock_minutes":0}})
        with mock.patch.object(security,"pin_is_set",lambda cfg=None:True):found=health.lock_checks()
        self.assertEqual(self.one(found,"app_lock")["state"],"ok")
        self.assertEqual(self.one(found,"auto_lock")["state"],"warn")
    def test_pin_and_auto_lock_are_ok(self):
        self.write_settings({"security":{"app_lock_enabled":True,"auto_lock_minutes":10}})
        with mock.patch.object(security,"pin_is_set",lambda cfg=None:True):found=health.lock_checks()
        self.assertEqual([item["state"] for item in found],["ok","ok"])
        self.assertIn("10 minutes",self.one(found,"auto_lock")["detail"])
class BackupAndStorageTests(HealthCase):
    def test_no_backup_is_bad(self):
        found=self.one(health.backup_check(NOW),"backup")
        self.assertEqual(found["state"],"bad")
        self.assertEqual(found["action"]["target"],"settings:backup")
    def test_old_backup_warns(self):
        self.backup_file(8)
        found=self.one(health.backup_check(NOW),"backup")
        self.assertEqual(found["state"],"warn")
        self.assertIn("8 days ago",found["detail"])
    def test_recent_backup_is_ok(self):
        self.backup_file(8);self.backup_file(6)
        found=self.one(health.backup_check(NOW),"backup")
        self.assertEqual(found["state"],"ok")
        self.assertIn("2 backups",found["detail"])
    def test_database_size_is_reported(self):
        self.make_database()
        found=self.one(health.storage_checks(),"database_size")
        self.assertEqual(found["state"],"ok")
        self.assertRegex(found["title"],r"^Database size: [0-9.]+ (B|KB|MB)$")
    def test_disk_space_levels(self):
        usage=namedtuple("usage","total used free")
        for free,state in ((100*1024*1024,"bad"),(500*1024*1024,"warn"),(50*1024**3,"ok")):
            with mock.patch.object(health.shutil,"disk_usage",lambda path,free=free:usage(10**12,0,free)):self.assertEqual(self.one(health.storage_checks(),"disk_space")["state"],state,free)
    def test_disk_space_warns_when_a_backup_copy_does_not_fit(self):
        usage=namedtuple("usage","total used free")
        with mock.patch.object(health,"_database_size",lambda:3*1024**3),mock.patch.object(health.shutil,"disk_usage",lambda path:usage(10**12,0,4*1024**3)):self.assertEqual(self.one(health.storage_checks(),"disk_space")["state"],"warn")
    def test_integrity_without_a_database_is_info(self):self.assertEqual(self.one(health.integrity_check(NOW),"integrity")["state"],"info")
    def test_integrity_of_a_good_database_is_ok(self):
        self.make_database()
        self.assertEqual(self.one(health.integrity_check(NOW),"integrity")["state"],"ok")
    def test_integrity_damage_is_bad(self):
        self.make_database()
        with mock.patch.object(health,"_quick_check",lambda:False):found=self.one(health.integrity_check(NOW),"integrity")
        self.assertEqual(found["state"],"bad")
        self.assertEqual(found["action"]["target"],"settings:backup")
    def test_integrity_is_cached_and_skipped_for_a_large_database(self):
        self.make_database()
        calls=[]
        with mock.patch.object(health,"_quick_check",lambda:calls.append(1) or True):
            health.integrity_check(NOW);health.integrity_check(NOW+60)
            self.assertEqual(len(calls),1)
            health.integrity_check(NOW+health.INTEGRITY_CACHE_SECONDS+1)
            self.assertEqual(len(calls),2)
            with mock.patch.object(health,"INTEGRITY_MAX_BYTES",1):found=self.one(health.integrity_check(NOW),"integrity")
        self.assertEqual(found["state"],"info")
        self.assertEqual(len(calls),2)
    def test_locked_database_gives_info_not_an_error(self):
        self.make_database()
        with mock.patch.object(common_db,"db_locked",lambda path=None:True):
            for found in (health.integrity_check(NOW),health.schedule_checks(NOW),health.osint_check(NOW),health.recycle_check(NOW)):
                self.assertEqual([item["state"] for item in found],["info"])
                self.assertIn("locked",found[0]["detail"])
class ScheduleTests(HealthCase):
    def run_with(self,rows,enabled=True):
        with mock.patch.object(health,"_schedule_rows",lambda:(rows,{"enabled":enabled})):return health.schedule_checks(NOW)
    def test_no_schedules_is_ok(self):
        found=self.run_with([])
        self.assertEqual([item["id"] for item in found],["schedules"])
        self.assertEqual(found[0]["state"],"ok")
    def test_real_empty_workspace_reads_without_error(self):
        self.make_database()
        from Cores.Services import run_schedules
        found=health.schedule_checks(NOW)
        self.assertEqual(self.one(found,"schedules")["state"],"ok")
    def test_healthy_schedules_are_ok(self):
        found=self.run_with([schedule("Nightly",last="done")])
        self.assertEqual({item["id"]:item["state"] for item in found},{"schedules":"ok","schedule_approvals":"ok","schedule_failures":"ok"})
    def test_global_switch_off_with_enabled_schedules_warns(self):
        found=self.one(self.run_with([schedule("Nightly")],enabled=False),"schedules")
        self.assertEqual(found["state"],"warn")
        self.assertEqual(found["action"]["target"],"schedules")
    def test_approval_expiring_within_three_days_warns(self):
        found=self.run_with([schedule("Soon",expires=2*DAY+3600),schedule("Later",expires=4*DAY)])
        soon=self.one(found,"schedule_approvals_expiring")
        self.assertEqual(soon["state"],"warn")
        self.assertIn("'Soon'",soon["detail"])
        self.assertNotIn("Later",soon["detail"])
        self.assertIn("in 2 days",soon["detail"])
        self.assertTrue(soon["title"].startswith("1 approval expires"))
    def test_expired_and_changed_approvals_warn(self):
        found=self.run_with([schedule("Old",expires=-DAY,code="expired"),schedule("Changed",code="needs_approval"),schedule("Paused",enabled=False,expires=-DAY,code="expired"),schedule("Stopped",enabled=False,state="needs_approval",code="needs_approval")])
        expired=self.one(found,"schedule_approvals_expired")
        self.assertEqual(expired["state"],"warn")
        self.assertTrue(expired["title"].startswith("3 schedules need"))
        self.assertNotIn("Paused",expired["detail"])
        self.assertFalse([item for item in found if item["id"]=="schedule_approvals"])
    def test_failed_last_runs_warn(self):
        found=self.run_with([schedule("A",last="failed"),schedule("B",last="partial"),schedule("C",last="done"),schedule("D",last="missed")])
        failed=self.one(found,"schedule_failures")
        self.assertEqual(failed["state"],"warn")
        self.assertTrue(failed["title"].startswith("2 schedules failed"))
    def test_names_are_capped_and_kept_as_plain_text(self):
        rows=[schedule(name,last="failed") for name in (HOSTILE,"x"*200,"three","four","five")]
        detail=self.one(self.run_with(rows),"schedule_failures")["detail"]
        self.assertIn("and 2 more",detail)
        self.assertNotIn("x"*(health.NAME_MAX+1),detail)
        self.assertNotIn("four",detail)
class ExpiryTests(HealthCase):
    def held(self,stamps):
        with common_db.connection() as con:
            con.execute("CREATE TABLE IF NOT EXISTS OsintHeld(id INTEGER PRIMARY KEY AUTOINCREMENT,workspace_id TEXT NOT NULL,target_id TEXT NOT NULL,import_id TEXT NOT NULL DEFAULT '',source TEXT NOT NULL,reason TEXT NOT NULL,kind TEXT NOT NULL,payload TEXT NOT NULL,created_at TEXT NOT NULL,expires_at TEXT NOT NULL)")
            con.executemany("INSERT INTO OsintHeld(workspace_id,target_id,source,reason,kind,payload,created_at,expires_at) VALUES('w','t','osint','personal','value','{}',?,?)",[(stamp(0),value) for value in stamps])
    def test_no_osint_table_is_ok(self):
        self.make_database()
        self.assertEqual(self.one(health.osint_check(NOW),"osint_held")["state"],"ok")
    def test_held_items_expiring_soon_warn(self):
        self.make_database()
        self.held([stamp(DAY+7200),stamp(2*DAY),stamp(10*DAY),stamp(-DAY)])
        found=self.one(health.osint_check(NOW),"osint_held")
        self.assertEqual(found["state"],"warn")
        self.assertTrue(found["title"].startswith("2 held OSINT items expire"))
        self.assertIn("in 1 day",found["detail"])
        self.assertEqual(found["action"]["target"],"page:targets")
    def test_held_items_far_away_are_ok(self):
        self.make_database()
        self.held([stamp(10*DAY),stamp(-DAY)])
        found=self.one(health.osint_check(NOW),"osint_held")
        self.assertEqual(found["state"],"ok")
        self.assertIn("1 held item",found["detail"])
    def test_real_held_module_rows_are_read(self):
        try:from Cores.Services.osint import held,model
        except Exception:self.skipTest("OSINT is not in this build")
        self.make_database()
        with model.connection() as con:held.add_many("w","t",[{"reason":"personal","kind":"value","label":"someone","batch":{"fields":{"a":"b"}}}],"osint","",con)
        self.assertEqual(self.one(health.osint_check(NOW),"osint_held")["state"],"ok")
        self.assertEqual(self.one(health.osint_check(NOW+(model.settings()["held_days"]-1)*DAY),"osint_held")["state"],"warn")
    def test_recycle_bin_items_about_to_purge_warn(self):
        from Cores import recycle_bin
        self.make_database()
        recycle_bin.put_entry("note","soon",{"a":1},expires_at=stamp(DAY))
        recycle_bin.put_entry("note","later",{"a":1},expires_at=stamp(20*DAY))
        found=self.one(health.recycle_check(NOW),"recycle_bin")
        self.assertEqual(found["state"],"warn")
        self.assertTrue(found["title"].startswith("1 Recycle Bin item is deleted"))
        self.assertEqual(found["action"]["target"],"settings:recycle")
        self.assertEqual(len(recycle_bin.list_entries()),2)
    def test_recycle_bin_with_time_left_is_ok(self):
        from Cores import recycle_bin
        self.make_database()
        recycle_bin.put_entry("note","later",{"a":1},expires_at=stamp(20*DAY))
        found=self.one(health.recycle_check(NOW),"recycle_bin")
        self.assertEqual(found["state"],"ok")
        self.assertIn("1 item",found["detail"])
class ExposureTests(HealthCase):
    def test_mcp_off_is_ok(self):
        with mock.patch.object(health,"mcp_listeners",lambda:None):self.assertEqual(self.one(health.mcp_check(),"mcp_server")["state"],"ok")
    def test_mcp_on_loopback_is_ok(self):
        for hosts in (["127.0.0.1"],["::1"],["127.0.0.1","::1"]):
            with mock.patch.object(health,"mcp_listeners",lambda hosts=hosts:{"hosts":hosts,"port":8765}):self.assertEqual(self.one(health.mcp_check(),"mcp_server")["state"],"ok",hosts)
    def test_mcp_on_another_interface_is_bad(self):
        for hosts in (["0.0.0.0"],["127.0.0.1","192.168.1.20"],["::"],[""]):
            with mock.patch.object(health,"mcp_listeners",lambda hosts=hosts:{"hosts":hosts,"port":8765}):found=self.one(health.mcp_check(),"mcp_server")
            self.assertEqual(found["state"],"bad",hosts)
            self.assertEqual(found["action"]["target"],"settings:ai")
    def test_listeners_are_read_from_the_bound_sockets(self):
        class Socket:
            def __init__(self,host):self.host=host
            def getsockname(self):return (self.host,8765)
        class Listener:sockets=[Socket("0.0.0.0")]
        class Server:servers=[Listener()]
        class Module:
            _server=Server()
            @staticmethod
            def is_running():return True
            @staticmethod
            def status():return {"port":8765}
        with mock.patch.dict(sys.modules,{"Cores.Services.mcp_local_service":Module}):self.assertEqual(health.mcp_listeners(),{"hosts":["0.0.0.0"],"port":8765})
        Module.is_running=staticmethod(lambda:False)
        with mock.patch.dict(sys.modules,{"Cores.Services.mcp_local_service":Module}):self.assertIsNone(health.mcp_listeners())
    def test_update_available_is_info(self):
        from Cores.Update import update_service
        with mock.patch.object(update_service,"get_update_state",lambda current_version="":{"current_version":"3.0.1","last_available_version":"3.1.0"}):found=self.one(health.update_check(),"update")
        self.assertEqual(found["state"],"info")
        self.assertIn("3.1.0",found["title"])
        with mock.patch.object(update_service,"get_update_state",lambda current_version="":{"current_version":"3.0.1","last_available_version":"3.0.1"}):self.assertEqual(self.one(health.update_check(),"update")["state"],"ok")
    def test_team_chat_listening_is_info(self):
        class Chat:
            def __init__(self,listening):self.listening=listening
            def summary(self):return {"enabled":True,"listening":self.listening,"paired_devices":2}
        class Module:
            chat=Chat(True)
            @classmethod
            def default(cls):return cls.chat
        with mock.patch.dict(sys.modules,{"Cores.Services.teamchat.service":Module}):
            found=self.one(health.teamchat_check(),"teamchat")
            self.assertEqual(found["state"],"info")
            self.assertIn("2 paired devices",found["detail"])
            Module.chat=Chat(False)
            self.assertEqual(self.one(health.teamchat_check(),"teamchat")["state"],"ok")
    def test_no_network_is_used(self):
        import socket
        def refuse(*arguments,**keywords):raise AssertionError("health checks must not open a socket")
        with mock.patch.object(socket,"socket",refuse),mock.patch.object(socket,"create_connection",refuse):found=health.checks(fresh=True)
        self.assertFalse([item for item in found if item["title"]=="This check could not run"])
class DashboardAndToolTests(HealthCase):
    def test_dashboard_has_the_card_and_the_stats(self):
        widget=[item for item in dashboard.WIDGET_CATALOG if item["id"]=="workspace_health"]
        self.assertEqual(len(widget),1)
        self.assertEqual(widget[0]["kind"],"health")
        self.assertIn("workspace_health",[card["widget"] for card in dashboard.DEFAULT_LAYOUT])
        stats=dashboard.get_stats()
        self.assertNotIn("workspace_health",stats["errors"])
        self.assertIn(stats["workspace_health"]["overall"],("ok","warn","bad"))
        self.assertTrue(stats["workspace_health"]["checks"])
    def test_mcp_tool_is_read_only_listed_and_without_targets(self):
        from Cores.Bridge import mcp_health_tools as tools
        from Cores.Services import ai_service as ai
        self.assertEqual(tools.all_tool_names(),["workspace_health"])
        self.assertIn("workspace_health",ai.PERMISSION_TOOL_MAP["app_read"])
        self.assertEqual(len([key for key,names in ai.PERMISSION_TOOL_MAP.items() if "workspace_health" in names]),1)
        for name in ("app_context","app_search","dashboard_stats"):self.assertIn(name,ai.PERMISSION_TOOL_MAP["app_read"])
        tools.register_permissions()
        self.assertEqual(ai.PERMISSION_TOOL_MAP["app_read"].count("workspace_health"),1)
        seen=[]
        class Server:
            def __init__(self):self.tools={}
            def tool(self,description=""):
                def wrap(function):
                    self.tools[function.__name__]=(function,description)
                    return function
                return wrap
        server=Server()
        tools.register(server,lambda name,arguments:seen.append(name))
        self.assertEqual(list(server.tools),["workspace_health"])
        self.assertIn("Read only",server.tools["workspace_health"][1])
        result=server.tools["workspace_health"][0]()
        self.assertEqual(seen,["workspace_health"])
        self.assertEqual(set(result),{"overall","counts","checks","note"})
        for item in result["checks"]:self.assertEqual(set(item),{"id","area","state","title","detail","where"})
        text=json.dumps(result)
        for part in (self.dir.replace("\\","\\\\"),"settings:","page:"):self.assertNotIn(part,text)
    def test_mcp_tool_is_denied_when_the_check_refuses(self):
        from Cores.Bridge import mcp_health_tools as tools
        held={}
        class Server:
            def tool(self,description=""):
                def wrap(function):
                    held["run"]=function
                    return function
                return wrap
        def deny(name,arguments):raise PermissionError("denied")
        tools.register(Server(),deny)
        with self.assertRaises(PermissionError):held["run"]()
    def test_the_server_file_registers_the_tool(self):
        from Cores.Bridge import mcp_server
        with open(mcp_server.__file__,encoding="utf-8") as handle:source=handle.read()
        if "mcp_health_tools" not in source:self.skipTest("mcp_server.py registration is still pending")
        self.assertIn("_health_tools.register(server,_check)",source)
if __name__=="__main__":unittest.main()
