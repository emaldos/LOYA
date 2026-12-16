import time
import unittest
import _isolate
from Cores.Services import terminal_service
class BareTokenRedactionTest(unittest.TestCase):
    def redact(self,text):return terminal_service.redact_secrets(text)[0]
    def test_bare_cloud_keys_and_tokens_are_masked_in_prose(self):
        samples=["AKIAIOSFODNN7EXAMPLE","ASIAIOSFODNN7EXAMPLE","ghp_"+"a1"*18,"gho_"+"Z9"*20,"github_pat_"+"A1_"*10,"xoxb-1234567890-abcdefghij","AIza"+"Bc_-"*8+"xyz"]
        for sample in samples:
            out=self.redact("The finding text mentions "+sample+" in the config.")
            self.assertNotIn(sample,out,sample)
            self.assertIn("[redacted]",out,sample)
    def test_ordinary_words_and_short_ids_stay(self):
        for text in ("AKIA is a prefix","ASIAN market report","ghp_short","xox-no","AIzaShort","the ask-a-human-to-approve rule"):
            self.assertEqual(text,self.redact(text),text)
    def test_detection_kinds_are_known(self):
        for label in ("aws access key","github token","slack token","google api key"):self.assertIn(label,terminal_service._DETECT_KINDS)
    def test_hostile_input_stays_fast(self):
        hostile=("AKIA"+"A"*15+" ")*30000+("ghp_"+"b"*35+" ")*20000+"xoxb-"*40000
        started=time.perf_counter()
        terminal_service.redact_secrets(hostile)
        self.assertLess(time.perf_counter()-started,3.0)
if __name__=="__main__":
    unittest.main()
