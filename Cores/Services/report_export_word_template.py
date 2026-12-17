import io,os,re,copy,json,uuid,zipfile,hashlib,posixpath,threading
from datetime import datetime,timezone
from lxml import etree as _etree
from Cores import common_db as _common_db
from Cores.Services import report_export as rx
from Cores.Services import report_export_language as _language
from Cores.Services import report_sections as _sections
MAX_FILE_BYTES=20*1024*1024
MAX_UNPACKED_BYTES=160*1024*1024
MAX_PART_BYTES=64*1024*1024
MAX_ENTRIES=800
MAX_RATIO=120
RATIO_FLOOR=1024*1024
MAX_TEMPLATES=40
NAME_MAX=120
EXTENSIONS=("docx","dotx")
MACRO_EXTENSIONS=("docm","dotm")
DOCUMENT_TYPE="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"
TEMPLATE_TYPE="application/vnd.openxmlformats-officedocument.wordprocessingml.template.main+xml"
W_NS="http://schemas.openxmlformats.org/wordprocessingml/2006/main"
R_NS="http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PACKAGE_RELS_NS="http://schemas.openxmlformats.org/package/2006/relationships"
CONTENT_TYPES_NS="http://schemas.openxmlformats.org/package/2006/content-types"
WP_NS="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"
HYPERLINK_TYPE="http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink"
ATTACHED_TEMPLATE_TYPE="http://schemas.openxmlformats.org/officeDocument/2006/relationships/attachedTemplate"
ALLOWED_PARTS=tuple(re.compile(pattern) for pattern in (
    r"\[Content_Types\]\.xml",r"_rels/\.rels",r"docProps/(core|app|custom)\.xml",r"docProps/thumbnail\.(jpe?g|png|emf|wmf)",
    r"word/document\.xml",r"word/(styles|stylesWithEffects|numbering|settings|webSettings|fontTable|footnotes|endnotes|comments|commentsExtended|commentsIds|commentsExtensible|people)\.xml",
    r"word/theme/theme\d+\.xml",r"word/(header|footer)\d+\.xml",r"word/_rels/[A-Za-z0-9]+\.xml\.rels",r"word/media/[A-Za-z0-9_\-]+\.(png|jpe?g|gif|bmp|tiff?|emf|wmf|svg|wdp)",
    r"word/fonts/[A-Za-z0-9_\-]+\.odttf",r"word/glossary/(document|styles|stylesWithEffects|numbering|settings|webSettings|fontTable)\.xml",r"word/glossary/_rels/[A-Za-z0-9]+\.xml\.rels",
    r"word/glossary/media/[A-Za-z0-9_\-]+\.(png|jpe?g|gif|bmp|emf|wmf|svg)",r"customXml/item\d+\.xml",r"customXml/itemProps\d+\.xml",r"customXml/_rels/item\d+\.xml\.rels",
    r"word/diagrams/[A-Za-z0-9_\-]+\.xml",r"word/diagrams/_rels/[A-Za-z0-9_\-]+\.xml\.rels",
))
FORBIDDEN_PARTS=((re.compile(r"(?i)vbaProject\.bin$|vbaData\.xml$"),"Word macros (VBA)"),(re.compile(r"(?i)/activeX/"),"ActiveX controls"),(re.compile(r"(?i)/embeddings/"),"embedded objects"),(re.compile(r"(?i)\.(exe|dll|bin|js|vbs|ps1|bat|cmd|hta|lnk)$"),"program files"))
SCALAR_KEYS=("client","client_contact","engagement","project_code","report_type","title","report_title","company","start_date","end_date","report_date","testing_period","classification","version","report_status",
    "authors","reviewers","testers","tester","methodology","scope","scope_out","total_findings","findings_total","critical_count","high_count","medium_count","low_count","info_count","overall_risk","today",
    "authorization_reference","emergency_contact")
