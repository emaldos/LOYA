import http.server,json,logging,os,threading,unittest
from unittest import mock
from _run_schedule_fixture import SECRET,ScheduleCase
from Cores import common_db
from Cores.Services import ext_agents_service as agents
from Cores.Services import notify_channels as channels
from Cores.Services import run_scheduler as scheduler
from Cores.Services import run_schedules as schedules
from Cores.Services import security_service as security
TOKEN="tk_ChannelToken_0123456789abcdef"
class FakeKeyring:
    def __init__(self):self.items={}
    def set_password(self,service,user,value):self.items[(service,user)]=value
    def get_password(self,service,user):return self.items.get((service,user))
    def delete_password(self,service,user):self.items.pop((service,user),None)
class Handler(http.server.BaseHTTPRequestHandler):
    seen=[]
    answers=[]
    def log_message(self,*arguments):pass
    def _serve(self):
        length=int(self.headers.get("Content-Length") or 0)
        body=self.rfile.read(length).decode("utf-8") if length else ""
        Handler.seen.append({"method":self.command,"path":self.path,"headers":{name.lower():value for name,value in self.headers.items()},"body":body})
        code,extra=Handler.answers.pop(0) if Handler.answers else (200,())
        data=b"{}"
        self.send_response(code)
        self.send_header("Content-Type","application/json");self.send_header("Content-Length",str(len(data)))
        for name,value in extra:self.send_header(name,value)
        self.end_headers()
        self.wfile.write(data)
    do_POST=_serve
    do_PUT=_serve
    do_GET=_serve
class LogCapture(logging.Handler):
    def __init__(self):
        super().__init__()
        self.lines=[]
    def emit(self,record):self.lines.append(record.getMessage())
class ChannelCase(ScheduleCase):
    @classmethod
    def setUpClass(cls):
        cls.server=http.server.ThreadingHTTPServer(("127.0.0.1",0),Handler)
        cls.server.daemon_threads=True
        cls.base="http://127.0.0.1:%d"%cls.server.server_address[1]
        threading.Thread(target=cls.server.serve_forever,daemon=True).start()
    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown();cls.server.server_close()
    def setUp(self):
        super().setUp()
        del Handler.seen[:];del Handler.answers[:]
        self.keyring=FakeKeyring()
        self.audit=[]
        self.capture=LogCapture()
        logger=logging.getLogger("Note")
        self.level=logger.level
        logger.addHandler(self.capture);logger.setLevel(logging.DEBUG)
        self.addCleanup(lambda:(logger.removeHandler(self.capture),logger.setLevel(self.level)))
        for patch in (mock.patch.object(agents,"_keyring",lambda:self.keyring),mock.patch.object(security,"log_audit_event",lambda event,detail="",success=True:self.audit.append((event,detail,success))),mock.patch.object(channels,"RETRY_DELAY_SECONDS",0)):
            patch.start();self.addCleanup(patch.stop)
        channels._session_tokens.clear()
    def tearDown(self):
        channels.wait_idle(20)
        super().tearDown()
    def add(self,kind="ntfy",**changes):
        payload={"type":kind,"name":"Ops "+kind,"server":self.base,"topic":{"ntfy":"loya_runs","matrix":"!room123:example.org"}.get(kind,""),"token":TOKEN,"enabled":True,"events":["schedule_finished","schedule_failed","changes_found"]}
        payload.update(changes)
        return channels.save(payload)
    def results(self,state="done",name="web01",**extra):return [dict({"target_id":"1","name":name,"state":state,"reason":"","run_ref":""},**extra)]
    def finish(self,state="done",row=None,results=None):
        queued=channels.schedule_finished(row or {"name":"Nightly","kind":"chain"},state,results or self.results(state))
        self.assertTrue(channels.wait_idle(30))
        return queued
    def settings_text(self):
        with open(os.path.join(common_db.data_dir(),"settings.json"),encoding="utf-8") as handle:return handle.read()
