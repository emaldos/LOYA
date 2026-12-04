import asyncio,os,ssl,sys,time,unittest
from unittest import mock
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import teamchat_testing as testing
import teamchat_attack_testing as attack
from Cores.Services.sync import crypto as sync_crypto
from Cores.Services.teamchat import discovery,frames,identity as identity_module,limits,messages,netpolicy,pairing,panic,tls
class RuntimeAttackBase(attack.CleanLogs,unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.alpha,cls.alpha_store=attack.new_device()
        cls.bravo,cls.bravo_store=attack.new_device()
        cls.mallory,mallory_store=attack.new_device()
        cls.class_secrets=attack.identity_secrets(cls.alpha,cls.alpha_store)+attack.identity_secrets(cls.bravo,cls.bravo_store)+attack.identity_secrets(cls.mallory,mallory_store)
    def setUp(self):
        super().setUp()
        self.stack.enter_context(testing.loopback_allowed())
    def harness(self,prefix=8):
        harness=attack.RuntimeHarness(self.alpha,[attack.runtime_peer(self.bravo,self.bravo_store)],prefix=prefix).start()
        self.addCleanup(harness.stop)
        return harness
    async def bravo_session(self,harness,local_address=None):
        reader,writer=await tls.connect_tls(attack.HOST,harness.port,tls.client_context(self.bravo,self.alpha.cert_pem),local_address=local_address)
        from Cores.Services.teamchat import handshake
        return await handshake.client(reader,writer,self.bravo,testing.peer_record(self.alpha),timeout=5)
    async def wait_link(self,harness,timeout=5):
        end=time.monotonic()+timeout
        while bravo_missing(harness,self.bravo) and time.monotonic()<end:await asyncio.sleep(0.02)
        return harness.runtime.links.get(self.bravo.device_id)
    async def idle_connection(self,port,local_address):
        reader,writer=await asyncio.open_connection(attack.HOST,port,local_addr=(local_address,0))
        return reader,writer
def bravo_missing(harness,bravo):return bravo.device_id not in harness.runtime.links
class Panic(RuntimeAttackBase):
    def test_panic_closes_both_ports_aborts_sessions_and_wipes_keys(self):
        harness=self.harness()
        async def scenario():
            client=await self.bravo_session(harness)
            link=await self.wait_link(harness)
            self.assertIsNotNone(link)
            self.secrets+=attack.session_secrets(client)+attack.session_secrets(link.session)
            await client.send(frames.MSG,{"text":attack.MARKER})
            harness.runtime.pair_listen_start()
            self.assertTrue(attack.port_open(harness.port+1))
            listening=(attack.port_bindable(harness.port),attack.port_bindable(harness.port+1))
            started=time.monotonic()
            result=await asyncio.to_thread(panic.run,harness.chat,{})
            elapsed=time.monotonic()-started
            closed_ports=(attack.port_bindable(harness.port),attack.port_bindable(harness.port+1),attack.port_open(harness.port),attack.port_open(harness.port+1))
            try:
                await asyncio.wait_for(client.recv(),3)
                client_state="open"
            except Exception as error:client_state=type(error).__name__
            return result,elapsed,listening,closed_ports,link,client_state
        result,elapsed,listening,closed_ports,link,client_state=testing.run(scenario())
        self.assertLess(elapsed,0.2)
        self.assertEqual(listening,(False,False))
        self.assertEqual(closed_ports,(True,True,False,False))
        self.assertEqual(result["sessions"],1)
        self.assertTrue(link.closed)
        self.assertTrue(attack.wiped(link.session))
        self.assertIn(client_state,("SessionClosed","SessionError"))
        self.assertIsNone(harness.chat.identity)
        self.assertFalse(harness.runtime.alive())
        self.assertIn("teamchat_panic",self.trap.events())
class Floods(RuntimeAttackBase):
    def test_unauthenticated_cap_refuses_extra_connections_before_tls(self):
        harness=self.harness()
        async def scenario():
            held=[await self.idle_connection(harness.port,f"127.0.0.{10+index}") for index in range(limits.UNAUTHENTICATED_MAX)]
            await asyncio.sleep(0.3)
            reader,writer=await self.idle_connection(harness.port,"127.0.0.30")
            started=time.monotonic()
            closed=await attack.closed_soon(reader,2)
            elapsed=time.monotonic()-started
            for _reader,held_writer in held+[(reader,writer)]:held_writer.transport.abort()
            return closed,elapsed
        closed,elapsed=testing.run(scenario())
        self.assertTrue(closed)
        self.assertLess(elapsed,1)
        self.assertEqual(len(harness.entered),limits.UNAUTHENTICATED_MAX)
        self.assertNotIn("127.0.0.30",harness.entered)
    def test_connection_flood_from_one_address_is_rate_limited_before_tls(self):
        harness=self.harness()
        async def scenario():
            for _ in range(limits.CONNECTIONS_PER_MINUTE+4):
                reader,writer=await self.idle_connection(harness.port,"127.0.0.40")
                writer.write(b"\x00"*8)
                await attack.closed_soon(reader,3)
                writer.transport.abort()
        testing.run(scenario())
        self.assertLessEqual(harness.entered.count("127.0.0.40"),limits.CONNECTIONS_PER_MINUTE)
    def test_failed_handshakes_ban_the_address(self):
        harness=self.harness()
        async def scenario():
            for _ in range(limits.FAILED_HANDSHAKES_PER_MINUTE+2):
                try:
                    reader,writer=await tls.connect_tls(attack.HOST,harness.port,tls.client_context(self.mallory,self.alpha.cert_pem),local_address="127.0.0.41")
                    await attack.closed_soon(reader,3)
                    writer.transport.abort()
                except tls.TlsRefused:pass
        testing.run(scenario())
        self.assertLessEqual(harness.entered.count("127.0.0.41"),limits.FAILED_HANDSHAKES_PER_MINUTE)
    def test_one_address_cannot_starve_paired_peers_with_slow_handshakes(self):
        with mock.patch.object(limits,"HANDSHAKE_SECONDS",1):
            harness=self.harness()
            async def scenario():
                for _round in range(2):
                    held=[await self.idle_connection(harness.port,"127.0.0.42") for _ in range(limits.UNAUTHENTICATED_MAX)]
                    if _round==0:
                        await asyncio.sleep(1.5)
                        for _reader,writer in held:writer.transport.abort()
                await asyncio.sleep(0.2)
                try:
                    client=await self.bravo_session(harness,local_address="127.0.0.2")
                    client.abort("done")
                    return "session"
                except Exception as error:return getattr(error,"reason",type(error).__name__)
            self.assertEqual(testing.run(scenario()),"session")
    def test_source_outside_the_bound_subnet_refused_before_tls(self):
        harness=self.harness(prefix=32)
        async def scenario():
            try:
                client=await self.bravo_session(harness,local_address="127.0.0.2")
                client.abort("done")
                return "session"
            except Exception as error:return getattr(error,"reason",type(error).__name__)
        self.assertNotEqual(testing.run(scenario()),"session")
        self.assertEqual(harness.entered,[])
        self.assertIn("teamchat_handshake_refused",self.trap.events())
class PublicAddresses(RuntimeAttackBase):
    PUBLIC=("8.8.8.8","203.0.113.5","100.64.0.1","0.0.0.0","255.255.255.255","224.0.0.1","::ffff:8.8.8.8","2001:db8::1","::")
    def test_bind_check_refuses_public_any_multicast_and_unconfirmed_cgnat(self):
        for address in self.PUBLIC+("::ffff:0.0.0.0",):
            with self.assertRaises(netpolicy.BindRefused,msg=address):netpolicy.bind_check(address,24)
        previous=netpolicy._LOOPBACK_FOR_TESTS
        netpolicy._LOOPBACK_FOR_TESTS=False
        try:
            with self.assertRaises(netpolicy.BindRefused):netpolicy.bind_check("127.0.0.1",8)
        finally:netpolicy._LOOPBACK_FOR_TESTS=previous
    def test_service_refuses_public_addresses_from_the_interface_list(self):
        from Cores.Services.teamchat import service
        chat=service.TeamChat()
        for address in self.PUBLIC:self.assertFalse(chat.bind_allowed({"address":address}),address)
    def test_runtime_never_dials_or_pairs_a_public_address(self):
        harness=self.harness()
        opened=[]
        real=asyncio.open_connection
        async def watch(host=None,port=None,**keywords):
            opened.append(host)
            return await real(host,port,**keywords)
        with mock.patch.object(asyncio,"open_connection",watch):
            for address in self.PUBLIC:
                peer=dict(attack.runtime_peer(self.bravo,self.bravo_store,address=address,port=47820))
                with self.assertRaises(Exception) as caught:harness.call(harness.runtime._dial(peer),5)
                self.assertEqual(getattr(caught.exception,"reason",""),"address policy",address)
                pair_id=harness.runtime.pair_connect(address,47821)["pair_id"]
                end=time.monotonic()+3
                while harness.runtime.pair_state(pair_id)["state"] not in ("failed",) and time.monotonic()<end:time.sleep(0.02)
                self.assertEqual(harness.runtime.pair_state(pair_id)["state"],"failed",address)
        self.assertEqual(opened,[])
    def test_runtime_refuses_to_listen_on_an_unspecified_address_from_a_tampered_setting(self):
        from Cores.Services.teamchat import server
        hosts=[]
        class FakeServer:
            sockets=[]
            def close(self):pass
        async def fake_start_server(handler,host=None,port=None,**keywords):
            hosts.append(host)
            return FakeServer()
        harness=attack.RuntimeHarness(self.alpha,[],address="0.0.0.0")
        with mock.patch.object(asyncio,"start_server",fake_start_server):
            try:harness.start()
            except ValueError:pass
            finally:harness.stop()
        self.assertEqual(hosts,[])
class PairingWindow(RuntimeAttackBase):
    async def pairing_attempt(self,harness,port):
        try:reader,writer=await tls.connect_tls(attack.HOST,port,tls.pairing_client_context(self.mallory),timeout=3)
        except tls.TlsRefused:return "refused"
        try:
            start={"type":pairing.START,"proto":pairing.PROTO,"versions":[1],"device":self.mallory.device_id,"label":"Alpha","cert":sync_crypto.b64(self.mallory.cert_der()),"port":47820,"commit":sync_crypto.b64(os.urandom(32))}
            await frames.send_json(writer,start,limits.FRAME_LIMIT_PAIRING)
            reply=await asyncio.wait_for(frames.receive_json(reader,limits.FRAME_LIMIT_PAIRING),3)
            await frames.send_json(writer,{"type":pairing.REVEAL,"n_B":sync_crypto.b64(os.urandom(32))},limits.FRAME_LIMIT_PAIRING)
            await attack.closed_soon(reader,3)
        except (ConnectionError,OSError,ssl.SSLError,frames.FrameError,asyncio.TimeoutError):reply=None
        writer.transport.abort()
        end=time.monotonic()+3
        while harness.runtime.window is not None and harness.runtime.window.busy and time.monotonic()<end:await asyncio.sleep(0.02)
        return "tls" if reply else "tls_no_reply"
    def test_pairing_attempts_beyond_the_window_limit_are_refused(self):
        harness=self.harness()
        opened=harness.runtime.pair_listen_start()
        async def scenario():return [await self.pairing_attempt(harness,opened["port"]) for _ in range(limits.PAIRING_ATTEMPTS+3)]
        results=testing.run(scenario())
        self.assertEqual(results,["tls"]*limits.PAIRING_ATTEMPTS+["refused"]*3)
        self.assertFalse(attack.port_open(opened["port"]))
        self.assertNotEqual(harness.runtime.pair_state(opened["pair_id"])["state"],"paired")
        self.assertIn("teamchat_pair_failed",self.trap.events())
    def test_pairing_port_closes_when_the_window_expires(self):
        with mock.patch.object(limits,"PAIRING_WINDOW_SECONDS",1):
            harness=self.harness()
            opened=harness.runtime.pair_listen_start()
            self.assertTrue(attack.port_open(opened["port"]))
            time.sleep(1.6)
            self.assertFalse(attack.port_open(opened["port"]))
            self.assertEqual(testing.run(self.pairing_attempt(harness,opened["port"])),"refused")
    def test_silent_connection_cannot_hold_the_pairing_slot_for_the_whole_window(self):
        with mock.patch.object(limits,"HANDSHAKE_SECONDS",1):
            harness=self.harness()
            opened=harness.runtime.pair_listen_start()
            async def scenario():
                reader,writer=await tls.connect_tls(attack.HOST,opened["port"],tls.pairing_client_context(self.mallory),timeout=3)
                dropped=await attack.closed_soon(reader,4)
                busy=harness.runtime.window.busy
                writer.transport.abort()
                return dropped,busy
            dropped,busy=testing.run(scenario())
        self.assertTrue(dropped,"a TLS connection that never sends PAIR_START keeps the only pairing slot busy until the 120 s window ends")
        self.assertFalse(busy)
class Beacons(RuntimeAttackBase):
    def setUp(self):
        super().setUp()
        self.rogue_port=attack.free_port_pair()
        self.runtime_harness=attack.RuntimeHarness(self.alpha,[attack.runtime_peer(self.bravo,self.bravo_store)],discovery="paired").start()
        self.addCleanup(self.runtime_harness.stop)
        self.runtime=self.runtime_harness.runtime
        self.assertIsNotNone(self.runtime.discovery)
        self.found=[]
        inner=self.runtime.discovery.on_found
        def counted(result):
            self.found.append(dict(result))
            inner(result)
        self.runtime.discovery.on_found=counted
        self.bravo_beacon=discovery.Beacon(self.bravo.beacon_key(),self.rogue_port)
    def feed(self,packets):
        async def inside():
            for packet,address in packets:self.runtime.discovery._received(packet,(address,self.runtime_harness.port))
            await asyncio.sleep(0.05)
        self.runtime_harness.call(inside(),10)
    def peer(self):return self.runtime.peer_cache[self.bravo.device_id]
    def test_forged_stale_and_tampered_beacons_change_nothing(self):
        forged=discovery.Beacon(os.urandom(32),self.rogue_port).paired_packet()
        stale=self.bravo_beacon.paired_packet(time.time()-3*limits.BEACON_SLOT_SECONDS)
        future=self.bravo_beacon.paired_packet(time.time()+3*limits.BEACON_SLOT_SECONDS)
        fresh=bytearray(self.bravo_beacon.paired_packet())
        tampered_port=bytes(fresh[:6])+(1234).to_bytes(2,"big")+bytes(fresh[8:])
        flipped_tag=bytes(fresh[:-1])+bytes([fresh[-1]^1])
        own=discovery.Beacon(self.alpha.beacon_key(),self.rogue_port).paired_packet()
        self.feed([(packet,"127.0.0.9") for packet in (forged,stale,future,tampered_port,flipped_tag,own,bytes(fresh)+b"x",bytes(fresh[:-1]),bytes(300))])
        self.assertEqual(self.found,[])
        self.assertEqual(self.peer()["address"],"")
        self.assertEqual(self.runtime.discovered,{})
        self.assertNotIn(self.bravo.device_id,self.runtime.dialers)
    def test_beacons_from_outside_the_subnet_are_dropped(self):
        packet=self.bravo_beacon.paired_packet()
        with mock.patch.object(netpolicy,"_LOOPBACK_FOR_TESTS",False):self.feed([(packet,"127.0.0.9")])
        self.feed([(packet,address) for address in ("8.8.8.8","10.1.2.3","::1","::ffff:8.8.8.8")])
        self.assertEqual(self.found,[])
        self.assertEqual(self.peer()["address"],"")
    def test_beacon_flood_is_capped_per_second(self):
        packet=self.bravo_beacon.paired_packet()
        started=time.monotonic()
        self.feed([(packet,"127.0.0.9") for _ in range(400)])
        elapsed=time.monotonic()-started
        self.assertLessEqual(len(self.found),limits.BEACON_PER_SECOND+int(elapsed*limits.BEACON_PER_SECOND)+1)
    def test_spoofed_announce_is_ignored_in_paired_mode(self):
        announce=discovery.Beacon(os.urandom(32),self.rogue_port,window=type("Open",(),{"is_open":lambda self:True})()).pairing_packet("Bravo laptop",self.bravo.short_fingerprint)
        self.feed([(announce,"127.0.0.9")])
        self.assertEqual(self.runtime.discovered,{})
    def test_replayed_valid_beacon_only_leads_to_a_refused_connection(self):
        rogue_outcomes=[]
        thread=testing.LoopThread()
        self.addCleanup(thread.stop)
        async def rogue():
            context=tls.server_context(self.mallory,[self.alpha.cert_pem])
            async def handle(reader,writer):
                try:
                    await tls.accept_tls(reader,writer,context,timeout=3)
                    rogue_outcomes.append("tls")
                except tls.TlsRefused as error:rogue_outcomes.append(error.reason)
                writer.transport.abort()
            return await asyncio.start_server(handle,"127.0.0.9",self.rogue_port)
        server=thread.call(rogue())
        self.addCleanup(lambda:thread.call(self.close_server(server)))
        self.feed([(self.bravo_beacon.paired_packet(),"127.0.0.9")])
        end=time.monotonic()+5
        while not rogue_outcomes and time.monotonic()<end:time.sleep(0.05)
        time.sleep(0.3)
        self.assertEqual(self.peer()["address"],"")
        self.assertTrue(rogue_outcomes)
        self.assertNotIn("tls",rogue_outcomes)
        self.assertNotIn(self.bravo.device_id,self.runtime.links)
    async def close_server(self,server):
        server.close()
        await asyncio.sleep(0.05)
if __name__=="__main__":unittest.main()
