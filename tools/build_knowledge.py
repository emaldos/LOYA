#!/usr/bin/env python3
import argparse,json,os,re,sys
from html.parser import HTMLParser
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_OUT=os.path.join(ROOT,"Assets","knowledge")
KNOWN_PORTS_PATH=os.path.join(ROOT,"Cores","Services","profiles","known_ports.json")
SOURCE_NAME="Cyber Epistemology"
FALLBACK_SITE_VERSION="3.2.2"
PACK_VERSION=1
VOID_TAGS={"area","base","br","col","embed","hr","img","input","link","meta","param","source","track","wbr"}
MONTH_RX=re.compile(r"^\d{4}-\d{2}$")
ATTACK_ID_RX=re.compile(r"^(?:T\d{4}(?:\.\d{3})?|AML\.T\d{4}(?:\.\d{3})?|LLM\d{2}|ASI\d{2}|TA\d{4})$")
OS_PAGES=(("Windows_11","windows-11","Windows 11"),("Windows_Server","windows-server","Windows Server"),("Ubuntu_Server","ubuntu-server","Ubuntu Server"),("Kali_Linux","kali-linux","Kali Linux"),("macOS","macos","macOS"),("Android","android","Android"),("IOS","ios","iOS"))
SHELL_PAGES=(("Bash","bash"),("PS","powershell"),("CMD","cmd"),("macOS","macos"))
AI_PAGES=("Overview","Prompt_Injection","Agent_And_Tool_Attacks","AI_Red_Teaming","AI_Labs")
COMMAND_FIRST_HEADERS={"command","syntax","item","check","location"}
CLOUD_PROVIDERS=(("aws","AWS"),("azure","Azure"),("microsoft graph","Microsoft Graph"),("google cloud","Google Cloud"))
PRICING_TAGS={"free","freemium","paid","commercial","open source","trial"}
PLAYBOOK_PHASES=("contain","investigate","recover","report")
PORT_SECTION_CATEGORIES={"Remote Access and VPN":"Remote access","Web and Proxies":"Web","Email":"Mail","File Sharing and Printing":"File sharing","Directory and Authentication":"Directory","Databases and Caches":"Database","Network Services":"Network services","Containers and Orchestration":"Containers","Industrial and IoT":"Industrial","Common Malware and C2 Defaults":"Malware and C2"}
PORT_SECTION_C2="Common Malware and C2 Defaults"
NEW_PORT_SERVICES={(512,"tcp"):("exec","Remote access"),(513,"tcp"):("login","Remote access"),(514,"tcp"):("shell","Remote access"),(5938,"tcp"):("teamviewer","Remote access"),(5938,"udp"):("teamviewer","Remote access"),(51820,"udp"):("wireguard","VPN"),(990,"tcp"):("ftps","File transfer"),(3260,"tcp"):("iscsi","File sharing"),(49,"tcp"):("tacacs","Directory"),(1812,"udp"):("radius","Directory"),(5355,"udp"):("llmnr","Name services"),(5355,"tcp"):("llmnr","Name services"),(5984,"tcp"):("couchdb","Database"),(853,"tcp"):("domain-s","Name services"),(853,"udp"):("domain-s","Name services"),(546,"udp"):("dhcpv6-client","Network services"),(547,"udp"):("dhcpv6-server","Network services"),(6514,"tcp"):("syslog-tls","Network services"),(3478,"udp"):("stun","Media and voice"),(3478,"tcp"):("stun","Media and voice"),(4840,"tcp"):("opcua","Industrial"),(2404,"tcp"):("iec-104","Industrial"),(1911,"tcp"):("fox","Industrial"),(8883,"tcp"):("secure-mqtt","Messaging"),(5683,"udp"):("coap","Industrial"),(7547,"tcp"):("cwmp","Management"),(5555,"tcp"):("adb","Remote access"),(4444,"tcp"):("metasploit","Malware and C2"),(50050,"tcp"):("cobalt-strike","Malware and C2"),(31337,"udp"):("back-orifice","Malware and C2"),(9001,"tcp"):("tor-orport","Malware and C2"),(9050,"tcp"):("tor-socks","Malware and C2"),(3333,"tcp"):("stratum","Malware and C2")}
MINIMUM_COUNTS={"resources":205,"os_paths":560,"os_triage":177,"os_hardening":95,"os_artifact_map":11,"cheatsheets":1200,"three_shell":18,"event_ids":26,"filters":184,"cloud":69,"cloud_misconfig":16,"cloud_logs":13,"tools_index":781,"ai_security":100,"playbooks":10,"glossary":189,"ports":114}
REQUIRED_FIELDS={"resources":("id","name","category","url"),"os_paths":("id","os","category","path"),"os_triage":("id","os","task","command"),"os_hardening":("id","os","item"),"os_artifact_map":("artifact",),"cheatsheets":("id","shell","section","command"),"three_shell":("task",),"event_ids":("id","log","meaning"),"filters":("id","kind","filter","shows"),"cloud":("id","provider","command"),"cloud_misconfig":("id","title"),"cloud_logs":("id","log","provider"),"tools_index":("name","category","url"),"ai_security":("id","section","title"),"playbooks":("id","title","audience","phases"),"glossary":("term","definition"),"ports":("id","port","protocols","service")}
PACK_TITLES={"resources":"Security websites","os_paths":"OS security paths","os_triage":"OS triage commands","os_hardening":"OS hardening checklist","os_artifact_map":"Cross OS artifact map","cheatsheets":"Shell cheat sheets","three_shell":"Same task in three shells","event_ids":"Windows Event IDs","filters":"Wireshark, BPF and tshark filters","cloud":"Cloud CLI commands","cloud_misconfig":"Cloud misconfigurations","cloud_logs":"Cloud log sources","tools_index":"Kali tools A to Z","ai_security":"AI security","playbooks":"Incident response playbooks","glossary":"Glossary","ports":"Ports and protocols"}
def clean_text(text):return re.sub(r"\s+"," ",text or "").strip()
def value_or_none(text):
    text=clean_text(text)
    return None if not text or text.lower()=="not available" else text