class DefaultsAndStorageTests(ChannelCase):
    def test_nothing_is_configured_or_sent_by_default(self):
        self.assertEqual([],channels.list_channels()["channels"])
        self.assertEqual(0,self.finish())
        self.assertEqual([],Handler.seen)
    def test_a_new_channel_is_off_unless_enabled_and_a_disabled_one_sends_nothing(self):
        saved=channels.save({"type":"ntfy","server":self.base,"topic":"loya_runs","token":TOKEN,"events":list(channels.EVENTS)})
        self.assertFalse(saved["enabled"])
        self.assertEqual(0,self.finish())
        self.assertEqual([],Handler.seen)
        channels.enable(saved["id"],True)
        self.assertEqual(1,self.finish())
        self.assertEqual(1,len(Handler.seen))
        channels.enable(saved["id"],False)
        self.assertEqual(0,self.finish())
        self.assertEqual(1,len(Handler.seen))
    def test_only_the_chosen_events_are_sent(self):
        self.add(events=["schedule_failed"])
        self.assertEqual(0,self.finish("done"))
        self.assertEqual(1,self.finish("failed"))
        self.assertEqual(1,len(Handler.seen))
        self.assertEqual(["schedule_finished","changes_found"],channels.schedule_events("done",2,0))
        self.assertEqual(["schedule_failed"],channels.schedule_events("skipped",0,0))
    def test_the_token_goes_to_the_keyring_and_never_to_settings_the_view_the_log_or_the_audit(self):
        saved=self.add()
        self.finish()
        channels.send_test(saved["id"])
        self.assertEqual([TOKEN],list(self.keyring.items.values()))
        self.assertEqual("keyring",saved["token_store"])
        self.assertTrue(saved["token_stored"])
        everything=self.settings_text()+json.dumps(channels.list_channels())+json.dumps(saved)+"\n".join(self.capture.lines)+json.dumps(self.audit)
        self.assertNotIn(TOKEN,everything)
        self.assertNotIn("token",json.loads(self.settings_text())["notify_channels"]["channels"][0])
    def test_without_a_keyring_the_token_goes_to_the_secret_store_then_to_the_session(self):
        held={}
        class Secrets:
            def put(self,name,value,hint=""):
                held[name]=value
                return True
            def get(self,name):return held.get(name)
            def delete(self,name):return held.pop(name,None) is not None
        with mock.patch.object(agents,"_keyring",lambda:None),mock.patch.object(agents,"_secrets",lambda:Secrets()):
            saved=self.add()
            self.assertEqual("encrypted",saved["token_store"])
            self.assertEqual({"notify_channels:"+saved["id"]:TOKEN},held)
            self.finish()
            self.assertEqual("Bearer "+TOKEN,Handler.seen[0]["headers"]["authorization"])
            channels.delete(saved["id"])
            self.assertEqual({},held)
        with mock.patch.object(agents,"_keyring",lambda:None),mock.patch.object(agents,"_secrets",lambda:None):
            saved=self.add()
            self.assertEqual("session",saved["token_store"])
            self.assertTrue(any("until LOYA NG closes" in line for line in saved["warnings"]))
            self.assertNotIn(TOKEN,self.settings_text())
    def test_a_changed_server_needs_the_token_again_and_delete_forgets_it(self):
        saved=self.add("gotify")
        kept=channels.save({"id":saved["id"],"type":"gotify","name":"Renamed","server":self.base,"enabled":True,"events":["schedule_failed"]})
        self.assertTrue(kept["token_stored"])
        with self.assertRaisesRegex(ValueError,"type the token again"):channels.save({"id":saved["id"],"type":"gotify","server":"https://other.example.org","enabled":True})
        self.assertEqual(self.base,channels.get(saved["id"])["server"])
        channels.delete(saved["id"])
        self.assertEqual({},self.keyring.items)
        self.assertEqual([],channels.list_channels()["channels"])
    def test_ntfy_asks_before_dropping_its_token_on_a_server_change(self):
        saved=self.add("ntfy")
        with self.assertRaisesRegex(ValueError,"type the token again"):channels.save({"id":saved["id"],"type":"ntfy","server":"https://other.example.org","topic":"loya_runs","enabled":True})
        self.assertEqual((self.base,True),(channels.get(saved["id"])["server"],channels.get(saved["id"])["token_stored"]))
        self.assertEqual([TOKEN],list(self.keyring.items.values()))
        moved=channels.save({"id":saved["id"],"type":"ntfy","server":"https://other.example.org","topic":"loya_runs","enabled":True,"token":TOKEN+"x"})
        self.assertTrue(moved["token_stored"])
        self.assertEqual([TOKEN+"x"],list(self.keyring.items.values()))
        cleared=channels.save({"id":saved["id"],"type":"ntfy","server":"https://third.example.org","topic":"loya_runs","enabled":True,"clear_token":True})
        self.assertFalse(cleared["token_stored"])
        self.assertEqual({},self.keyring.items)
    def test_changes_are_refused_while_locked(self):
        with mock.patch.object(common_db,"is_locked",lambda:True):
            with self.assertRaisesRegex(ValueError,"locked"):self.add()
    def test_audit_events_name_the_host_only(self):
        saved=self.add()
        channels.save({"id":saved["id"],"type":"ntfy","name":"Other","server":self.base,"topic":"loya_runs","enabled":False,"events":[]})
        channels.enable(saved["id"],True)
        channels.send_test(saved["id"])
        channels.delete(saved["id"])
        self.assertEqual(["notify_channel_added","notify_channel_changed","notify_channel_enabled","notify_channel_enabled","notify_channel_test","notify_channel_removed"],[entry[0] for entry in self.audit])
        host=self.base.split("//")[1]
        for event,detail,success in self.audit:
            self.assertIn(host,detail)
            self.assertNotIn(TOKEN,detail)
            self.assertNotIn("loya_runs",detail)
