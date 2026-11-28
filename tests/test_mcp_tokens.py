import asyncio,base64,inspect,io,json,logging,os,stat,subprocess,sys,unittest
from unittest import mock
from _mcp_client import McpHarness,McpClient,WINDOWS_OWNER_ONLY_TRUSTEES,current_user_trustees,dacl_trustees,initialize_body,raw_status,read_text,result_text,windows_dacl
from Cores import common_db
from Cores import hidden_process
from Cores.Services import ai_service
from Cores.Services import ext_agents_service
from Cores.Services import ext_connections_service
from Cores.Services import mcp_local_service
from Cores.Services import security_service
from Cores.Update import health_check
UNAUTHORIZED=401
class TokenCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.harness=McpHarness().start()
    @classmethod
    def tearDownClass(cls):
        cls.harness.stop()
    def tearDown(self):
        self.harness.unlock()
        ai_service.revoke_session_grant()
    def initialize_with_header(self,authorization):
        headers={"Content-Type":"application/json","Accept":"application/json, text/event-stream"}
        if authorization is not None:headers["Authorization"]=authorization
        return self.harness.http("POST","/mcp",headers,initialize_body())
    def tool_events(self):
        return [event["detail"] for event in security_service.list_audit_events(500) if event["event"]=="ai_tool"]
