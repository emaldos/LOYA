import asyncio,os,ssl,sys,unittest
from unittest import mock
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import teamchat_testing as testing
from Cores.Services.teamchat import handshake,tls
class FakeSslObject:
    def __init__(self,version="TLSv1.3",suite="TLS_AES_256_GCM_SHA384",compression=None,alpn=tls.ALPN_CHAT):
        self._version,self._suite,self._compression,self._alpn=version,suite,compression,alpn
    def version(self):return self._version
    def cipher(self):return (self._suite,self._version,256)
    def compression(self):return self._compression
    def selected_alpn_protocol(self):return self._alpn
class ContextSettings(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.alpha=testing.new_identity()
        cls.bravo=testing.new_identity()
    def contexts(self):return [tls.server_context(self.alpha,[self.bravo.cert_pem]),tls.client_context(self.alpha,self.bravo.cert_pem),tls.pairing_server_context(self.alpha),tls.pairing_client_context(self.alpha)]
    def test_every_context_is_tls13_only_with_level_3(self):
        for context in self.contexts():
            self.assertEqual(context.minimum_version,ssl.TLSVersion.TLSv1_3)
            self.assertEqual(context.maximum_version,ssl.TLSVersion.TLSv1_3)
            self.assertEqual(context.security_level,3)
            self.assertTrue(context.options&ssl.OP_NO_TICKET)
            self.assertTrue(context.options&ssl.OP_NO_COMPRESSION)
            self.assertTrue(context.options&ssl.OP_NO_RENEGOTIATION)
            self.assertFalse(context.check_hostname)
            self.assertTrue(context.verify_flags&tls.NO_CHECK_TIME)
            self.assertTrue(context.verify_flags&ssl.VERIFY_X509_STRICT)
            self.assertFalse(context.post_handshake_auth)
    def test_server_sends_no_tickets(self):
        self.assertEqual(tls.server_context(self.alpha,[]).num_tickets,0)
        self.assertEqual(tls.pairing_server_context(self.alpha).num_tickets,0)
    def test_chat_contexts_require_certificates_and_pairing_does_not(self):
        contexts=self.contexts()
        self.assertEqual(contexts[0].verify_mode,ssl.CERT_REQUIRED)
        self.assertEqual(contexts[1].verify_mode,ssl.CERT_REQUIRED)
        self.assertEqual(contexts[2].verify_mode,ssl.CERT_NONE)
        self.assertEqual(contexts[3].verify_mode,ssl.CERT_NONE)
    def test_keylog_stays_off_with_environment_variable(self):
        path=os.path.join(testing.temp_folder(),"keys.log")
        with mock.patch.dict(os.environ,{"SSLKEYLOGFILE":path}):
            for context in self.contexts():self.assertIsNone(context.keylog_filename)
        self.assertFalse(os.path.exists(path))
    def test_client_context_needs_a_pin(self):
        with self.assertRaises(tls.TlsRefused):tls.client_context(self.alpha,"")
    def test_private_key_file_is_encrypted_and_removed(self):
        seen=[]
        real=tls._load_chain
        def watch(context,cert_path,key_path,password):
            with open(key_path,"rb") as handle:seen.append((key_path,handle.read(),os.path.basename(os.path.dirname(key_path))))
            real(context,cert_path,key_path,password)
        with mock.patch.object(tls,"_load_chain",watch):tls.server_context(self.alpha,[])
        key_path,data,folder=seen[0]
        self.assertTrue(data.startswith(b"-----BEGIN ENCRYPTED PRIVATE KEY-----"))
        self.assertTrue(folder.startswith("loya_tc_"))
        self.assertFalse(os.path.exists(key_path))
        self.assertFalse(os.path.exists(os.path.dirname(key_path)))
        self.assertNotIn(self.alpha.private_key().encode("ascii"),data)
class PlatformCheck(unittest.TestCase):
    def test_default_platform_passes(self):
        result=tls.check_platform()
        self.assertTrue(result["ok"],result["message"])
        self.assertTrue(set(result["suites"])<=set(tls.ALLOWED_SUITES))
    def test_ccm8_in_the_list_refuses(self):
        fake=[{"name":"TLS_AES_256_GCM_SHA384","protocol":"TLSv1.3"},{"name":"TLS_AES_128_CCM_8_SHA256","protocol":"TLSv1.3"},{"name":"ECDHE-RSA-AES128-SHA","protocol":"TLSv1.0"}]
        result=tls.check_platform(fake)
        self.assertFalse(result["ok"])
        self.assertIn("TLS_AES_128_CCM_8_SHA256",result["message"])
        self.assertIn("OPENSSL_CONF",result["message"])
    def test_empty_tls13_list_refuses(self):self.assertFalse(tls.check_platform([])["ok"])
class Negotiated(unittest.TestCase):
    def test_good_connection(self):self.assertEqual(tls.check_negotiated(FakeSslObject(),tls.ALPN_CHAT)["suite"],"TLS_AES_256_GCM_SHA384")
    def test_refusals(self):
        for fake,reason in ((FakeSslObject(version="TLSv1.2"),"tls_version"),(FakeSslObject(suite="TLS_AES_128_CCM_SHA256"),"suite"),(FakeSslObject(suite="TLS_AES_128_CCM_8_SHA256"),"suite"),(FakeSslObject(compression="zlib"),"compression"),(FakeSslObject(alpn=None),"alpn"),(FakeSslObject(alpn="loya-chat/2"),"alpn"),(None,"tls_version")):
            with self.assertRaises(tls.TlsRefused) as caught:tls.check_negotiated(fake,tls.ALPN_CHAT)
            self.assertEqual(caught.exception.reason,reason)
class LiveTls(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.alpha=testing.new_identity()
        cls.bravo=testing.new_identity()
        cls.charlie=testing.new_identity()
    def test_handshake_uses_an_allowlisted_suite_and_no_resumption(self):
        async def scenario():
            sessions=[]
            for _ in range(2):
                client,accepted,server=await testing.session_pair(self.alpha,self.bravo)
                ssl_object=client.writer.get_extra_info("ssl_object")
                sessions.append((ssl_object.version(),ssl_object.cipher()[0],ssl_object.session_reused,ssl_object.selected_alpn_protocol()))
                client.abort("done");accepted.abort("done");server.close()
            return sessions
        for version,suite,reused,alpn in testing.run(scenario()):
            self.assertEqual(version,"TLSv1.3")
            self.assertIn(suite,tls.ALLOWED_SUITES)
            self.assertFalse(reused)
            self.assertEqual(alpn,tls.ALPN_CHAT)
    def test_tls12_client_refused(self):
        async def scenario():
            server,port,outcomes=await testing.tls_listener(tls.server_context(self.alpha,[self.bravo.cert_pem]),None)
            context=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            context.check_hostname=False
            context.verify_mode=ssl.CERT_NONE
            context.maximum_version=ssl.TLSVersion.TLSv1_2
            with self.assertRaises(tls.TlsRefused):await tls.connect_tls(testing.HOST,port,context)
            await asyncio.sleep(0.2)
            server.close()
            return outcomes
        self.assertEqual(testing.run(scenario()),[("error","handshake")])
    def test_unpaired_client_certificate_refused(self):
        async def scenario():
            server,port,outcomes=await testing.tls_listener(tls.server_context(self.alpha,[self.bravo.cert_pem]),None)
            try:
                reader,writer=await tls.connect_tls(testing.HOST,port,tls.client_context(self.charlie,self.alpha.cert_pem))
                with self.assertRaises(handshake.HandshakeRefused):await handshake.client(reader,writer,self.charlie,testing.peer_record(self.alpha),timeout=3)
            except tls.TlsRefused:pass
            await asyncio.sleep(0.2)
            server.close()
            return outcomes
        self.assertEqual(testing.run(scenario()),[("error","handshake")])
    def test_other_paired_device_answering_is_refused(self):
        async def scenario():
            server,port,outcomes=await testing.tls_listener(tls.server_context(self.charlie,[self.bravo.cert_pem]),None)
            with self.assertRaises(tls.TlsRefused):await tls.connect_tls(testing.HOST,port,tls.client_context(self.bravo,self.alpha.cert_pem))
            server.close()
        testing.run(scenario())
    def test_revoked_peer_refused_after_trust_swap(self):
        async def scenario():
            contexts={"current":tls.server_context(self.alpha,[self.bravo.cert_pem])}
            outcomes=[]
            async def handle(reader,writer):
                try:
                    await tls.accept_tls(reader,writer,contexts["current"])
                    outcomes.append("tls")
                except tls.TlsRefused:outcomes.append("refused")
                writer.close()
            server,port=await testing.start_server(handle)
            reader,writer=await tls.connect_tls(testing.HOST,port,tls.client_context(self.bravo,self.alpha.cert_pem))
            writer.close()
            contexts["current"]=tls.server_context(self.alpha,[])
            try:
                reader,writer=await tls.connect_tls(testing.HOST,port,tls.client_context(self.bravo,self.alpha.cert_pem))
                await reader.read(1)
            except (tls.TlsRefused,ssl.SSLError,ConnectionError):pass
            await asyncio.sleep(0.2)
            server.close()
            return outcomes
        self.assertEqual(testing.run(scenario()),["tls","refused"])
    def test_revoked_state_refused_in_hello(self):
        async def scenario():
            lookup=lambda device:testing.peer_record(self.bravo,"revoked")
            with self.assertRaises(handshake.HandshakeRefused) as caught:await testing.session_pair(self.alpha,self.bravo,lookup=lookup)
            return caught.exception.reason
        self.assertIn(testing.run(scenario()),("revoked","closed"))
    def test_spki_mismatch_with_valid_chain_refused(self):
        async def scenario():
            result={}
            def lookup(device):
                record=testing.peer_record(self.charlie)
                record["device_id"]=device
                return record
            loop=asyncio.get_running_loop()
            refused=loop.create_future()
            server_context=tls.server_context(self.alpha,[self.bravo.cert_pem])
            async def handle(reader,writer):
                try:
                    await tls.accept_tls(reader,writer,server_context)
                    await handshake.server(reader,writer,self.alpha,lookup,timeout=3)
                    refused.set_result("accepted")
                except handshake.HandshakeRefused as error:refused.set_result(error.reason)
                writer.close()
            server,port=await testing.start_server(handle)
            reader,writer=await tls.connect_tls(testing.HOST,port,tls.client_context(self.bravo,self.alpha.cert_pem))
            try:await handshake.client(reader,writer,self.bravo,testing.peer_record(self.alpha),timeout=3)
            except handshake.HandshakeRefused:pass
            result["server"]=await refused
            server.close()
            return result
        self.assertEqual(testing.run(scenario())["server"],"pin_mismatch")
    def test_client_refuses_pin_mismatch_on_its_side(self):
        async def scenario():
            wrong=testing.peer_record(self.alpha)
            wrong["spki_sha256"]=self.charlie.spki_sha256
            with self.assertRaises(handshake.HandshakeRefused) as caught:await testing.session_pair(self.alpha,self.bravo,client_peer=wrong)
            return caught.exception.reason
        self.assertEqual(testing.run(scenario()),"pin_mismatch")
class StartTlsWithoutWaiting(unittest.TestCase):
    def test_listeners_start_tls_before_anything_can_read_the_client_hello(self):
        import inspect
        from Cores.Services.teamchat import server
        for function in (server.Runtime._pair_accept,server.Runtime._authenticate_inbound):
            source=inspect.getsource(function)
            before=source.split("tls.accept_tls(",1)[0]
            self.assertEqual(1,before.count("await "),function.__name__)
            self.assertTrue(before.rstrip().endswith("await"),function.__name__)
if __name__=="__main__":unittest.main()