class AddressTests(ChannelCase):
    def test_refused_addresses(self):
        refused=("ftp://example.org","file:///etc/passwd","example.org","https://user:pass@example.org","https://token@example.org","http://169.254.169.254","http://169.254.170.2/x","http://100.100.100.200","http://[fd00:ec2::254]","http://[::ffff:169.254.169.254]","http://169.254.10.20","http://[fe80::1]","http://0.0.0.0","http://224.0.0.1","http://metadata.google.internal","http://metadata","https://example.org/?token=abc","https://example.org/#x","https://exa mple.org","https://example.org\\@evil.example","https://exa_mple.org","https://","https://example.org:99999")
        for address in refused:
            with self.subTest(address=address):
                with self.assertRaises(channels.ChannelError):channels.check_server(address)
                with self.assertRaises(ValueError):self.add(server=address)
        self.assertEqual([],channels.list_channels()["channels"])
        self.assertEqual({},self.keyring.items)
    def test_accepted_addresses_are_normalized_and_show_the_host(self):
        self.assertEqual({"url":"https://ntfy.example.org:8443/push","scheme":"https","host":"ntfy.example.org:8443","loopback":False},channels.check_server(" HTTPS://Ntfy.Example.org:8443/push/ "))
        self.assertTrue(channels.check_server("http://127.0.0.1:8080")["loopback"])
        self.assertEqual("192.168.1.20",channels.check_server("http://192.168.1.20")["host"])
        saved=self.add(server="http://192.168.1.20")
        self.assertEqual("192.168.1.20",saved["host"])
        self.assertTrue(any("not HTTPS" in line for line in saved["warnings"]))
    def test_only_an_exact_loopback_host_skips_the_plain_http_warning(self):
        for address in ("http://localhost","http://localhost.:8080","http://127.0.0.1:2586","http://127.10.20.30","http://[::1]:80"):
            with self.subTest(address=address):self.assertTrue(channels.check_server(address)["loopback"])
        for address in ("http://localhost.example.com","http://127.0.0.1.example.com","http://mylocalhost","http://localhost-dev.example.org","http://127.1"):
            with self.subTest(address=address):
                self.assertFalse(channels.check_server(address)["loopback"])
                saved=self.add(server=address,token="")
                self.assertTrue(any("not HTTPS" in line for line in saved["warnings"]))
    def test_a_stored_address_is_checked_again_before_sending(self):
        saved=self.add()
        raw=channels.get_raw(saved["id"])
        raw["server"]="http://169.254.169.254"
        result=channels.deliver(raw,"Title","Text")
        self.assertFalse(result["ok"])
        self.assertIn("metadata",result["message"])
        self.assertEqual([],Handler.seen)
    def test_topic_room_and_token_checks(self):
        for kind,topic in (("ntfy","a/b"),("ntfy",""),("ntfy","x"*65),("matrix","#alias:example.org"),("matrix","!a b:example.org"),("matrix","")):
            with self.subTest(kind=kind,topic=topic):
                with self.assertRaises(ValueError):self.add(kind,topic=topic)
        for kind,token in (("gotify",""),("matrix",""),("ntfy","a b"),("ntfy","a\r\nX-Injected: 1"),("gotify","x"*5000)):
            with self.subTest(kind=kind,token=token[:20]):
                with self.assertRaises(ValueError):self.add(kind,token=token)
        self.assertFalse(self.add("ntfy",token="")["token_stored"])
    def test_tls_checks_are_on_by_default_and_off_warns(self):
        saved=self.add()
        self.assertTrue(saved["verify_tls"])
        with mock.patch.object(channels._flow_nodes(),"http_request",return_value={"status":200}) as request:
            channels.deliver(channels.get_raw(saved["id"]),"Title","Text")
            self.assertIs(True,request.call_args[0][5])
            self.assertIs(False,request.call_args[0][6])
            self.assertEqual(channels.TIMEOUT_SECONDS,request.call_args[0][4])
        lab=self.add(verify_tls=False)
        self.assertTrue(any("certificate checks are off" in line for line in lab["warnings"]))
        self.assertIn("notify_channel_tls_off",[entry[0] for entry in self.audit])
