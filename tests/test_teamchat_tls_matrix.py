import asyncio,os,shutil,subprocess,sys,time,unittest
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import teamchat_testing as testing
from Cores.Services.teamchat import tls
OPENSSL=shutil.which("openssl")
@unittest.skipUnless(OPENSSL,"no openssl binary on PATH")
class OpensslMatrix(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.alpha=testing.new_identity()
        cls.bravo=testing.new_identity()
        cls.folder=testing.temp_folder()
        cls.cert_path,cls.key_path=testing.write_plain_identity(cls.bravo,cls.folder)
        cls.thread=testing.LoopThread()
        cls.outcomes=[]
        context=tls.server_context(cls.alpha,[cls.bravo.cert_pem])
        async def on_tls(reader,writer):
            try:
                tls.check_negotiated(writer.get_extra_info("ssl_object"),tls.ALPN_CHAT)
                cls.outcomes.append(("accepted",None))
            except tls.TlsRefused as error:cls.outcomes.append(("error",error.reason))
        async def start():return await testing.tls_listener(context,on_tls,cls.outcomes)
        cls.server,cls.port,_=cls.thread.call(start())
    @classmethod
    def tearDownClass(cls):
        async def close():
            cls.server.close()
            await asyncio.sleep(0.1)
        cls.thread.call(close())
        cls.thread.stop()
        testing.remove_folder(cls.folder)
    def connect(self,*options,with_certificate=True):
        self.outcomes.clear()
        command=[OPENSSL,"s_client","-connect",f"{testing.HOST}:{self.port}","-alpn",tls.ALPN_CHAT,*options]
        if with_certificate:command+=["-cert",self.cert_path,"-key",self.key_path]
        try:subprocess.run(command,input=b"",capture_output=True,timeout=20)
        except subprocess.TimeoutExpired:pass
        for _ in range(100):
            if self.outcomes:break
            time.sleep(0.02)
        return list(self.outcomes)
    def assert_refused(self,*options,with_certificate=True):
        outcomes=self.connect(*options,with_certificate=with_certificate)
        self.assertTrue(outcomes,"the server saw nothing")
        self.assertNotIn(("accepted",None),outcomes)
        self.assertNotIn(("tls",None),outcomes)
    def test_default_tls13_with_the_paired_certificate_is_accepted(self):
        self.assertIn(("accepted",None),self.connect("-tls1_3"))
    def test_tls12_refused(self):self.assert_refused("-tls1_2")
    def test_ccm_refused(self):self.assert_refused("-tls1_3","-ciphersuites","TLS_AES_128_CCM_SHA256")
    def test_ccm8_refused(self):self.assert_refused("-tls1_3","-ciphersuites","TLS_AES_128_CCM_8_SHA256")
    def test_ffdhe2048_refused(self):self.assert_refused("-tls1_3","-groups","ffdhe2048")
    def test_without_client_certificate_refused(self):self.assert_refused("-tls1_3",with_certificate=False)
if __name__=="__main__":unittest.main()