SCALAR_FAMILIES=("project.","profile.")
SECTION_KINDS=("executive_summary","scope","methodology","findings_summary","findings","remediation_roadmap","conclusion","document_control","appendix_tools","appendix_commands","appendix_evidence","appendix_timeline","custom")+_sections.EXTRA_KINDS
BLOCK_KEYS=("sections","findings","severity_table","findings_table")
FINDING_KEYS=("id","title","severity","cvss","cvss_vector","status","cwe","owasp","affected","likelihood","found_by","description","impact","steps","remediation","references","retest_status","retest_date")
LOOP_NAME="findings"
PLACEHOLDER_RX=re.compile(r"\{\{\s*([#/]?)\s*([A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*){0,2})\s*\}\}")
DOCTYPE_RX=re.compile(rb"<!DOCTYPE|<!ENTITY",re.I)
TABLES=("CREATE TABLE IF NOT EXISTS ReportWordTemplates(uid TEXT PRIMARY KEY,name TEXT NOT NULL,file_name TEXT NOT NULL DEFAULT '',data BLOB NOT NULL,sha256 TEXT NOT NULL,size INTEGER NOT NULL,placeholders TEXT NOT NULL DEFAULT '[]',unknown TEXT NOT NULL DEFAULT '[]',warnings TEXT NOT NULL DEFAULT '[]',created_at TEXT NOT NULL,updated_at TEXT NOT NULL)",)
NOT_FOUND="Word template not found. Import it again or choose another one."
_ready=set()
_schema_lock=threading.Lock()
def _tag(namespace,name):return "{"+namespace+"}"+name
W_P=_tag(W_NS,"p");W_T=_tag(W_NS,"t");W_TR=_tag(W_NS,"tr");W_TBL=_tag(W_NS,"tbl");W_TC=_tag(W_NS,"tc");W_BR=_tag(W_NS,"br");W_R=_tag(W_NS,"r");W_PPR=_tag(W_NS,"pPr");W_SECTPR=_tag(W_NS,"sectPr")
SPACE_ATTRIBUTE="{http://www.w3.org/XML/1998/namespace}space"
LIBXML_SAFE_VERSION=(2,15,4)
def libxml_version():return tuple(int(part) for part in _etree.LIBXML_VERSION)
def parser_ready():return libxml_version()>=LIBXML_SAFE_VERSION
def unavailable_reason():
    if parser_ready():return ""
    return "Word templates are off on this install: reading a template file needs the XML library libxml2 "+".".join(str(part) for part in LIBXML_SAFE_VERSION)+" or newer, and this install has "+".".join(str(part) for part in libxml_version())+" (older ones have known parser bugs). They turn on by themselves once LOYA ships a newer lxml."
def _require_parser():
    reason=unavailable_reason()
    if reason:raise ValueError(reason)
def syntax():
    return {"unavailable":unavailable_reason(),"scalars":["{{"+key+"}}" for key in SCALAR_KEYS]+["{{project.name}}","{{profile.<field>}}"],
        "blocks":["{{sections}}","{{findings}}","{{severity_table}}","{{findings_table}}"]+["{{section."+kind+"}}" for kind in SECTION_KINDS],
        "loop":{"start":"{{#findings}}","end":"{{/findings}}","fields":["{{finding."+key+"}}" for key in FINDING_KEYS]},
        "rules":["Text placeholders work anywhere: body, tables, headers and footers, even when Word splits them across formatting runs.",
            "Block placeholders must sit alone in their own paragraph; the paragraph is replaced by the generated content.",
            "Put {{#findings}} in the first and {{/findings}} in the last table row of a block: those rows repeat once per finding. Around body paragraphs the paragraphs repeat.",
            "Unknown placeholders are listed on import and stay visible in the export."]}
def known(prefix,name):
    name=name.lower()
    if prefix:return name==LOOP_NAME
    if name in SCALAR_KEYS or name in BLOCK_KEYS:return True
    if any(name.startswith(family) and len(name)>len(family) for family in SCALAR_FAMILIES):return True
    if name.startswith("finding."):return name[8:] in FINDING_KEYS
    if name.startswith("section."):return name[8:] in SECTION_KINDS
    return False
def token(prefix,name):return "{{"+prefix+name+"}}"
def _safe_name(name):
    if not name or name.startswith("/") or "\\" in name or ":" in name.split("/")[0] or "\x00" in name:return False
    return ".." not in name.split("/")
def _read_part(archive,info,budget):
    with archive.open(info) as handle:data=handle.read(min(MAX_PART_BYTES,budget)+1)
    if len(data)>MAX_PART_BYTES or len(data)>budget:raise ValueError("The template unpacks to more data than LOYA accepts (zip bomb protection).")
    return data
def _parser():return _etree.XMLParser(resolve_entities=False,no_network=True,load_dtd=False,dtd_validation=False,huge_tree=False,remove_blank_text=False)
def _xml(data,name):
    if DOCTYPE_RX.search(data):raise ValueError(f"The template part {name} declares a DTD, which Word files never need.")
    try:return _etree.fromstring(data,_parser())
    except _etree.XMLSyntaxError as error:raise ValueError(f"The template part {name} is not valid XML ({error}).") from None
def _serialize(root):return _etree.tostring(root,xml_declaration=True,encoding="UTF-8",standalone=True)
def _rels_target(rels_name,target):
    base=posixpath.dirname(posixpath.dirname(rels_name))
    joined=posixpath.normpath(posixpath.join(base,target)) if not target.startswith("/") else posixpath.normpath(target.lstrip("/"))
    return joined