class RequestTests(ChannelCase):
    def test_ntfy_request(self):
        self.add("ntfy")
        self.finish()
        seen=Handler.seen[0]
        self.assertEqual(("POST","/loya_runs"),(seen["method"],seen["path"]))
        self.assertEqual("Bearer "+TOKEN,seen["headers"]["authorization"])
        self.assertEqual("LOYA NG: scheduled run finished",seen["headers"]["title"])
        self.assertEqual("3",seen["headers"]["priority"])
        self.assertTrue(seen["headers"]["content-type"].startswith("text/plain"))
        self.assertEqual("A scheduled run finished: 1 done.",seen["body"])
    def test_ntfy_without_a_token_and_failed_priority(self):
        self.add("ntfy",token="")
        self.finish("failed")
        seen=Handler.seen[0]
        self.assertNotIn("authorization",seen["headers"])
        self.assertEqual("4",seen["headers"]["priority"])
    def test_gotify_request(self):
        self.add("gotify")
        self.finish("failed")
        seen=Handler.seen[0]
        self.assertEqual(("POST","/message"),(seen["method"],seen["path"]))
        self.assertEqual(TOKEN,seen["headers"]["x-gotify-key"])
        self.assertNotIn("authorization",seen["headers"])
        self.assertEqual("application/json",seen["headers"]["content-type"])
        self.assertEqual({"title":"LOYA NG: scheduled run failed","message":"A scheduled run failed: 1 failed.","priority":7},json.loads(seen["body"]))
    def test_matrix_request(self):
        self.add("matrix")
        self.finish()
        seen=Handler.seen[0]
        self.assertEqual("PUT",seen["method"])
        self.assertRegex(seen["path"],r"^/_matrix/client/v3/rooms/%21room123%3Aexample\.org/send/m\.room\.message/loya[0-9a-f]{32}$")
        self.assertEqual("Bearer "+TOKEN,seen["headers"]["authorization"])
        self.assertEqual({"msgtype":"m.text","body":"LOYA NG: scheduled run finished\nA scheduled run finished: 1 done."},json.loads(seen["body"]))
    def test_a_server_path_prefix_is_kept(self):
        self.add("gotify",server=self.base+"/gotify/")
        self.finish()
        self.assertEqual("/gotify/message",Handler.seen[0]["path"])
    def test_a_title_that_is_not_ascii_is_encoded_for_the_header(self):
        request=channels.build_request({"type":"ntfy","server":self.base,"topic":"t"},"","Pr\u00fcfung","Text")
        self.assertEqual("=?UTF-8?B?UHLDvGZ1bmc=?=",dict(request["headers"])["Title"])
    def test_send_test_records_the_last_result(self):
        saved=channels.save({"type":"gotify","server":self.base,"token":TOKEN})
        answer=channels.send_test(saved["id"])
        self.assertTrue(answer["result"]["ok"])
        self.assertEqual("LOYA NG test message",json.loads(Handler.seen[0]["body"])["title"])
        last=channels.get(saved["id"])["last"]
        self.assertEqual((True,200,True),(last["ok"],last["status"],last["test"]))
        Handler.answers.append((401,()))
        answer=channels.send_test(saved["id"])
        self.assertEqual((False,401),(answer["result"]["ok"],answer["result"]["status"]))
        self.assertIn("Check the token",channels.get(saved["id"])["last"]["message"])
        with self.assertRaisesRegex(ValueError,"Save the channel first"):channels.send_test("nc_000000000000")
