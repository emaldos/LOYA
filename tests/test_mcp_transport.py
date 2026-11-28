import ast,inspect,json,os,socket,time,unittest
from unittest import mock
from _mcp_client import McpHarness,free_port,initialize_body,raw_status,read_text
from _isolate import ROOT
from Cores.Services import mcp_local_service
REFUSED=(400,403,404,421)
class TransportCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.harness=McpHarness(seed=False).start()
    @classmethod
    def tearDownClass(cls):
        cls.harness.stop()
    def tearDown(self):
        self.harness.unlock()
    def initialize(self,host=None,origin=None,extra=None,token=None):
        headers=self.harness.authorized_headers(token,extra)
        if origin is not None:headers["Origin"]=origin
        return self.harness.http("POST","/mcp",headers,initialize_body(),host=host)
    def assert_refused(self,reply,label):
        self.assertIn(reply.status,REFUSED,f"{label}: HTTP {reply.status} {reply.text[:120]}")
        self.assertEqual("",reply.header("mcp-session-id"),label)
        self.assertNotIn('"result"',reply.text,label)
    def assert_no_cors(self,reply,label):
        for name in reply.headers:self.assertFalse(name.startswith("access-control-"),f"{label}: {name}")
    def raw_request(self,lines,body=b""):
        return self.harness.raw(b"\r\n".join(lines)+b"\r\n\r\n"+body)
    def raw_initialize_lines(self,first_line,host_lines):
        token=self.harness.main_token().encode()
        body=initialize_body()
        return [first_line]+host_lines+[b"Authorization: Bearer "+token,b"Content-Type: application/json",b"Accept: application/json, text/event-stream",b"Content-Length: "+str(len(body)).encode(),b"Connection: close"],body
class HostHeaderTest(TransportCase):
    def test_local_hosts_are_accepted(self):
        port=self.harness.port
        for host in (f"127.0.0.1:{port}",f"localhost:{port}",f"[::1]:{port}"):
            with self.subTest(host=host):self.assertEqual(200,self.initialize(host=host).status)
    def test_unexpected_host_values_are_refused(self):
        port=self.harness.port
        hosts=[f"evil.example:{port}","attacker.example",f"localhost.attacker.example:{port}",f"127.0.0.1.nip.io:{port}",f"rebind.127.0.0.1.example:{port}","127.0.0.1:evil","localhost:evil","[::1]:evil",f"127.0.0.1:{port}.evil.example",f"127.0.0.1:{port}@evil.example",f"127.0.0.1:{port} evil.example","127.0.0.1:99999","127.0.0.1:",f"127.0.0.2:{port}",f"127.1:{port}",f"2130706433:{port}",f"0x7f000001:{port}",f"0177.0.0.1:{port}",f"0.0.0.0:{port}",f"[::ffff:127.0.0.1]:{port}",f"[0:0:0:0:0:0:0:1]:{port}",f"localhost.:{port}",f"[::1:{port}","127.0.0.1","localhost","[::1]"]
        for host in hosts:
            with self.subTest(host=host):self.assert_refused(self.initialize(host=host),host)
    def test_sa_121_host_with_a_non_numeric_port_is_refused_by_loya_itself(self):
        for host in ("127.0.0.1:evil","localhost:evil.example","[::1]:x","127.0.0.1:80:80","127.0.0.1:+80","127.0.0.1:\u0661\u0662","127.0.0.1:123456"):
            with self.subTest(host=host):self.assertFalse(mcp_local_service._host_ok(host))
        for host in ("127.0.0.1:8765","localhost:1","[::1]:65535","::1","localhost"):
            with self.subTest(host=host):self.assertTrue(mcp_local_service._host_ok(host))
    def test_missing_empty_and_duplicate_host_are_refused(self):
        port=str(self.harness.port).encode()
        cases={"missing host on HTTP/1.1":(b"POST /mcp HTTP/1.1",[]),"missing host on HTTP/1.0":(b"POST /mcp HTTP/1.0",[]),"empty host":(b"POST /mcp HTTP/1.1",[b"Host: "]),"duplicate host, evil second":(b"POST /mcp HTTP/1.1",[b"Host: 127.0.0.1:"+port,b"Host: evil.example:"+port]),"duplicate host, evil first":(b"POST /mcp HTTP/1.1",[b"Host: evil.example:"+port,b"Host: 127.0.0.1:"+port]),"absolute form to another host":(b"POST http://evil.example/mcp HTTP/1.1",[b"Host: 127.0.0.1:"+port])}
        for label,(first_line,host_lines) in cases.items():
            with self.subTest(case=label):
                lines,body=self.raw_initialize_lines(first_line,host_lines)
                response=self.raw_request(lines,body)
                self.assertIn(raw_status(response),REFUSED,f"{label}: {response[:120]}")
                self.assertNotIn(b"mcp-session-id",response.lower())
