import dataclasses,json,os,sys,unittest
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import ROOT
from Cores.Services.ai_futures import contracts,layout,models,profiles
from Cores.Services.ai_futures.converters.evaluation import EvaluationConverter,BENCHMARK_PATH,scenario_key
from Cores.Services.ai_futures.quality import fingerprints
from Cores.Services.ai_futures.quality.conflicts import ConflictCheck
from Cores.Services.ai_futures.quality.dedupe import DuplicateCheck
from Cores.Services.ai_futures.quality.leakage import LeakageCheck
from Cores.Services.ai_futures.quality.splits import GroupedSplitter,check_ratios
from Cores.Services.ai_futures.quality.validate import SchemaCheck,NOT_CORRECTNESS
REPORT_ID=models.stable_id("report","db:Reports","rpt1")
FINDING_ID=models.stable_id("finding","db:ReportFindings","rpt1/f1")
LONG_TEXT="The file server accepts SMB sessions without message signing, so an attacker inside the network can relay captured authentication to it and act as the relayed user against shares and services that trust that account."
def record(record_type,natural_key,**changes):
    source_key={"finding":"db:ReportFindings","evidence":"db:ReportEvidence","cve":"db:CveRecords","note":"db:Notes","generated_example":"db:Notes"}[record_type]
    values=dict(id=models.stable_id(record_type,source_key,natural_key),record_type=record_type,title="Fake "+record_type,content="Fake content for "+natural_key,source=models.source_info(source_key,natural_key,{"key":natural_key}),review_status=models.REVIEW_APPROVED)
    values.update(changes)
    return models.Record(**values).finalized()