class ContentTests(ChannelCase):
    def test_minimal_detail_carries_no_names(self):
        self.add("gotify")
        self.finish("partial",{"name":"Client Acme nightly","kind":"rescan"},[{"target_id":"1","name":"acme-web01","state":"done","reason":"","run_ref":"","diff":{"new":3,"closed":1,"changed":0,"lines":["+ 10.0.0.5 22/tcp ssh"]}},{"target_id":"2","name":"acme-db01","state":"failed","reason":"nmap: could not resolve acme-db01.internal","run_ref":""}])
        message=json.loads(Handler.seen[0]["body"])["message"]
        self.assertEqual("A scheduled run partly finished: 1 done, 1 failed. Ports: 3 added, 1 closed, 0 changed.",message)
    def test_names_detail_adds_the_schedule_and_profile_names_but_no_reasons_or_output(self):
        self.add("gotify",detail="names")
        self.finish("failed",{"name":"Nightly","kind":"chain"},[{"target_id":"1","name":"web01","state":"failed","reason":"Step 2 failed: hydra -p hunter2 10.0.0.5","run_ref":"","diff":{"new":0,"closed":0,"changed":0,"lines":["+ 10.0.0.5 22/tcp"]}}])
        message=json.loads(Handler.seen[0]["body"])["message"]
        self.assertEqual("Scheduled run 'Nightly' failed: 1 failed. Ports: 0 added, 0 closed, 0 changed. Profiles: web01 (failed).",message)
    def test_secrets_are_redacted_from_the_message(self):
        self.add("gotify",detail="names")
        with mock.patch("Cores.Services.terminal_service.known_secret_values",lambda:[SECRET]):
            self.finish("done",{"name":"Run "+SECRET+" password=Sup3rS3cret99","kind":"chain"},self.results("done","host "+SECRET))
        body=Handler.seen[0]["body"]
        self.assertNotIn(SECRET,body)
        self.assertNotIn("Sup3rS3cret99",body)
        self.assertIn("Scheduled run",body)
    def test_the_message_is_capped_and_has_no_control_characters(self):
        request=channels.build_request({"type":"gotify","server":self.base,"topic":""},TOKEN,"T\r\nitle"*50,"line\nbreak\x00\u202e"+"x"*5000)
        sent=json.loads(request["body"])
        self.assertLessEqual(len(sent["title"]),channels.TITLE_MAX)
        self.assertLessEqual(len(sent["message"]),channels.TEXT_MAX)
        self.assertNotRegex(sent["title"]+sent["message"],"[\\x00-\\x1f\u202e]")
    def test_app_alerts_are_a_count(self):
        self.add("gotify",events=["app_alerts"])
        self.assertEqual(1,channels.publish_alert(2,"Engagement Acme ends"))
        self.assertTrue(channels.wait_idle(30))
        self.assertEqual("2 app alerts.",json.loads(Handler.seen[0]["body"])["message"])
    def test_app_alerts_that_fire_go_out_as_a_count_once(self):
        from Cores.Services import alerts_service as alerts
        self.add("gotify",events=["app_alerts"])
        self.add("matrix",events=["app_alerts"],detail="names")
        notices=[{"kind":"expiry","date":"2026-12-08","days_left":7,"message":"Certificate www.acme.example of 'Acme' expires in 7 days (2026-12-08)","place":{"kind":"target","id":"a1","name":"Acme"}},{"kind":"task","date":"2026-12-09","days_left":1,"message":"Task 'Report' in 'Acme' is due tomorrow (2026-12-09)","place":{"kind":"project","id":1,"name":"Acme"}},{"kind":"expiry","date":"2026-12-09","days_left":8,"message":"Domain registration acme.example of 'Acme' expires in 8 days","place":{"kind":"target","id":"a1","name":"Acme"}}]
        answers=[notices,[],[]]
        with mock.patch.object(alerts,"due",lambda channel="app",now=None,projects=True,jobs=True,mark=True:answers.pop(0) if channel=="app" and answers else []),mock.patch.object(alerts,"_os_enabled",lambda:False):
            self.assertEqual(3,len(alerts.poll(True)["notices"]))
            self.assertTrue(channels.wait_idle(30))
            self.assertEqual([],alerts.poll(True)["notices"])
            self.assertTrue(channels.wait_idle(30))
        self.assertEqual(2,len(Handler.seen))
        bodies=[json.loads(seen["body"]) for seen in Handler.seen]
        gotify=next(body for body in bodies if "message" in body)
        matrix=next(body for body in bodies if "msgtype" in body)
        self.assertEqual("3 app alerts.",gotify["message"])
        self.assertEqual("LOYA NG alert\n3 app alerts: 2 expiry dates, 1 task.",matrix["body"])
        everything=json.dumps(bodies)
        for name in ("Acme","acme.example","Report"):self.assertNotIn(name,everything)
