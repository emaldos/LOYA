import unittest
import _isolate
from Cores.Services import flow_rules,scan_import
from Cores.Services.profiles import transfer
class ImporterCrashFixesTest(unittest.TestCase):
    def assert_clean(self,call):
        try:call()
        except ValueError as error:self.assertTrue(str(error))
    def test_a_line_of_commas_is_not_a_name_list(self):
        for text in (" , ",",,,\n,,,"):self.assert_clean(lambda:scan_import.parse(text,"auto"))
    def test_assetfinder_with_only_commas(self):
        self.assert_clean(lambda:scan_import.parse(",","assetfinder"))
    def test_deep_json_in_a_rule(self):
        with self.assertRaises(ValueError):flow_rules.parse_tool_output("json","["*200000)
    def test_deep_json_in_a_profile_file(self):
        with self.assertRaises(ValueError) as caught:transfer.parse_text("["*200000)
        self.assertIn("nests too deeply",str(caught.exception))
if __name__=="__main__":
    unittest.main()
class JsonDepthTest(unittest.TestCase):
    def test_deep_but_parseable_json_is_refused_on_every_platform(self):
        deep="["*500+"]"*500
        with self.assertRaises(ValueError):flow_rules.parse_tool_output("json",deep)
        with self.assertRaises(ValueError) as caught:transfer.parse_text(deep)
        self.assertIn("nests too deeply",str(caught.exception))
    def test_normal_nesting_still_reads(self):
        self.assertTrue(flow_rules.parse_tool_output("json",'{"a":[{"b":[1,2,{"c":3}]}]}'))