class OriginHeaderTest(TransportCase):
    def test_local_origins_are_accepted(self):
        port=self.harness.port
        for origin in (f"http://127.0.0.1:{port}",f"http://localhost:{port}",f"http://[::1]:{port}"):
            with self.subTest(origin=origin):self.assertEqual(200,self.initialize(origin=origin).status)
    def test_web_page_origins_are_refused(self):
        port=self.harness.port
        origins=["http://evil.example","https://evil.example",f"http://evil.example:{port}","null","",f"http://localhost.evil.example:{port}",f"http://127.0.0.1.nip.io:{port}","http://localhost:evil","http://localhost@evil.example",f"http://evil.example@localhost:{port}",f"http://localhost:{port}@evil.example","file://","file:///C:/test/page.html","chrome-extension://abcdefghijklmnop","moz-extension://test-example",f"http://[::ffff:127.0.0.1]:{port}",f"http://127.0.0.2:{port}",f"http://0.0.0.0:{port}",f"ws://localhost:{port}",f"http://localhost:{port}/page",f"http://localhost:{port}?x=1",f"http://localhost:{port}#x"]
        for origin in origins:
            with self.subTest(origin=origin):self.assert_refused(self.initialize(origin=origin),origin)
    def test_sa_121_origin_rules_reject_userinfo_paths_and_bad_ports(self):
        for origin in ("http://localhost:evil","http://user@localhost","http://localhost/path","http://localhost:8765/x","http://localhost?x","http://localhost:99999","null",""):
            with self.subTest(origin=origin):self.assertFalse(mcp_local_service._origin_ok(origin))
        for origin in (None,"http://localhost","http://localhost:8765","https://127.0.0.1:1","http://[::1]:8765","http://localhost:8765/"):
            with self.subTest(origin=origin):self.assertTrue(mcp_local_service._origin_ok(origin))
    def test_foreign_origin_is_refused_on_every_method(self):
        headers=self.harness.authorized_headers(extra={"Origin":"http://evil.example"})
        for method in ("GET","POST","DELETE","OPTIONS","PUT"):
            with self.subTest(method=method):self.assert_refused(self.harness.http(method,"/mcp",headers,initialize_body() if method in ("POST","PUT") else b""),method)
class CorsTest(TransportCase):
    def test_preflight_never_allows_a_web_page(self):
        port=self.harness.port
        for origin in ("http://evil.example",f"http://localhost:{port}"):
            with self.subTest(origin=origin):
                reply=self.harness.http("OPTIONS","/mcp",{"Origin":origin,"Access-Control-Request-Method":"POST","Access-Control-Request-Headers":"authorization, content-type, mcp-session-id"})
                self.assertNotIn(reply.status,(200,204))
                self.assert_no_cors(reply,origin)
    def test_no_response_carries_cors_allow_headers(self):
        port=self.harness.port
        replies={"allowed origin":self.initialize(origin=f"http://localhost:{port}"),"no origin":self.initialize(),"no token":self.harness.http("POST","/mcp",{"Content-Type":"application/json","Origin":f"http://localhost:{port}"},initialize_body()),"foreign origin":self.initialize(origin="http://evil.example")}
        for label,reply in replies.items():
            with self.subTest(case=label):self.assert_no_cors(reply,label)
    def test_simple_cross_site_requests_cannot_reach_tools(self):
        form=b'{"jsonrpc":"2.0","id":1,"method":"tools/list"}'
        cases={"text/plain from a page":{"Content-Type":"text/plain","Origin":"http://evil.example"},"form post from a page":{"Content-Type":"application/x-www-form-urlencoded","Origin":"http://evil.example"},"text/plain with a token and no origin":{"Content-Type":"text/plain","Authorization":"Bearer "+self.harness.main_token()}}
        for label,headers in cases.items():
            with self.subTest(case=label):
                reply=self.harness.http("POST","/mcp",headers,form)
                self.assertIn(reply.status,(400,401,403,406,415),f"{label}: {reply.status}")
                self.assertNotIn('"tools"',reply.text)
