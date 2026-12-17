import re
LANGUAGES=[{"id":"en","label":"English","native":"English","dir":"ltr"},{"id":"ar","label":"Arabic","native":"العربية","dir":"rtl"}]
LANGUAGE_IDS=tuple(language["id"] for language in LANGUAGES)
DEFAULT_LANGUAGE="en"
ARABIC={
    "Critical":"حرج","High":"مرتفع","Medium":"متوسط","Low":"منخفض","Informational":"معلوماتي","Info":"معلومات",
    "Open":"مفتوحة","Retest":"إعادة الاختبار","Fixed":"مُعالجة","Risk Accepted":"خطر مقبول","Risk accepted":"خطر مقبول","Accepted":"مقبولة","Closed":"مغلقة",
    "Not tested":"لم تُختبر","Partially fixed":"معالجة جزئيا","Not fixed":"غير مُعالجة","Not retested":"لم يُعد اختبارها",
    "Matches":"مطابق","Changed since capture":"تغيّر منذ الالتقاط","Not recorded":"غير مسجّل","Recording":"قيد التسجيل","Still recording":"ما زال قيد التسجيل","Recorded":"مسجّل",
    "Draft":"مسودة","In Review":"قيد المراجعة","Final":"نهائي",
    "Severity":"الخطورة","Status":"الحالة","Likelihood":"الاحتمالية","CVSS vector":"متجه CVSS","Affected":"الأصول المتأثرة","Affected assets":"الأصول المتأثرة","Found by":"اكتُشفت بواسطة","Not scored":"غير مُقيّمة",
    "Description":"الوصف","Impact":"الأثر","Steps to Reproduce":"خطوات إعادة الإنتاج","Remediation":"المعالجة","Evidence":"الأدلة","References":"المراجع",
    "Original status":"الحالة الأصلية","Retest result":"نتيجة إعادة الاختبار","Retest date":"تاريخ إعادة الاختبار","Retest Notes":"ملاحظات إعادة الاختبار","Retest Evidence":"أدلة إعادة الاختبار",
    "ID":"المعرّف","Finding":"النتيجة","Findings":"النتائج","Total":"الإجمالي","CVSS":"CVSS","Classification":"التصنيف",
    "Approved scope":"النطاق المعتمد","In scope":"ضمن النطاق","Out of scope":"خارج النطاق","Target":"الهدف","Rules of engagement":"قواعد الاشتباك","Targets in scope":"الأهداف ضمن النطاق",
    "Findings by severity":"النتائج حسب الخطورة","Risk matrix":"مصفوفة المخاطر","Findings overview":"نظرة عامة على النتائج",
    "Priority":"الأولوية","Recommended action":"الإجراء الموصى به","Target date":"الموعد المستهدف","Immediate":"فورا","30 days":"خلال 30 يوما","90 days":"خلال 90 يوما","Next release":"الإصدار التالي","Backlog":"قائمة الانتظار","See finding details.":"راجع تفاصيل النتيجة.",
    "Document information":"معلومات الوثيقة","Title":"العنوان","Client":"العميل","Engagement":"المهمة","Project code":"رمز المشروع","Document version":"إصدار الوثيقة","Report date":"تاريخ التقرير",
    "Prepared by":"أعدّه","Authors":"المؤلفون","Reviewers":"المراجعون","Client contact":"جهة الاتصال لدى العميل","Version history":"سجل الإصدارات","Version":"الإصدار","Date":"التاريخ","Author":"المؤلف",
    "Assessment team":"فريق التقييم","Name":"الاسم","Role":"الدور","Contact":"التواصل","Distribution list":"قائمة التوزيع","Recipient":"المستلم","Testing period":"فترة الاختبار",
    "Time (UTC)":"الوقت (UTC)","Command":"الأمر","Exit":"رمز الخروج","Type":"النوع","Activity":"النشاط","Tool":"الأداة","Invocations":"مرات التشغيل","Captured (UTC)":"وقت الالتقاط (UTC)","Recorded (UTC)":"وقت التسجيل (UTC)","Check":"التحقق",
    "Command output":"مخرجات أمر","Session recording":"تسجيل جلسة","Note":"ملاحظة","Screenshot":"لقطة شاشة","Snapshot":"لقطة","Other":"أخرى",
    "Evidence index":"فهرس الأدلة","Evidence integrity":"سلامة الأدلة","Evidence detail":"تفاصيل الأدلة",
    "Terminal":"الطرفية","Quick Run":"التشغيل السريع","Commands":"الأوامر","Action chain":"سلسلة إجراءات","AI":"الذكاء الاصطناعي","Fan-out run":"تشغيل متوازٍ","Manual":"يدوي","Import":"استيراد",
    "Milestone":"المرحلة","Notes":"ملاحظات","Completed":"مكتملة","Planned":"مخطط لها","To be agreed":"يُتفق عليه لاحقا",
    "Likelihood / Impact":"الاحتمالية / الأثر","Low impact":"أثر منخفض","Medium impact":"أثر متوسط","High impact":"أثر مرتفع","Low likelihood":"احتمالية منخفضة","Medium likelihood":"احتمالية متوسطة","High likelihood":"احتمالية مرتفعة",
    "Overall risk rating":"تصنيف المخاطر العام","No open risk":"لا توجد مخاطر مفتوحة","Overall risk":"المخاطر العامة",
    "Mapping basis per finding":"أساس الربط لكل نتيجة","Control":"الضابط","Control area":"مجال الضابط","Mapped from":"مربوط من","Not mapped":"غير مربوط",
    "No findings are included in this report.":"لا يتضمن هذا التقرير أي نتائج.","No milestones have been scheduled for this engagement.":"لم تُجدول أي مراحل لهذه المهمة.",
    "No command evidence is referenced by this report.":"لا يشير هذا التقرير إلى أي أدلة أوامر.","No timestamped evidence is referenced by this report.":"لا يشير هذا التقرير إلى أي أدلة مؤرخة.",
    "No evidence is referenced by this report.":"لا يشير هذا التقرير إلى أي أدلة.","No targets are linked to this report.":"لا توجد أهداف مرتبطة بهذا التقرير.",
    "No framework is chosen for this section.":"لم يُختر أي إطار لهذا القسم.","No finding in this report maps to a control of this framework.":"لا ترتبط أي نتيجة في هذا التقرير بضابط من هذا الإطار.",
    "Likelihood is estimated from the CVSS exploitability metrics where the finding does not state one.":"تُقدَّر الاحتمالية من مقاييس قابلية الاستغلال في CVSS عندما لا تحددها النتيجة.",
    "Likelihood is estimated from the CVSS exploitability metrics where a finding does not state one. Fixed findings are not plotted.":"تُقدَّر الاحتمالية من مقاييس قابلية الاستغلال في CVSS عندما لا تحددها النتيجة. لا تظهر النتائج المعالجة في المصفوفة.",
    "Fixed findings are not plotted.":"لا تظهر النتائج المعالجة في المصفوفة.",
    "SHA-256 of each item, recorded when it was captured: the stored text for command output, notes and recordings, the image file for screenshots.":"بصمة SHA-256 لكل عنصر، سُجلت عند التقاطه: النص المخزن لمخرجات الأوامر والملاحظات والتسجيلات، وملف الصورة للقطات الشاشة.",
    "This report has no visible sections.":"لا يحتوي هذا التقرير على أقسام ظاهرة.",
    "Table of Contents":"جدول المحتويات","Contents":"المحتويات","Appendices":"الملاحق","Section":"القسم","Prepared for":"أُعدّ لصالح","Page":"صفحة","of":"من","Figure":"الشكل",
    "REDACTED":"محجوب","Image not available":"الصورة غير متاحة","Image could not be embedded":"تعذّر تضمين الصورة","Known exploited":"مستغلة فعليا",
    "Page numbers appear once the table is updated: right-click it in Word and choose Update Field.":"تظهر أرقام الصفحات بعد تحديث الجدول: انقر عليه بزر الفأرة الأيمن في Word واختر تحديث الحقل.",
    "BY STATUS":"حسب الحالة","LIKELIHOOD":"الاحتمالية","IMPACT":"الأثر","finding":"نتيجة","findings":"نتائج","open":"مفتوحة","awaiting retest":"بانتظار إعادة الاختبار","fixed":"مُعالجة","risk accepted":"خطر مقبول",
    "partially fixed":"معالجة جزئيا","not fixed":"غير مُعالجة","not tested":"لم تُختبر","not retested":"لم يُعد اختبارها","more":"أخرى",
    "Executive Summary":"الملخص التنفيذي","Summary":"الملخص","Scope":"النطاق","Scope and Rules of Engagement":"النطاق وقواعد الاشتباك","Scope & Rules of Engagement":"النطاق وقواعد الاشتباك","Methodology":"المنهجية","Approach":"المنهجية",
    "Findings Summary":"ملخص النتائج","Detailed Findings":"النتائج التفصيلية","Remediation Roadmap":"خارطة طريق المعالجة","Conclusion":"الخلاصة","Document Control":"ضبط الوثيقة",
    "Tools Used":"الأدوات المستخدمة","Commands Run":"الأوامر المنفذة","Testing Timeline":"الجدول الزمني للاختبار","Timeline":"الجدول الزمني",
    "Risk Matrix":"مصفوفة المخاطر","Attack Narrative":"سرد الهجوم","Project Timeline":"الجدول الزمني للمشروع","Retest Results":"نتائج إعادة الاختبار","External Footprint":"البصمة الخارجية","Compliance Mapping":"ربط الامتثال",
    "Environment Overview":"نظرة عامة على البيئة","Detection and Response Assessment":"تقييم الاكتشاف والاستجابة","New Section":"قسم جديد","Appendix":"الملحق",
    "Vulnerability":"ثغرة","Warning":"تحذير","Credential":"بيانات اعتماد",
}
VALUE_WORDS=frozenset(("Open","Retest","Fixed","Risk Accepted","Accepted","Closed","Not tested","Partially fixed","Not fixed","Not retested","Matches","Changed since capture","Not recorded","Recording","Still recording","Recorded",
    "Draft","In Review","Final","Not scored","Low","Medium","High","Critical","Informational","Info","Total","Immediate","30 days","90 days","Next release","Backlog","See finding details.","Command output","Session recording","Note","Screenshot","Snapshot",
    "Evidence","Command","Other","Completed","Planned","To be agreed","Not mapped","Terminal","Quick Run","Commands","Action chain","AI","Fan-out run","Manual","Import"))