def slug(text,limit=56):
    found=re.sub(r"[^a-z0-9]+","-",(text or "").lower()).strip("-")
    return found[:limit].strip("-") or "item"
class IdMaker:
    def __init__(self):self.seen=set()
    def make(self,prefix,text):
        base=(f"{prefix}-{slug(text)}" if prefix else slug(text)).replace("sk-","sk_")
        found=base
        number=2
        while found in self.seen:
            found=f"{base}-{number}"
            number+=1
        self.seen.add(found)
        return found
class Capture:
    def __init__(self,kind,depth,attributes=None):
        self.kind=kind
        self.depth=depth
        self.attributes=attributes or {}
        self.parts=[]
    def text(self):return clean_text("".join(self.parts))
class PageParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack=[]
        self.captures=[]
        self.blocks=[]
        self.headings={}
        self.table=None
        self.row=None
        self.cell=None
        self.list_block=None
        self.list_item=None
        self.definition=None
    def reviewed(self):
        for entry in reversed(self.stack):
            found=entry["attributes"].get("data-reviewed") or ""
            if MONTH_RX.match(found):return found
        return ""
    def heading(self):
        for level in (4,3,2):
            if self.headings.get(level):return self.headings[level]
        return ""
    def heading_path(self):return [self.headings[level] for level in (2,3,4) if self.headings.get(level)]
    def section_id(self):
        for entry in reversed(self.stack):
            if entry["tag"]=="section" and entry["attributes"].get("id"):return entry["attributes"]["id"]
        return ""
    def context(self):return {"heading":self.heading(),"headings":self.heading_path(),"reviewed":self.reviewed(),"section_id":self.section_id()}
    def handle_starttag(self,tag,attrs):
        attributes={name:(value or "") for name,value in attrs}
        classes=set(attributes.get("class","").split())
        if tag in VOID_TAGS:
            if tag=="br":self.handle_data(" ")
            return
        entry={"tag":tag,"attributes":attributes,"role":""}
        self.stack.append(entry)
        depth=len(self.stack)
        if tag in ("h1","h2","h3","h4"):
            self.captures.append(Capture("heading",depth,{"level":int(tag[1])}))
        elif tag=="table":
            self.table=dict(self.context(),headers=[],rows=[],type="table")
            entry["role"]="table"
        elif tag=="tr" and self.table is not None:
            self.row=[]
            entry["role"]="row"
        elif tag in ("td","th") and self.row is not None:
            self.cell={"header":tag=="th","tags":[],"attack":[],"links":[],"code":[]}
            self.captures.append(Capture("cell",depth))
        elif self.cell is not None and ("attack-tag" in classes):
            self.captures.append(Capture("attack",depth,{"href":attributes.get("href","")}))
        elif self.cell is not None and tag=="span" and "tag" in classes:
            self.captures.append(Capture("tag",depth,{"classes":classes}))
        elif self.cell is not None and tag=="a":
            self.captures.append(Capture("link",depth,{"href":attributes.get("href","")}))
        elif self.cell is not None and tag=="code":
            self.captures.append(Capture("code",depth))
        elif tag in ("ul","ol") and classes&{"checklist","steps"}:
            self.list_block=dict(self.context(),kind="checklist" if "checklist" in classes else "steps",items=[],type="list")
            entry["role"]="list"
        elif tag=="li" and self.list_block is not None:
            self.list_item={"lead":"","attack":[]}
            self.captures.append(Capture("item",depth))
        elif tag=="strong" and self.list_item is not None and not self.list_item["lead"]:
            self.captures.append(Capture("lead",depth))
        elif self.list_item is not None and "attack-tag" in classes:
            self.captures.append(Capture("item_attack",depth))
        elif tag=="div" and "definition" in classes:
            self.definition=dict(self.context(),id=attributes.get("id",""),term="",text="",type="definition")
            entry["role"]="definition"
        elif self.definition is not None and tag=="span" and "definition-term" in classes:
            self.captures.append(Capture("term",depth))
        elif self.definition is not None and tag=="span" and "definition-text" in classes:
            self.captures.append(Capture("definition_text",depth))
    def handle_endtag(self,tag):
        if tag in VOID_TAGS:return
        position=next((index for index in range(len(self.stack)-1,-1,-1) if self.stack[index]["tag"]==tag),None)
        if position is None:return
        while len(self.stack)>position:
            depth=len(self.stack)
            while self.captures and self.captures[-1].depth>=depth:self.finish_capture(self.captures.pop())
            self.finish_element(self.stack.pop())
    def handle_data(self,data):
        for capture in self.captures:capture.parts.append(data)
    def finish_capture(self,capture):
        text=capture.text()
        if capture.kind=="heading":
            level=capture.attributes["level"]
            self.headings[level]=text
            for lower in range(level+1,7):self.headings.pop(lower,None)
        elif capture.kind=="cell" and self.cell is not None:
            self.cell["text"]=text
            self.row.append(self.cell)
            self.cell=None
        elif capture.kind=="attack" and self.cell is not None:
            self.cell["attack"].append(text)
        elif capture.kind=="tag" and self.cell is not None:
            self.cell["tags"].append({"text":text,"classes":sorted(capture.attributes["classes"])})
        elif capture.kind=="link" and self.cell is not None:
            self.cell["links"].append({"href":capture.attributes["href"],"text":text})
        elif capture.kind=="code" and self.cell is not None:
            self.cell["code"].append(text)
        elif capture.kind=="item" and self.list_item is not None:
            self.list_item["text"]=text
            self.list_block["items"].append(self.list_item)
            self.list_item=None
        elif capture.kind=="lead" and self.list_item is not None:
            self.list_item["lead"]=text
        elif capture.kind=="item_attack" and self.list_item is not None:
            self.list_item["attack"].append(text)
        elif capture.kind=="term" and self.definition is not None:
            self.definition["term"]=text
        elif capture.kind=="definition_text" and self.definition is not None:
            self.definition["text"]=text
    def finish_element(self,entry):
        role=entry["role"]
        if role=="row" and self.table is not None:
            if self.row and all(cell["header"] for cell in self.row) and not self.table["headers"] and not self.table["rows"]:self.table["headers"]=[cell["text"] for cell in self.row]
            elif self.row:self.table["rows"].append(self.row)
            self.row=None
        elif role=="table" and self.table is not None:
            self.blocks.append(self.table)
            self.table=None
        elif role=="list" and self.list_block is not None:
            self.blocks.append(self.list_block)
            self.list_block=None
        elif role=="definition" and self.definition is not None:
            self.blocks.append(self.definition)
            self.definition=None
