import gc,json,threading,time,tracemalloc,unittest
from unittest import mock
from _mcp_client import McpHarness,McpClient,result_text
from Cores.Bridge import api
from Cores.Services import ai_service
from Cores.Services import ext_agents_service
from Cores.Services import mcp_local_service
from Cores.Services import terminal_service
REDACTION_INPUT_CHARS=120_000
REDACTION_SECONDS_LIMIT=5.0
ADVERSARIAL_UNITS=("\n","\n ","ab://c:","http://","!a/b:","-----BEGIN RSA PRIVATE KEY-----","-----BEGIN RSA PRIVATE KEY-----\nAAAA","<b ","<b class=\"note-secret\" ","<b class=\"note-secret\">","<span class=\"note-secret\"><span>","-u a:","-U a%",": $1$","password: ","Authorization: Bearer ","--hashes ")
def session_managers():
    from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
    return [item for item in gc.get_objects() if isinstance(item,StreamableHTTPSessionManager) and item._task_group is not None]
class LimitsCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.harness=McpHarness().start()
    @classmethod
    def tearDownClass(cls):
        cls.harness.stop()
    def tearDown(self):
        self.harness.unlock()
        ai_service.revoke_session_grant()
        self.harness.set_levels(ai_service._default_levels())
        for approval in ai_service.pending_approvals():ai_service.resolve_approval(approval["id"],"deny")