def inspect(data,file_name="template.docx"):
    _require_parser()
    extension=os.path.splitext(str(file_name or ""))[1].lower().lstrip(".")
    if extension in MACRO_EXTENSIONS:raise ValueError("Macro-enabled Word files (.docm, .dotm) are not accepted. Save the template as a .docx or .dotx file without macros.")
    if extension not in EXTENSIONS:raise ValueError("Choose a Word template (.docx or .dotx).")
    if not isinstance(data,(bytes,bytearray)) or not data:raise ValueError("The template file is empty.")
    if len(data)>MAX_FILE_BYTES:raise ValueError(f"The template is larger than {MAX_FILE_BYTES//(1024*1024)} MB.")
    try:archive=zipfile.ZipFile(io.BytesIO(bytes(data)))
    except (zipfile.BadZipFile,ValueError):raise ValueError("The file is not a Word document (it is not a valid .docx package).") from None
    with archive:
        infos=archive.infolist()
        if len(infos)>MAX_ENTRIES:raise ValueError("The template holds too many parts.")
        names=[info.filename for info in infos]
        if len(set(name.lower() for name in names))!=len(names):raise ValueError("The template holds duplicate part names.")
        declared=0
        for info in infos:
            if not _safe_name(info.filename):raise ValueError(f"The template holds an unsafe part name: {info.filename[:80]}")
            if info.flag_bits & 0x1:raise ValueError("Encrypted or password protected Word files are not accepted.")
            declared+=info.file_size
            if info.file_size>MAX_PART_BYTES or declared>MAX_UNPACKED_BYTES:raise ValueError("The template unpacks to more data than LOYA accepts (zip bomb protection).")
            if info.file_size>RATIO_FLOOR and info.file_size>MAX_RATIO*max(1,info.compress_size):raise ValueError("The template is compressed suspiciously well (zip bomb protection).")
        for name in names:
            if name.endswith("/"):continue
            for pattern,label in FORBIDDEN_PARTS:
                if pattern.search("/"+name):raise ValueError(f"The template contains {label} ({name}). Remove them in Word, save as .docx and import again.")
        unknown_parts=[name for name in names if not name.endswith("/") and not any(pattern.fullmatch(name) for pattern in ALLOWED_PARTS)]
        if unknown_parts:raise ValueError("The template holds parts LOYA does not accept: "+", ".join(unknown_parts[:6])+(" and more" if len(unknown_parts)>6 else "")+".")
        if "[Content_Types].xml" not in names or "word/document.xml" not in names:raise ValueError("The file is not a Word document (word/document.xml is missing).")
        budget=MAX_UNPACKED_BYTES;parts={}
        for info in infos:
            if info.filename.endswith("/"):continue
            parts[info.filename]=_read_part(archive,info,budget);budget-=len(parts[info.filename])
    types=_xml(parts["[Content_Types].xml"],"[Content_Types].xml")
    main_type=""
    for element in types.iter(_tag(CONTENT_TYPES_NS,"Override"),_tag(CONTENT_TYPES_NS,"Default")):
        content_type=element.get("ContentType","")
        if "macroEnabled" in content_type or "vbaProject" in content_type or "vbaData" in content_type or "activeX" in content_type.lower():raise ValueError("The template is macro-enabled. Save it as a .docx or .dotx file without macros.")
        if element.get("PartName","").lower()=="/word/document.xml":main_type=content_type
    if main_type not in (DOCUMENT_TYPE,TEMPLATE_TYPE):raise ValueError("The file is not a Word document or Word template.")
    warnings=[];changed={}
    for name in sorted(parts):
        if not name.endswith(".rels"):continue
        root=_xml(parts[name],name);drop=[]
        for relation in list(root.iter(_tag(PACKAGE_RELS_NS,"Relationship"))):
            kind=relation.get("Type","");target=relation.get("Target","")
            if relation.get("TargetMode","")=="External":
                if kind==HYPERLINK_TYPE:continue
                if kind==ATTACHED_TEMPLATE_TYPE:
                    drop.append(relation);warnings.append("The link to the template the file was based on was removed.");continue
                raise ValueError(f"The template links to an outside file ({kind.rsplit('/',1)[-1]}: {target[:80]}). Remove the link in Word and import again.")
            resolved=_rels_target(name,target)
            if resolved.startswith("..") or not _safe_name(resolved):raise ValueError(f"The template points outside the package ({target[:80]}).")
        if drop:
            dropped_ids={relation.get("Id") for relation in drop}
            for relation in drop:relation.getparent().remove(relation)
            changed[name]=_serialize(root)
            owner=posixpath.join(posixpath.dirname(posixpath.dirname(name)),posixpath.basename(name)[:-5])
            if owner in parts:changed[owner]=_drop_attached_template(parts[owner],dropped_ids)
    for name,data_part in parts.items():
        if name.endswith(".xml") and name not in changed:_xml(data_part,name)
    found=[]
    for name in sorted(parts):
        if re.fullmatch(r"word/(document|header\d+|footer\d+)\.xml",name):found.extend(_tokens(parts.get(name) if name not in changed else changed[name]))
    seen=[];unknown=[]
    for prefix,name in found:
        shown=token(prefix,name)
        if shown in seen:continue
        seen.append(shown)
        if not known(prefix,name):unknown.append(shown)
    opens=sum(1 for prefix,name in found if prefix=="#");closes=sum(1 for prefix,name in found if prefix=="/")
    if opens!=closes:warnings.append("The template has a different number of {{#findings}} and {{/findings}} markers.")
    clean=_rebuild(parts,changed) if changed else bytes(data)
    return {"data":clean,"placeholders":seen,"unknown":unknown,"warnings":list(dict.fromkeys(warnings)),"template":main_type==TEMPLATE_TYPE}
