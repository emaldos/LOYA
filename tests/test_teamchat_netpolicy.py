import asyncio,json,os,socket,sys,time,unittest
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import teamchat_testing as testing
from Cores.Services.teamchat import limits,netif,netpolicy,tls
class Addresses(unittest.TestCase):
    def test_allowed_matrix(self):
        for address in ("10.1.2.3","172.16.0.1","172.31.255.254","192.168.56.20","169.254.10.10","fd12:3456::1","fc00::5","fe80::1%12","::ffff:192.168.1.4"):
            self.assertTrue(netpolicy.allowed(address),address)
        for address in ("8.8.8.8","172.32.0.1","100.64.0.1","100.127.255.254","127.0.0.1","::1","224.0.0.251","ff02::1","0.0.0.0","::","255.255.255.255","192.0.2.1","2001:db8::1","::ffff:8.8.8.8","::ffff:127.0.0.1","not an address",""):
            self.assertFalse(netpolicy.allowed(address),address)
    def test_cgnat_only_when_allowed(self):
        self.assertEqual(netpolicy.classify("100.64.1.1"),"cgnat")
        self.assertTrue(netpolicy.allowed("100.64.1.1",allow_cgnat=True))
    def test_same_subnet(self):
        bound="192.168.56.20/24"
        self.assertTrue(netpolicy.allowed("192.168.56.99",bound))
        self.assertFalse(netpolicy.allowed("192.168.57.99",bound))
        self.assertTrue(netpolicy.allowed("192.168.57.99",bound,same_subnet=False))
        self.assertFalse(netpolicy.allowed("fd00::1",bound))
        self.assertTrue(netpolicy.allowed("10.9.9.9",{"address":"10.0.0.5","prefix":8}))
    def test_link_local_scope(self):
        bound={"address":"fe80::10","prefix":64,"scope":"12"}
        self.assertTrue(netpolicy.allowed("fe80::20%12",bound))
        self.assertFalse(netpolicy.allowed("fe80::20%13",bound))
    def test_loopback_only_with_the_module_flag(self):
        self.assertFalse(netpolicy.allowed("127.0.0.1"))
        with testing.loopback_allowed():
            self.assertTrue(netpolicy.allowed("127.0.0.1","127.0.0.1/8"))
            netpolicy.bind_check("127.0.0.1",8)
        self.assertFalse(netpolicy.allowed("127.0.0.1"))
        with self.assertRaises(netpolicy.BindRefused):netpolicy.bind_check("127.0.0.1",8)
    def test_ports(self):
        self.assertEqual(netpolicy.check_port("47820"),47820)
        for value in (80,1023,65535,"x",None):
            with self.assertRaises(netpolicy.NetPolicyError):netpolicy.check_port(value)
class Binding(unittest.TestCase):
    def test_lan_bind(self):
        result=netpolicy.bind_check("192.168.56.20",24,{"name":"eth0","description":"Intel Ethernet"})
        self.assertEqual((result["address"],result["prefix"],result["override"]),("192.168.56.20",24,""))
    def test_refused_binds(self):
        for address in ("0.0.0.0","::","8.8.8.8","224.0.0.1","2001:db8::5","x"):
            with self.assertRaises(netpolicy.BindRefused):netpolicy.bind_check(address,24)
    def test_vpn_and_cgnat_need_the_typed_confirm(self):
        for address,interface in (("10.8.0.2",{"name":"tun0"}),("10.6.0.2",{"name":"wg0"}),("172.21.6.191",{"name":"Kaspersky VPN WG Nt Adapter","description":"Kaspersky VPN"}),("192.168.5.5",{"name":"Ethernet 3","description":"TAP-Windows Adapter V9"}),("100.101.1.2",{"name":"Ethernet"}),("10.1.1.1",{"name":"x","description":"y","if_type":131})):
            with self.assertRaises(netpolicy.BindRefused):netpolicy.bind_check(address,24,interface)
            with self.assertRaises(netpolicy.BindRefused):netpolicy.bind_check(address,24,interface,"bind vpn")
            self.assertIn(netpolicy.bind_check(address,24,interface,netpolicy.CONFIRM_TEXT)["override"],("vpn","cgnat"))
    def test_vpn_names(self):
        for interface in ("tun0","tap1","wg0","ppp0","tailscale0","zt7abc",{"description":"WireGuard Tunnel"},{"description":"Wintun Userspace Tunnel"},{"description":"ZeroTier One Virtual Port"},{"description":"OpenVPN Data Channel Offload"}):self.assertTrue(netpolicy.vpn_like(interface),interface)
        for interface in ("eth0","wlan0","enp3s0",{"name":"Wi-Fi","description":"Intel(R) Wi-Fi 6 AX201"},{"name":"Ethernet","description":"Realtek PCIe GbE Family Controller"},{"name":"vEthernet","description":"Hyper-V Virtual Ethernet Adapter"},None):self.assertFalse(netpolicy.vpn_like(interface),interface)