def finding():return record("finding","rpt1/f1",title="SMB signing not required",content=LONG_TEXT,severity="medium",assessment="confirmed",confidence="high",interpretation="Relay works inside the network.",observations=[models.observation("service","445/tcp microsoft-ds",state="observed")],relationships=[models.relationship("part_of",REPORT_ID)])
def evidence():return record("evidence","ev1",title="Nmap output",content="Port scan output",assessment="observed",observations=[models.observation("service","445/tcp open")],relationships=[models.relationship("evidence_for",FINDING_ID)])
def cve():return record("cve","CVE-2024-1234",entity_id="cve:CVE-2024-1234",content="A fake buffer overflow in a fake parser lets a remote user run code.",references=[models.reference("cwe","CWE-787")],scores={"cvss":[models.cvss_entry("3.1","CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H",9.8,"critical")]})
def example():return record("generated_example","ex1",attributes={"question":"Which port does SMB use on a modern Windows host?","expected_answer":"SMB listens on TCP port 445 on modern Windows hosts, with NetBIOS session on 139 as a legacy path."})
def row(profile_id,path,payload,record_ids=(),group_key="",split=None,file_format="jsonl"):return contracts.OutputRow(profile_id=profile_id,path=path,file_format=file_format,payload=payload,record_ids=tuple(record_ids),group_key=group_key,split=split)
def rid(number,record_type="note"):return models.stable_id(record_type,"db:Notes",str(number))
def sft_row(number,question,answer,group_key=None,split=None):return row(profiles.SFT,"training/sft/{split}.jsonl",{"messages":[{"role":"user","content":question},{"role":"assistant","content":answer}]},(rid(number),),group_key or f"group:{number}",split)
def words(seed,count=40):return " ".join(f"word{(seed*7919+position*104729)%100003}" for position in range(count))
def codes(issues):return [issue.code for issue in issues]
class EvaluationConverterTests(unittest.TestCase):
    def setUp(self):self.converter=EvaluationConverter()
    def convert(self,item):return list(self.converter.convert(item,contracts.ExportContext(export_id="x")))
    def test_finding_becomes_a_rating_item_with_criteria(self):
        rows=self.convert(finding())
        self.assertEqual(1,len(rows));item=rows[0]
        self.assertEqual(BENCHMARK_PATH,item.path);self.assertEqual("jsonl",item.file_format);self.assertEqual(profiles.EVALUATION,item.profile_id)
        self.assertNotIn(layout.SPLIT_PLACEHOLDER,item.path);self.assertIsNone(item.split)
        payload=item.payload
        self.assertEqual({"severity":"medium","assessment":"confirmed","confidence":"high"},payload["expected_answer"])
        self.assertEqual({"severity","assessment","confidence"},{criterion["id"] for criterion in payload["criteria"]})
        self.assertNotIn("Relay works",payload["question"]);self.assertNotIn("observed",payload["question"].split("Observations:")[1].replace("Observed",""))
        self.assertEqual("evaluation_only",payload["use"]);self.assertEqual([finding().id],payload["source_record_ids"])
        self.assertEqual("scenario:"+REPORT_ID,item.group_key);self.assertGreater(item.token_estimate,0)
        self.assertEqual([],SchemaCheck().row_issues(item))
    def test_evidence_cve_and_explicit_examples(self):
        evidence_row=self.convert(evidence())[0]
        self.assertEqual({"assessment":"observed"},evidence_row.payload["expected_answer"]);self.assertIn("False Positive",evidence_row.payload["question"])
        self.assertEqual("scenario:"+FINDING_ID,evidence_row.group_key)
        cve_row=self.convert(cve())[0].payload
        self.assertEqual(["CWE-787"],cve_row["expected_answer"]["cwe"]);self.assertEqual("critical",cve_row["expected_answer"]["cvss_severity"])
        self.assertNotIn("9.8",cve_row["question"]);self.assertNotIn("CWE-787",cve_row["question"]);self.assertTrue(any("not proof" in notice for notice in cve_row["notices"]))
        example_row=self.convert(example())[0].payload
        self.assertEqual("reference_answer",example_row["task"]);self.assertEqual("text",example_row["answer_format"]);self.assertTrue(example_row["criteria"])
    def test_no_defensible_answer_means_no_row(self):
        self.assertEqual([],self.convert(record("note","n1")))
        self.assertEqual([],self.convert(record("generated_example","ex2",attributes={"question":"Only a question"})))
        self.assertEqual([],self.convert(record("finding","rpt1/f9")))
        self.assertEqual([],self.convert(record("cve","CVE-2024-9999",entity_id="cve:CVE-2024-9999",content="No scores here.")))
        self.assertEqual(4,self.converter.skipped["no_expected_answer"])
    def test_unapproved_or_foreign_records_are_not_accepted(self):
        self.assertEqual([],self.convert(dataclasses.replace(finding(),review_status=models.REVIEW_PENDING)))
        command=models.Record(id=models.stable_id("command","db:Commands","1"),record_type="command",title="Fake",content="Fake",source=models.source_info("db:Commands","1",{}),review_status=models.REVIEW_APPROVED,attributes={"question":"q","expected_answer":"a"}).finalized()
        self.assertEqual([],self.convert(command))
    def test_html_content_is_reduced_to_text(self):
        item=self.convert(record("finding","rpt1/f2",content="<p>Signing <b>off</b></p><script>alert(1)</script>",content_format="html",severity="low"))[0]
        self.assertIn("Signing off",item.payload["question"]);self.assertNotIn("alert",item.payload["question"]);self.assertNotIn("<",item.payload["question"])
    def test_scenario_key_falls_back_to_the_record(self):self.assertEqual("scenario:"+cve().id,scenario_key(cve()))