def _drop_attached_template(xml_bytes,relation_ids):
    root=_xml(xml_bytes,"word/settings.xml")
    for element in list(root.iter(_tag(W_NS,"attachedTemplate"))):
        if element.get(_tag(R_NS,"id")) in relation_ids:element.getparent().remove(element)
    return _serialize(root)
def _rebuild(parts,changed):
    output=io.BytesIO()
    with zipfile.ZipFile(output,"w",zipfile.ZIP_DEFLATED) as archive:
        order=["[Content_Types].xml"]+[name for name in parts if name!="[Content_Types].xml"]
        for name in order:archive.writestr(name,changed.get(name,parts[name]))
    return output.getvalue()
def _paragraph_text(paragraph):return "".join(element.text or "" for element in paragraph.iter(W_T))
def _tokens(xml_bytes):
    root=_xml(xml_bytes,"word part")
    out=[]
    for paragraph in root.iter(W_P):
        for found in PLACEHOLDER_RX.finditer(_paragraph_text(paragraph)):out.append((found.group(1),found.group(2).lower()))
    return out
def ensure(con):
    key=_common_db.db_path() or ""
    if key in _ready:return
    with _schema_lock:
        if key in _ready:return
        for statement in TABLES:con.execute(statement)
        con.commit()
        _ready.add(key)
def forget():
    with _schema_lock:_ready.clear()
class _Connection:
    def __enter__(self):
        self.inner=_common_db.connection(_common_db.db_path(),timeout=5)
        con=self.inner.__enter__()
        try:
            _common_db.ensure_schema(con);ensure(con)
        except BaseException:
            self.inner.__exit__(None,None,None)
            raise
        return con
    def __exit__(self,kind,value,trace):return self.inner.__exit__(kind,value,trace)
def _now():return datetime.now(timezone.utc).isoformat(timespec="seconds")
def _summary(row):
    return {"id":row[0],"name":row[1],"file_name":row[2],"size":row[3],"placeholders":json.loads(row[4] or "[]"),"unknown":json.loads(row[5] or "[]"),"warnings":json.loads(row[6] or "[]"),"created_at":row[7],"updated_at":row[8]}
_COLUMNS="uid,name,file_name,size,placeholders,unknown,warnings,created_at,updated_at"
def list_templates():
    with _Connection() as con:
        rows=con.execute(f"SELECT {_COLUMNS} FROM ReportWordTemplates ORDER BY name COLLATE NOCASE,created_at").fetchall()
    return [_summary(row) for row in rows]
def get(template_id):
    template_id=str(template_id or "").strip()
    with _Connection() as con:
        row=con.execute(f"SELECT {_COLUMNS} FROM ReportWordTemplates WHERE uid=?",(template_id,)).fetchone()
    if not row:raise ValueError(NOT_FOUND)
    return _summary(row)
def data_of(template_id):
    with _Connection() as con:
        row=con.execute("SELECT data,sha256 FROM ReportWordTemplates WHERE uid=?",(str(template_id or "").strip(),)).fetchone()
    if not row:raise ValueError(NOT_FOUND)
    data=bytes(row[0])
    if hashlib.sha256(data).hexdigest()!=row[1]:raise ValueError("The stored Word template is damaged. Import it again.")
    return data