_APPENDIX_RX=re.compile(r"^Appendix\s*([A-Z0-9]{0,3})\s*[-:]\s*(.+)$")
_COUNT_RX=re.compile(r"^(.+) \((\d+)\)$")
_RETESTED_RX=re.compile(r"^(\d+) findings? retested: (.+)\.$")
_GONE_RX=re.compile(r"^\[Evidence (.+) is no longer available\]$")
_FRAMEWORKS_RX=re.compile(r"^Frameworks: (.+)\. Basis: the CWE of each finding, or its finding category when it has no CWE that the mapping knows\.$")
_UNMAPPED_RX=re.compile(r"^Not mapped \(no known CWE and no clear finding category\): (.+)\.$")
_FIGURE_RX=re.compile(r"^Figure (\d+)(.*)$",re.S)
MONTHS={"January":"يناير","February":"فبراير","March":"مارس","April":"أبريل","May":"مايو","June":"يونيو","July":"يوليو","August":"أغسطس","September":"سبتمبر","October":"أكتوبر","November":"نوفمبر","December":"ديسمبر"}
_DATE_RX=re.compile(r"\b("+"|".join(MONTHS)+r") (\d{4})\b")
_ARABIC_RX=re.compile("[؀-ۿݐ-ݿࢠ-ࣿﭐ-﷿ﹰ-﻿]")
def language_id(value):
    value=str(value or "").strip().lower()
    return value if value in LANGUAGE_IDS else DEFAULT_LANGUAGE