class MissingAndWrongTokenTest(TokenCase):
    def test_no_token_is_refused_before_any_tool_runs(self):
        before=len(self.tool_events())
        reply=self.initialize_with_header(None)
        self.assertEqual(UNAUTHORIZED,reply.status)
        self.assertIn("Bearer",reply.header("www-authenticate"))
        self.assertEqual("",reply.header("mcp-session-id"))
        client=self.harness.client("token-none-session")
        reply=client.post({"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"notes_list","arguments":{}}},token="")
        self.assertEqual(UNAUTHORIZED,reply.status)
        self.assertEqual(before,len(self.tool_events()))
    def test_malformed_tokens_are_refused(self):
        token=self.harness.main_token()
        cases=["","Bearer","Bearer ","Bearer    ",token,"Token "+token,"Basic "+base64.b64encode(("test:"+token).encode()).decode(),"Bearer "+token+" extra","Bearer "+token+token,"Bearer "+token[:-1],"Bearer "+token[1:],"Bearer "+"a"*8000,"Bearer "+token+",Bearer "+token,"Bearer \""+token+"\""]
        for authorization in cases:
            with self.subTest(authorization=authorization[:40]):self.assertEqual(UNAUTHORIZED,self.initialize_with_header(authorization).status)
    def test_control_and_non_ascii_bytes_in_the_token_are_refused(self):
        token=self.harness.main_token().encode()
        port=str(self.harness.port).encode()
        body=initialize_body()
        for presented in (token+b"\x00",token[:-1]+b"\xe9",b"\xff"*43,token[:8]+b"\x01"+token[8:]):
            with self.subTest(presented=presented[-4:]):
                request=b"POST /mcp HTTP/1.1\r\nHost: 127.0.0.1:"+port+b"\r\nAuthorization: Bearer "+presented+b"\r\nContent-Type: application/json\r\nAccept: application/json, text/event-stream\r\nContent-Length: "+str(len(body)).encode()+b"\r\nConnection: close\r\n\r\n"+body
                self.assertIn(raw_status(self.harness.raw(request)),(400,UNAUTHORIZED))
    def test_token_in_the_query_string_is_not_accepted(self):
        token=self.harness.main_token()
        headers={"Content-Type":"application/json","Accept":"application/json, text/event-stream"}
        for path in (f"/mcp?access_token={token}",f"/mcp?token={token}"):
            with self.subTest(path=path[:24]):self.assertEqual(UNAUTHORIZED,self.harness.http("POST",path,headers,initialize_body()).status)
    def test_wrong_token_is_refused(self):
        for token in ("wrong-token-test-"+"x"*26,"fake-token-example"):
            with self.subTest(token=token):self.assertEqual(UNAUTHORIZED,self.initialize_with_header("Bearer "+token).status)
    def test_bearer_scheme_is_case_insensitive_but_the_token_is_not(self):
        token=self.harness.main_token()
        self.assertEqual(200,self.initialize_with_header("bearer "+token).status)
        self.assertEqual(200,self.initialize_with_header("BEARER "+token).status)
        swapped=token.swapcase()
        if swapped!=token:self.assertEqual(UNAUTHORIZED,self.initialize_with_header("Bearer "+swapped).status)
class RevokedAndStaleTokenTest(TokenCase):
    def test_revoked_client_token_is_refused_even_inside_its_session(self):
        client=self.harness.client("token-revoked")
        self.assertTrue(client.list_tools())
        self.harness.revoke_token(client.token)
        reply=client.post({"jsonrpc":"2.0","id":9,"method":"tools/list"})
        self.assertEqual(UNAUTHORIZED,reply.status)
        self.assertEqual(UNAUTHORIZED,self.initialize_with_header("Bearer "+client.token).status)
    def test_revoked_connection_token_is_refused(self):
        token="connection-token-test-"+os.urandom(8).hex()
        ext_connections_service._write_conn("claude_code",{"tool":"claude_code","token":token,"port":self.harness.port})
        try:
            client=self.harness.client("token-connection",token=token)
            self.assertTrue(client.list_tools())
        finally:
            ext_connections_service._delete_conn("claude_code")
        self.assertEqual(UNAUTHORIZED,client.post({"jsonrpc":"2.0","id":4,"method":"tools/list"}).status)
        self.assertEqual(UNAUTHORIZED,self.initialize_with_header("Bearer "+token).status)
    def test_token_from_a_previous_server_start_is_refused(self):
        old_main=self.harness.main_token()
        old_client=self.harness.issue_token("token-previous-start")
        self.assertEqual(200,self.initialize_with_header("Bearer "+old_client).status)
        old_port=self.harness.port
        self.harness.restart()
        self.assertNotEqual(old_main,self.harness.main_token())
        for token in (old_main,old_client):
            with self.subTest(token=token[:4]):self.assertEqual(UNAUTHORIZED,self.initialize_with_header("Bearer "+token).status)
        self.assertEqual(200,self.initialize_with_header("Bearer "+self.harness.main_token()).status)
        self.assertNotEqual(0,old_port)
class LockTest(TokenCase):
    def test_valid_token_after_lock_gets_423_with_no_data(self):
        client=self.harness.client("token-lock")
        self.harness.lock()
        replies=[self.initialize_with_header("Bearer "+client.token),client.post({"jsonrpc":"2.0","id":5,"method":"tools/list"}),client.post({"jsonrpc":"2.0","id":6,"method":"tools/call","params":{"name":"notes_list","arguments":{}}}),client.post({"jsonrpc":"2.0","method":"notifications/initialized"}),client.listen(1.0),self.harness.http("DELETE","/mcp",client.headers(),b"")]
        for reply in replies:
            with self.subTest(status=reply.status):
                self.assertEqual(423,reply.status)
                self.assertEqual({"error"},set(json.loads(reply.text)))
                self.assertEqual("",reply.header("mcp-session-id"))
                self.assertNotIn("Test note",reply.text)
    def test_no_token_while_locked_is_still_401(self):
        self.harness.lock()
        self.assertEqual(UNAUTHORIZED,self.initialize_with_header(None).status)
    def test_same_token_and_session_work_again_after_unlock(self):
        client=self.harness.client("token-unlock")
        self.harness.lock()
        self.assertEqual(423,client.post({"jsonrpc":"2.0","id":7,"method":"tools/list"}).status)
        self.harness.unlock()
        self.assertTrue(client.list_tools())
        self.assertIn("Test note",result_text(client.call_tool("notes_list",{})))
    def test_tool_layer_refuses_too_when_the_lock_lands_mid_session(self):
        from Cores.Bridge import mcp_server
        self.harness.lock()
        with self.assertRaises(ValueError):mcp_server._check("notes_list",{})
class ConstantTimeTest(TokenCase):
    def count_comparisons(self,module,presented):
        calls=[]
        original=module.hmac.compare_digest
        def counting(first,second):
            calls.append(1)
            return original(first,second)
        with mock.patch.object(module.hmac,"compare_digest",counting):module.resolve_token(presented)
        return len(calls)
    def test_every_live_token_is_compared_whether_or_not_one_matches(self):
        first=self.harness.issue_token("constant-first")
        last=self.harness.issue_token("constant-last")
        with mock.patch.object(mcp_local_service,"_token_resolvers",[]):
            counts={name:self.count_comparisons(mcp_local_service,value) for name,value in (("main",self.harness.main_token()),("first",first),("last",last),("wrong","wrong-token-test-"+"y"*26))}
        self.assertEqual(1,len(set(counts.values())),counts)
        self.assertGreaterEqual(counts["main"],3)
    def test_connection_tokens_are_compared_in_constant_time(self):
        ext_connections_service._write_conn("claude_code",{"tool":"claude_code","token":"connection-token-test-a"+"a"*20,"port":1})
        ext_connections_service._write_conn("codex_cli",{"tool":"codex_cli","token":"connection-token-test-b"+"b"*20,"port":1})
        try:
            counts={value:self.count_comparisons(ext_connections_service,value) for value in ("connection-token-test-a"+"a"*20,"connection-token-test-b"+"b"*20,"wrong-token-test")}
        finally:
            ext_connections_service._delete_conn("claude_code")
            ext_connections_service._delete_conn("codex_cli")
        self.assertEqual({2},set(counts.values()),counts)
    def test_token_checks_never_use_plain_equality(self):
        for function in (mcp_local_service.resolve_token,ext_connections_service.resolve_token):
            source=inspect.getsource(function)
            with self.subTest(function=function.__module__):
                self.assertIn("compare_digest",source)
                self.assertNotIn("==",source)
                self.assertNotIn(" in _client_tokens",source)
class SessionBindingTest(TokenCase):
    def test_sa_120_client_b_token_cannot_continue_client_a_session(self):
        first=self.harness.client("binding-a")
        second=self.harness.client("binding-b")
        before=len(self.tool_events())
        reply=second.post({"jsonrpc":"2.0","id":11,"method":"tools/call","params":{"name":"notes_list","arguments":{}}},session_id=first.session_id)
        self.assertEqual(404,reply.status)
        self.assertNotIn("Test note",reply.text)
        self.assertEqual(before,len(self.tool_events()))
        self.assertEqual(404,second.post({"jsonrpc":"2.0","id":12,"method":"tools/list"},session_id=first.session_id).status)
        self.assertEqual(404,second.listen(1.0,session_id=first.session_id).status)
        self.assertEqual(404,self.harness.http("DELETE","/mcp",second.headers(session_id=first.session_id),b"").status)
        self.assertTrue(first.list_tools())
    def test_sa_120_main_token_cannot_continue_an_agent_session(self):
        agent=self.harness.client("binding-agent")
        external=McpClient(self.harness,self.harness.main_token(),"binding-external")
        external.session_id=agent.session_id
        external.protocol_version=agent.protocol_version
        self.assertEqual(404,external.post({"jsonrpc":"2.0","id":13,"method":"tools/list"}).status)
        agent_on_external=self.harness.client("binding-external-owner",token=self.harness.main_token())
        intruder=McpClient(self.harness,agent.token,"binding-intruder")
        intruder.session_id=agent_on_external.session_id
        self.assertEqual(404,intruder.post({"jsonrpc":"2.0","id":14,"method":"tools/list"}).status)
    def test_sa_120_session_id_alone_is_not_authentication(self):
        owner=self.harness.client("binding-owner")
        reply=owner.post({"jsonrpc":"2.0","id":15,"method":"tools/list"},token="")
        self.assertEqual(UNAUTHORIZED,reply.status)
    def test_each_token_gets_its_own_principal(self):
        self.assertNotEqual(mcp_local_service.token_principal("test-a"),mcp_local_service.token_principal("test-b"))
        self.assertEqual(mcp_local_service.token_principal("test-a"),mcp_local_service.token_principal("test-a"))
        self.assertNotIn("test-a",mcp_local_service.token_principal("test-a"))
class NoPassthroughTest(TokenCase):
    def run_guard(self,headers):
        seen={}
        async def downstream(scope,receive,send):
            seen["scope"]=scope
            await send({"type":"http.response.start","status":200,"headers":[]})
            await send({"type":"http.response.body","body":b""})
        guard=mcp_local_service.AuthGuard(downstream,locked=lambda:False)
        async def receive():return {"type":"http.request","body":b"","more_body":False}
        async def send(message):pass
        scope={"type":"http","method":"POST","path":"/mcp","headers":[(name.encode("latin-1"),value.encode("latin-1")) for name,value in headers]}
        asyncio.run(guard(scope,receive,send))
        return seen.get("scope")
    def test_sa_122_the_bearer_token_never_reaches_the_tool_layer(self):
        token=self.harness.issue_token("passthrough")
        scope=self.run_guard([("host","127.0.0.1:1"),("authorization","Bearer "+token),("x-loya-client",json.dumps({"label":"LOYA AI"}))])
        self.assertIsNotNone(scope)
        names=[name.decode("latin-1").lower() for name,_value in scope["headers"]]
        self.assertNotIn("authorization",names)
        self.assertEqual(1,names.count("x-loya-client"))
        flattened=json.dumps([[name.decode("latin-1"),value.decode("latin-1")] for name,value in scope["headers"]])
        self.assertNotIn(token,flattened)
        self.assertEqual("",scope["user"].access_token.token)
        self.assertNotIn(token,scope["user"].access_token.client_id)
        self.assertNotIn(token,json.dumps(scope["user"].access_token.model_dump()))
    def test_agent_tokens_only_point_at_the_local_server(self):
        with mock.patch.object(ext_agents_service,"codex_path",return_value="codex-test"):argv=ext_agents_service.codex_argv({"sandbox":"read-only"},"workspace",f"http://127.0.0.1:{self.harness.port}/mcp",None)
        token=self.harness.issue_token("codex-argv")
        self.assertNotIn(token," ".join(argv))
        self.assertTrue(any("bearer_token_env_var" in part for part in argv))
        self.assertTrue(any(part.startswith('mcp_servers.loya.url="http://127.0.0.1:') for part in argv))
        self.assertNotIn("--token",ext_connections_service.bridge_argv("claude_code"))
class FilePermissionTest(unittest.TestCase):
    def setUp(self):
        self.harness=McpHarness(seed=False).start()
    def tearDown(self):
        self.harness.stop()
    def assert_owner_only(self,path,is_directory=False):
        if os.name=="nt":
            trustees=dacl_trustees(windows_dacl(path))
            allowed=set(WINDOWS_OWNER_ONLY_TRUSTEES)|current_user_trustees()
            self.assertTrue(trustees,path)
            self.assertEqual(set(),trustees-allowed,f"{path}: {windows_dacl(path)}")
        else:
            mode=stat.S_IMODE(os.stat(path).st_mode)
            self.assertEqual(0,mode&0o077,f"{path}: {oct(mode)}")
            self.assertEqual(0o700 if is_directory else 0o600,mode&0o700 if is_directory else mode,f"{path}: {oct(mode)}")
    def permissive_data_folder(self):
        parent=os.path.join(self.harness.data_dir,"simulated-app-root")
        os.makedirs(parent)
        if os.name=="nt":
            result=subprocess.run(["icacls",parent,"/grant","*S-1-5-32-545:(OI)(CI)(RX)"],capture_output=True,text=True,timeout=30,creationflags=hidden_process.hidden_process_flags())
            self.assertEqual(0,result.returncode,result.stderr or result.stdout)
        data=os.path.join(parent,"Data")
        os.makedirs(data)
        if os.name=="nt":self.assertIn("BU",dacl_trustees(windows_dacl(data)))
        else:os.chmod(data,0o755)
        return data
    def test_connection_files_are_readable_only_by_the_user(self):
        data=self.permissive_data_folder()
        with mock.patch.object(common_db,"data_dir",lambda:data):
            security_service._harden_windows_acls([data]) if os.name=="nt" else security_service.harden_data_permissions(os.path.dirname(data))
            ext_connections_service._write_conn("claude_code",{"tool":"claude_code","token":"connection-token-test-acl","port":1})
            try:
                path=ext_connections_service.connection_file("claude_code")
                self.assert_owner_only(path)
                self.assert_owner_only(ext_connections_service.connections_dir(),True)
            finally:
                ext_connections_service._delete_conn("claude_code")
    def test_agent_mcp_json_is_readable_only_by_the_user_and_removed_after_the_run(self):
        data=self.permissive_data_folder()
        seen={}
        def fake_popen(argv,**keywords):
            payload_file=ext_agents_service._run_dir()
            files=[os.path.join(payload_file,name) for name in os.listdir(payload_file) if name.endswith(".mcp.json")]
            seen["files"]=files
            for path in files:
                seen.setdefault("contents",[]).append(json.loads(read_text(path)))
                self.assert_owner_only(path)
            raise OSError("test harness: no agent process is started")
        with mock.patch.object(common_db,"data_dir",lambda:data):
            security_service._harden_windows_acls([data]) if os.name=="nt" else security_service.harden_data_permissions(os.path.dirname(data))
            with mock.patch.object(ext_agents_service,"_preflight",lambda provider,session_id:{"auth":"api_key","model":"","effort":""}),mock.patch.object(ext_agents_service,"get_api_key",lambda provider:"sk-ant-fake-test-key"),mock.patch.object(ext_agents_service,"_mirror_personal_skills",lambda provider:None),mock.patch.object(ext_agents_service,"install_bundled_skills",lambda folder:{}),mock.patch.object(ext_agents_service.subprocess,"Popen",fake_popen):
                with self.assertRaises(ext_agents_service.ExtAgentError):ext_agents_service.start_run("claude","test-acl-session","hello test")
            self.assertEqual(1,len(seen.get("files") or []))
            self.assertFalse(os.path.exists(seen["files"][0]))
        server=seen["contents"][0]["mcpServers"]["loya"]
        self.assertTrue(server["url"].startswith("http://127.0.0.1:"))
        token=server["headers"]["Authorization"].split(" ",1)[1]
        self.assertIsNone(mcp_local_service.resolve_token(token))
class TokensNeverLeakTest(TokenCase):
    def test_tokens_never_appear_in_logs_errors_or_tools_list(self):
        captured=io.StringIO()
        handler=logging.StreamHandler(captured)
        handler.setLevel(logging.DEBUG)
        logger_names=["","mcp","uvicorn","uvicorn.error","uvicorn.access","starlette","Note","Target","Commands","Search"]
        previous={}
        for name in logger_names:
            logger=logging.getLogger(name)
            previous[name]=logger.level
            logger.setLevel(logging.DEBUG)
        quieted={existing:existing.level for existing in logging.getLogger().handlers}
        for existing in quieted:existing.setLevel(logging.CRITICAL)
        logging.getLogger().addHandler(handler)
        stderr=io.StringIO()
        main_token=self.harness.main_token()
        client_token=self.harness.issue_token("leak-check")
        revoked_token=self.harness.issue_token("leak-check-revoked")
        wrong_token="wrong-token-test-"+os.urandom(12).hex()
        replies=[]
        try:
            with mock.patch.object(sys,"stderr",stderr):
                client=self.harness.client("leak-check",token=client_token)
                external=self.harness.client("leak-check-external",token=main_token)
                tools=client.list_tools()
                replies.append(json.dumps(tools))
                for name,arguments in (("notes_list",{}),("notes_get",{"note_id":999999}),("targets_list",{}),("settings_get",{}),("app_context",{})):
                    replies.append(json.dumps(client.call_tool(name,arguments)))
                    replies.append(json.dumps(external.call_tool(name,arguments)))
                ai_service.set_permission_levels({"notes_delete":"deny"})
                replies.append(json.dumps(client.call_tool("notes_delete",{"note_id":1})))
                self.harness.revoke_token(revoked_token)
                for authorization in ("Bearer "+wrong_token,"Bearer "+revoked_token,"Basic "+client_token,client_token):
                    reply=self.initialize_with_header(authorization)
                    replies.append(reply.text+json.dumps(reply.headers))
                hijack=client.post({"jsonrpc":"2.0","id":31,"method":"tools/list"},session_id=external.session_id)
                replies.append(hijack.text+json.dumps(hijack.headers))
                self.harness.lock()
                locked=client.post({"jsonrpc":"2.0","id":32,"method":"tools/list"})
                replies.append(locked.text+json.dumps(locked.headers))
                self.harness.unlock()
                replies.append(json.dumps(mcp_local_service.status()))
                replies.append(json.dumps(mcp_local_service.token_info()))
        finally:
            logging.getLogger().removeHandler(handler)
            for existing,level in quieted.items():existing.setLevel(level)
            for name,level in previous.items():logging.getLogger(name).setLevel(level)
        haystacks={"responses":"\n".join(replies),"log records":captured.getvalue(),"stderr":stderr.getvalue(),"audit log":json.dumps(security_service.list_audit_events(1000)),"approvals":json.dumps(ai_service.pending_approvals())}
        for root in (self.harness.data_dir,health_check.logs_dir()):
            for directory,_folders,files in os.walk(root):
                for name in files:
                    path=os.path.join(directory,name)
                    try:
                        with open(path,"rb") as handle:haystacks[path]=handle.read().decode("latin-1")
                    except OSError:pass
        for token in (main_token,client_token,revoked_token,wrong_token):
            for where,text in haystacks.items():
                with self.subTest(token=token[:4],where=os.path.basename(where)):self.assertNotIn(token,text)
        self.assertIn("leak-check",captured.getvalue()+haystacks["audit log"])
if __name__=="__main__":
    unittest.main()
