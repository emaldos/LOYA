from Cores.Services.ai_futures import models as _models
from Cores.Services.ai_futures import profiles as _profiles
from Cores.Services.ai_futures.converters import markup as _markup
from Cores.Services.ai_futures.converters import training as _training
DEFAULT_SYSTEM_PROMPT="You are a penetration testing assistant. Answer accurately and only for authorized security testing."
PROMPTS={"command_from_purpose":"Which command does this?\n\n{context}","purpose_from_command":"What does this command do?\n\n{command}","finding_remediation":"How should this finding be remediated?\n\n{finding}","finding_impact":"What is the impact of this finding?\n\n{finding}","interpret_evidence":"What does this evidence show?\n\n{evidence}"}
REMEDIATION_FIELDS=("remediation","recommendation","recommendations","mitigation","fix")
REMEDIATION_HEADINGS=("remediation","recommendation","recommendations","mitigation","fix","solution")
IMPACT_FIELDS=("impact",)
IMPACT_HEADINGS=("impact","business impact")
EXAMPLE_SCHEMA={"title":"LOYA SFT example","type":"object","required":["id","messages","metadata"],"additionalProperties":False,"properties":{"id":{"type":"string","pattern":_models.RECORD_ID_PATTERN},"messages":{"type":"array","minItems":2,"items":{"type":"object","required":["role","content"],"additionalProperties":False,"properties":{"role":{"enum":list(_training.ROLES)},"content":{"type":"string","minLength":1}}}},"metadata":_training.METADATA_SCHEMA}}
def _user(text):return {"role":"user","content":text}
def _assistant(text):return {"role":"assistant","content":text}
def _platform_line(record):
    platforms=[str(item) for item in record.platform or [] if str(item).strip()]
    return "\n\nPlatform: "+", ".join(platforms) if platforms else ""
def command_examples(record):
    command=_markup.attribute_string(record,"command").strip("\n")
    if not command.strip():return [],"missing_command"
    purpose=_markup.content_markdown(record).text.strip();purpose_source="content"
    if not _markup.meaningful(purpose) or purpose.strip()==command.strip():purpose,purpose_source=_training.attribute_text(record,"description")
    if not purpose or _training.same_text(purpose,command):return [],"missing_documented_purpose"
    title=_markup.record_title(record)
    context=purpose if title=="Untitled" or _training.same_text(title,purpose) or purpose.startswith(title) else title+"\n\n"+purpose
    block=_markup.fenced(command,"")
    return [("command_from_purpose",[_user(PROMPTS["command_from_purpose"].format(context=context+_platform_line(record))),_assistant(block)],"attributes.command"),("purpose_from_command",[_user(PROMPTS["purpose_from_command"].format(command=block)),_assistant(purpose)],purpose_source)],""
def _answer(record,body,fields,headings):
    answer,source=_training.attribute_text(record,*fields)
    section,remainder=_markup.take_section(body,headings)
    if section:body=remainder
    if not answer and _markup.meaningful(section):answer,source=section,"content.section"
    return answer,source,body
def finding_examples(record):
    body=_markup.content_markdown(record).text.strip()
    remediation,remediation_source,body=_answer(record,body,REMEDIATION_FIELDS,REMEDIATION_HEADINGS)
    impact,impact_source,body=_answer(record,body,IMPACT_FIELDS,IMPACT_HEADINGS)
    if not remediation and not impact:return [],"missing_expected_answer"
    description=body.strip()
    if not _markup.meaningful(description):description,_source=_training.attribute_text(record,"description")
    for answer in (remediation,impact):
        if answer and description:description=description.replace(answer,"").strip()
    lines=[_markup.record_title(record)]
    if record.severity:lines.append("Severity: "+str(record.severity))
    finding="\n".join(lines)+("\n\n"+description if _markup.meaningful(description) else "")+_platform_line(record)
    examples=[]
    if remediation:examples.append(("finding_remediation",[_user(PROMPTS["finding_remediation"].format(finding=finding)),_assistant(remediation)],remediation_source))
    if impact:examples.append(("finding_impact",[_user(PROMPTS["finding_impact"].format(finding=finding)),_assistant(impact)],impact_source))
    return examples,""
