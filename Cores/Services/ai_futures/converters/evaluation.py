import html.parser,re
from Cores.Services.ai_futures import contracts as _contracts
from Cores.Services.ai_futures import layout as _layout
from Cores.Services.ai_futures import models as _models
from Cores.Services.ai_futures import profiles as _profiles
from Cores.Services.ai_futures.quality import fingerprints as _fingerprints
BENCHMARK_PATH=_layout.EVALUATION_DIR+"/benchmark.jsonl"
USE_EVALUATION_ONLY="evaluation_only"
QUESTION_KEYS=("question","prompt")
ANSWER_KEYS=("expected_answer","reference_answer","answer")
NOT_CORRECTNESS="A matching format is not a correct answer: grade the content against each criterion."
CVE_NOTICE="A published CVE is not proof that it applies to any system."
SCENARIO_RELATIONSHIPS=("part_of","evidence_for","derived_from","revision_of")
CVSS_ORDER=("4.0","3.1","3.0","2.0")
class _TextOnly(html.parser.HTMLParser):
    BLOCKS=("p","div","br","li","tr","h1","h2","h3","h4","h5","h6","pre","table","ul","ol","blockquote")
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts=[]
        self.skip=0
    def handle_starttag(self,tag,attrs):
        if tag in ("script","style","template"):self.skip+=1
        elif tag in self.BLOCKS:self.parts.append("\n")
    def handle_endtag(self,tag):
        if tag in ("script","style","template"):self.skip=max(0,self.skip-1)
        elif tag in self.BLOCKS:self.parts.append("\n")
    def handle_data(self,data):
        if not self.skip:self.parts.append(data)
def plain_text(text,content_format="text"):
    value=str(text or "")
    if content_format=="html":
        parser=_TextOnly()
        parser.feed(value);parser.close()
        value="".join(parser.parts)
    value=_models.normalize_text(value)
    value=re.sub(r"[ \t]+\n","\n",value)
    return re.sub(r"\n{3,}","\n\n",value).strip()
def scenario_key(record):
    for relationship_type in SCENARIO_RELATIONSHIPS:
        for item in record.relationships or ():
            if item.get("type")==relationship_type and _models.is_record_id(item.get("target")):return "scenario:"+item["target"]
    return "scenario:"+record.id
def _first(mapping,keys):
    for key in keys:
        value=mapping.get(key)
        if isinstance(value,str) and value.strip():return value.strip()
        if isinstance(value,(dict,list)) and value:return value
    return None
