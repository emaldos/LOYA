import asyncio,os,socket,ssl,sys,time,unittest
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import teamchat_testing as testing
import teamchat_attack_testing as attack
from cryptography import x509
from Cores.Services.teamchat import frames,handshake,identity as identity_module,limits,tls
class TlsAttackBase(attack.CleanLogs,unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.alpha,alpha_store=attack.new_device()
        cls.bravo,bravo_store=attack.new_device()
        cls.charlie,charlie_store=attack.new_device()
        cls.mallory,mallory_store=attack.new_device()
        cls.class_secrets=[]
        for identity,store in ((cls.alpha,alpha_store),(cls.bravo,bravo_store),(cls.charlie,charlie_store),(cls.mallory,mallory_store)):cls.class_secrets+=attack.identity_secrets(identity,store)
        cls.folder=testing.temp_folder()
        cls.bravo_files=testing.write_plain_identity(cls.bravo,cls.folder)
        cls.mallory_files=testing.write_plain_identity(cls.mallory,cls.folder)
    @classmethod
    def tearDownClass(cls):testing.remove_folder(cls.folder)
    def refused_only(self,outcomes):
        self.assertTrue(outcomes,"the server saw nothing")
        self.assertFalse([item for item in outcomes if item[0]=="session"],outcomes)
class PythonClientAttacks(TlsAttackBase):
    def attack(self,body,peers=None,**options):
        async def scenario():
            server=await attack.ChatServer(self.alpha,peers if peers is not None else [self.bravo,self.charlie],**options).start()
            try:
                await body(server)
                return await server.wait()
            finally:server.close()
        return testing.run(scenario())
    async def try_raw(self,server,context,hello_device=None):
        try:
            reader,writer=await attack.raw_tls(server.port,context)
        except (ssl.SSLError,ConnectionError,OSError,asyncio.TimeoutError):return "tls_failed"
        try:
            await frames.send_json(writer,attack.hello_frame(hello_device or self.bravo.device_id),limits.FRAME_LIMIT_HANDSHAKE)
            await attack.closed_soon(reader)
        except (ssl.SSLError,ConnectionError,OSError,frames.FrameError):pass
        writer.transport.abort()
        return "tls_done"
    def test_tls12_and_older_client_with_the_paired_certificate_refused(self):
        for maximum in (ssl.TLSVersion.TLSv1_2,):
            async def body(server):
                context=attack.raw_client_context(*self.bravo_files,maximum=maximum)
                self.assertEqual(await self.try_raw(server,context),"tls_failed")
            outcomes=self.attack(body)
            self.assertEqual(outcomes,[("refused","handshake")])
    def test_client_without_certificate_refused(self):
        async def body(server):await self.try_raw(server,attack.raw_client_context(minimum=ssl.TLSVersion.TLSv1_3))
        self.assertEqual(self.attack(body),[("refused","handshake")])
    def test_unpaired_client_certificate_refused(self):
        async def body(server):
            with self.assertRaises((tls.TlsRefused,handshake.HandshakeRefused)):
                session=await attack.dial(self.mallory,self.alpha,server.port)
                await session.recv()
        self.refused_only(self.attack(body))
    def test_certificate_copying_a_paired_name_with_another_key_refused(self):
        bravo_name=x509.load_pem_x509_certificate(self.bravo.cert_pem.encode("ascii")).subject
        private,certificate=attack.forge_certificate(identity_module.certificate_common_name(self.bravo.device_id))
        self.assertEqual(certificate.subject,bravo_name)
        files=attack.write_pem(self.folder,"copied_name",private,certificate)
        async def body(server):await self.try_raw(server,attack.raw_client_context(*files,minimum=ssl.TLSVersion.TLSv1_3))
        self.assertEqual(self.attack(body),[("refused","handshake")])
    def minted_leaf_attack(self):
        charlie_certificate=x509.load_pem_x509_certificate(self.charlie.cert_pem.encode("ascii"))
        charlie_key=identity_module.private_key_object(self.charlie.private_key())
        private,leaf=attack.forge_certificate(identity_module.certificate_common_name(self.bravo.device_id),signer=charlie_key,issuer_name=charlie_certificate.subject,ca=False)
        files=attack.write_pem(self.folder,"minted_leaf",private,leaf,chain=(charlie_certificate,))
        passed_tls=[]
        async def body(server):
            for index,claimed in enumerate((self.bravo.device_id,self.charlie.device_id)):
                await self.try_raw(server,attack.raw_client_context(*files,minimum=ssl.TLSVersion.TLSv1_3),claimed)
                await server.wait(index+1)
            passed_tls.append(server.tls_done)
        return self.attack(body),passed_tls[0]
    def test_certificate_minted_by_a_paired_insider_is_refused_by_the_pin(self):
        outcomes,_passed_tls=self.minted_leaf_attack()
        self.refused_only(outcomes)
        self.assertEqual(len(outcomes),2)
        for outcome in outcomes:self.assertIn(outcome,(("refused","handshake"),("refused","pin_mismatch")))
    def test_certificate_minted_by_a_paired_insider_is_refused_by_tls(self):
        outcomes,passed_tls=self.minted_leaf_attack()
        self.assertEqual(passed_tls,0,"device certificates are CA:TRUE with keyCertSign, so a paired device can mint leaves that pass TLS; only the SPKI pin stops them")
    def test_paired_insider_claiming_another_device_in_hello_refused(self):
        async def body(server):
            reader,writer=await tls.connect_tls(attack.HOST,server.port,tls.client_context(self.charlie,self.alpha.cert_pem))
            with self.assertRaises(handshake.HandshakeRefused):
                session=await handshake.client(reader,writer,attack.Impostor(self.bravo,self.charlie),testing.peer_record(self.alpha),timeout=5)
                await session.recv()
        self.assertEqual(self.attack(body),[("refused","pin_mismatch")])
    def test_alpn_downgrade_and_cross_port_alpn_refused(self):
        for alpn in ((),("loya-chat/0",),(tls.ALPN_PAIR,),("http/1.1","h2")):
            async def body(server):await self.try_raw(server,attack.raw_client_context(*self.bravo_files,alpn=alpn,minimum=ssl.TLSVersion.TLSv1_3))
            outcomes=self.attack(body)
            self.assertEqual(len(outcomes),1)
            self.assertIn(outcomes[0],(("refused","alpn"),("refused","handshake")),alpn)
    def test_garbage_before_client_hello_refused(self):
        for garbage in (b"GET / HTTP/1.1\r\nHost: x\r\n\r\n",os.urandom(600),b"\x16\x03\x01\x00\x05hello",(1<<30).to_bytes(4,"big")):
            async def body(server):
                reader,writer=await asyncio.open_connection(attack.HOST,server.port)
                writer.write(garbage)
                self.assertTrue(await attack.closed_soon(reader,5))
                writer.close()
            self.assertEqual(self.attack(body,tls_timeout=1),[("refused","handshake")])
    def test_wrong_pinned_server_refused_by_the_client(self):
        alpha_name=x509.load_pem_x509_certificate(self.alpha.cert_pem.encode("ascii")).subject
        private,copied=attack.forge_certificate(alpha_name.get_attributes_for_oid(x509.NameOID.COMMON_NAME)[0].value)
        copied_files=attack.write_pem(self.folder,"copied_alpha",private,copied)
        async def scenario():
            results=[]
            for files in (self.mallory_files,copied_files):
                context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
                context.minimum_version=ssl.TLSVersion.TLSv1_3
                context.load_cert_chain(*files)
                context.verify_mode=ssl.CERT_OPTIONAL
                context.load_verify_locations(cadata=self.bravo.cert_pem)
                context.set_alpn_protocols([tls.ALPN_CHAT])
                server=await asyncio.start_server(lambda reader,writer:None,attack.HOST,0,ssl=context)
                port=server.sockets[0].getsockname()[1]
                try:
                    await attack.dial(self.bravo,self.alpha,port)
                    results.append("connected")
                except (tls.TlsRefused,handshake.HandshakeRefused) as error:results.append(error.reason)
                finally:server.close()
            return results
        self.assertEqual(testing.run(scenario()),["handshake","handshake"])
    def test_other_paired_device_answering_for_the_dialled_peer_refused(self):
        async def scenario():
            server=await attack.ChatServer(self.charlie,[self.bravo]).start()
            try:
                with self.assertRaises(tls.TlsRefused):await attack.dial(self.bravo,self.alpha,server.port)
                return await server.wait()
            finally:server.close()
        self.assertEqual(testing.run(scenario()),[("refused","handshake")])
    def test_no_session_tickets_and_no_resumption(self):
        async def scenario():
            server=await attack.ChatServer(self.alpha,[self.bravo],read=False).start()
            try:
                port=server.port
                context=tls.client_context(self.bravo,self.alpha.cert_pem)
                def blocking(session=None):
                    with socket.create_connection((attack.HOST,port),5) as raw:
                        with context.wrap_socket(raw,server_hostname=None,session=session) as wrapped:
                            wrapped.settimeout(0.5)
                            try:wrapped.recv(1)
                            except (TimeoutError,socket.timeout,ssl.SSLError,OSError):pass
                            return wrapped.session,wrapped.session_reused
                first,first_reused=await asyncio.to_thread(blocking)
                second,second_reused=await asyncio.to_thread(blocking,first)
                await server.wait(2,source="reused")
                return first,first_reused,second_reused,list(server.reused)
            finally:server.close()
        first,first_reused,second_reused,server_reused=testing.run(scenario())
        self.assertFalse(first.has_ticket)
        self.assertFalse(first_reused)
        self.assertFalse(second_reused)
        self.assertEqual(server_reused,[False,False])
    def test_recorded_tls_stream_replayed_on_a_new_connection_refused(self):
        async def scenario():
            server=await attack.ChatServer(self.alpha,[self.bravo]).start()
            recorded=[]
            async def relay(reader,writer):
                upstream_reader,upstream_writer=await asyncio.open_connection(attack.HOST,server.port)
                async def pump(source,target,record):
                    try:
                        while data:=await source.read(65536):
                            if record:recorded.append(data)
                            target.write(data)
                            await target.drain()
                    except (ConnectionError,OSError):pass
                    finally:
                        try:target.close()
                        except Exception:pass
                await asyncio.gather(pump(reader,upstream_writer,True),pump(upstream_reader,writer,False))
            proxy=await asyncio.start_server(relay,attack.HOST,0)
            try:
                session=await attack.dial(self.bravo,self.alpha,proxy.sockets[0].getsockname()[1])
                await session.send(frames.MSG,{"text":attack.MARKER})
                await server.wait(1,source="received")
                session.abort("recorded")
                await asyncio.sleep(0.2)
                reader,writer=await asyncio.open_connection(attack.HOST,server.port)
                writer.write(b"".join(recorded))
                await attack.closed_soon(reader,5)
                writer.close()
                return await server.wait(2),list(server.received)
            finally:
                proxy.close();server.close()
        outcomes,received=testing.run(scenario())
        self.assertEqual(outcomes[0][0],"session")
        self.assertEqual(outcomes[1],("refused","handshake"))
        self.assertEqual(sum(1 for item in received if item[0]=="frame"),1)
    def test_slowloris_before_client_hello_closed(self):
        async def body(server):
            reader,writer=await asyncio.open_connection(attack.HOST,server.port)
            writer.write(b"\x16\x03")
            started=time.monotonic()
            self.assertTrue(await attack.closed_soon(reader,5))
            self.assertLess(time.monotonic()-started,3)
            writer.close()
        self.assertEqual(self.attack(body,tls_timeout=0.5),[("refused","handshake")])
class EndEntityCertificates(TlsAttackBase):
    def legacy_device(self):
        secrets_store={}
        settings={}
        identity_module.load_or_create(secrets_store.get,secrets_store.__setitem__,settings)
        private=identity_module.private_key_object(secrets_store[identity_module.SECRET_DEVICE_KEY])
        _private,legacy=attack.forge_certificate(identity_module.certificate_common_name(settings["device_id"]),signer=private,public_key=private.public_key(),ca=True)
        settings["cert_pem"]=identity_module.cert_pem(legacy)
        self.secrets+=attack.identity_secrets(None,secrets_store)
        return secrets_store,settings,legacy
    def test_device_certificates_are_end_entity(self):
        for identity in (self.alpha,self.bravo):
            certificate=x509.load_pem_x509_certificate(identity.cert_pem.encode("ascii"))
            constraints=certificate.extensions.get_extension_for_class(x509.BasicConstraints)
            usage=certificate.extensions.get_extension_for_class(x509.KeyUsage).value
            self.assertTrue(constraints.critical)
            self.assertFalse(constraints.value.ca)
            self.assertTrue(usage.digital_signature)
            self.assertFalse(usage.key_cert_sign or usage.crl_sign or usage.key_encipherment or usage.key_agreement)
            self.assertEqual(identity_module.check_peer_certificate(identity.cert_pem,identity.device_id)["spki_sha256"],identity.spki_sha256)
    def test_certificate_authority_refused_by_the_peer_check(self):
        _secrets_store,settings,legacy=self.legacy_device()
        with self.assertRaises(identity_module.IdentityError):identity_module.check_peer_certificate(legacy,settings["device_id"])
    def test_legacy_identity_gets_an_end_entity_certificate_from_the_same_key(self):
        secrets_store,settings,legacy=self.legacy_device()
        loaded=identity_module.load_or_create(secrets_store.get,secrets_store.__setitem__,settings)
        self.assertEqual(loaded.spki_sha256,identity_module.spki_sha256(legacy))
        self.assertTrue(identity_module.is_end_entity(loaded.cert_pem))
        self.assertEqual(identity_module.check_peer_certificate(loaded.cert_pem,loaded.device_id)["spki_sha256"],loaded.spki_sha256)
        self.assertEqual(settings["cert_pem"],loaded.cert_pem)
        again=identity_module.load_or_create(secrets_store.get,secrets_store.__setitem__,settings)
        self.assertEqual(again.cert_pem,loaded.cert_pem)
        async def scenario():
            server=await attack.ChatServer(self.alpha,[self.bravo],context=tls.server_context(self.alpha,[identity_module.cert_pem(legacy)])).start()
            server.peers[loaded.device_id]=testing.peer_record(loaded)
            try:
                session=await attack.dial(loaded,self.alpha,server.port)
                session.abort("test")
                return await server.wait()
            finally:server.close()
        self.assertEqual(testing.run(scenario()),[("session",loaded.device_id)])
        async def reverse():
            server=await attack.ChatServer(loaded,[self.alpha]).start()
            record=testing.peer_record(loaded)
            record["cert_pem"]=identity_module.cert_pem(legacy)
            try:
                reader,writer=await tls.connect_tls(attack.HOST,server.port,tls.client_context(self.alpha,record["cert_pem"]))
                session=await handshake.client(reader,writer,self.alpha,record,timeout=5)
                session.abort("test")
                return await server.wait()
            finally:server.close()
        self.assertEqual(testing.run(reverse()),[("session",self.alpha.device_id)])
@unittest.skipUnless(attack.OPENSSL,"no openssl binary on PATH")
class OpensslAttacks(TlsAttackBase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.thread=testing.LoopThread()
        async def start():return await attack.ChatServer(cls.alpha,[cls.bravo],hello_timeout=2).start()
        cls.server=cls.thread.call(start())
    @classmethod
    def tearDownClass(cls):
        async def close():
            cls.server.close()
            await asyncio.sleep(0.1)
        cls.thread.call(close())
        cls.thread.stop()
        super().tearDownClass()
    def run_client(self,*options,cert=True,alpn=tls.ALPN_CHAT,stdin=b"",expected=1):
        self.server.outcomes.clear();self.server.reused.clear();self.server.tls_done=0
        output=attack.openssl(self.server.port,*options,cert=self.bravo_files if cert is True else cert,alpn=alpn,stdin=stdin)
        end=time.monotonic()+5
        while len(self.server.outcomes)<expected and time.monotonic()<end:time.sleep(0.02)
        time.sleep(0.1)
        return list(self.server.outcomes),output
    def assert_refused_at_tls(self,*options,**keywords):
        outcomes,output=self.run_client(*options,**keywords)
        self.refused_only(outcomes)
        self.assertEqual(self.server.tls_done,0,output[-400:])
        return outcomes
    def test_old_protocol_versions_refused(self):
        for options in (("-tls1","-cipher","DEFAULT:@SECLEVEL=0"),("-tls1_1","-cipher","DEFAULT:@SECLEVEL=0"),("-tls1_2",),("-tls1_2","-cipher","ECDHE-ECDSA-AES128-SHA:@SECLEVEL=0")):self.assert_refused_at_tls(*options)
    def test_weak_or_unlisted_tls13_suites_refused(self):
        for suite in ("TLS_AES_128_CCM_SHA256","TLS_AES_128_CCM_8_SHA256","TLS_AES_128_CCM_SHA256:TLS_AES_128_CCM_8_SHA256"):self.assert_refused_at_tls("-tls1_3","-ciphersuites",suite)
    def test_each_listed_suite_negotiates_only_itself(self):
        for suite in tls.ALLOWED_SUITES:
            outcomes,output=self.run_client("-tls1_3","-ciphersuites",suite)
            self.assertEqual(self.server.tls_done,1)
            self.assertIn(suite,output)
            self.refused_only(outcomes)
    def test_weak_key_exchange_group_refused(self):self.assert_refused_at_tls("-tls1_3","-groups","ffdhe2048")
    def test_no_client_certificate_refused(self):
        self.assert_refused_at_tls("-tls1_3",cert=None)
        self.assert_refused_at_tls("-tls1_3","-psk","00112233445566778899aabbccddeeff","-psk_identity","loya",cert=None)
    def test_unpaired_certificate_refused(self):self.assert_refused_at_tls("-tls1_3",cert=self.mallory_files)
    def test_raw_public_key_instead_of_a_certificate_refused(self):
        self.assert_refused_at_tls("-tls1_3","-enable_client_rpk","-key",self.mallory_files[1],cert=None)
        outcomes,output=self.run_client("-tls1_3","-enable_client_rpk")
        self.refused_only(outcomes)
    def test_missing_or_other_alpn_refused_after_tls(self):
        for alpn in (None,"loya-chat/0",tls.ALPN_PAIR,"loya-chat/2,loya-chat/0"):
            outcomes,output=self.run_client("-tls1_3",alpn=alpn)
            self.assertEqual(outcomes,[("refused","alpn")],alpn)
    def test_renegotiation_request_does_nothing(self):
        outcomes,output=self.run_client("-tls1_3",stdin=b"R\n")
        self.assertEqual(self.server.tls_done,1)
        self.assertEqual(self.server.reused,[False])
        self.refused_only(outcomes)
        self.assertTrue(self.server.context.options&ssl.OP_NO_RENEGOTIATION)
    def test_session_resumption_and_tickets_refused(self):
        session_path=os.path.join(self.folder,"resume.pem")
        self.run_client("-tls1_3","-sess_out",session_path)
        self.assertFalse(os.path.exists(session_path) and os.path.getsize(session_path)>0)
        outcomes,output=self.run_client("-tls1_3","-reconnect",expected=6)
        self.assertGreaterEqual(len(self.server.reused),2)
        self.assertFalse(any(self.server.reused))
        self.assertNotIn("Reused,",output)
if __name__=="__main__":unittest.main()