class Limits(unittest.TestCase):
    def test_rate_limit_then_ban(self):
        clock=testing.FakeClock()
        limiter=netpolicy.Limiter(clock)
        for _ in range(limits.CONNECTIONS_PER_MINUTE):
            self.assertEqual(limiter.admit("192.168.1.9"),"")
            limiter.release("192.168.1.9")
        self.assertEqual(limiter.admit("192.168.1.9"),"rate")
        self.assertTrue(limiter.banned("::ffff:192.168.1.9"))
        self.assertEqual(limiter.admit("192.168.1.10"),"")
        clock.advance(limits.BAN_SECONDS-1)
        self.assertEqual(limiter.admit("192.168.1.9"),"banned")
        clock.advance(2)
        self.assertEqual(limiter.admit("192.168.1.9"),"")
    def test_failed_handshakes_ban(self):
        clock=testing.FakeClock()
        limiter=netpolicy.Limiter(clock)
        self.assertFalse(limiter.failed("10.0.0.7"))
        clock.advance(61)
        self.assertFalse(limiter.failed("10.0.0.7"))
        self.assertFalse(limiter.failed("10.0.0.7"))
        self.assertTrue(limiter.failed("10.0.0.7"))
        self.assertEqual(limiter.admit("10.0.0.7"),"banned")
    def test_unauthenticated_and_session_caps(self):
        limiter=netpolicy.Limiter(testing.FakeClock())
        for index in range(limits.UNAUTHENTICATED_MAX):self.assertEqual(limiter.admit(f"10.0.0.{index+1}"),"")
        self.assertEqual(limiter.admit("10.0.0.200"),"busy")
        limiter.release()
        self.assertEqual(limiter.admit("10.0.0.200"),"")
        for _ in range(limits.SESSIONS_MAX):self.assertTrue(limiter.session_opened())
        self.assertFalse(limiter.session_opened())
        self.assertFalse(limiter.can_open_session())
        limiter.session_closed()
        self.assertTrue(limiter.can_open_session())
    def test_address_table_is_bounded(self):
        limiter=netpolicy.Limiter(testing.FakeClock())
        for index in range(limits.LIMITER_ADDRESSES_MAX+50):
            limiter.admit(f"10.{index//65536}.{index//256%256}.{index%256}")
            limiter.release()
        self.assertLessEqual(len(limiter.records),limits.LIMITER_ADDRESSES_MAX)
    def test_token_bucket_and_strikes(self):
        clock=testing.FakeClock()
        bucket=netpolicy.TokenBucket(100,200,clock)
        self.assertTrue(all(bucket.try_take() for _ in range(200)))
        self.assertFalse(bucket.try_take())
        self.assertAlmostEqual(bucket.take(),0.01,places=3)
        clock.advance(0.5)
        self.assertTrue(all(bucket.try_take() for _ in range(50)))
        strikes=netpolicy.StrikeCounter(3,60,clock)
        self.assertFalse(strikes.hit());self.assertFalse(strikes.hit())
        clock.advance(61)
        self.assertFalse(strikes.hit());self.assertFalse(strikes.hit())
        self.assertTrue(strikes.hit())
    def test_slowloris_closed_at_the_handshake_timeout(self):
        identity=testing.new_identity()
        async def scenario():
            outcomes=[]
            context=tls.server_context(identity,[])
            async def handle(reader,writer):
                started=time.monotonic()
                try:await tls.accept_tls(reader,writer,context,timeout=0.5)
                except tls.TlsRefused as error:outcomes.append((error.reason,time.monotonic()-started))
                writer.close()
            server,port=await testing.start_server(handle)
            reader,writer=await asyncio.open_connection(testing.HOST,port)
            closed=await asyncio.wait_for(reader.read(10),5)
            writer.close()
            server.close()
            return outcomes,closed
        outcomes,closed=testing.run(scenario())
        self.assertEqual(closed,b"")
        self.assertEqual(outcomes[0][0],"handshake")
        self.assertLess(outcomes[0][1],3)