class Site:
    def __init__(self,folder):
        self.folder=os.path.abspath(folder)
        self.cache={}
        self.version=self.read_version()
    def path(self,page):return os.path.join(self.folder,*page.split("/"))
    def read(self,page):
        with open(self.path(page),encoding="utf-8") as handle:return handle.read()
    def page(self,page):
        if page not in self.cache:
            parser=PageParser()
            text=self.read(page)
            parser.feed(text)
            parser.close()
            found=re.search(r'<main[^>]*data-reviewed="(\d{4}-\d{2})"',text)
            self.cache[page]={"blocks":parser.blocks,"reviewed":found.group(1) if found else ""}
        return self.cache[page]
    def tables(self,page):return [block for block in self.page(page)["blocks"] if block["type"]=="table"]
    def read_version(self):
        try:found=re.search(r"V(\d+\.\d+\.\d+)",self.read("Assets/Script/Site.js"))
        except OSError:found=None
        return found.group(1) if found else FALLBACK_SITE_VERSION
def header_key(text):return clean_text(text).lower()
def cell_text(row,index):return value_or_none(row[index]["text"]) if index<len(row) else None
def cell_attack(row,index):
    if index>=len(row):return []
    return [text for text in row[index]["attack"] if ATTACK_ID_RX.match(text)]