class SchemaCheckTests(unittest.TestCase):
    def test_valid_rows_pass_and_the_summary_says_schema_is_not_correctness(self):
        issues=list(SchemaCheck().check([sft_row(1,"How do I list SMB shares?","Use smbclient -L against the host."),row(profiles.RAG,"knowledge/chunks.jsonl",{"text":"x"},(rid(2),))]))
        self.assertEqual(["schema_not_correctness"],codes(issues))
        self.assertIn("Schema validity is not technical correctness",issues[0].message);self.assertIn("2 of 2",issues[0].message)
    def test_invalid_records_are_reported_without_values(self):
        bad=finding().to_dict();bad["severity"]="SECRET-VALUE-123"
        issues=[issue for issue in SchemaCheck().check([row(profiles.EVIDENCE,"evidence/evidence.jsonl",bad,(bad["id"],))]) if issue.code=="invalid_record"]
        self.assertEqual(1,len(issues));self.assertIn("$.severity",issues[0].message);self.assertNotIn("SECRET-VALUE-123",issues[0].message)
        tampered=finding().to_dict();tampered["content"]="changed after hashing"
        found=list(SchemaCheck().check_records([finding(),tampered,{"id":"nope"},"not a record"]))
        self.assertEqual(["invalid_record","invalid_record","invalid_record","schema_not_correctness"],codes(found))
        self.assertIn("$.content_hash",found[0].message);self.assertEqual((tampered["id"],),found[0].record_ids)
        self.assertIn("1 of 4",found[-1].message)
    def test_paths_formats_and_folders(self):
        check=SchemaCheck()
        self.assertEqual(["unsafe_path"],codes(check.row_issues(row(profiles.RAG,"../escape.jsonl",{},(rid(1),)))))
        self.assertEqual(["unsafe_path"],codes(check.row_issues(row(profiles.RAG,"C:/knowledge/a.jsonl",{},(rid(1),)))))
        self.assertEqual(["unsafe_path"],codes(check.row_issues(row(profiles.RAG,"manifest.json",{},(rid(1),),file_format="json"))))
        self.assertEqual(["extension_mismatch"],codes(check.row_issues(row(profiles.RAG,"knowledge/a.json",{},(rid(1),)))))
        self.assertEqual(["wrong_folder"],codes(check.row_issues(row(profiles.RAG,"tools/a.jsonl",{},(rid(1),)))))
        self.assertEqual(["unknown_profile"],codes(check.row_issues(row("bogus","knowledge/a.jsonl",{},(rid(1),)))))
        self.assertEqual(["unknown_format"],codes(check.row_issues(row(profiles.RAG,"knowledge/a.csv",{},(rid(1),),file_format="csv"))))
        self.assertEqual(["invalid_split"],codes(check.row_issues(sft_row(1,"q","a",split="holdout"))))
        self.assertEqual(["no_provenance"],codes(check.row_issues(row(profiles.RAG,"knowledge/a.jsonl",{"text":"x"}))))
        self.assertEqual(["invalid_record_id"],codes(check.row_issues(row(profiles.RAG,"knowledge/a.jsonl",{"text":"x"},("bad id",)))))
    def test_payload_values_and_encoding(self):
        check=SchemaCheck()
        self.assertEqual(["not_json_value"],codes(check.row_issues(row(profiles.RAG,"knowledge/a.jsonl",{"score":float("nan")},(rid(1),)))))
        self.assertEqual(["invalid_encoding"],codes(check.row_issues(row(profiles.RAG,"knowledge/a.jsonl",{"text":"bad \ud800 surrogate"},(rid(1),)))))
        self.assertEqual(["row_not_object"],codes(check.row_issues(row(profiles.RAG,"knowledge/a.jsonl",["list"],(rid(1),)))))
        self.assertEqual(["text_row_not_text"],codes(check.row_issues(row(profiles.RAG,"knowledge/documents/a.md",{"x":1},(rid(1),),file_format="md"))))
    def test_training_and_evaluation_shapes(self):
        check=SchemaCheck()
        broken=row(profiles.SFT,"training/sft/{split}.jsonl",{"messages":[{"role":"assistant","content":"a"},{"role":"user","content":"q"}]},(rid(1),))
        found=check.row_issues(broken)
        self.assertEqual(["sft_shape"],codes(found));self.assertIn(NOT_CORRECTNESS,found[0].message)
        self.assertEqual(["dpo_shape"],codes(check.row_issues(row(profiles.DPO,"training/dpo/{split}.jsonl",{"prompt":"p","chosen":"same","rejected":"same"},(rid(1),)))))
        self.assertEqual(["evaluation_shape"],codes(check.row_issues(row(profiles.EVALUATION,BENCHMARK_PATH,{"question":"q","expected_answer":""},(rid(1),)))))
        self.assertEqual([],codes(check.row_issues(row(profiles.SFT,"training/sft/other_framework.jsonl",{"anything":1},(rid(1),)))))