def language_of(holder):
    if not isinstance(holder,dict):return DEFAULT_LANGUAGE
    if isinstance(holder.get("design"),dict) and holder["design"].get("language"):return language_id(holder["design"]["language"])
    if isinstance(holder.get("options"),dict) and holder["options"].get("language"):return language_id(holder["options"]["language"])
    return language_id(holder.get("language"))
def is_rtl(language):return language_id(language)=="ar"
def direction(language):return "rtl" if is_rtl(language) else "ltr"
def has_arabic(text):return bool(_ARABIC_RX.search(str(text or "")))
def text(language,english):
    if language_id(language)=="en":return english
    return ARABIC.get(english,english)
def phrase(language,english):
    english=str(english if english is not None else "")
    if language_id(language)=="en" or not english:return english
    if english in ARABIC:return ARABIC[english]
    found=_APPENDIX_RX.match(english)
    if found:return (f"{ARABIC['Appendix']} {found.group(1)}: " if found.group(1) else f"{ARABIC['Appendix']}: ")+phrase(language,found.group(2).strip())
    found=_COUNT_RX.match(english)
    if found and found.group(1) in ARABIC:return f"{ARABIC[found.group(1)]} ({found.group(2)})"
    found=_RETESTED_RX.match(english)
    if found:
        parts=[]
        for part in found.group(2).split(", "):
            count,_space,word=part.partition(" ")
            parts.append(f"{count} {ARABIC.get(word,word)}")
        return f"أُعيد اختبار {found.group(1)} من النتائج: {'، '.join(parts)}."
    found=_GONE_RX.match(english)
    if found:return f"[الدليل {found.group(1)} لم يعد متاحا]"
    found=_FRAMEWORKS_RX.match(english)
    if found:return f"الأطر: {found.group(1)}. أساس الربط: معرّف CWE لكل نتيجة، أو فئة النتيجة عندما لا يكون لها معرّف CWE معروف في جداول الربط."
    found=_UNMAPPED_RX.match(english)
    if found:return f"غير مربوطة (لا يوجد معرّف CWE معروف ولا فئة واضحة): {found.group(1)}."
    if english.startswith("Overall risk: "):return f"{ARABIC['Overall risk']}: {phrase(language,english[len('Overall risk: '):])}"
    return english