def cell_tags(row,index,neutral=None):
    if index>=len(row):return []
    found=[]
    for tag in row[index]["tags"]:
        is_neutral="tag-neutral" in tag["classes"]
        if neutral is None or neutral==is_neutral:found.append(tag["text"])
    return found
def cell_risk(row,index):
    if index>=len(row):return None
    for tag in row[index]["tags"]:
        if any(name.startswith("tag-") and name!="tag-neutral" for name in tag["classes"]):return tag["text"]
    tags=[tag["text"] for tag in row[index]["tags"]]
    return tags[0] if tags else None
def cell_url(row,index):
    if index>=len(row):return None
    for link in row[index]["links"]:
        if link["href"].startswith(("https://","http://")):return link["href"]
    return None
def item_with_source(item,page,reviewed,pack_page,pack_reviewed):
    if page!=pack_page:item["page"]=page
    if reviewed and reviewed!=pack_reviewed:item["reviewed"]=reviewed
    return item
def build_resources(site):
    page="Data/Cyber_Websites.html"
    ids=IdMaker()
    items=[]
    for table in site.tables(page):
        headers=[header_key(text) for text in table["headers"]]
        if headers[:1]!=["site"]:continue
        for row in table["rows"]:
            name=cell_text(row,0)
            tags=cell_tags(row,1)
            pricing=next((tag for tag in tags if tag.lower() in PRICING_TAGS),None)
            items.append({"id":ids.make("",name),"name":name,"category":table["heading"],"tags":[tag for tag in tags if tag!=pricing],"pricing":pricing,"description":cell_text(row,2),"url":cell_url(row,3),"reviewed":table["reviewed"]})
    return items,page
def build_os(site):
    paths=[];triage=[];hardening=[]
    path_ids=IdMaker();triage_ids=IdMaker();hardening_ids=IdMaker()
    for file_name,os_key,os_name in OS_PAGES:
        page=f"Data/OS/{file_name}.html"
        for block in site.page(page)["blocks"]:
            if block["type"]=="table":
                headers=[header_key(text) for text in block["headers"]]
                if headers[:3]==["path","contents","why it matters"]:
                    for row in block["rows"]:
                        path=cell_text(row,0)
                        paths.append({"id":path_ids.make(os_key,path),"os":os_name,"category":block["heading"],"path":path,"contents":cell_text(row,1),"why":cell_text(row,2),"risk":cell_risk(row,3),"attack":cell_attack(row,3),"page":page,"reviewed":block["reviewed"]})
                elif headers[:2]==["task","command"]:
                    for row in block["rows"]:
                        task=cell_text(row,0)
                        triage.append({"id":triage_ids.make(os_key,task),"os":os_name,"task":task,"command":cell_text(row,1),"notes":cell_text(row,2),"page":page,"reviewed":block["reviewed"]})
            elif block["type"]=="list" and block["kind"]=="checklist" and block["section_id"]=="hardening":
                for entry in block["items"]:
                    text=value_or_none(entry["text"])
                    if text:hardening.append({"id":hardening_ids.make(os_key,text[:40]),"os":os_name,"item":text,"page":page,"reviewed":block["reviewed"]})
    artifact_page="Data/System_Files_Info.html"
    artifacts=[]
    for table in site.tables(artifact_page):
        headers=[header_key(text) for text in table["headers"]]
        if headers[:1]!=["artifact"]:continue
        for row in table["rows"]:artifacts.append({"artifact":cell_text(row,0),"windows":cell_text(row,headers.index("windows")),"macos":cell_text(row,headers.index("macos")),"linux":cell_text(row,headers.index("linux")),"page":artifact_page,"reviewed":table["reviewed"]})
    return paths,triage,hardening,artifacts
