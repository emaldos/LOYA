import asyncio,os,sys,time,unittest
from unittest import mock
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import teamchat_testing as testing
import teamchat_attack_testing as attack
from Cores.Services.sync import crypto as sync_crypto
from Cores.Services.teamchat import frames,handshake,limits,session as session_module,tls
FATAL=session_module.SessionError
class SessionAttackBase(attack.CleanLogs,unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.alpha,alpha_store=attack.new_device()
        cls.bravo,bravo_store=attack.new_device()
        cls.class_secrets=attack.identity_secrets(cls.alpha,alpha_store)+attack.identity_secrets(cls.bravo,bravo_store)
    def pairs(self,body,count=1):
        async def scenario():
            made=[]
            try:
                for _ in range(count):
                    client,accepted,server=await testing.session_pair(self.alpha,self.bravo)
                    made.append((client,accepted,server))
                    self.secrets+=attack.session_secrets(client)+attack.session_secrets(accepted)
                    await client.send(frames.MSG,{"text":attack.MARKER})
                    self.assertEqual(await accepted.recv(),(frames.MSG,{"text":attack.MARKER}))
                return await body(*[item[:2] for item in made])
            finally:
                for client,accepted,server in made:
                    client.abort("test");accepted.abort("test");server.close()
        return testing.run(scenario())
    async def expect_fatal(self,session,*reasons,timeout=5):
        with self.assertRaises(FATAL) as caught:await asyncio.wait_for(session.recv(),timeout)
        self.assertIn(caught.exception.reason,reasons)
        self.assertTrue(session.closed)
        self.assertTrue(attack.wiped(session))
        return caught.exception.reason
class BeforeHello(SessionAttackBase):
    def attack(self,payload,hello_timeout=limits.HANDSHAKE_SECONDS,expect_close=True):
        async def scenario():
            server=await attack.ChatServer(self.alpha,[self.bravo],hello_timeout=hello_timeout).start()
            try:
                reader,writer=await tls.connect_tls(attack.HOST,server.port,tls.client_context(self.bravo,self.alpha.cert_pem))
                started=time.monotonic()
                writer.write(payload)
                closed=await attack.closed_soon(reader,5)
                elapsed=time.monotonic()-started
                writer.transport.abort()
                return await server.wait(),closed,elapsed
            finally:server.close()
        return testing.run(scenario())
    def test_oversize_hello_length_is_cut_before_the_body(self):
        outcomes,closed,elapsed=self.attack((limits.FRAME_LIMIT_HANDSHAKE+1).to_bytes(4,"big"))
        self.assertEqual(outcomes,[("refused","malformed")])
        self.assertTrue(closed)
        self.assertLess(elapsed,2)
        outcomes,closed,elapsed=self.attack((0xFFFFFFFF).to_bytes(4,"big")+os.urandom(64))
        self.assertEqual(outcomes,[("refused","malformed")])
    def test_slowloris_partial_hello_is_closed_at_the_timeout(self):
        for payload in (b"\x00\x00",(200).to_bytes(4,"big")+b'{"type":"HEL'):
            outcomes,closed,elapsed=self.attack(payload,hello_timeout=0.5)
            self.assertEqual(outcomes,[("refused","timeout")])
            self.assertTrue(closed)
            self.assertLess(elapsed,3)
    def test_garbage_inside_tls_before_hello_refused(self):
        hello=attack.hello_frame(self.bravo.device_id)
        bodies=[os.urandom(64),b"[1,2,3]",b'{"a":'*40+b"1"+b"}"*40,sync_crypto.canonical(dict(hello,extra="x")),sync_crypto.canonical(dict(hello,device=self.bravo.device_id.upper())),sync_crypto.canonical(dict(hello,versions=[0])),sync_crypto.canonical(dict(hello,versions=[True])),sync_crypto.canonical(dict(hello,type="FINISH")),sync_crypto.canonical(dict(hello,eph="AAAA"))]
        for body in bodies:
            outcomes,closed,elapsed=self.attack(frames.length_prefix(len(body))+body)
            self.assertEqual(outcomes,[("refused","malformed")],body[:40])
            self.assertTrue(closed)
    def test_unknown_device_in_hello_refused(self):
        body=sync_crypto.canonical(attack.hello_frame("tc_"+"0"*20))
        outcomes,closed,elapsed=self.attack(frames.length_prefix(len(body))+body)
        self.assertEqual(outcomes,[("refused","unpaired")])
class InsideSession(SessionAttackBase):
    def test_random_garbage_closes_and_wipes(self):
        async def body(pair):
            client,accepted=pair
            client.writer.write(os.urandom(200))
            await self.expect_fatal(accepted,"magic","oversize","undersize","version","reserved","tag","sequence","closed")
        self.pairs(body)
    def test_garbage_inside_a_valid_length_closes(self):
        async def body(pair):
            client,accepted=pair
            junk=os.urandom(80)
            client.writer.write(frames.length_prefix(len(junk))+junk)
            await self.expect_fatal(accepted,"magic","version","reserved","tag","sequence")
        self.pairs(body)
    def test_oversize_session_frame_is_cut_before_the_body(self):
        async def body(pair):
            client,accepted=pair
            client.writer.write((limits.FRAME_LIMIT_SESSION+1).to_bytes(4,"big"))
            await self.expect_fatal(accepted,"oversize",timeout=2)
        self.pairs(body)
    def test_slowloris_partial_session_frame_is_closed(self):
        async def body(pair):
            client,accepted=pair
            wire=client._seal(frames.MSG,b'{"n":1}',0)
            client.writer.write(wire[:len(wire)//2])
            with mock.patch.object(limits,"IDLE_CLOSE_SECONDS",0.5):await self.expect_fatal(accepted,"idle",timeout=3)
        self.pairs(body)
    def test_reordered_frames_close(self):
        async def body(pair):
            client,accepted=pair
            first=client._seal(frames.MSG,b'{"n":1}',0)
            second=client._seal(frames.MSG,b'{"n":2}',0)
            client.writer.write(second+first)
            await self.expect_fatal(accepted,"sequence")
        self.pairs(body)
    def test_replayed_frame_closes(self):
        async def body(pair):
            client,accepted=pair
            wire=client._seal(frames.MSG,b'{"n":1}',0)
            client.writer.write(wire)
            self.assertEqual(await accepted.recv(),(frames.MSG,{"n":1}))
            client.writer.write(wire)
            await self.expect_fatal(accepted,"sequence")
        self.pairs(body)
    def test_frame_for_another_session_closes(self):
        async def body(first,second):
            wire=first[0]._seal(frames.MSG,b'{"n":1}',0)
            second[0]._out.sequence+=1
            second[0].writer.write(wire)
            await self.expect_fatal(second[1],"tag")
        self.pairs(body,2)
    def test_session_id_is_bound_in_the_aad(self):
        async def body(first,second):
            client=second[0]
            direction=client._out
            direction.sequence+=1
            header=frames.pack_header(frames.MSG,direction.sequence)
            data=b'{"n":1}'
            prefix=frames.length_prefix(frames.HEADER_SIZE+len(data)+frames.TAG_SIZE)
            client.writer.write(prefix+header+direction.aead.encrypt(direction.nonce(direction.sequence),data,prefix+header+bytes.fromhex(first[0].session_id)))
            await self.expect_fatal(second[1],"tag")
        self.pairs(body,2)
    def test_frames_recorded_in_an_old_session_refused_in_a_new_one(self):
        async def body(first,second):
            recorded=first[0]._seal(frames.MSG,b'{"n":1}',0)+first[0]._seal(frames.MSG,b'{"n":2}',0)
            first[0].abort("gone");first[1].abort("gone")
            second[0].writer.write(recorded)
            await self.expect_fatal(second[1],"tag","sequence")
        self.pairs(body,2)
    def test_reflected_frame_closes(self):
        async def body(pair):
            client,accepted=pair
            accepted.writer.write(client._seal(frames.MSG,b'{"n":1}',0))
            await self.expect_fatal(client,"tag","sequence")
        self.pairs(body)
class Rekey(SessionAttackBase):
    def record(self,session,store):
        inner=session._write_sealed
        async def recorder(frame_type,data,flags):
            store.append((frame_type,bytes(data),flags))
            return await inner(frame_type,data,flags)
        session._write_sealed=recorder
    async def rekey(self,client,accepted,sent,acked):
        self.record(client,sent);self.record(accepted,acked)
        self.assertTrue(await client.maybe_rekey(force=True))
        await client.send(frames.MSG,{"n":"after"})
        receiving=asyncio.ensure_future(client.recv())
        self.assertEqual(await accepted.recv(),(frames.MSG,{"n":"after"}))
        await accepted.send(frames.MSG,{"n":"back"})
        self.assertEqual(await receiving,(frames.MSG,{"n":"back"}))
        self.assertEqual((client.rekeys,accepted.rekeys),(1,1))
        self.secrets+=attack.session_secrets(client)+attack.session_secrets(accepted)
        rekey=next(item for item in sent if item[0]==frames.REKEY)
        ack=next(item for item in acked if item[0]==frames.REKEY_ACK)
        return rekey,ack
    def test_replayed_rekey_refused(self):
        async def body(pair):
            client,accepted=pair
            rekey,ack=await self.rekey(client,accepted,[],[])
            async with client._write_lock:await client._write_sealed(*rekey)
            await self.expect_fatal(accepted,"rekey")
        self.pairs(body)
    def test_replayed_rekey_ack_refused(self):
        async def body(pair):
            client,accepted=pair
            rekey,ack=await self.rekey(client,accepted,[],[])
            async with accepted._write_lock:await accepted._write_sealed(*ack)
            await self.expect_fatal(client,"rekey")
        self.pairs(body)
    def test_stale_rekey_ack_for_a_new_rekey_refused(self):
        async def body(pair):
            client,accepted=pair
            rekey,ack=await self.rekey(client,accepted,[],[])
            del accepted._write_sealed
            self.assertTrue(await client.maybe_rekey(force=True))
            async with accepted._write_lock:await accepted._write_sealed(*ack)
            await self.expect_fatal(client,"rekey")
        self.pairs(body)
    def test_rekey_from_another_session_refused(self):
        async def body(first,second):
            sent=[]
            self.record(first[0],sent)
            await first[0].maybe_rekey(force=True)
            rekey=next(item for item in sent if item[0]==frames.REKEY)
            async with second[0]._write_lock:await second[0]._write_sealed(*rekey)
            await self.expect_fatal(second[1],"rekey")
        self.pairs(body,2)
    def test_rekey_in_the_wrong_direction_refused(self):
        async def body(first,second):
            body_bytes=frames.encode_json({"eph":sync_crypto.b64(os.urandom(32)),"counter":1,"sig":sync_crypto.b64(bytes(64))})
            async with first[1]._write_lock:await first[1]._write_sealed(frames.REKEY,body_bytes,frames.FLAG_CRITICAL)
            await self.expect_fatal(first[0],"rekey")
            async with second[0]._write_lock:await second[0]._write_sealed(frames.REKEY_ACK,body_bytes,frames.FLAG_CRITICAL)
            await self.expect_fatal(second[1],"rekey")
        self.pairs(body,2)
    def test_rekey_with_a_skipped_counter_refused(self):
        async def body(pair):
            client,accepted=pair
            private=session_module.X25519PrivateKey.generate()
            eph=session_module.x25519_public_b64(private)
            signature=self.bravo.sign(session_module.rekey_message(bytes.fromhex(client.session_id),5,"client",eph))
            async with client._write_lock:await client._write_sealed(frames.REKEY,frames.encode_json({"eph":eph,"counter":5,"sig":sync_crypto.b64(signature)}),frames.FLAG_CRITICAL)
            await self.expect_fatal(accepted,"rekey")
        self.pairs(body)
class CounterWrap(SessionAttackBase):
    def test_sender_stops_at_the_last_sequence_instead_of_wrapping(self):
        async def body(pair):
            client,accepted=pair
            top=(1<<64)-1
            client._out.sequence=top-1
            accepted._in.sequence=top-1
            await client.send(frames.MSG,{"n":"last"})
            self.assertEqual(await accepted.recv(),(frames.MSG,{"n":"last"}))
            written=[]
            original=client.writer.write
            client.writer.write=lambda data:written.append(bytes(data))
            try:
                for _ in range(2):
                    with self.assertRaises(session_module.SessionError):await client.send(frames.MSG,{"n":"wrapped"})
            finally:client.writer.write=original
            self.assertEqual(written,[])
            self.assertTrue(client.closed)
            self.assertEqual(client.close_reason,"sequence")
            self.assertGreater(client._out.sequence,top)
        self.pairs(body)
    def test_wrapped_sequence_zero_refused_by_the_receiver(self):
        async def body(pair):
            client,accepted=pair
            accepted._in.sequence=(1<<64)-1
            direction=client._out
            header=frames.pack_header(frames.MSG,0)
            data=b'{"n":"wrap"}'
            prefix=frames.length_prefix(frames.HEADER_SIZE+len(data)+frames.TAG_SIZE)
            client.writer.write(prefix+header+direction.aead.encrypt(direction.nonce(0),data,prefix+header+bytes.fromhex(client.session_id)))
            await self.expect_fatal(accepted,"sequence")
        self.pairs(body)
if __name__=="__main__":unittest.main()