class LoopbackBindingTest(TransportCase):
    def listening_addresses(self):
        server=mcp_local_service._server
        return [sock.getsockname()[0] for listener in getattr(server,"servers",[]) or [] for sock in getattr(listener,"sockets",[]) or []]
    def test_server_listens_on_loopback_only(self):
        addresses=self.listening_addresses()
        self.assertTrue(addresses)
        for address in addresses:self.assertEqual("127.0.0.1",address)
    def test_server_is_not_reachable_on_another_local_address(self):
        candidates=set()
        try:
            for family,_type,_proto,_name,address in self.harness.guard.original_getaddrinfo(socket.gethostname(),None,socket.AF_INET):
                if not address[0].startswith("127."):candidates.add(address[0])
        except OSError:pass
        route_probe=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
        try:
            self.harness.guard.original_connect(route_probe,("192.0.2.1",9))
            if not route_probe.getsockname()[0].startswith(("127.","0.")):candidates.add(route_probe.getsockname()[0])
        except OSError:pass
        finally:
            route_probe.close()
        if not candidates:self.skipTest("this machine has no non loopback IPv4 address")
        for address in candidates:
            with self.subTest(address=address):
                probe=socket.socket(socket.AF_INET,socket.SOCK_STREAM)
                probe.settimeout(2)
                try:
                    with self.assertRaises(OSError):self.harness.guard.original_connect(probe,(address,self.harness.port))
                finally:
                    probe.close()
    def test_port_fallback_only_binds_loopback(self):
        busy=socket.socket(socket.AF_INET,socket.SOCK_STREAM)
        busy.bind(("127.0.0.1",free_port()))
        busy.listen(1)
        busy_port=busy.getsockname()[1]
        try:
            mcp_local_service.stop_server()
            with mock.patch.object(mcp_local_service,"DEFAULT_PORT",busy_port):
                status=mcp_local_service.start_server(None,register_provider=False)
                self.assertNotEqual(busy_port,status["port"])
                for address in self.listening_addresses():self.assertEqual("127.0.0.1",address)
                mcp_local_service.stop_server()
                with mock.patch.object(mcp_local_service,"AUTO_PORT_TRIES",0):
                    status=mcp_local_service.start_server(None,register_provider=False)
                    self.assertNotEqual(busy_port,status["port"])
                    for address in self.listening_addresses():self.assertEqual("127.0.0.1",address)
                mcp_local_service.stop_server()
            with self.assertRaises(RuntimeError):mcp_local_service.start_server(busy_port,register_provider=False)
        finally:
            busy.close()
            mcp_local_service.stop_server()
            self.harness.start_server()
    def test_every_bind_in_the_mcp_service_is_loopback(self):
        tree=ast.parse(inspect.getsource(mcp_local_service))
        hosts=[]
        binds=[]
        for node in ast.walk(tree):
            if isinstance(node,ast.keyword) and node.arg=="host":hosts.append(ast.unparse(node.value))
            if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=="bind":binds.append(ast.unparse(node.args[0]))
        self.assertTrue(hosts)
        self.assertEqual({"'127.0.0.1'"},set(hosts))
        for bind in binds:self.assertTrue(bind.startswith("('127.0.0.1'"),bind)
    def test_standalone_http_server_entry_point_is_loopback(self):
        source=read_text(os.path.join(ROOT,"Cores","Bridge","mcp_server.py"))
        self.assertNotIn("0.0.0.0",source)
        constants={node.value for node in ast.walk(ast.parse(inspect.getsource(mcp_local_service))) if isinstance(node,ast.Constant) and isinstance(node.value,str)}
        for wildcard in ("0.0.0.0","::","[::]"):self.assertNotIn(wildcard,constants)