def build_cheatsheets(site):
    ids=IdMaker()
    items=[]
    for file_name,shell in SHELL_PAGES:
        page=f"Data/Commands/{file_name}.html"
        for table in site.tables(page):
            headers=[header_key(text) for text in table["headers"]]
            for row in table["rows"]:
                found=cheatsheet_row(shell,headers,row)
                if found:items.append({"id":ids.make(found["shell"],found["command"]),"shell":found["shell"],"section":table["heading"],"command":found["command"],"purpose":found["purpose"],"example":found["example"],"page":page,"reviewed":table["reviewed"]})
    return items
def cheatsheet_row(shell,headers,row):
    if len(headers)==3 and headers[0] in COMMAND_FIRST_HEADERS and headers[1:]==["purpose","example"]:return {"shell":shell,"command":cell_text(row,0),"purpose":cell_text(row,1),"example":cell_text(row,2)}
    if headers==["keys","action"]:return {"shell":shell,"command":cell_text(row,0),"purpose":cell_text(row,1),"example":None}
    if headers==["legacy","use today","note"]:
        note=cell_text(row,2)
        return {"shell":shell,"command":cell_text(row,1),"purpose":f"Use instead of {cell_text(row,0)}"+(f". {note}" if note else ""),"example":cell_text(row,1)}
    if headers==["task","gnu/linux","macos"]:return {"shell":"macos","command":cell_text(row,2),"purpose":f"{cell_text(row,0)} (GNU/Linux: {cell_text(row,1)})","example":cell_text(row,2)}
    return None
def build_three_shell(site):
    page="Data/Commands.html"
    items=[]
    for table in site.tables(page):
        headers=[header_key(text) for text in table["headers"]]
        if headers[:4]!=["task","bash","powershell","cmd"]:continue
        for row in table["rows"]:items.append({"task":cell_text(row,0),"bash":cell_text(row,1),"powershell":cell_text(row,2),"cmd":cell_text(row,3),"reviewed":table["reviewed"]})
    return items,page
def build_event_ids(site):
    page="Data/Commands/PS.html"
    items=[]
    for table in site.tables(page):
        headers=[header_key(text) for text in table["headers"]]
        if headers[:3]!=["event id","log","meaning"]:continue
        for row in table["rows"]:items.append({"id":cell_text(row,0),"log":cell_text(row,1),"meaning":cell_text(row,2),"reviewed":table["reviewed"]})
    return items,page
def build_filters(site):
    page="Data/Guides/Wireshark_Filters.html"
    counters={}
    items=[]
    for table in site.tables(page):
        headers=[header_key(text) for text in table["headers"]]
        kind={"filter":"wireshark","capture filter (bpf)":"bpf","command":"tshark"}.get(headers[0] if headers else "")
        if not kind:continue
        for row in table["rows"]:
            counters[kind]=counters.get(kind,0)+1
            items.append({"id":f"{kind}-{counters[kind]:03d}","kind":kind,"section":table["heading"],"filter":cell_text(row,0),"shows":cell_text(row,1),"reviewed":table["reviewed"]})
    return items,page
def cloud_provider(heading):
    lower=heading.lower()
    return next((name for key,name in CLOUD_PROVIDERS if lower.startswith(key)),heading)
def build_cloud(site):
    page="Data/Guides/Cloud_Security.html"
    commands=[];misconfigurations=[];logs=[]
    command_ids=IdMaker();misconfiguration_ids=IdMaker();log_ids=IdMaker()
    for table in site.tables(page):
        headers=[header_key(text) for text in table["headers"]]
        if headers[:3]==["command","purpose","example"]:
            provider=cloud_provider(table["heading"])
            for row in table["rows"]:
                command=cell_text(row,0)
                commands.append({"id":command_ids.make(slug(provider,12),command),"provider":provider,"command":command,"purpose":cell_text(row,1),"example":cell_text(row,2),"tags":cell_tags(row,3),"reviewed":table["reviewed"]})
        elif headers[:1]==["misconfiguration"]:
            for row in table["rows"]:
                title=cell_text(row,0)
                misconfigurations.append({"id":misconfiguration_ids.make("",title),"title":title,"find":cell_text(row,1),"fix":cell_text(row,2),"risk":cell_risk(row,3),"attack":cell_attack(row,3),"reviewed":table["reviewed"]})
        elif headers[:2]==["log","provider"]:
            for row in table["rows"]:
                log=cell_text(row,0)
                logs.append({"id":log_ids.make("",log),"log":log,"provider":cell_text(row,1),"records":cell_text(row,2),"retention":cell_text(row,3),"reviewed":table["reviewed"]})
    return commands,misconfigurations,logs,page
