import asyncio,os,secrets,sys,unittest
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import teamchat_testing as testing
from Cores.Services.sync import crypto as sync_crypto
from Cores.Services.teamchat import frames,limits,pairing,tls
async def wait_compare(*sides):
    for _ in range(500):
        if all(side.state in ("compare","failed") for side in sides):return
        await asyncio.sleep(0.01)
async def send(writer,value):await frames.send_json(writer,value,limits.FRAME_LIMIT_PAIRING)
async def receive(reader):return await frames.receive_json(reader,limits.FRAME_LIMIT_PAIRING)
class Codes(unittest.TestCase):
    def test_sas_format_and_vector(self):
        value=pairing.sas_value(bytes(32),bytes([1])*32,"aa"*32,"bb"*32,"tc_"+"1"*20,"tc_"+"2"*20)
        self.assertEqual(value,42685971)
        self.assertEqual(pairing.sas_text(value),"4268 5971")
        self.assertEqual(pairing.sas_text(12),"0000 0012")
    def test_labels_are_cleaned(self):
        self.assertEqual(pairing.clean_label("  Lee‮\x00 laptop\n "),"Lee laptop")
        self.assertEqual(len(pairing.clean_label("x"*500)),limits.LABEL_MAX)
class Window(unittest.TestCase):
    def test_window_rules(self):
        clock=testing.FakeClock()
        window=pairing.PairingWindow(clock)
        self.assertFalse(window.admit())
        self.assertFalse(window.is_open())
        window.open()
        self.assertTrue(window.admit())
        self.assertFalse(window.admit())
        window.finish()
        self.assertTrue(window.admit());window.finish()
        self.assertTrue(window.admit());window.finish()
        self.assertFalse(window.admit())
        self.assertFalse(window.is_open())
        window.open()
        clock.advance(limits.PAIRING_WINDOW_SECONDS)
        self.assertFalse(window.admit())
        window.open()
        clock.advance(limits.PAIRING_WINDOW_SECONDS-1)
        self.assertTrue(window.admit())
        window.close()
        self.assertFalse(window.is_open())