def import_bytes(data,file_name,name=""):
    found=inspect(data,file_name)
    clean=found["data"]
    display=re.sub(r"\s+"," ",str(name or "").strip() or os.path.splitext(os.path.basename(str(file_name or "")))[0]).strip()[:NAME_MAX] or "Word template"
    now=_now();uid=uuid.uuid4().hex
    with _Connection() as con:
        if con.execute("SELECT COUNT(*) FROM ReportWordTemplates").fetchone()[0]>=MAX_TEMPLATES:raise ValueError(f"LOYA keeps up to {MAX_TEMPLATES} Word templates. Delete one first.")
        con.execute("INSERT INTO ReportWordTemplates(uid,name,file_name,data,sha256,size,placeholders,unknown,warnings,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (uid,display,os.path.basename(str(file_name or ""))[:200],clean,hashlib.sha256(clean).hexdigest(),len(clean),json.dumps(found["placeholders"]),json.dumps(found["unknown"]),json.dumps(found["warnings"]),now,now))
    _audit("report_word_template_import",{"id":uid,"name":display,"size":len(clean),"unknown":len(found["unknown"])})
    return get(uid)
def import_file(path,name=""):
    path=str(path or "")
    if not os.path.isfile(path):raise ValueError("That file is no longer available.")
    if os.path.getsize(path)>MAX_FILE_BYTES:raise ValueError(f"The template is larger than {MAX_FILE_BYTES//(1024*1024)} MB.")
    with open(path,"rb") as handle:data=handle.read(MAX_FILE_BYTES+1)
    return import_bytes(data,os.path.basename(path),name)
def rename(template_id,name):
    display=re.sub(r"\s+"," ",str(name or "")).strip()[:NAME_MAX]
    if not display:raise ValueError("A Word template needs a name.")
    with _Connection() as con:
        changed=con.execute("UPDATE ReportWordTemplates SET name=?,updated_at=? WHERE uid=?",(display,_now(),str(template_id or "").strip())).rowcount
    if not changed:raise ValueError(NOT_FOUND)
    return get(template_id)
def delete(template_id):
    with _Connection() as con:
        removed=con.execute("DELETE FROM ReportWordTemplates WHERE uid=?",(str(template_id or "").strip(),)).rowcount
    if not removed:raise ValueError(NOT_FOUND)
    _audit("report_word_template_delete",{"id":str(template_id)})
    return {"ok":True,"id":str(template_id)}
def _audit(event,detail):
    try:
        from Cores.Services import security_service as _security
        _security.log_audit_event(event,detail,True)
    except Exception:pass
def _as_document(data):
    archive=zipfile.ZipFile(io.BytesIO(data))
    parts={info.filename:archive.read(info) for info in archive.infolist() if not info.filename.endswith("/")}
    types=parts["[Content_Types].xml"]
    if TEMPLATE_TYPE.encode() in types:parts["[Content_Types].xml"]=types.replace(TEMPLATE_TYPE.encode(),DOCUMENT_TYPE.encode())
    return _rebuild(parts,{})
def _plain(blocks):return rx.blocks_text(blocks).strip()
def _values(doc):
    language=_language.language_of(doc);meta=doc["meta"];cover=doc["cover"]
    values=rx._placeholders({"title":doc["title"]},meta,doc["branding"],doc["findings"],getattr(doc.get("ctx"),"personal","masked"))
    testers=values.get("testers","")
    overall=doc.get("overall") or ""
    values.update({"title":doc["title"],"report_title":doc["title"],"tester":testers,"testing_period":cover.get("period",""),"report_status":cover.get("status_label",""),
        "scope":", ".join(rx._s(item).strip() for item in meta.get("scope_in") or [] if rx._s(item).strip()),"scope_out":", ".join(rx._s(item).strip() for item in meta.get("scope_out") or [] if rx._s(item).strip()),
        "overall_risk":_language.text(language,rx.SEV_LABELS[overall]) if overall else _language.text(language,"No open risk"),"total_findings":str(doc["total"]),"findings_total":str(doc["total"])})
    for severity in rx.SEVERITIES:values[severity+"_count"]=str(doc["counts"][severity])
    return values
def _finding_values(doc,finding):
    language=_language.language_of(doc)
    return {"id":finding["number"],"title":finding["title"],"severity":_language.text(language,rx.SEV_LABELS[finding["severity"]]),"cvss":finding["cvss"],"cvss_vector":finding.get("cvss_vector_any") or finding["cvss_vector"],
        "status":_language.phrase(language,rx.STATUS_LABELS.get(finding["status"],finding["status"].title())),"cwe":finding["cwe"],"owasp":finding["owasp"],"affected":finding["affected_text"],
        "likelihood":_language.phrase(language,finding["likelihood"].title()),"found_by":finding.get("found_by",""),"description":_plain(finding["description"]),"impact":_plain(finding["impact"]),
        "steps":_plain(finding["steps"]),"remediation":_plain(finding["remediation"]),"references":"\n".join(finding["references"]),
        "retest_status":_language.phrase(language,rx.RETEST_LABELS.get(finding.get("retest_status"),"")) if finding.get("retest_status") else "","retest_date":finding.get("retest_date","")}
def _locate(starts,lengths,position):
    for index in range(len(starts)-1,-1,-1):
        if starts[index]<=position and (position<starts[index]+lengths[index] or lengths[index]==0 and position==starts[index]):return index
    for index in range(len(starts)-1,-1,-1):
        if starts[index]<=position:return index
    return 0
def _set_text(element,value):
    element.text=value
    if value!=value.strip() or "\n" in value:element.set(SPACE_ATTRIBUTE,"preserve")
def replace_in_paragraph(paragraph,resolve):
    texts=list(paragraph.iter(W_T))
    full="".join(element.text or "" for element in texts)
    if "{{" not in full:return False
    starts=[];lengths=[];position=0
    for element in texts:
        starts.append(position);lengths.append(len(element.text or ""));position+=lengths[-1]
    changed=False
    for found in reversed(list(PLACEHOLDER_RX.finditer(full))):
        value=resolve(found.group(1),found.group(2).lower())
        if value is None:continue
        first=_locate(starts,lengths,found.start());last=_locate(starts,lengths,found.end()-1)
        head=texts[first];tail=texts[last]
        prefix=(head.text or "")[:found.start()-starts[first]];suffix=(tail.text or "")[found.end()-starts[last]:]
        if first==last:_set_text(head,prefix+value+suffix)
        else:
            _set_text(head,prefix+value)
            for index in range(first+1,last):_set_text(texts[index],"")
            _set_text(tail,suffix)
        changed=True
    for element in texts:
        if element.text and "\n" in element.text:_split_lines(element)
    return changed
def _split_lines(element):
    from docx.oxml import OxmlElement
    lines=element.text.split("\n")
    _set_text(element,lines[0]);anchor=element
    for line in lines[1:]:
        brk=OxmlElement("w:br");anchor.addnext(brk)
        text=OxmlElement("w:t");_set_text(text,line);text.set(SPACE_ATTRIBUTE,"preserve");brk.addnext(text);anchor=text
def _element_text(element):return "".join(item.text or "" for item in element.iter(W_T))
def _marker_only(paragraph):
    found=PLACEHOLDER_RX.fullmatch(_paragraph_text(paragraph).strip())
    return bool(found and found.group(1) and found.group(2).lower()==LOOP_NAME)
def _shade(cell,fill):
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from Cores.Services import report_export_docx as _docx
    properties=cell.find(_tag(W_NS,"tcPr"))
    if properties is None:
        properties=OxmlElement("w:tcPr");cell.insert(0,properties)
    shading=OxmlElement("w:shd");shading.set(qn("w:val"),"clear");shading.set(qn("w:color"),"auto");shading.set(qn("w:fill"),fill)
    _docx._put(properties,shading)
def _fill_clone(element,resolve):
    for paragraph in list(element.iter(W_P)):
        if _marker_only(paragraph) and paragraph.getparent() is not None and paragraph.getparent().tag!=W_TC:
            paragraph.getparent().remove(paragraph);continue
        replace_in_paragraph(paragraph,resolve)
def _severity_cell(cell):return PLACEHOLDER_RX.sub(lambda found:"" if found.group(1) else found.group(0),_element_text(cell)).strip().lower().replace(" ","")=="{{finding.severity}}"
def _expand(parent,child_tags,doc,scalar):
    changed=True
    while changed:
        changed=False
        children=[child for child in parent if child.tag in child_tags]
        start=next((index for index,child in enumerate(children) if "{{" in _element_text(child) and any(found.group(1)=="#" and found.group(2).lower()==LOOP_NAME for found in PLACEHOLDER_RX.finditer(_element_text(child)))),None)
        if start is None:return
        end=next((index for index in range(start,len(children)) if any(found.group(1)=="/" and found.group(2).lower()==LOOP_NAME for found in PLACEHOLDER_RX.finditer(_element_text(children[index])))),None)
        if end is None:end=start
        block=children[start:end+1];anchor=block[0]
        for finding in doc["findings"]:
            fields=_finding_values(doc,finding)
            def resolve(prefix,name,fields=fields):
                if prefix:return "" if name==LOOP_NAME else None
                if name.startswith("finding."):return fields.get(name[8:])
                return scalar(prefix,name)
            for element in block:
                clone=copy.deepcopy(element)
                marks=[cell for cell in clone.iter(W_TC) if _severity_cell(cell)]
                _fill_clone(clone,resolve)
                if clone.tag==W_P and _marker_only(element):continue
                for cell in marks:_shade(cell,rx.SEV_TINTS[finding["severity"]][1:].upper())
                anchor.addprevious(clone)
        for element in block:parent.remove(element)
        changed=True
def _render_parts(doc,sections,keep_headings):
    from docx import Document
    from Cores.Services import report_export_docx as _docx
    sub=dict(doc,options=dict(doc["options"],include_cover=False,include_toc=False),sections=sections,toc=[])
    buffer=io.BytesIO();_docx.write_docx(sub,buffer)
    source=Document(io.BytesIO(buffer.getvalue()))
    heading_ids=set()
    for style in source.styles.element.findall(_tag(W_NS,"style")):
        name=style.find(_tag(W_NS,"name"))
        if name is not None and name.get(_tag(W_NS,"val"))=="heading 1":heading_ids.add(style.get(_tag(W_NS,"styleId")))
    elements=[]
    for child in source.element.body:
        if child.tag==W_SECTPR:continue
        if not keep_headings and child.tag==W_P:
            properties=child.find(W_PPR);style=properties.find(_tag(W_NS,"pStyle")) if properties is not None else None
            if style is not None and style.get(_tag(W_NS,"val")) in heading_ids:continue
        elements.append(child)
    return source,elements
def _section(heading,blocks,anchor):return {"anchor":anchor,"number":"","letter":"","title":heading,"heading":heading,"kind":"custom","appendix":False,"blocks":blocks}
def _block_content(doc,name):
    language=_language.language_of(doc)
    if name=="sections":return doc["sections"],True
    if name=="findings":
        blocks=[]
        for section in doc["sections"]:
            if section["kind"]!="findings":continue
            started=False
            for block in section["blocks"]:
                started=started or block.get("t")=="finding"
                if started:blocks.append(block)
        if not blocks:blocks=[rx._p(_language.text(language,"No findings are included in this report."),i=True)]
        return [_section("",blocks,"tpl-findings")],False
    if name=="severity_table":return [_section("",_language.localize_blocks([rx._severity_table(doc["findings"],doc["counts"],doc["by_status"])],language),"tpl-severity")],False
    if name=="findings_table":return [_section("",_language.localize_blocks(rx._overview_table(doc["findings"]) or [rx._p("No findings are included in this report.",i=True)],language),"tpl-overview")],False
    if name.startswith("section."):
        kind=name[8:]
        return [dict(section,anchor=f"tpl-{kind}-{index}") for index,section in enumerate(doc["sections"]) if section["kind"]==kind],False
    return [],False
class _Merger:
    def __init__(self,target):
        self.target=target;self.bookmark_base=100000;self.abstract_map={}
    def merge(self,source,elements):
        from docx.oxml.ns import qn
        copies=[copy.deepcopy(element) for element in elements]
        self._styles(source,copies)
        self._numbering(source,copies,self.target.styles.element)
        self._relationships(source,copies)
        for element in copies:
            for bookmark in element.iter(_tag(W_NS,"bookmarkStart"),_tag(W_NS,"bookmarkEnd")):
                try:bookmark.set(qn("w:id"),str(int(bookmark.get(qn("w:id")))+self.bookmark_base))
                except (TypeError,ValueError):pass
        self.bookmark_base+=100000
        return copies
    def _styles(self,source,copies):
        target_root=self.target.styles.element;source_root=source.styles.element
        attribute=_tag(W_NS,"styleId");value=_tag(W_NS,"val")
        existing={style.get(attribute) for style in target_root.findall(_tag(W_NS,"style"))}
        source_styles={style.get(attribute):style for style in source_root.findall(_tag(W_NS,"style"))}
        wanted=[]
        for element in copies:
            for node in element.iter(_tag(W_NS,"pStyle"),_tag(W_NS,"rStyle"),_tag(W_NS,"tblStyle")):wanted.append(node.get(value))
        added=[]
        while wanted:
            style_id=wanted.pop()
            if not style_id or style_id in existing or style_id not in source_styles:continue
            style=copy.deepcopy(source_styles[style_id]);existing.add(style_id);added.append(style)
            for link in style.findall(_tag(W_NS,"basedOn"))+style.findall(_tag(W_NS,"next"))+style.findall(_tag(W_NS,"link")):
                linked=link.get(value)
                if linked in existing or linked in source_styles:wanted.append(linked)
                else:style.remove(link)
            target_root.append(style)
        self._added_styles=added
    def _numbering(self,source,copies,styles_root):
        number_attribute=_tag(W_NS,"val")
        nodes=[node for element in copies+getattr(self,"_added_styles",[]) for node in element.iter(_tag(W_NS,"numId"))]
        if not nodes:return
        try:
            source_root=source.part.numbering_part.element;target_root=self.target.part.numbering_part.element
        except Exception:return
        num_tag=_tag(W_NS,"num");abstract_tag=_tag(W_NS,"abstractNum");num_attribute=_tag(W_NS,"numId");abstract_attribute=_tag(W_NS,"abstractNumId")
        source_nums={node.get(num_attribute):node for node in source_root.findall(num_tag)}
        source_abstracts={node.get(abstract_attribute):node for node in source_root.findall(abstract_tag)}
        mapping={}
        def next_id(tag,attribute):
            used=[int(node.get(attribute)) for node in target_root.findall(tag) if (node.get(attribute) or "").isdigit()]
            return str(max(used+[0])+1)
        for node in nodes:
            old=node.get(number_attribute)
            if not old or old=="0":continue
            if old not in mapping:
                source_num=source_nums.get(old)
                if source_num is None:continue
                abstract_ref=source_num.find(abstract_attribute)
                abstract_id=abstract_ref.get(number_attribute) if abstract_ref is not None else None
                if abstract_id not in self.abstract_map and abstract_id in source_abstracts:
                    clone=copy.deepcopy(source_abstracts[abstract_id]);new_abstract=next_id(abstract_tag,abstract_attribute);clone.set(abstract_attribute,new_abstract)
                    for nsid in clone.findall(_tag(W_NS,"nsid")):clone.remove(nsid)
                    first_num=target_root.find(num_tag)
                    if first_num is not None:first_num.addprevious(clone)
                    else:target_root.append(clone)
                    self.abstract_map[abstract_id]=new_abstract
                if abstract_id not in self.abstract_map:continue
                clone=copy.deepcopy(source_num);new_num=next_id(num_tag,num_attribute);clone.set(num_attribute,new_num)
                reference=clone.find(abstract_attribute)
                if reference is not None:reference.set(number_attribute,self.abstract_map[abstract_id])
                target_root.append(clone);mapping[old]=new_num
            node.set(number_attribute,mapping[old])
    def _relationships(self,source,copies):
        from docx.opc.constants import RELATIONSHIP_TYPE as RT
        attributes=(_tag(R_NS,"embed"),_tag(R_NS,"id"),_tag(R_NS,"link"))
        cache={}
        for element in copies:
            for node in element.iter():
                for attribute in attributes:
                    old=node.get(attribute)
                    if not old:continue
                    if old not in cache:
                        relation=source.part.rels.get(old);new=None
                        if relation is not None:
                            if relation.is_external:
                                new=self.target.part.relate_to(relation.target_ref,relation.reltype,is_external=True) if relation.reltype==RT.HYPERLINK else None
                            elif relation.reltype==RT.IMAGE:new,_image=self.target.part.get_or_add_image(io.BytesIO(relation.target_part.blob))
                        cache[old]=new
                    if cache[old]:node.set(attribute,cache[old])
                    else:del node.attrib[attribute]
def _story_roots(document):
    roots=[document.element.body]
    for relation in document.part.rels.values():
        if relation.is_external:continue
        if relation.reltype.endswith("/header") or relation.reltype.endswith("/footer"):roots.append(relation.target_part.element)
    return roots
def _replace_block(paragraph,elements):
    from docx.oxml import OxmlElement
    parent=paragraph.getparent()
    properties=paragraph.find(W_PPR)
    keeps_section=properties is not None and properties.find(W_SECTPR) is not None
    for element in elements:paragraph.addprevious(element)
    if keeps_section:
        for child in list(paragraph):
            if child.tag!=W_PPR:paragraph.remove(child)
    else:parent.remove(paragraph)
    if parent.tag==W_TC and (len(parent)==0 or parent[-1].tag!=W_P):parent.append(OxmlElement("w:p"))
def write(doc,template_id,out_path):
    from docx import Document
    from Cores.Services import report_export_docx as _docx
    found=inspect(data_of(template_id),"template.docx")
    document=Document(io.BytesIO(_as_document(found["data"])))
    language=_language.language_of(doc)
    values=_values(doc)
    def scalar(prefix,name):
        if prefix:return None
        if name in values:return values[name]
        if name in SCALAR_KEYS or any(name.startswith(family) for family in SCALAR_FAMILIES):return ""
        return None
    body=document.element.body
    for table in list(body.iter(W_TBL)):_expand(table,(W_TR,),doc,scalar)
    for cell in list(body.iter(W_TC)):_expand(cell,(W_P,W_TBL),doc,scalar)
    _expand(body,(W_P,W_TBL),doc,scalar)
    blocks=[]
    for paragraph in list(body.iter(W_P)):
        match=PLACEHOLDER_RX.fullmatch(_paragraph_text(paragraph).strip())
        if match and not match.group(1):
            name=match.group(2).lower()
            if name in BLOCK_KEYS or (name.startswith("section.") and name[8:] in SECTION_KINDS):
                blocks.append((paragraph,name));continue
    for root in _story_roots(document):
        for paragraph in list(root.iter(W_P)):
            if any(paragraph is block for block,_name in blocks):continue
            replace_in_paragraph(paragraph,scalar)
    merger=_Merger(document);inserted=[]
    for paragraph,name in blocks:
        sections,keep=_block_content(doc,name)
        if not sections:
            _replace_block(paragraph,[]);continue
        source,elements=_render_parts(doc,sections,keep)
        copies=merger.merge(source,elements)
        _replace_block(paragraph,copies);inserted.extend(copies)
    if _language.is_rtl(language) and inserted:_docx.apply_rtl(document,doc["design"].get("docx_complex") or "Arial",inserted)
    for index,drawing in enumerate(body.iter(_tag(WP_NS,"docPr"))):drawing.set("id",str(index+1))
    try:
        properties=document.core_properties
        if not properties.title:properties.title=doc["title"][:255]
        properties.comments="Generated by LOYA NG"
    except Exception:pass
    document.save(out_path)
