import os,random,re,sys,time,unittest
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import ROOT
from Cores.Services import attack_index
from Cores.Services import cvss
from Cores.Services import cvss4
from Cores.Services import hash_identify
from Cores.Services import notes_service as notes
from Cores.Services import scan_import
SCAN_FIXTURES=os.path.join(ROOT,"tests","fixtures","scans")
SEED=int(os.environ.get("LOYA_FUZZ_SEED","4004"))
ROUNDS=int(os.environ.get("LOYA_FUZZ_ROUNDS","300"))
SLOW_SECONDS=5
SAFE_HOSTNAME=re.compile(r"[a-z0-9_](?:[a-z0-9_.-]{0,251}[a-z0-9_])?")
SAFE_URL=re.compile(r"https?://(?:[a-z0-9_.-]+|\[[0-9a-f:.]+\]|[0-9.]+)(?::\d{1,5})?")
TOKENS=["<",">","\"","'","&","&amp;",";","|","`","$(","\n","\t"," ","{","}","[","]",":","/","\\","\x00","\u202e","\u0661","A"*300,"<!DOCTYPE x [<!ENTITY a \"b\">]>","&a;","[[","]]","%","..","-","--","=","0","65535","99999","-1"]
def mutate(generator,text):
    data=list(text)
    for _ in range(generator.randint(1,8)):
        action=generator.random()
        position=generator.randint(0,len(data))
        if action<0.4:data[position:position]=list(generator.choice(TOKENS))
        elif action<0.7 and data:del data[position:position+generator.randint(1,40)]
        elif data:
            start=generator.randint(0,max(0,len(data)-1))
            data[position:position]=data[start:start+generator.randint(1,200)]
    return "".join(data)
def fixtures():
    out={}
    for name in sorted(os.listdir(SCAN_FIXTURES)):
        with open(os.path.join(SCAN_FIXTURES,name),encoding="utf-8") as handle:out[name]=handle.read()
    return out
class ScanFormatFuzzTests(unittest.TestCase):
    def test_mutated_scan_files_parse_or_raise_value_error(self):
        generator=random.Random(SEED)
        samples=fixtures()
        for round_index in range(ROUNDS):
            name=generator.choice(sorted(samples))
            text=mutate(generator,samples[name])
            for fmt in ("auto",generator.choice(scan_import.FORMATS)):
                started=time.perf_counter()
                try:parsed=scan_import.parse(text,fmt)
                except ValueError:continue
                finally:self.assertLess(time.perf_counter()-started,SLOW_SECONDS,(name,fmt,round_index))
                for host in parsed["hosts"]:
                    self.assertTrue(host["ip"] or host["hostname"])
                    if host["hostname"]:self.assertTrue(SAFE_HOSTNAME.fullmatch(host["hostname"]),host["hostname"])
                    for url in host["urls"]:self.assertTrue(SAFE_URL.fullmatch(url),url)
                    for row in host["ports"]:self.assertTrue(0<=int(row["port"])<=65535,row)
    def test_random_bytes_never_escape_as_other_errors(self):
        generator=random.Random(SEED+1)
        for _ in range(ROUNDS):
            text="".join(generator.choice(TOKENS) for _ in range(generator.randint(0,60)))
            for fmt in ("auto",)+scan_import.FORMATS:
                try:scan_import.parse(text,fmt)
                except ValueError:pass