class Interfaces(unittest.TestCase):
    def test_ip_json(self):
        sample=json.dumps([{"ifname":"lo","flags":["LOOPBACK","UP"],"link_type":"loopback","addr_info":[{"family":"inet","local":"127.0.0.1","prefixlen":8}]},{"ifname":"eth0","flags":["BROADCAST","UP"],"link_type":"ether","addr_info":[{"family":"inet","local":"192.168.56.20","prefixlen":24},{"family":"inet6","local":"fe80::a00:27ff:fe4e:66a1","prefixlen":64}]},{"ifname":"tun0","flags":["POINTOPOINT","UP"],"link_type":"none","addr_info":[{"family":"inet","local":"10.10.14.7","prefixlen":23}]},{"ifname":"eth1","flags":["BROADCAST"],"link_type":"ether","addr_info":[{"family":"inet","local":"10.0.0.2","prefixlen":24}]}])
        entries=netif.parse_ip_json(sample)
        self.assertEqual([(entry["name"],entry["address"],entry["prefix"],entry["vpn"]) for entry in entries],[("eth0","192.168.56.20",24,False),("eth0","fe80::a00:27ff:fe4e:66a1",64,False),("tun0","10.10.14.7",23,True)])
        self.assertEqual(entries[1]["scope"],"eth0")
        self.assertEqual(netif.parse_ip_json("not json"),[])
    def test_profiles(self):
        self.assertEqual(netif.parse_profiles('[{"InterfaceAlias":"Wi-Fi","NetworkCategory":0},{"InterfaceAlias":"Ethernet","NetworkCategory":1}]'),{"Wi-Fi":"Public","Ethernet":"Private"})
        self.assertEqual(netif.parse_profiles('{"InterfaceAlias":"Wi-Fi","NetworkCategory":"Private"}'),{"Wi-Fi":"Private"})
        self.assertEqual(netif.parse_profiles(""),{})
    def test_sockaddr(self):
        ipv4=(2).to_bytes(2,"little")+bytes(2)+bytes([192,168,1,4])+bytes(8)
        self.assertEqual(netif.parse_sockaddr(ipv4),("192.168.1.4",""))
        ipv6=(23).to_bytes(2,"little")+bytes(6)+bytes.fromhex("fe800000000000000000000000000001")+(7).to_bytes(4,"little")
        self.assertEqual(netif.parse_sockaddr(ipv6),("fe80::1","7"))
    def test_live_list_has_no_loopback_or_any(self):
        for entry in netif.interfaces(include_profile=False):
            self.assertNotIn(entry["address"],("127.0.0.1","::1","0.0.0.0","::"))
            self.assertIn(entry["family"],("ipv4","ipv6"))
            self.assertIn("vpn",entry)
if __name__=="__main__":unittest.main()