def build_tools_index(site):
    page="Data/Kali_Tools.html"
    items=[]
    for table in site.tables(page):
        headers=[header_key(text) for text in table["headers"]]
        if headers[:2]!=["tool","category"] or "page" not in headers:continue
        for row in table["rows"]:
            url=cell_url(row,headers.index("page"))
            items.append({"name":cell_text(row,0),"category":(cell_tags(row,1) or [cell_text(row,1)])[0],"url":url if url and url.startswith("https://www.kali.org/") else None,"reviewed":table["reviewed"]})
    return items,page
def row_ids(row):
    found=[]
    for cell in row:
        for text in cell["attack"]+[tag["text"] for tag in cell["tags"]]:
            if ATTACK_ID_RX.match(text) and text not in found:found.append(text)
    return found
def build_ai_security(site):
    ids=IdMaker()
    items=[]
    for file_name in AI_PAGES:
        page=f"Data/AI_Security/{file_name}.html"
        page_key=slug(file_name,24)
        for block in site.page(page)["blocks"]:
            if block["type"]=="table":
                headers=block["headers"]
                link_column=next((index for index,text in enumerate(headers) if header_key(text)=="link"),None)
                for row in block["rows"]:
                    title=cell_text(row,0)
                    if not title:
                        tags=cell_tags(row,0)
                        title=tags[0] if tags else None
                    lines=[]
                    for index in range(1,len(row)):
                        if index==link_column or index>=len(headers):continue
                        value=cell_text(row,index)
                        if value and header_key(headers[index]) not in ("tags","atlas techniques"):lines.append(f"{headers[index]}: {value}")
                    item={"id":ids.make(page_key,title),"kind":"table","section":block["heading"],"title":title,"text":"\n".join(lines),"ids":row_ids(row),"page":page,"reviewed":block["reviewed"]}
                    if link_column is not None:item["url"]=cell_url(row,link_column)
                    items.append(item)
            elif block["type"]=="list":
                for entry in block["items"]:
                    text=value_or_none(entry["text"])
                    if not text:continue
                    lead=clean_text(entry["lead"]).rstrip(":")
                    title=lead if lead and text.startswith(entry["lead"]) else text
                    body=clean_text(text[len(entry["lead"]):]) if title==lead and lead else ""
                    items.append({"id":ids.make(page_key,title[:40]),"kind":block["kind"],"section":block["heading"],"title":title,"text":body,"ids":[text for text in entry["attack"] if ATTACK_ID_RX.match(text)],"page":page,"reviewed":block["reviewed"]})
    return items
JS_STRING=r'"((?:[^"\\]|\\.)*)"'
def js_string(text):return json.loads('"'+text.replace("\\'","'")+'"')
def build_playbooks(site):
    page="Data/Incident_Response.html"
    reviewed=site.page(page)["reviewed"]
    source=site.read("Assets/Script/IncidentResponse.js")
    start=source.index("const playbooks = [")
    header_rx=re.compile(r'^\{ id: '+JS_STRING+r', audience: '+JS_STRING+r', title: '+JS_STRING+r', summary: '+JS_STRING+r', phases: \{$')
    phase_rx=re.compile(r"^(contain|investigate|recover|report): \[$")
    step_rx=re.compile(r'^step\('+JS_STRING+r', '+JS_STRING)
    command_rx=re.compile(r'command\('+JS_STRING+r', '+JS_STRING+r'\)')
    playbooks=[];current=None;phase=None
    for line in source[start:].splitlines()[1:]:
        stripped=line.strip()
        if stripped.startswith("];"):break
        found=header_rx.match(stripped)
        if found:
            current={"id":js_string(found.group(1)),"title":js_string(found.group(3)),"audience":js_string(found.group(2)),"summary":js_string(found.group(4)),"phases":{name:[] for name in PLAYBOOK_PHASES},"reviewed":reviewed}
            playbooks.append(current)
            phase=None
            continue
        found=phase_rx.match(stripped)
        if found and current is not None:
            phase=found.group(1)
            continue
        found=step_rx.match(stripped)
        if found and current is not None and phase:
            current["phases"][phase].append({"id":js_string(found.group(1)),"text":js_string(found.group(2)),"commands":[{"shell":js_string(shell),"code":js_string(code)} for shell,code in command_rx.findall(stripped)]})
    return playbooks,page