class LivePairing(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.alpha=testing.new_identity()
        cls.bravo=testing.new_identity()
        cls.mallory=testing.new_identity()
    def test_both_sides_show_the_same_code_and_store_after_both_confirm(self):
        async def scenario():
            responder,initiator,run,done,server=await testing.pairing_pair(self.alpha,self.bravo)
            task=asyncio.ensure_future(run)
            await wait_compare(responder,initiator)
            self.assertEqual(responder.sas,initiator.sas)
            self.assertRegex(responder.sas,r"^\d{4} \d{4}$")
            self.assertEqual(initiator.peer_fingerprint,self.alpha.fingerprint)
            self.assertEqual(responder.peer_fingerprint,self.bravo.fingerprint)
            self.assertEqual(initiator.peer_label,"Alpha")
            self.assertIsNone(responder.result())
            responder.confirm(True)
            await asyncio.sleep(0.1)
            self.assertIsNone(responder.result())
            initiator.confirm(True)
            from_initiator=await task
            from_responder=await done
            server.close()
            return from_initiator,from_responder
        from_initiator,from_responder=testing.run(scenario())
        self.assertEqual(from_initiator["device_id"],self.alpha.device_id)
        self.assertEqual(from_initiator["spki_sha256"],self.alpha.spki_sha256)
        self.assertEqual(from_initiator["beacon_key"],sync_crypto.b64(self.alpha.beacon_key()))
        self.assertEqual(from_initiator["port"],47820)
        self.assertEqual(from_responder["device_id"],self.bravo.device_id)
        self.assertEqual(from_responder["public_key"],self.bravo.public_key_b64)
        self.assertEqual(from_responder["port"],47830)
        for record in (from_initiator,from_responder):
            text=repr(record)
            self.assertNotIn(self.alpha.private_key(),text)
            self.assertNotIn(self.bravo.private_key(),text)
    def test_codes_differ_stores_nothing(self):
        async def scenario():
            responder,initiator,run,done,server=await testing.pairing_pair(self.alpha,self.bravo)
            task=asyncio.ensure_future(run)
            await wait_compare(responder,initiator)
            initiator.confirm(True)
            responder.confirm(False)
            results=await asyncio.gather(task,done,return_exceptions=True)
            server.close()
            return results,responder,initiator
        results,responder,initiator=testing.run(scenario())
        self.assertTrue(all(isinstance(result,pairing.PairingFailed) for result in results))
        self.assertEqual(responder.failure,"codes_differ")
        self.assertEqual(initiator.failure,"peer_aborted")
        self.assertIsNone(responder.result())
        self.assertIsNone(initiator.result())
        self.assertEqual(initiator.state,"failed")
    def test_timeout_stores_nothing(self):
        async def scenario():
            responder,initiator,run,done,server=await testing.pairing_pair(self.alpha,self.bravo)
            responder.timeout=1
            initiator.timeout=1
            task=asyncio.ensure_future(run)
            await wait_compare(responder,initiator)
            initiator.confirm(True)
            results=await asyncio.gather(task,done,return_exceptions=True)
            server.close()
            return results,responder
        results,responder=testing.run(scenario())
        self.assertTrue(all(isinstance(result,pairing.PairingFailed) for result in results))
        self.assertEqual(responder.failure,"timeout")
        self.assertIsNone(responder.result())
    def test_spliced_man_in_the_middle_gets_different_codes(self):
        async def scenario():
            first=await testing.pairing_pair(self.mallory,self.bravo)
            second=await testing.pairing_pair(self.alpha,self.mallory)
            tasks=[asyncio.ensure_future(first[2]),asyncio.ensure_future(second[2])]
            await wait_compare(first[0],first[1],second[0],second[1])
            codes=(first[1].sas,second[0].sas,first[1].peer_fingerprint,second[0].peer_fingerprint)
            for side in (first[0],first[1],second[0],second[1]):side.cancel()
            await asyncio.gather(*tasks,first[3],second[3],return_exceptions=True)
            first[4].close();second[4].close()
            return codes
        bravo_code,alpha_code,bravo_sees,alpha_sees=testing.run(scenario())
        self.assertNotEqual(bravo_code,alpha_code)
        self.assertNotEqual(bravo_sees,self.alpha.fingerprint)
        self.assertNotEqual(alpha_sees,self.bravo.fingerprint)
    def raw_responder_run(self,attack):
        async def scenario():
            loop=asyncio.get_running_loop()
            responder=pairing.Responder(self.alpha,"Alpha",47820)
            context=tls.pairing_server_context(self.alpha)
            done=loop.create_future()
            async def handle(reader,writer):
                try:
                    await tls.accept_tls(reader,writer,context)
                    done.set_result(await responder.run(reader,writer))
                except Exception as error:done.set_result(error)
            server,port=await testing.start_server(handle)
            reader,writer=await tls.connect_tls(testing.HOST,port,tls.pairing_client_context())
            seen=await attack(reader,writer)
            result=await done
            writer.close()
            server.close()
            return result,seen,responder
        return testing.run(scenario())
    def start_message(self,identity,n_b):return {"type":pairing.START,"proto":pairing.PROTO,"versions":[1],"device":identity.device_id,"label":"Bravo","cert":sync_crypto.b64(identity.cert_der()),"port":47830,"commit":sync_crypto.b64(pairing.commitment(n_b))}
    def test_commitment_mismatch_aborts(self):
        async def attack(reader,writer):
            await send(writer,self.start_message(self.bravo,secrets.token_bytes(32)))
            await receive(reader)
            await send(writer,{"type":pairing.REVEAL,"n_B":sync_crypto.b64(secrets.token_bytes(32))})
            return await receive(reader)
        result,seen,responder=self.raw_responder_run(attack)
        self.assertIsInstance(result,pairing.PairingFailed)
        self.assertEqual(result.reason,"commitment")
        self.assertEqual(seen,{"type":pairing.ABORT,"reason":"commitment"})
        self.assertEqual(responder.sas,"")
    def test_proof_mismatch_aborts(self):
        async def attack(reader,writer):
            n_b=secrets.token_bytes(32)
            start=self.start_message(self.bravo,n_b)
            await send(writer,start)
            reply=await receive(reader)
            reveal={"type":pairing.REVEAL,"n_B":sync_crypto.b64(n_b)}
            await send(writer,reveal)
            await send(writer,{"type":pairing.PROOF,"sig":sync_crypto.b64(self.mallory.sign(pairing.proof_data(pairing.Initiator.role,[start,reply,reveal])))})
            await receive(reader)
            return await receive(reader)
        result,seen,responder=self.raw_responder_run(attack)
        self.assertEqual(result.reason,"proof")
        self.assertEqual(seen["type"],pairing.ABORT)
    def test_certificate_must_name_the_device(self):
        async def attack(reader,writer):
            start=self.start_message(self.bravo,secrets.token_bytes(32))
            start["device"]=self.mallory.device_id
            await send(writer,start)
            return await receive(reader)
        result,seen,responder=self.raw_responder_run(attack)
        self.assertEqual(result.reason,"certificate")
    def test_pairing_with_itself_refused(self):
        async def attack(reader,writer):
            await send(writer,self.start_message(self.alpha,secrets.token_bytes(32)))
            return await receive(reader)
        result,seen,responder=self.raw_responder_run(attack)
        self.assertEqual(result.reason,"self")
    def test_reply_certificate_must_equal_tls_certificate(self):
        async def scenario():
            context=tls.pairing_server_context(self.alpha)
            async def handle(reader,writer):
                try:
                    await tls.accept_tls(reader,writer,context)
                    await receive(reader)
                    await send(writer,{"type":pairing.REPLY,"device":self.mallory.device_id,"label":"Alpha","cert":sync_crypto.b64(self.mallory.cert_der()),"port":47820,"n_A":sync_crypto.b64(secrets.token_bytes(32))})
                    await reader.read(100)
                except Exception:pass
            server,port=await testing.start_server(handle)
            reader,writer=await tls.connect_tls(testing.HOST,port,tls.pairing_client_context())
            initiator=pairing.Initiator(self.bravo,"Bravo",47830)
            try:await initiator.run(reader,writer)
            except pairing.PairingFailed as error:result=error.reason
            server.close()
            return result
        self.assertEqual(testing.run(scenario()),"certificate")
    def test_wrong_alpn_refused(self):
        async def scenario():
            context=tls.server_context(self.alpha,[self.bravo.cert_pem])
            responder=pairing.Responder(self.alpha,"Alpha",47820)
            loop=asyncio.get_running_loop()
            done=loop.create_future()
            async def handle(reader,writer):
                try:
                    await tls.accept_tls(reader,writer,context)
                    done.set_result(await responder.run(reader,writer))
                except Exception as error:done.set_result(error)
            server,port=await testing.start_server(handle)
            reader,writer=await tls.connect_tls(testing.HOST,port,tls.client_context(self.bravo,self.alpha.cert_pem))
            result=await done
            writer.close()
            server.close()
            return result
        result=testing.run(scenario())
        self.assertEqual(result.reason,"alpn")
if __name__=="__main__":unittest.main()
