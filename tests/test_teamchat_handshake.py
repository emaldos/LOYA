import asyncio,hashlib,hmac,json,os,sys,unittest
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import teamchat_testing as testing
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from Cores.Services.sync import crypto as sync_crypto
from Cores.Services.teamchat import frames,handshake,session as session_module,tls
def manual_hkdf(ikm,salt,info,length):
    prk=hmac.new(salt,ikm,hashlib.sha256).digest()
    output=b""
    block=b""
    counter=1
    while len(output)<length:
        block=hmac.new(prk,block+info+bytes([counter]),hashlib.sha256).digest()
        output+=block
        counter+=1
    return output[:length]
class KeySchedule(unittest.TestCase):
    def test_session_vector(self):
        keys=session_module.derive_session_keys(bytes(range(32)),bytes(range(32,64)))
        expected=manual_hkdf(bytes(range(32)),bytes(range(32,64)),b"loya-chat/1 session",96)
        self.assertEqual(bytes(keys["client_to_server"]),expected[:32])
        self.assertEqual(bytes(keys["server_to_client"]),expected[32:64])
        self.assertEqual(keys["session_id"],expected[64:80])
        self.assertEqual(bytes(keys["chain"]),expected[80:96])
        self.assertEqual(bytes(keys["client_to_server"]).hex(),"ec636168283777ac599722af36e3a41c2479b565fb87b3af1b13554cb46d6fca")
        self.assertEqual(keys["session_id"].hex(),"813f13964e1da82ae9c2a0120994eb14")
        self.assertNotEqual(keys["client_to_server"],keys["server_to_client"])
        self.assertIsInstance(keys["client_to_server"],bytearray)
    def test_rekey_vector(self):
        keys=session_module.derive_rekey(bytes(range(64,96)),bytes(range(16)),1)
        expected=manual_hkdf(bytes(range(64,96)),bytes(range(16)),b"loya-chat/1 rekey"+(1).to_bytes(8,"big"),80)
        self.assertEqual(bytes(keys["client_to_server"])+bytes(keys["server_to_client"])+bytes(keys["chain"]),expected)
        self.assertEqual(bytes(keys["chain"]).hex(),"e0fc290ce2b65efc6b0aec208d18a0d7")
        self.assertNotEqual(bytes(session_module.derive_rekey(bytes(range(64,96)),bytes(range(16)),2)["chain"]),bytes(keys["chain"]))
    def test_version_choice(self):
        self.assertEqual(handshake.choose_version((1,2),[1,2,3]),2)
        self.assertIsNone(handshake.choose_version((1,),[2]))
class TamperingWriter:
    def __init__(self,writer,change):
        self.writer=writer
        self.change=change
        self.done=False
    def write(self,data):
        if not self.done:
            self.done=True
            value=json.loads(bytes(data[4:]).decode("utf-8"))
            self.change(value)
            body=sync_crypto.canonical(value)
            data=len(body).to_bytes(4,"big")+body
        self.writer.write(data)
    async def drain(self):await self.writer.drain()
    def get_extra_info(self,name,default=None):return self.writer.get_extra_info(name,default)
    def close(self):self.writer.close()
