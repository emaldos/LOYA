import asyncio,os,sys,unittest
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import teamchat_testing as testing
from Cores.Services.teamchat import frames,limits,session as session_module
def forge(session,frame_type,data,flags=0,magic=frames.MAGIC,reserved=0,sequence=None,version=frames.VERSION):
    direction=session._out
    direction.sequence+=1
    number=direction.sequence if sequence is None else sequence
    header=frames.HEADER.pack(magic,version,frame_type,flags,reserved,number)
    prefix=frames.length_prefix(frames.HEADER_SIZE+len(data)+frames.TAG_SIZE)
    return prefix+header+direction.aead.encrypt(direction.nonce(number),data,prefix+header+bytes.fromhex(session.session_id))
class Reader(unittest.TestCase):
    def feed(self,data):
        async def scenario():
            reader=asyncio.StreamReader()
            reader.feed_data(data)
            reader.feed_eof()
            try:return await frames.read_frame(reader,1024,16),await reader.read()
            except frames.FrameError as error:return error.reason,await reader.read()
        return testing.run(scenario())
    def test_oversize_length_is_cut_before_the_body(self):
        reason,rest=self.feed((0x7FFFFFFF).to_bytes(4,"big")+b"x"*50)
        self.assertEqual(reason,"oversize")
        self.assertEqual(rest,b"x"*50)
    def test_gigabyte_prefix_never_buffers(self):
        reason,rest=self.feed((1<<30).to_bytes(4,"big"))
        self.assertEqual(reason,"oversize")
    def test_undersize(self):self.assertEqual(self.feed((3).to_bytes(4,"big")+b"abc")[0],"undersize")
    def test_cut_short_is_closed(self):self.assertEqual(self.feed((100).to_bytes(4,"big")+b"abc")[0],"closed")
    def test_good_frame(self):self.assertEqual(self.feed((20).to_bytes(4,"big")+b"y"*20)[0],b"y"*20)
class Encoding(unittest.TestCase):
    def test_header_checks(self):
        good=frames.pack_header(frames.MSG,7)
        self.assertEqual(frames.unpack_header(good),(frames.MSG,0,7))
        for data,reason in ((b"XX"+good[2:],"magic"),(good[:2]+b"\x02"+good[3:],"version"),(good[:6]+b"\x00\x01"+good[8:],"reserved"),(good[:10],"undersize")):
            with self.assertRaises(frames.FrameError) as caught:frames.unpack_header(data)
            self.assertEqual(caught.exception.reason,reason)
    def test_json_rules(self):
        self.assertEqual(frames.decode_json(b'{"a":1}'),{"a":1})
        for data in (b"[1]",b'{"a":NaN}',b'{"a":Infinity}',b"\xff",b"{",("{"+'"a":'*0+'"x":'+"["*70+"]"*70+"}").encode()):
            with self.assertRaises(frames.FrameError):frames.decode_json(data)
        with self.assertRaises(frames.FrameError):frames.decode_json(b"{}"+b" "*limits.JSON_BODY_MAX)
        self.assertFalse(frames.json_shape_ok({"a":list(range(10))},nodes_max=5))
    def test_canonical_encoding(self):self.assertEqual(frames.encode_json({"b":1,"a":"é"}),'{"a":"é","b":1}'.encode("utf-8"))
    def test_chunks(self):
        packed=frames.pack_chunk("ab"*16,5,b"data")
        self.assertEqual(frames.unpack_chunk(packed),{"uid":"ab"*16,"index":5,"data":b"data"})
        with self.assertRaises(frames.FrameError):frames.pack_chunk("ab"*16,0,b"x"*(limits.CHUNK_MAX+1))
        with self.assertRaises(frames.FrameError):frames.pack_chunk("ab"*8,0,b"")
        with self.assertRaises(frames.FrameError):frames.unpack_chunk(b"short")
