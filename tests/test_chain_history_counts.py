import unittest
import _isolate
from Cores.Services import chain_history
class NodeCountsTest(unittest.TestCase):
    def test_done_and_ok_count_as_success(self):
        counts=chain_history.node_counts({"nodes":{"a":{"state":"done"},"b":{"state":"ok"},"c":{"state":"success"},"d":{"state":"fail"}}})
        self.assertEqual((4,3,1,0),(counts["total"],counts["success"],counts["fail"],counts["other"]))
    def test_unknown_states_stay_other(self):
        counts=chain_history.node_counts({"nodes":{"a":{"state":"strange"},"b":{}}})
        self.assertEqual((2,0,1,1),(counts["total"],counts["success"],counts["pending"],counts["other"]))
if __name__=="__main__":
    unittest.main()