def build_glossary(site):
    page="Data/Glossary.html"
    items=[]
    for block in site.page(page)["blocks"]:
        if block["type"]!="definition" or not block["term"]:continue
        items.append({"id":re.sub(r"^term-","",block["id"]) or slug(block["term"]),"term":block["term"],"definition":value_or_none(block["text"]),"section":block["heading"],"reviewed":block["reviewed"]})
    return items,page
def build_ports(site):
    page="Data/Guides/Ports_And_Protocols.html"
    items=[]
    ids=IdMaker()
    for table in site.tables(page):
        headers=[header_key(text) for text in table["headers"]]
        if headers[:3]!=["port","protocol","service"]:continue
        for row in table["rows"]:
            port_text=cell_text(row,0) or ""
            if not port_text.isdigit():continue
            protocols=[tag.lower() for tag in cell_tags(row,1)]
            service=cell_text(row,2)
            items.append({"id":ids.make("",port_text+"-"+"-".join(protocols)),"port":int(port_text),"protocols":protocols,"service":service,"category":table["heading"],"notes":cell_text(row,3),"c2":table["heading"]==PORT_SECTION_C2,"reviewed":table["reviewed"]})
    return items,page
def merge_known_ports(ports,path):
    with open(path,encoding="utf-8") as handle:data=json.load(handle)
    table={(entry["port"],entry["protocol"]):entry for entry in data["ports"]}
    added=0
    for item in ports:
        for protocol in item["protocols"]:
            key=(item["port"],protocol)
            entry=table.get(key)
            if entry is None:
                sibling=next((table[(item["port"],other)] for other in ("tcp","udp") if (item["port"],other) in table),None)
                service,category=NEW_PORT_SERVICES.get(key) or ((sibling["service"],sibling["category"]) if sibling else (slug(item["service"],40),PORT_SECTION_CATEGORIES.get(item["category"],"Network services")))
                entry={"port":item["port"],"protocol":protocol,"service":service,"category":category}
                table[key]=entry
                added+=1
            entry["label"]=item["service"]
            if item["notes"]:entry["notes"]=item["notes"]
            if item["c2"]:entry["c2"]=True
            else:entry.pop("c2",None)
    ordered=[table[key] for key in sorted(table)]
    lines=['{"schema":'+json.dumps(data.get("schema",1))+",",'"ports":[']
    lines.append(",\n".join(" "+json.dumps(entry,ensure_ascii=False,separators=(",",":")) for entry in ordered))
    lines.append("]}")
    with open(path,"w",encoding="utf-8",newline="\n") as handle:handle.write("\n".join(lines)+"\n")
    return added,len(ordered)
def finish_items(items,page,pack_reviewed):
    finished=[]
    for item in items:
        item_page=item.pop("page",page)
        item_reviewed=item.pop("reviewed","")
        finished.append(item_with_source(item,item_page,item_reviewed,page,pack_reviewed))
    return finished
def make_pack(site,name,items,page):
    months=sorted({item.get("reviewed","") for item in items if item.get("reviewed")})
    reviewed=months[-1] if months else site.page(page)["reviewed"] if os.path.isfile(site.path(page)) else ""
    return {"pack":name,"title":PACK_TITLES[name],"version":PACK_VERSION,"source":{"name":SOURCE_NAME,"version":site.version,"page":page},"reviewed":reviewed,"count":len(items),"items":finish_items(items,page,reviewed)}
def build_all(site):
    resources,resources_page=build_resources(site)
    paths,triage,hardening,artifacts=build_os(site)
    three_shell,three_shell_page=build_three_shell(site)
    event_ids,event_ids_page=build_event_ids(site)
    filters,filters_page=build_filters(site)
    cloud,misconfigurations,logs,cloud_page=build_cloud(site)
    tools,tools_page=build_tools_index(site)
    playbooks,playbooks_page=build_playbooks(site)
    glossary,glossary_page=build_glossary(site)
    ports,ports_page=build_ports(site)
    packs=[make_pack(site,"resources",resources,resources_page),make_pack(site,"os_paths",paths,"Data/System_Files_Info.html"),make_pack(site,"os_triage",triage,"Data/System_Files_Info.html"),make_pack(site,"os_hardening",hardening,"Data/System_Files_Info.html"),make_pack(site,"os_artifact_map",artifacts,"Data/System_Files_Info.html"),make_pack(site,"cheatsheets",build_cheatsheets(site),"Data/Commands.html"),make_pack(site,"three_shell",three_shell,three_shell_page),make_pack(site,"event_ids",event_ids,event_ids_page),make_pack(site,"filters",filters,filters_page),make_pack(site,"cloud",cloud,cloud_page),make_pack(site,"cloud_misconfig",misconfigurations,cloud_page),make_pack(site,"cloud_logs",logs,cloud_page),make_pack(site,"tools_index",tools,tools_page),make_pack(site,"ai_security",build_ai_security(site),"Data/AI_Security/Overview.html"),make_pack(site,"playbooks",playbooks,playbooks_page),make_pack(site,"glossary",glossary,glossary_page),make_pack(site,"ports",ports,ports_page)]
    return packs,ports