class SessionFrames(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.alpha=testing.new_identity()
        cls.bravo=testing.new_identity()
    def scenario(self,body):
        async def wrapper():
            client,accepted,server=await testing.session_pair(self.alpha,self.bravo)
            try:return await body(client,accepted)
            finally:
                client.abort();accepted.abort();server.close()
        return testing.run(wrapper())
    async def expect_fatal(self,session,reason):
        with self.assertRaises(session_module.SessionError) as caught:await session.recv()
        self.assertEqual(caught.exception.reason,reason)
        self.assertTrue(session.closed)
        self.assertEqual(bytes(session.key_material()[0]),bytes(32))
    def test_replayed_frame_closes(self):
        async def body(client,accepted):
            wire=client._seal(frames.MSG,b'{"n":1}',0)
            client.writer.write(wire+wire)
            self.assertEqual(await accepted.recv(),(frames.MSG,{"n":1}))
            await self.expect_fatal(accepted,"sequence")
        self.scenario(body)
    def test_skipped_sequence_closes(self):
        async def body(client,accepted):
            client._out.sequence+=1
            await client.send(frames.MSG,{"n":1})
            await self.expect_fatal(accepted,"sequence")
        self.scenario(body)
    def test_tampered_tag_closes(self):
        async def body(client,accepted):
            wire=bytearray(client._seal(frames.MSG,b'{"n":1}',0))
            wire[-1]^=1
            client.writer.write(bytes(wire))
            await self.expect_fatal(accepted,"tag")
        self.scenario(body)
    def test_tampered_header_closes(self):
        async def body(client,accepted):
            wire=bytearray(client._seal(frames.MSG,b'{"n":1}',0))
            wire[4+3]=frames.ACK
            client.writer.write(bytes(wire))
            await self.expect_fatal(accepted,"tag")
        self.scenario(body)
    def test_frame_under_the_other_direction_key_closes(self):
        async def body(client,accepted):
            reflected=accepted._seal(frames.MSG,b'{"n":1}',0)
            client.writer.write(reflected)
            await self.expect_fatal(accepted,"tag")
        self.scenario(body)
    def test_bad_magic_and_reserved_close(self):
        async def body(client,accepted):
            client.writer.write(forge(client,frames.MSG,b"{}",magic=b"ZZ"))
            await self.expect_fatal(accepted,"magic")
        self.scenario(body)
        async def reserved(client,accepted):
            client.writer.write(forge(client,frames.MSG,b"{}",reserved=1))
            await self.expect_fatal(accepted,"reserved")
        self.scenario(reserved)
    def test_unknown_types(self):
        async def body(client,accepted):
            client.writer.write(forge(client,0x70,b"{}"))
            await client.send(frames.MSG,{"n":2})
            self.assertEqual(await accepted.recv(),(frames.MSG,{"n":2}))
            self.assertEqual(accepted.ignored,1)
            client.writer.write(forge(client,0x71,b"{}",flags=frames.FLAG_CRITICAL))
            await self.expect_fatal(accepted,"unknown_critical")
        self.scenario(body)
    def test_twenty_malformed_frames_close(self):
        async def body(client,accepted):
            for _ in range(limits.DROPPED_FRAMES_PER_MINUTE):await client.send(frames.MSG,b"not json")
            await self.expect_fatal(accepted,"strikes")
            self.assertEqual(accepted.dropped,limits.DROPPED_FRAMES_PER_MINUTE)
        self.scenario(body)
    def test_few_malformed_frames_are_dropped(self):
        async def body(client,accepted):
            await client.send(frames.MSG,b"[1,2]")
            await client.send(frames.FILE_CHUNK,b"short")
            await client.send(frames.MSG,{"ok":True})
            self.assertEqual(await accepted.recv(),(frames.MSG,{"ok":True}))
            self.assertEqual(accepted.dropped,2)
        self.scenario(body)
    def test_ping_pong_and_close(self):
        async def body(client,accepted):
            await client.send(frames.PING,{"t":1})
            await client.send(frames.MSG,{"after":"ping"})
            self.assertEqual(await accepted.recv(),(frames.MSG,{"after":"ping"}))
            await accepted.send(frames.MSG,{"x":1})
            self.assertEqual(await client.recv(),(frames.MSG,{"x":1}))
            await client.close("bye")
            with self.assertRaises(session_module.SessionClosed) as caught:await accepted.recv()
            self.assertEqual(caught.exception.reason,"peer_closed:bye")
            self.assertEqual(bytes(client.key_material()[0]),bytes(32))
        self.scenario(body)
    def test_size_limits_on_send(self):
        async def body(client,accepted):
            with self.assertRaises(session_module.SessionError):await client.send(frames.MSG,{"body":"x"*limits.MSG_BODY_MAX})
            with self.assertRaises(session_module.SessionError):await client.send(frames.FILE_CHUNK,b"x"*(limits.CHUNK_MAX+100))
            with self.assertRaises(session_module.SessionError):await client.send(frames.REKEY,{})
            await client.send(frames.FILE_CHUNK,frames.pack_chunk("00"*16,0,b"x"*limits.CHUNK_MAX))
            frame_type,chunk=await accepted.recv()
            self.assertEqual((frame_type,len(chunk["data"])),(frames.FILE_CHUNK,limits.CHUNK_MAX))
        self.scenario(body)
    def test_abort_wipes_and_blocks_sending(self):
        async def body(client,accepted):
            keys=client.key_material()
            client.abort("panic")
            for key in keys:self.assertEqual(bytes(key),bytes(len(key)))
            with self.assertRaises(session_module.SessionClosed):await client.send(frames.MSG,{"x":1})
            with self.assertRaises(session_module.SessionError):await accepted.recv()
        self.scenario(body)
    def test_idle_tick(self):
        async def wrapper():
            clock=testing.FakeClock()
            client,accepted,server=await testing.session_pair(self.alpha,self.bravo,clock=clock)
            try:
                clock.advance(limits.PING_IDLE_SECONDS+1)
                self.assertTrue(await client.tick())
                clock.advance(limits.IDLE_CLOSE_SECONDS)
                self.assertFalse(await accepted.tick())
                self.assertEqual(accepted.close_reason,"idle")
            finally:
                client.abort();accepted.abort();server.close()
        testing.run(wrapper())
if __name__=="__main__":unittest.main()
