import asyncio,os,secrets,sys,unittest
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import teamchat_testing as testing
from Cores.Services.teamchat import discovery,limits,pairing
NOW=1_800_000_000.0
class Packets(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.identity=testing.new_identity()
        cls.key=cls.identity.beacon_key()
        cls.other=secrets.token_bytes(32)
    def test_paired_beacon_has_no_identity(self):
        beacon=discovery.Beacon(self.key,47820,clock=lambda:NOW)
        packet=beacon.paired_packet()
        self.assertEqual(len(packet),64)
        self.assertTrue(packet.startswith(b"LTCB"))
        for marker in (self.identity.device_id.encode(),bytes.fromhex(self.identity.spki_sha256)[:8],self.identity.spki_sha256[:8].encode(),self.key[:8]):self.assertNotIn(marker,packet)
        self.assertNotEqual(beacon.paired_packet()[8:24],packet[8:24])
    def test_match_with_right_and_wrong_key(self):
        beacon=discovery.Beacon(self.key,47820,clock=lambda:NOW)
        packet=beacon.paired_packet()
        self.assertEqual(beacon.match(packet,{"tc_a":self.other,"tc_b":self.key}),{"kind":"paired","device_id":"tc_b","port":47820})
        self.assertIsNone(beacon.match(packet,{"tc_a":self.other}))
        self.assertIsNone(beacon.match(packet,{}))
        tampered=bytearray(packet)
        tampered[6]^=1
        self.assertIsNone(beacon.match(bytes(tampered),{"tc_b":self.key}))
    def test_time_slots(self):
        sender=discovery.Beacon(self.key,47820,clock=lambda:NOW)
        packet=sender.paired_packet()
        for offset,expected in ((0,True),(limits.BEACON_SLOT_SECONDS,True),(-limits.BEACON_SLOT_SECONDS,True),(3*limits.BEACON_SLOT_SECONDS,False),(-600,False)):
            receiver=discovery.Beacon(self.other,47820,clock=lambda offset=offset:NOW+offset)
            self.assertEqual(receiver.match(packet,{"tc_b":self.key}) is not None,expected,offset)
    def test_pairing_announce_only_while_a_window_is_open(self):
        window=pairing.PairingWindow(testing.FakeClock())
        beacon=discovery.Beacon(self.key,47820,window=window)
        self.assertIsNone(beacon.pairing_packet("Alex laptop",self.identity.short_fingerprint))
        self.assertIsNone(discovery.Beacon(self.key,47820).pairing_packet("Alex",self.identity.short_fingerprint))
        window.open()
        packet=beacon.pairing_packet("Alex laptop"+"x"*300,self.identity.short_fingerprint)
        self.assertLessEqual(len(packet),limits.BEACON_MAX_BYTES)
        parsed=discovery.parse_pairing(packet)
        self.assertEqual(parsed["port"],47821)
        self.assertEqual(parsed["short_fingerprint"],self.identity.short_fingerprint)
        self.assertTrue(parsed["label"].startswith("Alex laptop"))
        self.assertLessEqual(len(parsed["label"]),limits.LABEL_MAX)
        window.close()
        self.assertIsNone(beacon.pairing_packet("Alex",self.identity.short_fingerprint))
    def test_malformed_announces(self):
        for packet in (b"",b"LTCP",b"LTCP\x01\x00\xba\xad\xff",b"LTCP\x01\x00\xba\xad\x01A\x04<b>!",b"LTCB"+bytes(60)):self.assertIsNone(discovery.parse_pairing(packet))
    def test_broadcast_targets(self):
        self.assertEqual(discovery.broadcast_targets("192.168.56.20/24",47820),[("192.168.56.255",47820)])
        self.assertEqual(discovery.broadcast_targets("10.1.2.3/32",47820),[])
        self.assertEqual(discovery.broadcast_targets({"address":"fe80::5","prefix":64,"scope":"9"},47820),[("ff02::1",47820,0,9)])
class Receiving(unittest.TestCase):
    def setUp(self):
        self.key=secrets.token_bytes(32)
        self.clock=testing.FakeClock()
        self.beacon=discovery.Beacon(self.key,47820)
    def receiver(self,**options):return discovery.Receiver(self.beacon,"192.168.56.20/24",{"tc_peer":self.key},clock=self.clock,**options)
    def test_match_from_the_subnet(self):
        result=self.receiver().handle(self.beacon.paired_packet(),("192.168.56.30",47820))
        self.assertEqual((result["device_id"],result["address"]),("tc_peer","192.168.56.30"))
    def test_drops(self):
        receiver=self.receiver()
        packet=self.beacon.paired_packet()
        self.assertIsNone(receiver.handle(packet+bytes(300),("192.168.56.30",1)))
        self.assertIsNone(receiver.handle(packet,("192.168.57.30",1)))
        self.assertIsNone(receiver.handle(packet,("8.8.8.8",1)))
        self.assertIsNone(receiver.handle(packet,("127.0.0.1",1)))
        self.assertEqual(receiver.dropped,4)
    def test_rate_limit(self):
        receiver=self.receiver()
        packet=self.beacon.paired_packet()
        results=[receiver.handle(packet,("192.168.56.30",1)) for _ in range(limits.BEACON_PER_SECOND+10)]
        self.assertEqual(sum(result is not None for result in results),limits.BEACON_PER_SECOND)
        self.clock.advance(1)
        self.assertIsNotNone(receiver.handle(packet,("192.168.56.30",1)))
    def test_announces_only_when_accepted(self):
        window=pairing.PairingWindow(testing.FakeClock())
        window.open()
        packet=discovery.Beacon(self.key,47820,window=window).pairing_packet("Lee","c081 9e44 1a2f 0d6b")
        self.assertIsNone(self.receiver().handle(packet,("192.168.56.30",1)))
        self.assertEqual(self.receiver(accept_announces=True).handle(packet,("192.168.56.30",1))["label"],"Lee")
        self.assertIsNone(self.receiver(accept_announces=True,own_short_fingerprint="c081 9e44 1a2f 0d6b").handle(packet,("192.168.56.30",1)))
class LoopbackUdp(unittest.TestCase):
    def test_beacon_round_trip_on_loopback(self):
        key=secrets.token_bytes(32)
        async def scenario():
            found=[]
            port=testing.free_port()
            beacon=discovery.Beacon(key,port)
            receiver=discovery.Receiver(beacon,"127.0.0.1/8",{"tc_self":key})
            endpoint=discovery.Discovery(beacon,receiver,"127.0.0.1/8",port,found.append,targets=[(testing.HOST,port)],interval=0.05)
            await endpoint.start()
            for _ in range(100):
                if found:break
                await asyncio.sleep(0.02)
            endpoint.stop()
            return found
        with testing.loopback_allowed():found=testing.run(scenario())
        self.assertEqual(found[0]["device_id"],"tc_self")
        self.assertEqual(found[0]["address"],"127.0.0.1")
if __name__=="__main__":unittest.main()
