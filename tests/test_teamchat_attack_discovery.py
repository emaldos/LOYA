import asyncio,os,sys,time,unittest
from unittest import mock
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import teamchat_testing as testing
import teamchat_attack_testing as attack
from Cores.Services.sync import crypto as sync_crypto
from Cores.Services.teamchat import discovery,frames,limits,netpolicy,pairing,tls
class OpenWindow:
    def is_open(self):return True
class BeaconSpoofing(attack.CleanLogs,unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.alpha,alpha_store=attack.new_device()
        cls.bravo,bravo_store=attack.new_device()
        cls.class_secrets=attack.identity_secrets(cls.alpha,alpha_store)+attack.identity_secrets(cls.bravo,bravo_store)
    def setUp(self):
        super().setUp()
        self.clock=testing.FakeClock(1_800_000_000)
        self.alpha_beacon=discovery.Beacon(self.alpha.beacon_key(),47820,clock=self.clock)
        self.bravo_beacon=discovery.Beacon(self.bravo.beacon_key(),47820,clock=self.clock)
        self.keys={self.bravo.device_id:self.bravo.beacon_key()}
    def match(self,packet):return self.alpha_beacon.match(packet,self.keys)
    def tamper(self,packet,offset,value):
        data=bytearray(packet)
        data[offset]^=value
        return bytes(data)
    def test_every_tampered_field_is_refused(self):
        packet=self.bravo_beacon.paired_packet()
        self.assertEqual(self.match(packet)["device_id"],self.bravo.device_id)
        for offset in range(discovery.PAIRED_SIZE):self.assertIsNone(self.match(self.tamper(packet,offset,0x01)),offset)
    def test_forged_tags_and_unknown_keys_refused(self):
        for _ in range(50):
            forged=discovery.Beacon(os.urandom(32),47820,clock=self.clock).paired_packet()
            self.assertIsNone(self.match(forged))
        self.assertIsNone(self.match(self.alpha_beacon.paired_packet()))
    def test_replay_outside_the_time_slot_refused(self):
        packet=self.bravo_beacon.paired_packet()
        for shift in (2,3,100):
            for sign in (1,-1):
                self.clock.advance(sign*shift*limits.BEACON_SLOT_SECONDS)
                self.assertIsNone(self.match(packet),(sign,shift))
                self.clock.advance(-sign*shift*limits.BEACON_SLOT_SECONDS)
    def test_length_games_refused(self):
        packet=self.bravo_beacon.paired_packet()
        for data in (packet[:-1],packet+b"\x00",b"",packet*2,bytes(discovery.PAIRED_SIZE)):self.assertIsNone(self.match(data))
    def test_receiver_drops_outside_policy_oversize_and_floods(self):
        clock=testing.FakeClock()
        packet=self.bravo_beacon.paired_packet()
        receiver=discovery.Receiver(self.alpha_beacon,{"address":"192.168.10.5","prefix":24},self.keys,clock=clock)
        for address in ("192.168.11.9","10.0.0.9","8.8.8.8","127.0.0.1","::ffff:8.8.8.8","fe80::1","224.0.0.1"):self.assertIsNone(receiver.handle(packet,(address,47820)),address)
        self.assertIsNone(receiver.handle(packet+bytes(300),("192.168.10.9",47820)))
        accepted=sum(1 for _ in range(500) if receiver.handle(packet,("192.168.10.9",47820)))
        self.assertLessEqual(accepted,limits.BEACON_PER_SECOND)
        clock.advance(1)
        self.assertIsNotNone(receiver.handle(packet,("192.168.10.9",47820)))
    def test_spoofed_pairing_announce_is_sanitized_and_ignored_unless_asked(self):
        hostile="Bravo‮\u0000​<img src=x onerror=alert(1)>\n"+"x"*400
        announce=discovery.Beacon(os.urandom(32),47820,window=OpenWindow()).pairing_packet(hostile,"3f9a 01c2 aa00 ffee")
        receiver=discovery.Receiver(self.alpha_beacon,{"address":"192.168.10.5","prefix":24},self.keys)
        self.assertIsNone(receiver.handle(announce,("192.168.10.9",47820)))
        listening=discovery.Receiver(self.alpha_beacon,{"address":"192.168.10.5","prefix":24},self.keys,accept_announces=True,own_short_fingerprint=self.alpha.short_fingerprint)
        result=listening.handle(announce,("192.168.10.9",47820))
        self.assertLessEqual(len(result["label"]),limits.LABEL_MAX)
        for character in "‮\u0000​\n":self.assertNotIn(character,result["label"])
        echo=discovery.Beacon(os.urandom(32),47820,window=OpenWindow()).pairing_packet("Me",self.alpha.short_fingerprint)
        self.assertIsNone(listening.handle(echo,("192.168.10.9",47820)))
        bad_fingerprint=discovery.PAIRING_HEAD.pack(discovery.PAIRING_MAGIC,discovery.VERSION,0,47821)+bytes([1])+b"A"+bytes([5])+b"<svg>"
        self.assertIsNone(discovery.parse_pairing(bad_fingerprint))
        overflow=discovery.PAIRING_HEAD.pack(discovery.PAIRING_MAGIC,discovery.VERSION,0,47821)+bytes([250])+b"A"*10
        self.assertIsNone(discovery.parse_pairing(overflow))
    def test_paired_beacon_carries_no_identity(self):
        packet=self.bravo_beacon.paired_packet()
        for value in (self.bravo.device_id.encode("ascii"),bytes.fromhex(self.bravo.spki_sha256)[:8],self.bravo.beacon_key()[:8]):self.assertNotIn(value,packet)
class FakeSession:
    def __init__(self,device_id,address,closed=False):
        self.peer_device=device_id
        self.peer_address=address
        self.closed=closed
class BeaconReplay(attack.CleanLogs,unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.alpha,alpha_store=attack.new_device()
        cls.bravo,bravo_store=attack.new_device()
        cls.class_secrets=attack.identity_secrets(cls.alpha,alpha_store)+attack.identity_secrets(cls.bravo,bravo_store)
    def setUp(self):
        super().setUp()
        self.alpha_beacon=discovery.Beacon(self.alpha.beacon_key(),47820)
        self.bravo_beacon=discovery.Beacon(self.bravo.beacon_key(),47820)
        self.keys={self.bravo.device_id:self.bravo.beacon_key()}
    def receiver(self,clock):return discovery.Receiver(self.alpha_beacon,{"address":"192.168.10.5","prefix":24},self.keys,clock=clock)
    def test_valid_beacon_replayed_from_another_address_refused(self):
        clock=testing.FakeClock()
        receiver=self.receiver(clock)
        packet=self.bravo_beacon.paired_packet()
        self.assertEqual(receiver.handle(packet,("192.168.10.9",47820))["address"],"192.168.10.9")
        clock.advance(1)
        self.assertIsNone(receiver.handle(packet,("192.168.10.66",47820)))
        self.assertEqual(receiver.replayed,1)
        self.assertIsNotNone(receiver.handle(packet,("192.168.10.9",47820)))
        fresh=self.bravo_beacon.paired_packet()
        self.assertEqual(receiver.handle(fresh,("192.168.10.66",47820))["address"],"192.168.10.66")
    def test_replay_cache_expires_and_stays_bounded(self):
        clock=testing.FakeClock()
        receiver=self.receiver(clock)
        packet=self.bravo_beacon.paired_packet()
        receiver.handle(packet,("192.168.10.9",47820))
        clock.advance(discovery.REPLAY_SECONDS+1)
        receiver.handle(self.bravo_beacon.paired_packet(),("192.168.10.9",47820))
        self.assertNotIn(bytes(packet[discovery.RANDOM_OFFSET:discovery.RANDOM_OFFSET+discovery.RANDOM_LENGTH]),receiver.seen)
        for index in range(discovery.REPLAY_ENTRIES_MAX+50):receiver._fresh(index.to_bytes(16,"big"),"192.168.10.9")
        self.assertLessEqual(len(receiver.seen),discovery.REPLAY_ENTRIES_MAX)
    def test_new_address_is_stored_only_after_an_authenticated_session_to_it(self):
        clock=testing.FakeClock()
        candidates=discovery.AddressCandidates(clock)
        device=self.bravo.device_id
        stored={"address":"192.168.10.9","port":47820}
        self.assertFalse(candidates.offer(device,"192.168.10.9",47820,stored))
        self.assertIsNone(candidates.candidate(device))
        self.assertTrue(candidates.offer(device,"192.168.10.66",47820,stored))
        self.assertEqual(candidates.candidate(device),{"address":"192.168.10.66","port":47820})
        for session,address,port in ((None,"192.168.10.66",47820),(FakeSession(self.alpha.device_id,"192.168.10.66"),"192.168.10.66",47820),(FakeSession(device,"192.168.10.66",True),"192.168.10.66",47820),(FakeSession(device,"192.168.10.67"),"192.168.10.66",47820),(FakeSession(device,"192.168.10.66"),"192.168.10.66",47821),(FakeSession(device,"192.168.10.67"),"192.168.10.67",47820)):self.assertIsNone(candidates.confirm(device,session,address,port))
        self.assertEqual(candidates.confirm(device,FakeSession(device,"192.168.10.66"),"192.168.10.66",47820),{"address":"192.168.10.66","port":47820})
        self.assertIsNone(candidates.candidate(device))
        candidates.offer(device,"192.168.10.70",47820,stored)
        candidates.reject(device,"192.168.10.70",47820)
        self.assertIsNone(candidates.candidate(device))
        candidates.offer(device,"192.168.10.71",47820,stored)
        clock.advance(discovery.CANDIDATE_SECONDS+1)
        self.assertIsNone(candidates.candidate(device))
        self.assertIsNone(candidates.confirm(device,FakeSession(device,"192.168.10.71"),"192.168.10.71",47820))
class PairingBruteForce(attack.CleanLogs,unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.alpha,alpha_store=attack.new_device()
        cls.bravo,bravo_store=attack.new_device()
        cls.mallory,mallory_store=attack.new_device()
        cls.class_secrets=attack.identity_secrets(cls.alpha,alpha_store)+attack.identity_secrets(cls.bravo,bravo_store)+attack.identity_secrets(cls.mallory,mallory_store)
    def test_window_never_admits_more_than_the_attempt_limit(self):
        clock=testing.FakeClock()
        window=pairing.PairingWindow(clock)
        window.open()
        admitted=0
        for _ in range(100):
            if window.admit():
                admitted+=1
                window.finish()
        self.assertEqual(admitted,limits.PAIRING_ATTEMPTS)
        window.open()
        clock.advance(limits.PAIRING_WINDOW_SECONDS)
        self.assertFalse(any(window.admit() for _ in range(10)))
        window.open()
        self.assertTrue(window.admit())
        self.assertFalse(window.admit())
        window.close()
        self.assertFalse(window.admit())
    async def responder_server(self,responder_identity,timeout=3):
        loop=asyncio.get_running_loop()
        responder=pairing.Responder(responder_identity,"Alpha",47820,timeout=timeout)
        context=tls.pairing_server_context(responder_identity)
        done=loop.create_future()
        async def handle(reader,writer):
            try:
                await tls.accept_tls(reader,writer,context)
                done.set_result(await responder.run(reader,writer))
            except Exception as error:
                if not done.done():done.set_result(error)
        server,port=await testing.start_server(handle)
        return responder,done,server,port
    async def manual_initiator(self,port,identity,n_b,reveal=None,proof_messages=None,early_confirm=False):
        reader,writer=await tls.connect_tls(testing.HOST,port,tls.pairing_client_context(identity))
        start={"type":pairing.START,"proto":pairing.PROTO,"versions":[1],"device":identity.device_id,"label":"Alpha laptop","cert":sync_crypto.b64(identity.cert_der()),"port":47820,"commit":sync_crypto.b64(pairing.commitment(n_b))}
        await frames.send_json(writer,start,limits.FRAME_LIMIT_PAIRING)
        reply=await frames.receive_json(reader,limits.FRAME_LIMIT_PAIRING)
        reveal_message={"type":pairing.REVEAL,"n_B":sync_crypto.b64(reveal if reveal is not None else n_b)}
        await frames.send_json(writer,reveal_message,limits.FRAME_LIMIT_PAIRING)
        messages=proof_messages(start,reply,reveal_message) if proof_messages else [start,reply,reveal_message]
        try:
            await frames.send_json(writer,{"type":pairing.PROOF,"sig":sync_crypto.b64(identity.sign(pairing.proof_data(pairing.Initiator.role,messages)))},limits.FRAME_LIMIT_PAIRING)
            if early_confirm:await frames.send_json(writer,{"type":pairing.CONFIRM,"beacon_key":sync_crypto.b64(os.urandom(32))},limits.FRAME_LIMIT_PAIRING)
            await attack.closed_soon(reader,5)
        except (ConnectionError,OSError,frames.FrameError):pass
        writer.transport.abort()
        return reply
    def test_attacker_with_a_fixed_nonce_cannot_steer_the_code(self):
        fixed=bytes(range(32))
        async def scenario():
            codes=[]
            for _ in range(limits.PAIRING_ATTEMPTS):
                responder,done,server,port=await self.responder_server(self.alpha,timeout=2)
                task=asyncio.ensure_future(self.manual_initiator(port,self.mallory,fixed,early_confirm=True))
                for _ in range(200):
                    if responder.state in ("compare","failed"):break
                    await asyncio.sleep(0.01)
                codes.append(responder.sas)
                responder.confirm(False)
                result=await done
                await task
                server.close()
                self.assertIsInstance(result,pairing.PairingFailed)
                self.assertIsNone(responder.result())
            return codes
        codes=testing.run(scenario())
        self.assertEqual(len(set(codes)),len(codes))
        self.assertTrue(all(codes))
    def test_early_confirm_without_the_operator_stores_nothing(self):
        async def scenario():
            responder,done,server,port=await self.responder_server(self.alpha,timeout=1)
            await self.manual_initiator(port,self.mallory,os.urandom(32),early_confirm=True)
            result=await done
            server.close()
            return result,responder
        result,responder=testing.run(scenario())
        self.assertIsInstance(result,pairing.PairingFailed)
        self.assertIsNone(responder.result())
        self.assertEqual(responder.state,"failed")
    def test_changing_the_nonce_after_the_commitment_refused(self):
        async def scenario():
            responder,done,server,port=await self.responder_server(self.alpha)
            await self.manual_initiator(port,self.mallory,os.urandom(32),reveal=os.urandom(32))
            result=await done
            server.close()
            return result
        result=testing.run(scenario())
        self.assertIsInstance(result,pairing.PairingFailed)
        self.assertEqual(result.reason,"commitment")
    def test_proof_over_another_transcript_refused(self):
        def stale(start,reply,reveal):return [start,dict(reply,n_A=sync_crypto.b64(os.urandom(32))),reveal]
        async def scenario():
            responder,done,server,port=await self.responder_server(self.alpha)
            await self.manual_initiator(port,self.mallory,os.urandom(32),proof_messages=stale)
            result=await done
            server.close()
            return result
        result=testing.run(scenario())
        self.assertIsInstance(result,pairing.PairingFailed)
        self.assertEqual(result.reason,"proof")
    def test_certificate_of_a_known_device_cannot_be_claimed_without_its_key(self):
        async def scenario():
            responder,done,server,port=await self.responder_server(self.alpha)
            class Borrowed:
                device_id=self.bravo.device_id
                def cert_der(inner):return self.bravo.cert_der()
                def sign(inner,data):return self.mallory.sign(data)
            await self.manual_initiator(port,Borrowed(),os.urandom(32))
            result=await done
            server.close()
            return result
        result=testing.run(scenario())
        self.assertIsInstance(result,pairing.PairingFailed)
        self.assertEqual(result.reason,"proof")
    def test_peer_stalling_after_start_frees_the_slot_after_one_message_timeout(self):
        async def scenario():
            responder,done,server,port=await self.responder_server(self.alpha,timeout=60)
            reader,writer=await tls.connect_tls(testing.HOST,port,tls.pairing_client_context(self.mallory))
            start={"type":pairing.START,"proto":pairing.PROTO,"versions":[1],"device":self.mallory.device_id,"label":"Mallory","cert":sync_crypto.b64(self.mallory.cert_der()),"port":47820,"commit":sync_crypto.b64(pairing.commitment(os.urandom(32)))}
            await frames.send_json(writer,start,limits.FRAME_LIMIT_PAIRING)
            await frames.receive_json(reader,limits.FRAME_LIMIT_PAIRING)
            started=time.monotonic()
            result=await asyncio.wait_for(done,5)
            elapsed=time.monotonic()-started
            writer.transport.abort()
            server.close()
            return result,elapsed
        with mock.patch.object(limits,"HANDSHAKE_SECONDS",1):result,elapsed=testing.run(scenario())
        self.assertIsInstance(result,pairing.PairingFailed)
        self.assertEqual(result.reason,"timeout")
        self.assertLess(elapsed,3)
    def test_oversize_pairing_frame_cut(self):
        async def scenario():
            responder,done,server,port=await self.responder_server(self.alpha)
            reader,writer=await tls.connect_tls(testing.HOST,port,tls.pairing_client_context(self.mallory))
            writer.write((limits.FRAME_LIMIT_PAIRING+1).to_bytes(4,"big"))
            result=await asyncio.wait_for(done,3)
            writer.transport.abort()
            server.close()
            return result
        result=testing.run(scenario())
        self.assertIsInstance(result,pairing.PairingFailed)
        self.assertEqual(result.reason,"malformed")
if __name__=="__main__":unittest.main()