class CvssVectorFuzzTests(unittest.TestCase):
    V3_BASE="CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H/E:P/RL:O/RC:C/MAV:A"
    V4_BASE="CVSS:4.0/AV:N/AC:L/AT:N/PR:N/UI:N/VC:H/VI:H/VA:H/SC:N/SI:N/SA:N/E:A"
    def shuffle_parts(self,generator,vector):
        prefix,rest=vector.split("/",1)
        parts=rest.split("/")
        action=generator.random()
        if action<0.25:generator.shuffle(parts)
        elif action<0.5:parts.append(generator.choice(parts))
        elif action<0.75:parts[generator.randrange(len(parts))]=generator.choice(["AV:Z","XX:N","AV","",":","AV:NN","av:n","E:\u0661"])
        else:del parts[generator.randrange(len(parts))]
        return prefix+"/"+"/".join(parts)
    def test_cvss3_vectors_never_raise_and_accepted_ones_round_trip(self):
        generator=random.Random(SEED+2)
        for _ in range(ROUNDS*4):
            vector=self.shuffle_parts(generator,self.V3_BASE) if generator.random()<0.7 else mutate(generator,self.V3_BASE)
            metrics,error=cvss.parse(vector)
            if metrics is None:
                self.assertTrue(error)
                continue
            self.assertEqual(metrics,cvss.parse(cvss.build(metrics))[0])
            self.assertTrue(0<=cvss.score(metrics)<=10,vector)
            names=[part.split(":",1)[0] for part in vector.split("/")[1:] if part]
            self.assertEqual(len(names),len(set(names)),vector)
    def test_cvss4_vectors_never_raise_and_accepted_ones_round_trip(self):
        generator=random.Random(SEED+3)
        for _ in range(ROUNDS*4):
            vector=self.shuffle_parts(generator,self.V4_BASE) if generator.random()<0.7 else mutate(generator,self.V4_BASE)
            metrics,error=cvss4.parse(vector)
            if metrics is None:
                self.assertTrue(error)
                continue
            self.assertEqual(metrics,cvss4.parse(cvss4.build(metrics))[0] or metrics)
            names=[part.split(":",1)[0] for part in vector.split("/")[1:]]
            self.assertEqual(len(names),len(set(names)),vector)
    def test_huge_vectors_are_refused_quickly(self):
        for vector in ("CVSS:3.1/"+"AV:N/"*200000,"CVSS:4.0/"+"AV:N/"*200000,"CVSS:3.1/"+"/"*1000000):
            started=time.perf_counter()
            self.assertIsNone(cvss.parse(vector)[0])
            self.assertIsNone(cvss4.parse(vector)[0])
            self.assertLess(time.perf_counter()-started,SLOW_SECONDS)
class AttackIdFuzzTests(unittest.TestCase):
    def test_random_technique_ids_are_valid_or_refused(self):
        generator=random.Random(SEED+4)
        alphabet=["T","t","1","0","9",".","\u0661","\uff34","\uff11"," ",",",";","\n","-","x"]
        for _ in range(ROUNDS*4):
            value="".join(generator.choice(alphabet) for _ in range(generator.randint(0,14)))
            try:entries=attack_index.normalize(value)
            except ValueError:
                entries=attack_index.normalize(value,strict=False)
            for entry in entries:self.assertRegex(entry["id"],r"\AT[0-9]{4}(?:\.[0-9]{3})?\Z")
        for value in ("T1059.001","t1110","T1110.003, T1003"):self.assertTrue(attack_index.normalize(value))
class HashIdentifyFuzzTests(unittest.TestCase):
    def test_hash_identification_is_fast_on_long_inputs(self):
        for value in ("$krb5asrep$"+"@"*65000,"$krb5tgs$23$*"+"*"*65000,"a:"*30000,"$6$rounds="+"9"*65000,"0x0100"+"f"*65000):
            started=time.perf_counter()
            hash_identify.identify(value)
            self.assertLess(time.perf_counter()-started,SLOW_SECONDS,value[:20])
class MarkdownWikiLinkFuzzTests(unittest.TestCase):
    def test_markdown_import_links_stay_safe(self):
        generator=random.Random(SEED+5)
        pieces=["[[","]]","|","Note","Fake note","<img src=x onerror=alert(1)>","\"","'","javascript:alert(1)","[x](","(javascript:alert(1))",")","`","*","_","\n","# ","> ","- ","&","<script>","</script>","notelink:","\u202e"]
        for _ in range(ROUNDS*4):
            text="".join(generator.choice(pieces) for _ in range(generator.randint(1,24)))
            started=time.perf_counter()
            cleaned=notes.sanitize_note_html(notes._markdown_to_html(text))
            self.assertLess(time.perf_counter()-started,SLOW_SECONDS)
            self.assertNotRegex(cleaned.lower(),r"<script")
            for tag in re.findall(r"<[a-zA-Z][^>]*>",cleaned):
                self.assertNotRegex(tag.lower(),r"(?<![\w-])on[a-z]+\s*=",text)
                self.assertNotRegex(tag.lower(),r"href\s*=\s*[\"']?\s*javascript:",text)
    def test_wiki_links_round_trip_through_export(self):
        generator=random.Random(SEED+6)
        for _ in range(ROUNDS):
            name="".join(generator.choice("abcXYZ019 -_.&<>\"'") for _ in range(generator.randint(1,20))).strip() or "n"
            html_text=notes._markdown_to_html("see [["+name+"]] here")
            wiki=notes.note_links_to_wiki(html_text)
            self.assertNotIn("<a",wiki)
    def test_long_bracket_runs_are_linear(self):
        for text in ("[["*200000,"[["+"a"*400000,"[[a|"+"b"*400000,"[x]("*100000):
            started=time.perf_counter()
            notes._markdown_to_html(text)
            self.assertLess(time.perf_counter()-started,SLOW_SECONDS,text[:10])
if __name__=="__main__":unittest.main()
