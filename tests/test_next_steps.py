import json,os,sys,unittest
from unittest import mock
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData
from Cores import common_db,doc_store,target_profiles
from Cores.Bridge import api as bridge_api
from Cores.Bridge.next_steps_api import NextStepsAPI
from Cores.Services import next_steps,reports_service,search_service
from Cores.Services.projects import store
NOW="2026-12-01T10:00:00+00:00"
SECRET="NextStepsSecret-91"
PERSON_NAME="Jane Roe"
PERSON_EMAIL="jane.roe@example.org"
TARGET_IP="10.20.30.40"
TARGET_HOST="dc01.corp.acmefreight.test"
TARGET_NAME="Acme Freight DC"
PORTS=[{"id":"port_aaaaaaaaaaaa","port":80,"protocol":"tcp","status":"open","service":"http","product":"Apache httpd","version":"2.4.49 (Unix)","host_address":TARGET_IP},{"id":"port_bbbbbbbbbbbb","port":445,"protocol":"tcp","status":"open","service":"microsoft-ds","product":"Samba smbd "+TARGET_HOST,"version":"","host_address":TARGET_IP},{"id":"port_cccccccccccc","port":3306,"protocol":"tcp","status":"closed","service":"mysql","product":"MySQL","version":"8.0"},{"id":"port_dddddddddddd","port":8081,"protocol":"tcp","status":"open","service":"ssl/http","product":"nginx","version":"1.18"}]
VALUES={"IPv4":TARGET_IP,"Host":TARGET_HOST,"Username":"svc_backup","Password":SECRET,"Email":PERSON_EMAIL,"Employee":PERSON_NAME}
PROVIDER={"kind":"ollama","provider":"Ollama","model":"test-model","destination":"127.0.0.1:11434","local":True,"note":"","url":"http://127.0.0.1:11434/v1/chat/completions","headers":{},"style":"openai"}
REPLY="<think>plan</think>Here you go:\nCOMMAND: nxc smb {IPv4} --shares\nREASON: SMB is open, list the shares.\n1. COMMAND: `curl -sI http://{IPv4}:{Port}/`\nREASON: Read the server headers.\nCOMMAND: mysql -u root -p"+SECRET+" -h {IPv4}\nREASON: Try it with password: "+SECRET+"\nCOMMAND: nxc smb {IPv4} --shares\nREASON: duplicate\nnoise line\nREASON: orphan"
class Base(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        with common_db.connection() as con:common_db.ensure_schema(con)
        reports_service.list_reports()
        search_service._load_cmds(None,True)
        self.workspace=target_profiles.active_profile_id()
        self.write_targets([{"id":"tg_current","name":TARGET_NAME,"values":VALUES,"profile":{"ports":PORTS}},{"id":"tg_empty","name":"Empty host","values":{},"profile":{"ports":[]}}])
        search_service.invalidate_search_index()
    def tearDown(self):
        store.wait_pending(5)
        common_db.set_locked(False)
        search_service.invalidate_search_index()
        self.iso.stop()
    def write_targets(self,rows):doc_store.write_json(target_profiles.profile_targets_json_path(self.workspace),rows)
    def command(self,name,command,tags="",category="AD",sub="SMB"):
        with store.connection() as con:
            cur=con.cursor()
            cur.execute("INSERT INTO CommandsNotes(note_name,category,sub_category,command,tags) VALUES(?,?,?,?,?)",(name,category,sub,command,tags))
            con.commit()
        search_service.invalidate_search_index()
    def finding(self,title,target_id="tg_current",**data):
        with store.connection() as con:
            cur=con.cursor()
            cur.execute("INSERT INTO Reports(uid,title,status,profile_id,created_at,updated_at) VALUES(?,?,?,?,?,?)",("rp_"+str(abs(hash(title))),"Report","draft",self.workspace,NOW,NOW))
            report_id=cur.lastrowid
            cur.execute("INSERT INTO ReportTargets(report_id,uid,target_id,position) VALUES(?,?,?,0)",(report_id,"rt_"+str(report_id),target_id))
            cur.execute("INSERT INTO ReportFindings(report_id,uid,position,title,severity,status,data,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?)",(report_id,"fd_"+str(report_id),0,title,data.pop("severity","high"),"open",json.dumps(data),NOW,NOW))
            con.commit()
    def by_rule(self,result,rule,source=None):return [item for item in result["suggestions"] if item["rule"]==rule and (source is None or item["source"]==source)]
class RuleTests(Base):
    def test_open_ports_pick_rules_and_closed_ports_do_not(self):
        result=next_steps.for_target("tg_current")
        rules={item["rule"] for item in result["suggestions"]}
        self.assertEqual({"smb","http"},rules)
        self.assertEqual(3,result["open_ports"])
        self.assertTrue(all(item["source"]=="builtin" and item["reason"] and item["command"] for item in result["suggestions"]))
        self.assertIn("445/tcp",self.by_rule(result,"smb")[0]["ports"])
    def test_service_name_matches_on_an_unusual_port(self):
        result=next_steps.for_target("tg_current")
        self.assertEqual(["80/tcp","8081/tcp"],self.by_rule(result,"http")[0]["ports"])
        self.assertIn(":80",self.by_rule(result,"http")[0]["command"])
    def test_library_commands_come_first_by_tag_and_tool(self):
        self.command("My share listing","nxc smb {IPv4} -u '' -p '' --shares","acme,smb")
        self.command("Dir brute","ffuf -u http://{IPv4}/FUZZ -w words.txt","",category="Recon",sub="Content")
        self.command("Unrelated","whoami /all","windows",category="Privesc",sub="Windows")
        result=next_steps.for_target("tg_current")
        smb=self.by_rule(result,"smb")
        self.assertEqual(("library","My share listing"),(smb[0]["source"],smb[0]["title"]))
        self.assertIn("From your command library",smb[0]["reason"])
        self.assertEqual(["Dir brute"],[item["title"] for item in self.by_rule(result,"http","library")])
        self.assertNotIn("Unrelated",[item["title"] for item in result["suggestions"]])
        self.assertEqual(2,result["counts"]["library"])
    def test_no_open_ports_suggests_discovery(self):
        result=next_steps.for_target("tg_empty")
        self.assertEqual(["discovery"],[item["rule"] for item in result["suggestions"]])
        self.assertEqual("unknown",result["scope"]["status"])
    def test_every_suggestion_carries_the_scope_status(self):
        result=next_steps.for_target("tg_current")
        self.assertIn(result["scope"]["status"],next_steps.SCOPE_LABELS)
        self.assertTrue(all(item["scope"]==result["scope"]["status"] and item["scope_label"] for item in result["suggestions"]))
    def test_out_of_scope_target_is_flagged(self):
        with mock.patch("Cores.Services.scope.gate.check_values",return_value={"status":"out_of_scope","enforcement":"warn","items":[{"host":TARGET_IP,"verdict":"out"}]}):result=next_steps.for_target("tg_current")
        self.assertEqual("out_of_scope",result["scope"]["status"])
        self.assertEqual({"out_of_scope"},{item["scope"] for item in result["suggestions"]})
    def test_library_titles_are_redacted(self):
        self.command("login password="+SECRET,"smbclient -L //{IPv4}","smb")
        self.assertNotIn(SECRET,json.dumps([item["title"] for item in next_steps.for_target("tg_current")["suggestions"]]))
    def test_unknown_target_and_lock(self):
        with self.assertRaises(ValueError):next_steps.for_target("tg_missing")
        common_db.set_locked(True)
        with self.assertRaises(ValueError):next_steps.for_target("tg_current")
        with self.assertRaises(ValueError):next_steps.ai_preview("tg_current")
class SummaryTests(Base):
    def built(self):
        target=next_steps._target("tg_current")
        return next_steps.build_summary(target,next_steps._finding_titles("tg_current"),next_steps.suggest(target,[]))
    def test_summary_has_ports_services_and_finding_titles(self):
        self.finding("Apache path traversal",severity="critical")
        prompt=self.built()["prompt"]
        self.assertIn("Open ports: 3",prompt)
        self.assertIn("80/tcp http Apache httpd 2.4.49 (Unix)",prompt)
        self.assertIn("[critical] Apache path traversal",prompt)
        self.assertNotIn("3306",prompt)
    def test_summary_never_carries_secrets_addresses_or_personal_data(self):
        self.finding("Default password "+SECRET+" on "+TARGET_IP+" reported by "+PERSON_EMAIL)
        self.finding("Weak share on "+TARGET_HOST+" owned by "+PERSON_NAME)
        self.finding("Leaked mailbox of an employee",tags=["osint"])
        self.finding("Other target finding",target_id="tg_empty")
        built=self.built()
        everything=built["system"]+built["prompt"]+" ".join(built["summary"])
        for banned in (SECRET,TARGET_IP,TARGET_HOST,TARGET_NAME,PERSON_EMAIL,PERSON_NAME,"svc_backup","Leaked mailbox","Other target finding"):self.assertNotIn(banned,everything)
        self.assertIn("Findings already recorded: 2",built["prompt"])
        self.assertIn("[target]",built["prompt"])
    def test_mask_text_hides_addresses_urls_and_emails(self):
        masked=next_steps.mask_text("see http://intranet.example.com/a?token=1 at 192.168.1.9 or fe80:0:0:0:1:2:3:4, mail bob@example.com, host files.example.net")
        for banned in ("intranet","192.168.1.9","fe80","bob@","files.example.net"):self.assertNotIn(banned,masked)
    def test_digest_follows_the_text(self):
        first=self.built()["digest"]
        self.finding("New finding")
        self.assertNotEqual(first,self.built()["digest"])
class AiTests(Base):
    def levels(self,level):return mock.patch.object(next_steps._ai_service,"get_permission_levels",return_value={"targets_read":level})
    def provider(self):return mock.patch.object(next_steps._report_ai,"resolve_provider",return_value=dict(PROVIDER))
    def test_parse_reply_keeps_pairs_dedupes_and_redacts(self):
        found=next_steps.parse_reply(REPLY)
        self.assertEqual(["nxc smb {IPv4} --shares","curl -sI http://{IPv4}:{Port}/"],[item["command"] for item in found[:2]])
        self.assertEqual("SMB is open, list the shares.",found[0]["reason"])
        self.assertEqual(3,len(found))
        self.assertNotIn(SECRET,json.dumps(found))
        self.assertTrue(all(item["source"]=="ai" for item in found))
    def test_parse_reply_caps_and_flattens(self):
        found=next_steps.parse_reply("\n".join("COMMAND: echo "+str(index)+"\x07\tx\nREASON: r" for index in range(30)))
        self.assertEqual(next_steps.AI_SUGGESTION_CAP,len(found))
        self.assertNotIn("\x07",found[0]["command"])
        self.assertEqual([],next_steps.parse_reply("I cannot help with that."))
    def test_preview_needs_the_role_and_sends_nothing(self):
        with self.levels("deny"),self.provider(),mock.patch.object(next_steps._report_ai,"complete") as complete:
            with self.assertRaises(ValueError):next_steps.ai_preview("tg_current")
            with self.assertRaises(ValueError):next_steps.ai_run("tg_current","x")
            complete.assert_not_called()
        with self.levels("allow"),self.provider(),mock.patch.object(next_steps._report_ai,"complete") as complete:
            preview=next_steps.ai_preview("tg_current")
            complete.assert_not_called()
        self.assertEqual(("Ollama",True),(preview["provider"],preview["local"]))
        self.assertIn("Open ports: 3",preview["prompt"])
        self.assertTrue(preview["digest"] and preview["summary"])
    def test_run_needs_the_reviewed_digest(self):
        with self.levels("allow"),self.provider(),mock.patch.object(next_steps._report_ai,"complete",return_value=REPLY) as complete,mock.patch.object(next_steps._ai_service,"log_activity") as log:
            digest=next_steps.ai_preview("tg_current")["digest"]
            with self.assertRaises(ValueError):next_steps.ai_run("tg_current","")
            with self.assertRaises(ValueError):next_steps.ai_run("tg_current","0"*64)
            complete.assert_not_called()
            self.finding("Changed after the review")
            with self.assertRaises(ValueError):next_steps.ai_run("tg_current",digest)
            complete.assert_not_called()
            result=next_steps.ai_run("tg_current",next_steps.ai_preview("tg_current")["digest"])
            self.assertEqual(1,complete.call_count)
            self.assertEqual(1,log.call_count)
            sent=json.dumps(complete.call_args[0][1:])
            for banned in (SECRET,TARGET_IP,TARGET_HOST,TARGET_NAME,PERSON_EMAIL):self.assertNotIn(banned,sent)
        self.assertEqual(3,len(result["suggestions"]))
    def test_empty_reply_is_an_error(self):
        with self.levels("allow"),self.provider(),mock.patch.object(next_steps._report_ai,"complete",return_value="nothing useful"),mock.patch.object(next_steps._ai_service,"log_activity"):
            with self.assertRaises(ValueError):next_steps.ai_run("tg_current",next_steps.ai_preview("tg_current")["digest"])
class BridgeTests(Base):
    def test_bridge_has_no_run_or_write_call(self):
        names=sorted(name for name in vars(NextStepsAPI) if not name.startswith("_"))
        self.assertEqual(["ai_preview","ai_run","ai_status","for_target"],names)
        with open(next_steps.__file__,encoding="utf-8") as handle:source=handle.read()
        for banned in ("subprocess","terminal_service","os.system","INSERT ","UPDATE ","DELETE "):self.assertNotIn(banned,source)
    def test_bridge_is_registered_and_closed_while_locked(self):
        with open(bridge_api.__file__,encoding="utf-8") as handle:source=handle.read()
        self.assertIn("self.nextSteps=NextStepsAPI()",source)
        self.assertNotIn("nextSteps",bridge_api._LOCK_OPEN)
        self.assertEqual(next_steps.for_target("tg_current")["target_id"],NextStepsAPI().for_target("tg_current")["target_id"])
if __name__=="__main__":unittest.main()