def dates(language,value):
    value=str(value if value is not None else "")
    if language_id(language)=="en":return value
    return _DATE_RX.sub(lambda found:f"{MONTHS[found.group(1)]} {found.group(2)}",value)
def figure_label(language,number):return f"{text(language,'Figure')} {number}"
def page_label(language,number,total):return f"{text(language,'Page')} {number} {text(language,'of')} {total}"
def findings_count(language,count):
    if language_id(language)=="en":return f"{count} finding{'s' if count!=1 else ''}"
    return f"{count} {ARABIC['finding'] if count==1 else ARABIC['findings']}"
def truncated_label(language,count):
    if language_id(language)=="en":return f"Output truncated: {count} more line(s) not shown."
    return f"تم اقتطاع المخرجات: {count} سطر إضافي غير معروض."
def _localize_runs(language,runs):
    if runs and len(runs)==1 and isinstance(runs[0],dict) and not runs[0].get("href"):
        translated=phrase(language,runs[0].get("text",""))
        if translated!=runs[0].get("text",""):runs[0]["text"]=translated
def _localize_table(language,block):
    for row_index,row in enumerate(block.get("rows") or []):
        for cell in row:
            if not cell:continue
            value=cell.get("text","")
            if cell.get("runs") is not None:continue
            if cell.get("header"):
                if block.get("roadmap") and value=="Target":cell["text"]=ARABIC["Target date"]
                else:cell["text"]=phrase(language,value)
            elif cell.get("sev") or cell.get("status") or value in VALUE_WORDS or (row_index==0 and block.get("header")):cell["text"]=phrase(language,value)
            elif _DATE_RX.search(value) and re.fullmatch(r"[\d ]*[A-Za-z]+ \d{4}[\d: A-Z]*",value):cell["text"]=dates(language,value)
def localize_blocks(blocks,language):
    if language_id(language)=="en":return blocks
    for block in blocks or []:
        if not isinstance(block,dict) or block.get("user"):continue
        kind=block.get("t")
        if kind=="label":block["text"]=phrase(language,block.get("text",""))
        elif kind=="p":_localize_runs(language,block.get("runs"))
        elif kind=="table":_localize_table(language,block)
        elif kind in ("quote","callout"):
            if kind=="callout" and block.get("label"):block["label"]=phrase(language,block["label"])
            localize_blocks(block.get("blocks"),language)
        elif kind=="list":
            for item in block.get("items") or []:localize_blocks(item.get("blocks"),language)
        elif kind=="dashboard":block["overall_label"]=phrase(language,block.get("overall_label",""))
        elif kind=="timeline":
            for item in block.get("items") or []:
                item["date"]=phrase(language,item.get("date",""))
                item["label"]=phrase(language,item.get("label",""))
        elif kind=="figure" and block.get("caption"):
            caption=block["caption"]
            if caption=="Evidence":block["caption"]=ARABIC["Evidence"]
    return blocks
def localize(doc):
    language=language_of(doc)
    if language_id(language)=="en":return doc
    headings={}
    for section in doc.get("sections") or []:
        section["title"]=phrase(language,section.get("title",""))
        number=section.get("number") or ""
        section["heading"]=f"{number}. {section['title']}" if number else section["title"]
        headings[section.get("anchor")]=section["heading"]
        localize_blocks(section.get("blocks"),language)
    for entry in doc.get("toc") or []:
        if entry.get("level")==1 and entry.get("anchor") in headings:entry["text"]=headings[entry["anchor"]]
    cover=doc.get("cover") or {}
    status_english=cover.get("status_label") or ""
    if status_english:cover["status_label"]=phrase(language,status_english)
    if cover.get("facts"):
        facts=[]
        for key,value in cover["facts"]:
            if key=="Version" and status_english:value=value.replace(f"({status_english})",f"({cover['status_label']})")
            facts.append((phrase(language,key),dates(language,value)))
        cover["facts"]=facts
    for key in ("date","period"):
        if cover.get(key):cover[key]=dates(language,cover[key])
    return doc