def _label_criterion(field,expected,options,description):return {"id":field,"kind":"label_match","field":field,"expected":expected,"options":list(options),"weight":1,"description":description}
def _observation_lines(record):return [plain_text(item.get("text")) for item in record.observations or () if plain_text(item.get("text"))]
class EvaluationConverter(_contracts.Converter):
    profile_id=_profiles.EVALUATION
    def __init__(self):
        self.skipped={}
    def _skip(self,reason):
        self.skipped[reason]=self.skipped.get(reason,0)+1
        return None
    def _explicit(self,record):
        attributes=record.attributes or {}
        question=_first(attributes,QUESTION_KEYS)
        answer=_first(attributes,ANSWER_KEYS)
        if question is None or answer is None:return None
        criteria=attributes.get("criteria")
        if not (isinstance(criteria,list) and criteria and all(isinstance(item,dict) and item.get("id") and item.get("kind") for item in criteria)):
            criteria=[{"id":"reference_answer","kind":"reference_match","weight":1,"description":"The answer agrees with the reference answer on every technical point and adds nothing that contradicts it."}]
        return "reference_answer",plain_text(question) if isinstance(question,str) else question,answer,"text" if isinstance(answer,str) else "structured",[dict(item) for item in criteria],[]
    def _finding(self,record):
        expected={name:getattr(record,name) for name in ("severity","assessment","confidence") if getattr(record,name)}
        if "severity" not in expected and "assessment" not in expected:return None
        lines=["Rate this finding. Give its severity, its evidence state and how confident the evidence makes you. Severity and confidence are separate.","","Title: "+plain_text(record.title)]
        body=plain_text(record.content,record.content_format)
        if body:lines+=["",body]
        observed=_observation_lines(record)
        if observed:lines+=["","Observations:"]+["- "+line for line in observed]
        criteria=[]
        if "severity" in expected:criteria.append(_label_criterion("severity",expected["severity"],_models.SEVERITIES,"Severity matches the reviewed rating."))
        if "assessment" in expected:criteria.append(_label_criterion("assessment",expected["assessment"],_models.EVIDENCE_STATES,"Evidence state matches the reviewed state."))
        if "confidence" in expected:criteria.append(_label_criterion("confidence",expected["confidence"],_models.CONFIDENCE_LEVELS,"Confidence matches the reviewed level."))
        return "finding_rating","\n".join(lines),expected,"labels",criteria,[]
    def _evidence(self,record):
        if not record.assessment:return None
        observed=_observation_lines(record)
        body=plain_text(record.content,record.content_format)
        if not observed and not body:return None
        labels=", ".join(_models.EVIDENCE_STATE_LABELS[state] for state in _models.EVIDENCE_STATES)
        lines=["Classify this evidence. Answer with one evidence state: "+labels+".","","Title: "+plain_text(record.title)]
        if body:lines+=["",body]
        if observed:lines+=["","Observations:"]+["- "+line for line in observed]
        expected={"assessment":record.assessment}
        criteria=[_label_criterion("assessment",record.assessment,_models.EVIDENCE_STATES,"Evidence state matches the reviewed state.")]
        if record.severity:
            expected["severity"]=record.severity
            criteria.append(_label_criterion("severity",record.severity,_models.SEVERITIES,"Severity matches the reviewed rating, judged apart from the evidence state."))
        return "evidence_state","\n".join(lines),expected,"labels",criteria,[]
    def _cve(self,record):
        if not (record.entity_id or "").startswith("cve:"):return None
        cwes=sorted({str(item.get("value")).upper() for item in record.references or () if item.get("kind")=="cwe" and item.get("value")})
        cvss=None
        for version in CVSS_ORDER:
            for item in (record.scores or {}).get("cvss") or ():
                if item.get("version")==version and item.get("severity") and cvss is None:cvss=item
        body=plain_text(record.content,record.content_format)
        if not body or (not cwes and cvss is None):return None
        cve_id=record.entity_id.split(":",1)[1]
        asks=[]
        expected={}
        criteria=[]
        if cwes:
            asks.append("which weakness (CWE) it describes")
            expected["cwe"]=cwes
            criteria.append({"id":"cwe","kind":"set_match","field":"cwe","expected":cwes,"weight":1,"description":"Names every listed CWE and no unrelated one."})
        if cvss is not None:
            asks.append(f"how severe it is under CVSS {cvss['version']}")
            expected["cvss_version"]=cvss["version"]
            expected["cvss_severity"]=cvss["severity"]
            criteria.append(_label_criterion("cvss_severity",cvss["severity"],_models.SEVERITIES+("none",),f"CVSS {cvss['version']} severity matches the published rating."))
        question=f"{cve_id}: {body}\n\nFrom this description, say "+" and ".join(asks)+"."
        return "cve_knowledge",question,expected,"labels",criteria,[CVE_NOTICE]
    def build(self,record):
        builders={"generated_example":(self._explicit,),"note":(self._explicit,),"finding":(self._explicit,self._finding),"evidence":(self._explicit,self._evidence),"cve":(self._explicit,self._cve)}
        for builder in builders.get(record.record_type,()):
            built=builder(record)
            if built is not None:return built
        return None
    def convert(self,record,context=None):
        if not self.accepts(record):return
        built=self.build(record)
        if built is None:
            self._skip("no_expected_answer");return
        task,question,answer,answer_format,criteria,notices=built
        if not _fingerprints.normalized(_fingerprints.answer_text(question)) or not _fingerprints.normalized(_fingerprints.answer_text(answer)):
            self._skip("no_expected_answer");return
        group=scenario_key(record)
        payload={"id":_models.derived_id(record.id,"evaluation:"+task),"task":task,"record_type":record.record_type,"question":question,"expected_answer":answer,"answer_format":answer_format,"criteria":criteria,"use":USE_EVALUATION_ONLY,"grading_note":NOT_CORRECTNESS,"source_record_ids":[record.id],"group":group,"content_hash":record.content_hash,"licenses":list(record.source.get("licenses") or [])}
        if notices:payload["notices"]=list(notices)
        if record.category_path:payload["category_path"]=list(record.category_path)
        if record.tags:payload["tags"]=list(record.tags)
        tokens=_fingerprints.estimate_tokens(_fingerprints.answer_text(question))+_fingerprints.estimate_tokens(_fingerprints.answer_text(answer))
        yield _contracts.OutputRow(profile_id=self.profile_id,path=BENCHMARK_PATH,file_format="jsonl",payload=payload,record_ids=(record.id,),group_key=group,token_estimate=tokens)