def validate(pack):
    problems=[]
    name=pack["pack"]
    if pack["count"]<MINIMUM_COUNTS.get(name,1):problems.append(f"{name}: {pack['count']} items, expected at least {MINIMUM_COUNTS[name]}")
    for index,item in enumerate(pack["items"]):
        missing=[field for field in REQUIRED_FIELDS.get(name,()) if item.get(field) in (None,"",[],{})]
        if missing:problems.append(f"{name}[{index}]: missing {', '.join(missing)}")
    keys=[item.get("id") or item.get("name") or item.get("term") or item.get("artifact") or item.get("task") for item in pack["items"]]
    duplicates=sorted({key for key in keys if keys.count(key)>1}) if name not in ("event_ids",) else []
    if duplicates:problems.append(f"{name}: duplicate keys {', '.join(map(str,duplicates[:5]))}")
    if name=="playbooks":
        steps=sum(len(steps) for item in pack["items"] for steps in item["phases"].values())
        if steps<180:problems.append(f"playbooks: {steps} steps, expected at least 180")
    if name=="tools_index" and any(set(item)-{"name","category","url","page","reviewed"} for item in pack["items"]):problems.append("tools_index: only name, category and url are allowed")
    return problems
def pack_text(pack):
    header={key:value for key,value in pack.items() if key!="items"}
    head=json.dumps(header,ensure_ascii=False,separators=(",",":"))[:-1]
    rows=",\n".join(json.dumps(item,ensure_ascii=False,separators=(",",":")) for item in pack["items"])
    return head+',"items":[\n'+rows+"\n]}\n"
def write_packs(packs,out_folder):
    os.makedirs(out_folder,exist_ok=True)
    for pack in packs:
        path=os.path.join(out_folder,pack["pack"]+".json")
        with open(path,"w",encoding="utf-8",newline="\n") as handle:handle.write(pack_text(pack))
def main(argv=None):
    parser=argparse.ArgumentParser(description="Build the LOYA NG knowledge packs from the Cyber Epistemology site folder. Standard library only, no network.")
    parser.add_argument("site",help="Folder of the Cyber Epistemology site (the one with Data/ and Assets/)")
    parser.add_argument("--out",default=DEFAULT_OUT,help="Folder for the pack JSON files")
    parser.add_argument("--known-ports",default=KNOWN_PORTS_PATH,help="known_ports.json to merge the port notes into")
    parser.add_argument("--no-ports-merge",action="store_true",help="Leave known_ports.json alone")
    parser.add_argument("--check",action="store_true",help="Validate only, write nothing")
    arguments=parser.parse_args(argv)
    if not os.path.isdir(os.path.join(arguments.site,"Data")):
        print(f"Not a site folder (no Data/): {arguments.site}",file=sys.stderr)
        return 2
    site=Site(arguments.site)
    packs,ports=build_all(site)
    problems=[problem for pack in packs for problem in validate(pack)]
    for pack in packs:print(f"{pack['pack']:<16} {pack['count']:>5}  reviewed {pack['reviewed']}  {pack['source']['page']}")
    if problems:
        for problem in problems[:50]:print("PROBLEM "+problem,file=sys.stderr)
        return 1
    if arguments.check:return 0
    write_packs(packs,arguments.out)
    if not arguments.no_ports_merge:
        added,total=merge_known_ports(ports,arguments.known_ports)
        print(f"known_ports.json: {added} ports added, {total} in total")
    print(f"Site version {site.version}, {len(packs)} packs written to {arguments.out}")
    return 0
if __name__=="__main__":sys.exit(main())