_FORMS={
    0x0621:(0xFE80,),0x0622:(0xFE81,0xFE82),0x0623:(0xFE83,0xFE84),0x0624:(0xFE85,0xFE86),0x0625:(0xFE87,0xFE88),0x0626:(0xFE89,0xFE8A,0xFE8B,0xFE8C),0x0627:(0xFE8D,0xFE8E),
    0x0628:(0xFE8F,0xFE90,0xFE91,0xFE92),0x0629:(0xFE93,0xFE94),0x062A:(0xFE95,0xFE96,0xFE97,0xFE98),0x062B:(0xFE99,0xFE9A,0xFE9B,0xFE9C),0x062C:(0xFE9D,0xFE9E,0xFE9F,0xFEA0),
    0x062D:(0xFEA1,0xFEA2,0xFEA3,0xFEA4),0x062E:(0xFEA5,0xFEA6,0xFEA7,0xFEA8),0x062F:(0xFEA9,0xFEAA),0x0630:(0xFEAB,0xFEAC),0x0631:(0xFEAD,0xFEAE),0x0632:(0xFEAF,0xFEB0),
    0x0633:(0xFEB1,0xFEB2,0xFEB3,0xFEB4),0x0634:(0xFEB5,0xFEB6,0xFEB7,0xFEB8),0x0635:(0xFEB9,0xFEBA,0xFEBB,0xFEBC),0x0636:(0xFEBD,0xFEBE,0xFEBF,0xFEC0),0x0637:(0xFEC1,0xFEC2,0xFEC3,0xFEC4),
    0x0638:(0xFEC5,0xFEC6,0xFEC7,0xFEC8),0x0639:(0xFEC9,0xFECA,0xFECB,0xFECC),0x063A:(0xFECD,0xFECE,0xFECF,0xFED0),0x0641:(0xFED1,0xFED2,0xFED3,0xFED4),0x0642:(0xFED5,0xFED6,0xFED7,0xFED8),
    0x0643:(0xFED9,0xFEDA,0xFEDB,0xFEDC),0x0644:(0xFEDD,0xFEDE,0xFEDF,0xFEE0),0x0645:(0xFEE1,0xFEE2,0xFEE3,0xFEE4),0x0646:(0xFEE5,0xFEE6,0xFEE7,0xFEE8),0x0647:(0xFEE9,0xFEEA,0xFEEB,0xFEEC),
    0x0648:(0xFEED,0xFEEE),0x0649:(0xFEEF,0xFEF0),0x064A:(0xFEF1,0xFEF2,0xFEF3,0xFEF4),
}
_LAM_ALEF={0x0622:(0xFEF5,0xFEF6),0x0623:(0xFEF7,0xFEF8),0x0625:(0xFEF9,0xFEFA),0x0627:(0xFEFB,0xFEFC)}
_TATWEEL=0x0640
def _transparent(code):return 0x064B<=code<=0x065F or code==0x0670 or 0x06D6<=code<=0x06ED
def _joins_next(code):return code==_TATWEEL or len(_FORMS.get(code,()))==4
def _joins_previous(code):return code==_TATWEEL or (code in _FORMS and code!=0x0621)
def shape(value):
    codes=[ord(character) for character in str(value or "")]
    output=[];index=0;count=len(codes)
    def neighbour(start,step):
        position=start
        while 0<=position<count and _transparent(codes[position]):position+=step
        return codes[position] if 0<=position<count else None
    while index<count:
        code=codes[index]
        if code not in _FORMS:
            output.append(chr(code));index+=1;continue
        previous=neighbour(index-1,-1)
        linked_before=previous is not None and _joins_next(previous) and _joins_previous(code)
        if code==0x0644:
            following_index=index+1
            if following_index<count and codes[following_index] in _LAM_ALEF:
                isolated,final=_LAM_ALEF[codes[following_index]]
                output.append(chr(final if linked_before else isolated));index+=2;continue
        following=neighbour(index+1,1)
        linked_after=following is not None and _joins_next(code) and _joins_previous(following)
        forms=_FORMS[code]
        if linked_before and linked_after and len(forms)==4:form=forms[3]
        elif linked_after and len(forms)==4:form=forms[2]
        elif linked_before and len(forms)>1:form=forms[1]
        else:form=forms[0]
        output.append(chr(form));index+=1
    return "".join(output)