class LiveHandshake(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.alpha=testing.new_identity()
        cls.bravo=testing.new_identity()
        cls.charlie=testing.new_identity()
    def test_sessions_agree_and_directions_differ(self):
        async def scenario():
            client,accepted,server=await testing.session_pair(self.alpha,self.bravo)
            try:
                self.assertEqual(client.session_id,accepted.session_id)
                self.assertEqual(client.peer_device,self.alpha.device_id)
                self.assertEqual(accepted.peer_device,self.bravo.device_id)
                client_out,client_in,client_chain=client.key_material()
                server_out,server_in,server_chain=accepted.key_material()
                self.assertEqual(client_out,server_in)
                self.assertEqual(client_in,server_out)
                self.assertNotEqual(client_out,client_in)
                self.assertEqual(client_chain,server_chain)
                self.assertEqual(client.version,1)
                self.assertEqual(set(client.features),set(handshake.FEATURES))
            finally:
                client.abort();accepted.abort();server.close()
        testing.run(scenario())
    def test_device_that_maps_to_another_spki_refused(self):
        async def scenario():
            lookup=lambda device:dict(testing.peer_record(self.charlie),device_id=device)
            with self.assertRaises(handshake.HandshakeRefused):await testing.session_pair(self.alpha,self.bravo,lookup=lookup)
        testing.run(scenario())
    def test_unpaired_device_refused(self):
        async def scenario():
            with self.assertRaises(handshake.HandshakeRefused):await testing.session_pair(self.alpha,self.bravo,lookup=lambda device:None)
        testing.run(scenario())
    def run_tampered(self,change,client_versions=(1,2),server_versions=(1,2)):
        async def scenario():
            loop=asyncio.get_running_loop()
            server_result=loop.create_future()
            server_context=tls.server_context(self.alpha,[self.bravo.cert_pem])
            async def handle(reader,writer):
                try:
                    await tls.accept_tls(reader,writer,server_context)
                    session=await handshake.server(reader,writer,self.alpha,lambda device:testing.peer_record(self.bravo),versions=server_versions,timeout=3)
                    server_result.set_result("accepted")
                    session.abort()
                except handshake.HandshakeRefused as error:server_result.set_result(error.reason)
                writer.close()
            server,port=await testing.start_server(handle)
            reader,writer=await tls.connect_tls(testing.HOST,port,tls.client_context(self.bravo,self.alpha.cert_pem))
            client_reason="accepted"
            try:
                session=await handshake.client(reader,TamperingWriter(writer,change),self.bravo,testing.peer_record(self.alpha),versions=client_versions,timeout=3)
                session.abort()
            except handshake.HandshakeRefused as error:client_reason=error.reason
            writer.close()
            result=await server_result
            server.close()
            return client_reason,result
        return testing.run(scenario())
    def test_stripped_version_list_detected(self):
        def strip(value):value["versions"]=[1]
        client_reason,server_reason=self.run_tampered(strip)
        self.assertEqual(client_reason,"signature")
        self.assertNotEqual(server_reason,"accepted")
    def test_untouched_hello_with_two_versions_picks_the_highest(self):
        client_reason,server_reason=self.run_tampered(lambda value:None)
        self.assertEqual((client_reason,server_reason),("accepted","accepted"))
    def test_swapped_ephemeral_key_detected(self):
        def swap(value):value["eph"]=sync_crypto.b64(bytes(range(1,33)))
        client_reason,server_reason=self.run_tampered(swap)
        self.assertEqual(client_reason,"signature")
    def test_no_common_version(self):
        client_reason,server_reason=self.run_tampered(lambda value:None,client_versions=(2,),server_versions=(1,))
        self.assertEqual(server_reason,"version")
        self.assertNotEqual(client_reason,"accepted")
    def test_malformed_hello_refused(self):
        def extra(value):value["admin"]=True
        client_reason,server_reason=self.run_tampered(extra)
        self.assertEqual(server_reason,"malformed")
class Rekey(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.alpha=testing.new_identity()
        cls.bravo=testing.new_identity()
    def test_rekey_switches_keys_and_old_keys_refuse_new_frames(self):
        async def scenario():
            client,accepted,server=await testing.session_pair(self.alpha,self.bravo)
            try:
                old_out=bytes(client.key_material()[0])
                old_reference=client.key_material()[0]
                old_session=client.session_id
                self.assertTrue(await client.maybe_rekey(force=True))
                await client.send(frames.MSG,{"n":1})
                receiving=asyncio.ensure_future(client.recv())
                self.assertEqual(await accepted.recv(),(frames.MSG,{"n":1}))
                await accepted.send(frames.MSG,{"n":2})
                self.assertEqual(await receiving,(frames.MSG,{"n":2}))
                self.assertEqual((client.rekeys,accepted.rekeys),(1,1))
                self.assertEqual(client.session_id,old_session)
                new_out=bytes(client.key_material()[0])
                self.assertNotEqual(new_out,old_out)
                self.assertEqual(bytes(old_reference),bytes(len(old_reference)))
                wire=client._seal(frames.MSG,b"{}",0)
                sequence=int.from_bytes(wire[4+8:4+16],"big")
                with self.assertRaises(InvalidTag):AESGCM(old_out).decrypt(session_module.DIRECTION_CLIENT_TO_SERVER+sequence.to_bytes(8,"big"),wire[4+16:],wire[:4+16]+bytes.fromhex(old_session))
                AESGCM(new_out).decrypt(session_module.DIRECTION_CLIENT_TO_SERVER+sequence.to_bytes(8,"big"),wire[4+16:],wire[:4+16]+bytes.fromhex(old_session))
            finally:
                client.abort();accepted.abort();server.close()
        testing.run(scenario())
    def test_rekey_due_after_frames_or_time(self):
        async def scenario():
            clock=testing.FakeClock()
            client,accepted,server=await testing.session_pair(self.alpha,self.bravo,clock=clock)
            try:
                self.assertFalse(client.rekey_due())
                clock.advance(901)
                self.assertTrue(client.rekey_due())
                self.assertFalse(await accepted.maybe_rekey(force=True))
            finally:
                client.abort();accepted.abort();server.close()
        testing.run(scenario())
    def test_sends_during_rekey_are_buffered_then_flushed(self):
        async def scenario():
            client,accepted,server=await testing.session_pair(self.alpha,self.bravo)
            try:
                await client.maybe_rekey(force=True)
                await client.send(frames.MSG,{"n":"buffered"})
                self.assertTrue(client.rekey_pending)
                receiving=asyncio.ensure_future(client.recv())
                self.assertEqual(await accepted.recv(),(frames.MSG,{"n":"buffered"}))
                self.assertFalse(client.rekey_pending)
                await accepted.send(frames.MSG,{"n":"from server"})
                self.assertEqual(await receiving,(frames.MSG,{"n":"from server"}))
            finally:
                client.abort();accepted.abort();server.close()
        testing.run(scenario())
    def test_forged_rekey_signature_closes(self):
        async def scenario():
            client,accepted,server=await testing.session_pair(self.alpha,self.bravo)
            try:
                body=frames.encode_json({"eph":sync_crypto.b64(bytes(range(1,33))),"counter":1,"sig":sync_crypto.b64(bytes(64))})
                async with client._write_lock:await client._write_sealed(frames.REKEY,body,frames.FLAG_CRITICAL)
                with self.assertRaises(session_module.SessionError) as caught:await accepted.recv()
                self.assertEqual(caught.exception.reason,"rekey")
                self.assertTrue(accepted.closed)
            finally:
                client.abort();accepted.abort();server.close()
        testing.run(scenario())
if __name__=="__main__":unittest.main()