class RedactionTimeTest(unittest.TestCase):
    def test_sa_212_redaction_stays_linear_on_adversarial_text(self):
        slow=[]
        for unit in ADVERSARIAL_UNITS:
            text=unit*(REDACTION_INPUT_CHARS//len(unit))
            for name,function in (("redact_secrets",terminal_service.redact_secrets),("redact_text",ext_agents_service.redact_text),("detect_credentials",terminal_service.detect_credentials)):
                started=time.perf_counter()
                function(text)
                elapsed=time.perf_counter()-started
                if elapsed>REDACTION_SECONDS_LIMIT:slow.append((name,unit,round(elapsed,2)))
        self.assertEqual([],slow)
    def test_sa_212_bounded_patterns_still_redact_real_secrets(self):
        key="-----BEGIN RSA PRIVATE KEY-----\nMIIEowIBAAKCfakeTESTkeyMATERIAL\nProc-Type: 4,ENCRYPTED\n-----END RSA PRIVATE KEY-----"
        self.assertNotIn("fakeTESTkey",terminal_service.redact_secrets(key)[0])
        self.assertNotIn("FakeUrlPass-test",terminal_service.redact_secrets("mysql://admin:FakeUrlPass-test@db.example/x")[0])
        self.assertNotIn("FakeImpacketPass-test",terminal_service.redact_secrets("psexec.py corp/admin:FakeImpacketPass-test@10.0.0.11")[0])
        escaped=json.dumps({"content":key})
        self.assertNotIn("fakeTESTkey",ext_agents_service.redact_text(escaped))
        html='<p>login</p><span class="note-secret">FakeElementPass-test</span><b class="rpt-redact">FakeReportPass-test</b><SPAN class="x note-secret">FakeUpperPass-test</span>'
        out=ext_agents_service.redact_text(html)
        for secret in ("FakeElementPass-test","FakeReportPass-test","FakeUpperPass-test"):self.assertNotIn(secret,out)
        self.assertIn('<span class="note-secret">[redacted]</span>',out)
        self.assertEqual("<p>a</p><b class=\"note-secret\">open",ext_agents_service.redact_text("<p>a</p><b class=\"note-secret\">open"))
        self.assertIn("[redacted]",ext_agents_service.redact_text("\n\n  password: FakeLinePass-test\n"))
class InputSizeTest(LimitsCase):
    def test_deeply_nested_json_is_refused_quickly_and_the_server_stays_up(self):
        client=self.harness.client("limits-deep")
        for depth in (1000,100000):
            body=('{"jsonrpc":"2.0","id":5,"method":"tools/call","params":{"name":"notes_create","arguments":{"name":"deep","content":"x","tags":'+"["*depth+"]"*depth+'}}}').encode("utf-8")
            started=time.perf_counter()
            reply=client.post(body)
            self.assertLess(time.perf_counter()-started,10)
            self.assertIn(reply.status,(200,400))
            if reply.status==400:self.assertIn("recursion",reply.text)
        self.assertEqual({},client.ping())
    def test_a_large_argument_is_handled_and_a_body_over_the_limit_is_refused(self):
        self.harness.set_levels({"notes_add":"allow"})
        client=self.harness.client("limits-large")
        started=time.perf_counter()
        result=client.call_tool("notes_create",{"name":"Test large note","content":"<p>"+"A"*(3*1024*1024)+"</p>"},timeout=120)
        self.assertFalse(result.get("isError"),result_text(result)[:200])
        self.assertLess(time.perf_counter()-started,60)
        reply=client.post(b'{"jsonrpc":"2.0","id":9,"method":"ping","pad":"'+b"B"*(5*1024*1024)+b'"}')
        self.assertEqual(413,reply.status)
        self.assertEqual({},client.ping())
class ProfilePagingTest(LimitsCase):
    def test_profile_get_pages_records_and_ports(self):
        self.harness.set_levels({"targets_read":"allow","targets_edit":"allow"})
        client=self.harness.client("limits-profile")
        target_id=self.harness.profiles["A"]["target_id"]
        hosts=[{"match":{"ipv4_addresses":f"10.9.{index//200}.{index%200+1}"},"fields":{"host_name":f"host{index}","ipv4_addresses":[f"10.9.{index//200}.{index%200+1}"]}} for index in range(250)]
        ports=[{"port":1000+index,"protocol":"tcp","status":"open"} for index in range(230)]
        done=client.call_tool("profile_ingest",{"target_id":target_id,"batch":{"records":{"hosts":hosts},"ports":ports}},timeout=120)
        self.assertFalse(done.get("isError"),result_text(done)[:300])
        first=json.loads(result_text(client.call_tool("profile_get",{"target_id":target_id,"sections":["hosts","ports"],"limit":5000},timeout=120)))
        self.assertEqual((200,250,True),(len(first["records"]["hosts"]["items"]),first["records"]["hosts"]["total"],first["records"]["hosts"]["more"]))
        self.assertEqual((200,230,True),(len(first["ports"]["items"]),first["ports"]["total"],first["ports"]["more"]))
        rest=json.loads(result_text(client.call_tool("profile_get",{"target_id":target_id,"sections":["hosts","ports"],"offset":200,"limit":200},timeout=120)))
        self.assertEqual((50,False),(len(rest["records"]["hosts"]["items"]),rest["records"]["hosts"]["more"]))
        self.assertEqual(30,len(rest["ports"]["items"]))
        self.assertNotIn("FakePass-test-A",json.dumps(first)+json.dumps(rest))
class SessionLimitTest(LimitsCase):
    def test_sa_214_the_session_manager_has_a_small_cap_and_an_idle_timeout(self):
        managers=session_managers()
        self.assertEqual(1,len(managers))
        self.assertEqual(mcp_local_service.MAX_SESSIONS,managers[0].max_sessions)
        self.assertEqual(mcp_local_service.SESSION_IDLE_TIMEOUT,managers[0].session_idle_timeout)
        self.assertLessEqual(mcp_local_service.MAX_SESSIONS,1000)
        self.assertLessEqual(mcp_local_service.SESSION_IDLE_TIMEOUT,3600)
    def test_sa_214_abandoned_sessions_keep_memory_bounded(self):
        token=self.harness.issue_token("limits-memory","test","limits-memory")
        gc.collect()
        tracemalloc.start()
        try:
            before=tracemalloc.get_traced_memory()[0]
            clients=[self.harness.client("limits-memory-"+str(index),token=token) for index in range(120)]
            gc.collect()
            growth=tracemalloc.get_traced_memory()[0]-before
        finally:
            tracemalloc.stop()
        self.assertLess(growth/len(clients),1024*1024)
        for client in clients:client.close()
    def restart_with(self,name,value):
        with mock.patch.object(mcp_local_service,name,value):self.harness.restart()
        self.addCleanup(self.harness.restart)
    def test_sa_214_sessions_beyond_the_cap_get_503_and_a_closed_one_frees_a_slot(self):
        self.restart_with("MAX_SESSIONS",6)
        token=self.harness.issue_token("limits-cap","test","limits-cap")
        clients=[self.harness.client("limits-cap-"+str(index),token=token) for index in range(6)]
        extra=McpClient(self.harness,token,"limits-cap-extra")
        with self.assertRaises(AssertionError) as raised:extra.initialize()
        self.assertIn("503",str(raised.exception))
        self.assertEqual({},clients[0].ping())
        clients[0].close()
        deadline=time.time()+10
        while time.time()<deadline and not extra.session_id:
            try:extra.initialize()
            except AssertionError:time.sleep(0.1)
        self.assertTrue(extra.session_id)
        for client in clients[1:]+[extra]:client.close()
    def test_sa_214_an_idle_session_is_reaped(self):
        self.restart_with("SESSION_IDLE_TIMEOUT",1.0)
        client=self.harness.client("limits-idle")
        session_id=client.session_id
        deadline=time.time()+20
        status=200
        while time.time()<deadline and status!=404:
            time.sleep(2.0)
            status=client.post({"jsonrpc":"2.0","id":3,"method":"ping"},session_id=session_id).status
        self.assertEqual(404,status)
class ConcurrencyTest(LimitsCase):
    def test_sa_215_one_client_cannot_hold_every_worker_thread(self):
        self.harness.set_levels({"notes_read":"allow","notes_add":"ask"})
        attacker=self.harness.client("limits-attacker")
        victim=self.harness.client("limits-victim")
        outcomes=[]
        def flood(index):
            try:outcomes.append(result_text(attacker.call_tool("notes_create",{"name":"Test flood "+str(index),"content":"x"},timeout=60)))
            except Exception as error:outcomes.append(repr(error))
        threads=[threading.Thread(target=flood,args=(index,)) for index in range(mcp_local_service.MAX_CALLS_PER_CLIENT+6)]
        with mock.patch.object(ai_service,"APPROVAL_TIMEOUT",20):
            for thread in threads:thread.start()
            deadline=time.time()+15
            while time.time()<deadline and len(outcomes)<6:time.sleep(0.05)
            approvals_deadline=time.time()+15
            while time.time()<approvals_deadline and len(ai_service.pending_approvals())<mcp_local_service.MAX_CALLS_PER_CLIENT:time.sleep(0.05)
            self.assertEqual(mcp_local_service.MAX_CALLS_PER_CLIENT,len(ai_service.pending_approvals()))
            self.assertTrue(all("Too many tool calls at once" in outcome for outcome in outcomes[:6]),outcomes[:6])
            started=time.perf_counter()
            result=victim.call_tool("notes_list",{},timeout=60)
            self.assertLess(time.perf_counter()-started,5)
            self.assertFalse(result.get("isError"))
            for approval in ai_service.pending_approvals():ai_service.resolve_approval(approval["id"],"deny")
            for thread in threads:thread.join(30)
        deadline=time.time()+10
        while time.time()<deadline and mcp_local_service.calls_in_flight():time.sleep(0.05)
        self.assertEqual({},mcp_local_service.calls_in_flight())
        self.assertFalse(result_text(attacker.call_tool("notes_list",{})).startswith("Too many"))
    def test_sa_215_a_cancelled_slow_call_keeps_its_slot_until_the_thread_ends_and_others_go_on(self):
        self.harness.set_levels({"notes_read":"allow"})
        release=threading.Event()
        original=api.NotesAPI.list
        def slow_list(notes_api,include_archived=False):
            release.wait(30)
            return original(notes_api,include_archived)
        slow=self.harness.client("limits-slow")
        other=self.harness.client("limits-other")
        outcome={}
        with mock.patch.object(api.NotesAPI,"list",slow_list):
            def call():
                reply,message=slow.send("tools/call",{"name":"notes_list","arguments":{}},request_id=777,timeout=60)
                outcome["message"]=message
            thread=threading.Thread(target=call)
            thread.start()
            deadline=time.time()+10
            while time.time()<deadline and not mcp_local_service.calls_in_flight():time.sleep(0.05)
            self.assertEqual(1,sum(mcp_local_service.calls_in_flight().values()))
            slow.cancel(777)
            started=time.perf_counter()
            self.assertEqual({},other.ping())
            self.assertFalse(other.call_tool("notes_search",{"query":"test"}).get("isError"))
            self.assertLess(time.perf_counter()-started,5)
            self.assertEqual(1,sum(mcp_local_service.calls_in_flight().values()))
            release.set()
            thread.join(30)
        deadline=time.time()+10
        while time.time()<deadline and mcp_local_service.calls_in_flight():time.sleep(0.05)
        self.assertEqual({},mcp_local_service.calls_in_flight())
    def test_many_clients_at_once_get_their_own_results(self):
        self.harness.set_levels({"notes_read":"allow"})
        clients=[self.harness.client("limits-many-"+str(index)) for index in range(12)]
        failures=[]
        def run(client):
            try:
                for _round in range(3):
                    result=client.call_tool("notes_get",{"note_id":self.harness.profiles["A"]["note_id"]})
                    if "test marker A" not in result_text(result):failures.append(result_text(result)[:100])
            except Exception as error:failures.append(repr(error))
        threads=[threading.Thread(target=run,args=(client,)) for client in clients]
        started=time.perf_counter()
        for thread in threads:thread.start()
        for thread in threads:thread.join(120)
        self.assertEqual([],failures)
        self.assertLess(time.perf_counter()-started,120)
        for client in clients:client.close()
if __name__=="__main__":
    unittest.main()