class FailureTests(ChannelCase):
    def test_a_failed_send_is_retried_once_then_shown_as_a_notice(self):
        saved=self.add("gotify")
        Handler.answers.extend([(500,()),(500,()),(500,())])
        self.finish()
        self.assertEqual(2,len(Handler.seen))
        last=channels.get(saved["id"])["last"]
        self.assertEqual((False,500),(last["ok"],last["status"]))
        notices=scheduler.notices()["notices"]
        self.assertEqual(1,len(notices))
        self.assertIn("did not get the message",notices[0]["message"])
        self.assertNotIn(TOKEN,json.dumps(notices)+"\n".join(self.capture.lines))
    def test_a_retry_that_works_is_a_success(self):
        saved=self.add("matrix")
        Handler.answers.append((502,()))
        self.finish()
        self.assertEqual(2,len(Handler.seen))
        self.assertEqual(Handler.seen[0]["path"],Handler.seen[1]["path"])
        self.assertTrue(channels.get(saved["id"])["last"]["ok"])
        self.assertEqual([],scheduler.notices()["notices"])
    def test_a_redirect_is_not_followed(self):
        saved=self.add("gotify")
        Handler.answers.extend([(302,(("Location",self.base+"/elsewhere"),)),(307,(("Location","http://169.254.169.254/latest"),))])
        self.finish()
        self.assertEqual(["/message","/message"],[seen["path"] for seen in Handler.seen])
        self.assertIn("redirect",channels.get(saved["id"])["last"]["message"])
    def test_an_unreachable_server_does_not_raise_and_keeps_the_token_out(self):
        closed=http.server.ThreadingHTTPServer(("127.0.0.1",0),Handler);port=closed.server_address[1];closed.server_close()
        saved=self.add("gotify",server="http://127.0.0.1:%d"%port)
        self.finish()
        last=channels.get(saved["id"])["last"]
        self.assertFalse(last["ok"])
        self.assertNotIn(TOKEN,json.dumps(last)+"\n".join(self.capture.lines)+json.dumps(scheduler.notices()))
    def test_the_scheduler_finishes_when_the_channel_code_breaks(self):
        self.add("gotify")
        row=self.approve()
        raw=schedules.raw(row["id"])
        results=[{"target_id":self.web,"name":"web01","state":"done","reason":"","run_ref":""}]
        with mock.patch.object(channels,"schedule_finished",side_effect=RuntimeError("boom "+TOKEN)):
            log_id=schedules.add_log(raw["id"],schedules.iso(schedules.utc_now()),"running")
            done=scheduler._finish(raw,log_id,results)
        self.assertEqual("done",done["state"])
        self.assertEqual("done",schedules.log(raw["id"])[0]["state"])
        self.assertNotIn(TOKEN,"\n".join(self.capture.lines))
        with mock.patch.object(channels,"_stored",side_effect=RuntimeError("settings broke")):
            log_id=schedules.add_log(raw["id"],schedules.iso(schedules.utc_now()),"running")
            self.assertEqual("done",scheduler._finish(raw,log_id,results)["state"])
        self.assertEqual([],Handler.seen)
    def test_the_scheduler_hook_sends_on_a_background_thread(self):
        self.add("gotify",detail="names")
        row=self.approve()
        raw=schedules.raw(row["id"])
        log_id=schedules.add_log(raw["id"],schedules.iso(schedules.utc_now()),"running")
        names=[]
        original=channels._send_job
        def traced(job):
            names.append(threading.current_thread().name)
            return original(job)
        with mock.patch.object(channels,"_send_job",traced):
            scheduler._finish(raw,log_id,[{"target_id":self.web,"name":"web01","state":"done","reason":"","run_ref":""}])
            self.assertTrue(channels.wait_idle(30))
        self.assertEqual([channels.THREAD_NAME],names)
        self.assertEqual("Scheduled run 'Nightly' finished: 1 done. Profiles: web01 (done).",json.loads(Handler.seen[0]["body"])["message"])