class DuplicateCheckTests(unittest.TestCase):
    def test_exact_and_near_duplicates(self):
        base=words(1)
        near=base.rsplit(" ",1)[0]+" changed"
        rows=[sft_row(1,"Question one",base),sft_row(2,"  QUESTION one ",base.upper()),sft_row(3,"Question one",near),sft_row(4,"Something else",words(2)),row(profiles.CPT,"training/cpt/{split}.jsonl",{"text":base},(rid(5),))]
        found=DuplicateCheck().find(rows)
        self.assertEqual([("exact",1,0),("near",2,0)],[(item.kind,item.index,item.original) for item in found])
        issues=list(DuplicateCheck().check(rows))
        self.assertEqual(["exact_duplicate","near_duplicate"],codes(issues));self.assertEqual((rid(1),rid(2)),issues[0].record_ids)
        self.assertEqual([1],DuplicateCheck().exact_duplicate_indexes(rows))
        self.assertEqual(["exact_duplicate"],codes(DuplicateCheck(near=False).check(rows)))
    def test_short_texts_are_only_compared_exactly(self):
        self.assertEqual([],DuplicateCheck().find([sft_row(1,"a b","c d"),sft_row(2,"a b","c e")]))
    def test_records_with_the_same_content_hash(self):
        first=record("note","n1",content="Same body")
        second=record("note","n2",content="Same body")
        found=list(DuplicateCheck().check_records([first,second,record("note","n3",content="Other body")]))
        self.assertEqual(["duplicate_record"],codes(found));self.assertEqual((first.id,second.id),found[0].record_ids)
class ConflictCheckTests(unittest.TestCase):
    def test_same_prompt_with_different_answers(self):
        found=list(ConflictCheck().check([sft_row(1,"Default SMB port?","445"),sft_row(2,"default smb port","139"),sft_row(3,"Default SMB port?","445")]))
        self.assertEqual(["conflicting_answers"],codes(found));self.assertIn("schema validity is not technical correctness",found[0].message)
        self.assertEqual((rid(1),rid(2)),found[0].record_ids)
    def test_preference_pairs(self):
        path="training/dpo/{split}.jsonl"
        found=list(ConflictCheck().check([row(profiles.DPO,path,{"prompt":"p","chosen":"A good","rejected":"B bad"},(rid(1),)),row(profiles.DPO,path,{"prompt":"p","chosen":"B bad","rejected":"A good"},(rid(2),)),row(profiles.DPO,path,{"prompt":"q","chosen":"same","rejected":"Same "},(rid(3),))]))
        self.assertEqual(["conflicting_preference","conflicting_preference"],codes(found))
    def test_entities_that_disagree(self):
        first=cve().to_dict();second=dict(first,id=models.stable_id("cve","cveindex:cve","CVE-2024-1234"),severity="low",scores={"cvss":[models.cvss_entry("3.1","CVSS:3.1/AV:L",5.0,"medium")]})
        first["severity"]="critical"
        found=list(ConflictCheck().check_records([first,second]))
        self.assertEqual(["conflicting_severity","conflicting_scores"],codes(found))
        self.assertEqual([],list(ConflictCheck().check_records([cve(),cve()])))