def visual(value,rtl=None):
    value=str(value or "")
    if not has_arabic(value):return value
    shaped=shape(value)
    try:
        from fpdf.bidi import BidiParagraph
        from fpdf.enums import TextDirection
        base=TextDirection.RTL if rtl is True else TextDirection.LTR if rtl is False else None
        return BidiParagraph(shaped,base).get_reordered_string()
    except Exception:
        return shaped[::-1]
RTL_CSS="""
html[dir=rtl] body{direction:rtl}
html[dir=rtl] *{letter-spacing:0!important}
html[dir=rtl] p,html[dir=rtl] li,html[dir=rtl] blockquote,html[dir=rtl] h3,html[dir=rtl] h4{text-align:start}
html[dir=rtl] pre,html[dir=rtl] code,html[dir=rtl] .mono,html[dir=rtl] .cmdc pre,html[dir=rtl] .code{direction:ltr;text-align:left;unicode-bidi:isolate}
html[dir=rtl] table.t th,html[dir=rtl] table.t td{text-align:right}
html[dir=rtl] .r{text-align:left!important}
html[dir=rtl] ul,html[dir=rtl] ol{padding-left:0;padding-inline-start:16pt}
html[dir=rtl] blockquote{border-left:none;border-inline-start:2.5pt solid var(--secondary)}
html[dir=rtl] .code .lang{left:auto;right:0}
html[dir=rtl] .mk{margin-right:0;margin-left:-2px}
html[dir=rtl] .toc-r .pg{text-align:left}
html[dir=rtl] .toc-r.l2 .fid{margin-right:0;margin-left:2.2mm}
html[dir=rtl] .dot{margin-right:0;margin-left:2mm}
html[dir=rtl] .st i{margin-right:0;margin-left:3.5pt}
html[dir=rtl] .tile{border-left:none;border-right:2.5pt solid #fff;padding:9pt 10pt 7pt 4pt}
html[dir=rtl] .fd-badge{text-align:left}
html[dir=rtl] .fd-c{padding:5pt 0 5pt 8pt}
html[dir=rtl] .meter{margin-left:0;margin-right:6pt}
html[dir=rtl] .tag{margin-right:0;margin-left:5pt}
html[dir=rtl] .co{border-left:1px solid var(--rule);border-right:3pt solid var(--cc,#64748b)}
html[dir=rtl] .co-h .sv,html[dir=rtl] .co-h .cv{margin-left:0;margin-right:6pt}
html[dir=rtl] ul.ck{padding-inline-start:2pt}
html[dir=rtl] ul.ck>li{padding-left:0;padding-inline-start:15pt}
html[dir=rtl] .bx{left:auto;inset-inline-start:0}
html[dir=rtl] .cv-note{text-align:left}
html[dir=rtl] .cv-f{padding:3.2mm 0 3.2mm 6mm}
html[dir=rtl] .tl>div:first-child .ln{left:0;right:50%}
html[dir=rtl] .tl>div:last-child .ln{right:0;left:50%}
html[dir=rtl] .cs-band .cv-band:after{left:0;right:0}
html[dir=rtl].t-modern .sh .sn{padding-right:0;padding-left:5mm}
html[dir=rtl].t-modern .sh.nonum h1{border-left:none;padding-left:0;border-right:1.5mm solid var(--accent);padding-right:4mm}
html[dir=rtl].t-modern .label:before{margin-right:0;margin-left:5pt}
html[dir=rtl].t-modern .tile{border-right:none;padding-right:9pt}
html[dir=rtl].t-modern blockquote{border-inline-start-color:var(--accent)}
html[dir=rtl].t-minimal .sv:before{margin-right:0;margin-left:4pt}
html[dir=rtl].t-minimal .dash-o{border-left:1pt solid var(--text);border-right:4pt solid var(--sc)}
html[dir=rtl].t-minimal .tile{border-right:none}
html[dir=rtl].t-minimal .tile .n:before{margin-right:0;margin-left:5pt}
html[dir=rtl].t-minimal .fd-id{border-left:none;padding-left:10pt;border-right:3pt solid var(--sc);padding-right:8pt}
html[dir=rtl].t-minimal blockquote{border-inline-start-color:var(--text)}
html[dir=rtl].t-minimal .co{border-right-color:var(--text)}
"""