class DiagramDiffTests(ChannelCase):
    def test_a_diff_node_that_found_changes_sends_the_changes_event_as_a_count(self):
        self.add("gotify",events=["changes_found"])
        status={"nodes":{"scan":{"branch":"success","output":{"parsed":{"hosts":["10.0.0.5"]}}},"diff1":{"branch":"changed","output":{"parsed":{"changed":True,"added":["10.0.0.9 445/tcp"],"removed":[],"summary":"1 added"}}},"diff2":{"branch":"same","output":{"parsed":{"changed":False,"added":[],"removed":[]}}}}}
        with mock.patch("Cores.Services.flow_service.run_status",lambda run_ref,since=0:status):
            self.assertEqual(1,self.finish("done",{"name":"Watch","kind":"diagram"},self.results("done",run_ref="run_1")))
        self.assertEqual("A scheduled run finished: 1 done. 1 Diff check found changes.",json.loads(Handler.seen[0]["body"])["message"])
        self.assertNotIn("10.0.0.9",Handler.seen[0]["body"])
    def test_no_changes_sends_nothing_to_a_changes_only_channel(self):
        self.add("gotify",events=["changes_found"])
        with mock.patch("Cores.Services.flow_service.run_status",side_effect=ValueError("No such run.")):
            self.assertEqual(0,self.finish("done",None,self.results("done",run_ref="chain_1")))
        self.assertEqual([],Handler.seen)
if __name__=="__main__":unittest.main()