class GroupedSplitterTests(unittest.TestCase):
    def many_rows(self,count=200):return [sft_row(number,f"Question {number} "+words(number,12),words(number+5000,20)) for number in range(count)]
    def test_deterministic_seed_and_ratios(self):
        first=GroupedSplitter().assign(self.many_rows(),contracts.ExportContext(export_id="a"))
        second=GroupedSplitter().assign(list(reversed(self.many_rows())),contracts.ExportContext(export_id="b"))
        by_group={item.group_key:item.split for item in first}
        self.assertEqual(by_group,{item.group_key:item.split for item in second})
        counts=GroupedSplitter().counts(first)[profiles.SFT]
        self.assertEqual({"train":160,"validation":20,"test":20},counts)
        other=GroupedSplitter().assign(self.many_rows(),contracts.ExportContext(export_id="c",split_seed=7))
        self.assertNotEqual(by_group,{item.group_key:item.split for item in other})
        self.assertEqual(layout.DEFAULT_SPLIT_SEED,contracts.ExportContext(export_id="d").split_seed)
    def test_related_reports_stay_in_one_split(self):
        rows=self.many_rows(60)
        report_rows=[sft_row(1000+number,f"Report finding {number} "+words(9000+number,12),words(9100+number,20),group_key="scenario:"+REPORT_ID) for number in range(6)]
        shared=rid(77)
        cross=[row(profiles.SFT,"training/sft/{split}.jsonl",{"messages":[{"role":"user","content":"x "+words(31,10)},{"role":"assistant","content":words(32,10)}]},(shared,),"g:a"),row(profiles.CPT,"training/cpt/{split}.jsonl",{"text":words(33,30)},(shared,),"g:b")]
        result=GroupedSplitter().assign(rows+report_rows+cross,contracts.ExportContext(export_id="x"))
        self.assertEqual(1,len({item.split for item in result if item.group_key=="scenario:"+REPORT_ID}))
        self.assertEqual(result[-1].split,result[-2].split)
    def test_near_duplicates_share_a_split(self):
        base=words(4242,40)
        rows=self.many_rows(40)+[sft_row(500+number,"Same question",base.rsplit(" ",1)[0]+f" tail{number}") for number in range(8)]
        splitter=GroupedSplitter()
        result=splitter.assign(rows,contracts.ExportContext(export_id="x"))
        self.assertEqual(1,len({item.split for item in result[-8:]}))
        self.assertEqual(1,len({splitter.assignments[item.group_key] for item in result[-8:]}))
        self.assertEqual([],list(LeakageCheck().check(result)))
    def test_previous_assignments_are_kept(self):
        splitter=GroupedSplitter()
        first=splitter.assign(self.many_rows(100),contracts.ExportContext(export_id="x"))
        previous=dict(splitter.assignments)
        flipped={key:("test" if value=="train" else value) for key,value in list(previous.items())[:5]}
        previous.update(flipped)
        later=GroupedSplitter(previous_assignments=previous).assign(self.many_rows(130),contracts.ExportContext(export_id="y"))
        for item in later[:100]:self.assertEqual(previous[item.group_key],item.split)
        from_options=GroupedSplitter().assign(self.many_rows(130),contracts.ExportContext(export_id="z",options={"split_assignments":previous}))
        self.assertEqual([item.split for item in later],[item.split for item in from_options])
        self.assertTrue(all(item.split in layout.SPLITS for item in later[100:]))
    def test_unsplit_rows_and_bad_ratios(self):
        rag=row(profiles.RAG,"knowledge/chunks.jsonl",{"text":"x"},(rid(1),))
        GroupedSplitter().assign([rag],contracts.ExportContext(export_id="x"))
        self.assertIsNone(rag.split);self.assertEqual("knowledge/chunks.jsonl",rag.resolved_path())
        for ratios in ((0.5,0.5),(0.9,0.2,0.1),(-0.1,0.6,0.5),("a","b","c")):
            with self.assertRaises(ValueError):check_ratios(ratios)
        only_train=GroupedSplitter().assign(self.many_rows(10),contracts.ExportContext(export_id="x",split_ratios=(1.0,0.0,0.0)))
        self.assertEqual({"train"},{item.split for item in only_train})
        self.assertTrue(all(item.resolved_path()=="training/sft/train.jsonl" for item in only_train))