class LockedStateTest(TransportCase):
    def test_locked_state_answers_423_with_no_data_on_every_method(self):
        self.harness.lock()
        headers=self.harness.authorized_headers()
        for method in ("GET","POST","DELETE"):
            with self.subTest(method=method):
                reply=self.harness.http(method,"/mcp",headers,initialize_body() if method=="POST" else b"")
                self.assertEqual(423,reply.status)
                self.assertEqual(["error"],list(json.loads(reply.text)))
                self.assertEqual("",reply.header("mcp-session-id"))
                self.assert_no_cors(reply,method)
class SizeLimitTest(TransportCase):
    def test_oversized_body_is_refused(self):
        body=b'{"jsonrpc":"2.0","id":1,"method":"ping","params":{"pad":"'+b"x"*(5*1024*1024)+b'"}}'
        reply=self.harness.http("POST","/mcp",self.harness.authorized_headers(),body)
        self.assertEqual(413,reply.status)
    def test_oversized_chunked_body_is_refused(self):
        port=str(self.harness.port).encode()
        chunk=b"x"*(1024*1024)
        chunks=b"".join(hex(len(chunk))[2:].encode()+b"\r\n"+chunk+b"\r\n" for _index in range(5))+b"0\r\n\r\n"
        head=[b"POST /mcp HTTP/1.1",b"Host: 127.0.0.1:"+port,b"Authorization: Bearer "+self.harness.main_token().encode(),b"Content-Type: application/json",b"Accept: application/json, text/event-stream",b"Transfer-Encoding: chunked",b"Connection: close"]
        self.assertEqual(413,raw_status(self.harness.raw(b"\r\n".join(head)+b"\r\n\r\n"+chunks,timeout=30)))
    def test_unauthenticated_big_body_is_refused_before_it_is_read(self):
        started=time.time()
        reply=self.harness.http("POST","/mcp",{"Content-Type":"application/json"},b"x"*(3*1024*1024))
        self.assertEqual(401,reply.status)
        self.assertLess(time.time()-started,20)
    def test_oversized_headers_and_request_line_are_refused(self):
        port=str(self.harness.port).encode()
        cases={"one big header":[b"GET /mcp HTTP/1.1",b"Host: 127.0.0.1:"+port,b"X-Test-Padding: "+b"a"*(64*1024),b"Connection: close"],"many headers":[b"GET /mcp HTTP/1.1",b"Host: 127.0.0.1:"+port]+[b"X-Test-%d: %s" % (index,b"b"*40) for index in range(1000)]+[b"Connection: close"],"long request line":[b"GET /mcp?"+b"c"*(64*1024)+b" HTTP/1.1",b"Host: 127.0.0.1:"+port,b"Connection: close"]}
        for label,lines in cases.items():
            with self.subTest(case=label):
                status=raw_status(self.raw_request(lines))
                self.assertIn(status,(0,400,413,414,431),label)
    def test_sa_124_loya_caps_header_count_and_size_itself(self):
        small=[(b"host",b"127.0.0.1:1")]
        self.assertIsNone(mcp_local_service._headers_too_large({"headers":small,"query_string":b""}))
        self.assertEqual(431,mcp_local_service._headers_too_large({"headers":small+[(b"x-test-%d" % index,b"v") for index in range(mcp_local_service.MAX_HEADER_COUNT)]})[0])
        self.assertEqual(431,mcp_local_service._headers_too_large({"headers":small+[(b"x-test",b"a"*mcp_local_service.MAX_HEADER_BYTES)]})[0])
        self.assertEqual(414,mcp_local_service._headers_too_large({"headers":small,"query_string":b"q"*(mcp_local_service.MAX_HEADER_BYTES+1)})[0])
        port=str(self.harness.port).encode()
        lines=[b"POST /mcp HTTP/1.1",b"Host: 127.0.0.1:"+port,b"Authorization: Bearer "+self.harness.main_token().encode()]+[b"X-Test-%d: %s" % (index,b"b"*40) for index in range(300)]+[b"Content-Length: 0",b"Connection: close"]
        self.assertEqual(431,raw_status(self.raw_request(lines)))
    def test_service_still_answers_after_the_limit_cases(self):
        self.assertEqual(200,self.initialize().status)
if __name__=="__main__":
    unittest.main()
