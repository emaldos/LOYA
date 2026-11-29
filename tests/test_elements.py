import json,os,subprocess,sys,unittest
from _isolate import ROOT
from Cores import elements
MARKS={"element":"","forced":"=","ignored":"!"}
HOSTILE_VALUES=("{x}","{!x}","{=x}","}","{","{{","}}",'"',"$","{IPv4}")
HOSTILE='''
from Cores import elements
for unit in ("{","}","${","{{","}}","{!a","{=a","{a ",'{"',"{a}","{{a}}","{=a}","${a","{{a}","{ {a} }","{a:{b}","{!a}}","{{!a}}","{!!a}","{!!!!!!!!","{!=a}","{a:          {b}}"," "*999+"{{b}","{"+"a"*64):
    text=unit*((1000000 if unit=="{" else 200000)//len(unit))
    elements.parse(text);elements.fill(text,lambda _key:"x");elements.plain(text);elements.literal(text);elements.lookalikes(text,["a"]);elements.toggle(text,0);elements.force(text,0,len(text));elements.explain(text);elements.older(text);elements.rename(text,["a"],"b");elements.rename_in_markup(text,["a"],"b")
print("done")
'''
class ElementCaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(ROOT,"tests","fixtures","element_cases.json"),encoding="utf-8") as handle:cls.cases=json.load(handle)
    def test_there_are_enough_different_cases(self):
        texts=[case["text"] for case in self.cases["parse"]]
        self.assertGreaterEqual(len(texts),120)
        self.assertEqual(len(texts),len(set(texts)))
    def test_every_case_parses_fills_and_loses_its_marks(self):
        for case in self.cases["parse"]:
            text=case["text"]
            with self.subTest(text=text):
                spans=elements.parse(text)
                self.assertEqual(case["spans"],[MARKS[span["kind"]]+span["key"] for span in spans])
                for span in spans:self.assertEqual("{"+MARKS[span["kind"]]+span["key"]+"}",text[span["start"]:span["end"]])
                self.assertEqual(case["filled"],elements.fill(text,lambda key:"<"+key+">"))
                self.assertEqual(case["sent"],elements.plain(text))
                self.assertEqual(case["sent"],elements.fill(text,lambda _key:None))
                self.assertEqual([span.lstrip("=") for span in case["spans"] if span[0]!="!"],elements.keys(text))
    def test_every_span_toggles_and_sends_the_same_text(self):
        for case in self.cases["parse"]:
            for span in elements.parse(case["text"]):
                with self.subTest(text=case["text"],key=span["key"]):
                    once=elements.toggle(case["text"],span["start"])
                    now=next((other["kind"] for other in elements.parse(once) if other["start"]==span["start"]),"plain")
                    self.assertIn(now,("element","forced") if span["kind"]=="ignored" else ("ignored","plain"))
                    self.assertEqual(case["sent"],elements.plain(once))
        for case in self.cases["toggle"]:self.assertEqual(case["toggled"],elements.toggle(case["text"],case["start"]),case)
    def test_force(self):
        for case in self.cases["force"]:
            with self.subTest(case=case):self.assertEqual({"text":case["forced"],"count":case["count"],"refused":case["refused"]},elements.force(case["text"],case["start"],case["end"]))
    def test_literal_and_plain(self):
        for case in self.cases["literal"]:
            with self.subTest(case=case):
                self.assertEqual(case["escaped"],elements.literal(case["text"]))
                self.assertEqual(case["text"],elements.plain(case["escaped"]))
                self.assertEqual([],[span for span in elements.parse(case["escaped"]) if span["kind"]!="element"])
        for case in self.cases["parse"]:
            with self.subTest(text=case["text"]):
                text=case["text"]
                self.assertEqual(text,elements.plain(elements.literal(text)))
                self.assertEqual(text,elements.plain(elements.plain(elements.literal(elements.literal(text)))))
                found=elements.tokens(text)
                self.assertEqual(elements.parse(text),[span for span in found if span["kind"]!="literal"])
                for span in found:
                    if span["kind"]=="literal":self.assertEqual("{!"+span["key"]+"}",text[span["start"]:span["end"]])
    def test_explain_numbers_and_reasons(self):
        for case in self.cases["explain"]:
            with self.subTest(text=case["text"]):self.assertEqual(case["items"],[[item["key"],item["number"],item["kind"],item["code"]] for item in elements.explain(case["text"])])
        for case in self.cases["parse"]:
            with self.subTest(text=case["text"]):
                found=elements.explain(case["text"])
                self.assertEqual(case["spans"],[MARKS[item["kind"]]+item["key"] for item in found if item["kind"]!="plain"])
                for item in found:self.assertEqual(item["kind"]=="plain",bool(item["reason"]))
                for span in elements.parse(case["text"]):
                    before=next(item for item in found if item["start"]==span["start"])
                    after=next(item for item in elements.explain(elements.toggle(case["text"],span["start"])) if item["start"]==span["start"])
                    self.assertEqual((before["key"],before["number"]),(after["key"],after["number"]))
    def test_rename(self):
        for text,olds,new,expected in (
            ("a {IPv4} {!IPv4} {=ipv4} ${IPv4} {{IPv4}}",["IPv4"],"IP","a {IP} {!IPv4} {=IP} ${IPv4} {{IPv4}}"),
            ("git log @{Ref}",["ref"],"push","git log @{=push}"),
            ("{a} {b} {c}",["a","B"],"c","{c} {c} {c}"),
            ("{IP.v4} {IP-v4} {{IP.v4}}",["IP.v4"],"IPv4","{IPv4} {IP-v4} {{IP.v4}}"),
            ("{IPv4} {=IPv4}",["IPv4"],"IP.v4","{IP.v4} {IP.v4}"),
            ("{!word} {word}",["!word","word"],"x","{!word} {x}"),
            ("awk '{ {=n} {n} }'",["n"],"m","awk '{ {=m} {n} }'"),
            ("{!!a} {!=a} {a} {=a} {{!!a}}",["a","!a","=a"],"b","{!!a} {!=a} {b} {=b} {{!!a}}"),
            ("nothing",["a"],"b","nothing")):
            self.assertEqual(expected,elements.rename(text,olds,new),text)
        self.assertEqual("<p>{IP} {=IP} {!IPv4} ${IPv4}</p>",elements.rename_in_markup("<p>{IPv4} {=ipv4} {!IPv4} ${IPv4}</p>",["IPv4"],"IP"))
        self.assertEqual("{!!a} {!=a} {b}",elements.rename_in_markup("{!!a} {!=a} {a}",["a","!a","=a"],"b"))
        self.assertEqual("{!w}",elements.rename_in_markup("{!w}",["!w"],"x"))
    def test_older_names_are_only_those_the_rule_cannot_accept(self):
        self.assertEqual(["IP.v4","IP-v4","Paßwort"],[span["key"] for span in elements.older("{IPv4} {IP.v4} {IP-v4} {Paßwort} ${a.b} {{a.b}} {1.2} {a,b} {!a.b} {=a.b} {}")])
        self.assertEqual(["IPv4","IP.v4","Port"],elements.names("{IPv4} {IP.v4} {=Port} {!x}"))
    def test_a_value_is_never_read_again(self):
        for case in self.cases["parse"]:
            text=case["text"];spans=elements.tokens(text)
            for value in HOSTILE_VALUES:
                expected="";last=0
                for span in spans:
                    expected+=text[last:span["start"]]+(value if span["kind"] in ("element","forced") else "{"+span["key"]+"}");last=span["end"]
                self.assertEqual(expected+text[last:],elements.fill(text,lambda _key,value=value:value),(text,value))
    def test_empty_values_missing_and_no_text(self):
        self.assertEqual("ab",elements.fill("a{IPv4}b",lambda _key:""))
        self.assertEqual("0",elements.fill("{Port}",lambda _key:0))
        self.assertEqual(["b","a","d"],elements.missing("{b} {a} {b} {!c} {=d} {e}",lambda key:"" if key=="e" else None))
        self.assertEqual([[],"","",[],{"text":"","count":0,"refused":[]}],[elements.parse(None),elements.plain(None),elements.toggle(None,0),elements.keys(""),elements.force(None,0,5)])
        self.assertEqual("12",elements.plain(12))
    def test_hostile_input_of_one_megabyte_finishes(self):
        child=subprocess.run([sys.executable,"-B","-c",HOSTILE],cwd=ROOT,capture_output=True,text=True,timeout=600)
        self.assertEqual("done",child.stdout.strip(),child.stderr[-400:])
if __name__=="__main__":unittest.main()