class LeakageCheckTests(unittest.TestCase):
    def test_cross_split_duplicates(self):
        text=words(11,30)
        rows=[sft_row(1,"Q one",text,split="train"),sft_row(2,"Q one",text,split="test"),sft_row(3,"Q three",text.rsplit(" ",1)[0]+" other",split="validation"),sft_row(4,"Q four",words(12,30),split="train")]
        found=list(LeakageCheck().check(rows))
        self.assertEqual(["cross_split_duplicate","cross_split_near_duplicate"],codes(found))
        self.assertTrue(all(issue.severity==contracts.ISSUE_ERROR for issue in found))
        shared=[sft_row(5,"A",words(13,20),split="train"),dataclasses.replace(sft_row(6,"B",words(14,20),split="test"),record_ids=(rid(5),))]
        self.assertEqual(["cross_split_record"],codes(LeakageCheck().check(shared)))
    def test_benchmark_and_answers_kept_out_of_training_and_rag(self):
        converter=EvaluationConverter()
        benchmark=list(converter.convert(example(),None))+list(converter.convert(finding(),None))
        answer=example().attributes["expected_answer"]
        rag_same_record=row(profiles.RAG,"knowledge/chunks.jsonl",{"text":"A note chunk about something else entirely"},(finding().id,))
        sft_with_answer=sft_row(20,"Tell me about SMB","Background first. "+answer+" More text after.",split="train")
        rag_with_question=row(profiles.RAG,"knowledge/documents.jsonl",{"text":"Which port does SMB use on a modern Windows host?"},(rid(21),))
        clean=row(profiles.RAG,"knowledge/chunks.jsonl",{"text":words(22,30)},(rid(22),))
        other_profile=row(profiles.TOOL,"tools/tools.jsonl",{"text":answer},(finding().id,))
        rows=benchmark+[rag_same_record,sft_with_answer,rag_with_question,clean,other_profile]
        found=list(LeakageCheck().check(rows))
        self.assertEqual(sorted(["benchmark_record_in_rag","evaluation_answer_in_training","benchmark_item_in_rag"]),sorted(codes(found)))
        self.assertTrue(all(issue.severity==contracts.ISSUE_ERROR for issue in found))
        kept,removed=LeakageCheck().isolate_benchmark(rows)
        self.assertEqual(3,removed);self.assertIn(clean,kept);self.assertIn(other_profile,kept);self.assertEqual(2,sum(1 for item in kept if item.profile_id==profiles.EVALUATION))
        self.assertEqual([],list(LeakageCheck().check(kept)))
    def test_short_label_answers_do_not_count_as_leaks(self):
        benchmark=list(EvaluationConverter().convert(finding(),None))
        self.assertEqual([],list(LeakageCheck().check(benchmark+[sft_row(30,"Rate it","medium confirmed high",split="train")])))
class FingerprintTests(unittest.TestCase):
    def test_row_text_skips_metadata_and_keeps_message_order(self):
        text=fingerprints.row_text({"id":"x","source_record_ids":["y"],"messages":[{"role":"user","content":"first"},{"role":"assistant","content":"second"}]})
        self.assertNotIn("x",text.split());self.assertLess(text.index("first"),text.index("second"))
    def test_similarity_and_tokens(self):
        self.assertEqual(fingerprints.sketch(words(1)),fingerprints.sketch(words(1)))
        self.assertEqual((),fingerprints.sketch("too short"))
        self.assertEqual(1.0,fingerprints.similarity(fingerprints.sketch(words(1)),fingerprints.sketch(words(1).upper())))
        self.assertLess(fingerprints.similarity(fingerprints.sketch(words(1)),fingerprints.sketch(words(2))),0.2)
        self.assertEqual(3,fingerprints.estimate_tokens("abcdefghij"));self.assertEqual(0,fingerprints.estimate_tokens(""))
    def test_component_paths_resolve(self):
        for name,path in contracts.QUALITY_CHECKS:self.assertIsNotNone(profiles.load_component(path),name)
        self.assertIs(GroupedSplitter,profiles.load_component(contracts.SPLITTER))
        self.assertIs(EvaluationConverter,profiles.converter_class(profiles.EVALUATION))
if __name__=="__main__":unittest.main()