def analysis_examples(record):
    answer=_training.clean_text(record.interpretation);source="interpretation"
    if not answer:answer,source=_training.attribute_text(record,"interpretation","analysis")
    if not answer:return [],"missing_interpretation"
    parts=[]
    command=_markup.attribute_string(record,"command").strip("\n")
    if command.strip():parts.append("Command:\n"+_markup.fenced(command,""))
    if record.content_format=="text" and (record.content or "").strip():parts.append("Output:\n"+_markup.fenced(_markup.clean_controls(record.content).strip("\n"),""))
    else:
        content=_markup.content_markdown(record).text.strip()
        if _markup.meaningful(content):parts.append(content)
    observations=[]
    for item in record.observations or []:
        if not isinstance(item,dict) or not str(item.get("text") or "").strip():continue
        state=_models.EVIDENCE_STATE_LABELS.get(item.get("state"))
        observations.append("- "+_markup.one_line(_markup.neutralize(item["text"]))+(" ("+state+")" if state else ""))
    if observations:parts.append("Observations:\n"+"\n".join(observations))
    if not parts:return [],"missing_prompt_input"
    extras=[]
    if record.assessment in _models.EVIDENCE_STATE_LABELS:extras.append("Assessment: "+_models.EVIDENCE_STATE_LABELS[record.assessment]+".")
    if record.confidence:extras.append("Confidence: "+str(record.confidence)+".")
    if extras:source+="+assessment"
    evidence=_markup.record_title(record)+"\n\n"+"\n\n".join(parts)
    return [("interpret_evidence",[_user(PROMPTS["interpret_evidence"].format(evidence=evidence)),_assistant(answer+("\n\n"+" ".join(extras) if extras else ""))],source)],""
def note_examples(record):
    pairs=_markup.question_sections(_markup.content_markdown(record).text)
    if not pairs:return [],"no_question_answer_pairs"
    return [("note_question:"+str(position),[_user(question),_assistant(answer)],"content.question_section") for position,(question,answer) in enumerate(pairs)],""
def chat_examples(record):
    messages=_training.record_messages(record)
    if not messages:return [],"no_answered_turn"
    return [("conversation",messages,"messages")],""
def generated_examples(record):
    messages=_training.record_messages(record)
    if messages:return [("reviewed_example",messages,"attributes.messages")],""
    prompt,_prompt_source=_training.attribute_text(record,"prompt","question","instruction")
    answer,source=_training.attribute_text(record,"response","answer","completion","output","chosen")
    if not prompt:return [],"missing_prompt_input"
    if not answer:return [],"missing_expected_answer"
    return [("reviewed_example",[_user(prompt),_assistant(answer)],source)],""
BUILDERS={"command":command_examples,"finding":finding_examples,"finding_template":finding_examples,"evidence":analysis_examples,"report_section":analysis_examples,"note":note_examples,"ai_chat":chat_examples,"generated_example":generated_examples}
class SftConverter(_training.TrainingConverter):
    profile_id=_profiles.SFT
    def system_prompt(self,context):
        options=self.options(context)
        if options.get("include_system") is False:return ""
        prompt=options.get("system_prompt",DEFAULT_SYSTEM_PROMPT)
        if not isinstance(prompt,str) or not prompt.strip():raise ValueError("The system prompt for SFT examples cannot be empty.")
        return prompt.strip()
    def convert(self,record,context):
        if not self.accepts(record):return self.skip(record,"not_accepted")
        system=self.system_prompt(context);framework_ids=self.frameworks(context)
        examples,reason=BUILDERS[record.record_type](record)
        if not examples:return self.skip(record,reason or "missing_expected_answer")
        rows=[]
        for task,messages,answer_source in examples:
            messages=[dict(message) for message in messages]
            if system and messages[0]["role"]!="system":messages.insert(0,{"role":"system","content":system})
            if _training.validate_messages(messages):
                self.skip(record,"invalid_conversation");continue
            text="\n\n".join(message["content"] for message in messages)
            payload={"id":_models.derived_id(record.id,"sft:"+task),"messages":messages,"metadata":self.metadata(record,task,answer_source,text)}
            tokens=payload["metadata"]["token_estimate"]["tokens"]
            rows.append(self.row(record,payload,tokens=tokens))
            rows.extend(self.framework_rows(record,payload,framework_ids,tokens))
        return rows
