import io
from datetime import date,timedelta
from Cores.Services.osint import actions as _actions
from Cores.Services.osint import held as _held
from Cores.Services.osint import links as _links
from Cores.Services.osint import model as _model
from Cores.Services.osint import policy as _policy
from Cores.Services.osint import studio as _studio
DEMO_PREFIX="Demo:"
DEMO_NAME="Demo: Northwind Labs"
DEMO_PROJECT="Demo: Northwind engagement"
DEMO_REFERENCE="LOYA-DEMO"
DEMO_NOTE="Fictional demo data made by LOYA NG. No real person or company."
PEOPLE=(("mara","Mara Lindqvist","Head of Security","Security",(52,120,200)),("jonas","Jonas Reuter","DevOps Engineer","Engineering",(40,150,110)),("aiko","Aiko Tanabe","Finance Lead","Finance",(170,90,160)),("pieter","Pieter Vos","Support Agent","",(190,120,50)),("lena","Lena Okafor","Chief Technology Officer","Engineering",(120,80,190)),("sam","Sam Whitlock","Contractor","",(90,110,130)))
NODES=(("mail_mara","email","mara.lindqvist@northwind.example",None),("mail_jonas","email","jonas.reuter@northwind.example",None),("mail_aiko","email","aiko.tanabe@northwind.example",None),("mail_security","email","security@northwind.example",None),("phone_mara","phone","+1 555 0100",None),("phone_desk","phone","+1 555 0142",None),("acct_mara","account","CodeHub:mlindqvist",None),("acct_jonas","account","LinkUp:jonas-reuter",None),("acct_lena","account","Chirp:lokafor",None),("user_jonas","username","jreuter",None),("dom_root","domain","northwind.example",{"registrar":"Example Registrar"}),("dom_vpn","domain","vpn.northwind.example",None),("dom_mail","domain","mail.northwind.example",None),("dom_git","domain","git.northwind.example",None),("host_vpn","host","10.0.10.5",None),("host_mail","host","10.0.10.24",None),("host_git","host","10.0.20.7",None),("cert","certificate","*.northwind.example",None),("doc_report","document","Northwind annual report 2025.pdf",None),("doc_plan","document","Office floor plan.pdf",None),("breach","breach","Demo breach collection 2024",None),("loc_hq","text","HQ: 12 Harbour Street, Demo City",None),("loc_branch","text","Branch office: Pier Building, floor 2",None),("note","text","Reception said badges are checked only at the main door",None))
LINKS=(("mara","mail_mara","has_email","confirmed","Listed on the staff page of northwind.example."),("jonas","mail_jonas","has_email","high","Commit author address in the public git history."),("aiko","mail_aiko","has_email","medium","Pattern first.last matches two confirmed addresses."),("ROOT","mail_security","has_email","confirmed","Security contact in security.txt."),("mara","phone_mara","has_phone","medium","Signature of a public mailing list post."),("ROOT","phone_desk","has_phone","high","Reception number on the contact page."),("mara","acct_mara","has_account","high","Profile links back to the company page."),("jonas","acct_jonas","has_account","medium","Same photo and job title."),("lena","acct_lena","has_account","high","Linked from a conference speaker page."),("jonas","user_jonas","uses_username","high","Handle used in commits to git.northwind.example."),("acct_jonas","user_jonas","uses_username","low","Same handle on another platform, not verified."),("ROOT","dom_root","owns_domain","confirmed","Registrant organisation in the registry record."),("ROOT","dom_vpn","owns_domain","high","Subdomain found in certificate transparency."),("ROOT","dom_mail","owns_domain","high","MX record of northwind.example."),("ROOT","dom_git","owns_domain","high","Linked from the developer page."),("dom_vpn","host_vpn","resolves_to","confirmed","A record on the day of the check."),("dom_mail","host_mail","resolves_to","confirmed","A record on the day of the check."),("dom_git","host_git","resolves_to","high","A record, behind a reverse proxy."),("cert","dom_root","issued_for","confirmed","Wildcard certificate, valid for one year."),("cert","host_vpn","issued_for","high","Served on port 443 of the VPN host."),("lena","doc_report","authored","high","Author field in the PDF metadata."),("mara","doc_report","appears_in","medium","Named as security contact on page 12."),("mail_jonas","breach","appears_in","medium","Address appears in the collection, password not stored here."),("doc_plan","loc_hq","mentions","high","The plan is titled with the HQ address."),("ROOT","loc_hq","located_at","confirmed","Registered office in the company register."),("ROOT","loc_branch","located_at","medium","Named in a job posting."),("pieter","loc_branch","located_at","low","Photo tagged at the branch office."),("sam","loc_branch","located_at","low","Badge photo taken at the branch door."),("mara","lena","related_to","medium","Presented together at a security meetup."),("note","loc_hq","mentions","medium","Observation from the first site visit."))
AI_LINKS=(("sam","acct_mara","related_to","low","AI suggestion: the contractor follows this account and starred the same repositories."),("aiko","doc_report","appears_in","low","AI suggestion: the finance section of the report is probably written by this person."))
HELD=(("personal","value","email","mara.l@mailbox.example","Private mailbox found next to the work address."),("out_of_scope","value","domain","northwind-partners.example","Looks related, but the domain is not in the profile."),("low_confidence","value","phone","+1 555 0199","Seen once in an old forum post."))
AVATARS=("mara","jonas","lena","sam")
IMAGE_FOLDER=("Assets","demo","osint")
EXTRA_IMAGES=(("org-northwind.png","demo northwind logo.png","ROOT",""),("office-hq.png","demo office hq.png","","loc_hq"),("branch-office.png","demo branch office.png","","loc_branch"),("server-room.png","demo server room.png","host_git",""))
SCAN_SOURCE="nmap"
SCAN_LABEL="Demo scan"
SCAN_HOSTS=(("host_vpn","10.0.10.5","vpn-gw.northwind.example","OpenBSD","7.4","02:00:5e:10:0a:05"),("host_mail","10.0.10.24","mail01.northwind.example","Linux","Debian 12","02:00:5e:10:0a:18"),("host_git","10.0.20.7","git01.northwind.example","Linux","Ubuntu 22.04","02:00:5e:10:14:07"),("host_files","10.0.20.15","files01.northwind.example","Windows Server 2019","10.0.17763","02:00:5e:10:14:0f"),("host_db","10.0.20.30","db01.northwind.example","Linux","Rocky 9","02:00:5e:10:14:1e"),("host_printer","10.0.30.40","print-floor2.northwind.example","Embedded","","02:00:5e:10:1e:28"))
SCAN_PORTS=(("10.0.10.5",443,"tcp","https","OpenVPN Access Server","2.12"),("10.0.10.5",1194,"udp","openvpn","OpenVPN","2.6"),("10.0.10.5",22,"tcp","ssh","OpenSSH","9.5"),("10.0.10.24",25,"tcp","smtp","Postfix",""),("10.0.10.24",443,"tcp","https","nginx","1.24"),("10.0.10.24",993,"tcp","imaps","Dovecot",""),("10.0.20.7",22,"tcp","ssh","OpenSSH","8.9"),("10.0.20.7",443,"tcp","https","nginx","1.18"),("10.0.20.7",3000,"tcp","http","Gitea","1.21"),("10.0.20.15",135,"tcp","msrpc","Microsoft Windows RPC",""),("10.0.20.15",139,"tcp","netbios-ssn","",""),("10.0.20.15",445,"tcp","microsoft-ds","Windows Server 2019 SMB",""),("10.0.20.15",3389,"tcp","ms-wbt-server","Microsoft Terminal Services",""),("10.0.20.30",22,"tcp","ssh","OpenSSH","8.7"),("10.0.20.30",5432,"tcp","postgresql","PostgreSQL","15.4"),("10.0.30.40",80,"tcp","http","Embedded web server",""),("10.0.30.40",161,"udp","snmp","SNMPv1 server",""),("10.0.30.40",9100,"tcp","jetdirect","",""))
SCAN_SEGMENTS=(("Server VLAN","10.0.20.0/24",20),("Perimeter","10.0.10.0/24",10))
SCAN_FINDING=("SMB signing not required on 445/tcp","Medium","10.0.20.15")
LIBRARY_FOLDERS=(("office","Office",""),("floor2","Floor 2","office"),("infra","Infrastructure",""))
LIBRARY_LAYERS=(("People and accounts","office",("ROOT","mara","jonas","aiko","lena","mail_mara","mail_jonas","acct_mara","acct_jonas","acct_lena","user_jonas"),False,"identity","2d"),("Floor 2 staff","floor2",("pieter","sam","aiko","loc_branch","phone_desk","host_printer"),False,"","2d"),("Servers and services","infra",("host_git","host_files","host_db"),True,"network","2d"),("Domains to hosts","infra",("ROOT","dom_root","dom_vpn","dom_mail","dom_git","host_vpn","host_mail","host_git","cert"),False,"infrastructure","3d"))
def _future(days):return (date.today()+timedelta(days=days)).isoformat()
def _audit(action,target_id,count):
    try:
        from Cores.Services import security_service as _security
        _security.log_osint_event("osint_review",True,action=action,profile=target_id,kept=count,skipped=0)
    except Exception:pass
def is_demo(row):return isinstance(row,dict) and str(row.get("name") or "").startswith(DEMO_PREFIX)
def find(store):
    for row in getattr(store,"targets",[]) or []:
        if isinstance(row,dict) and row.get("name")==DEMO_NAME and not row.get("archived_at"):return row
    return None
def status(store):
    row=find(store)
    return {"exists":row is not None,"target_id":row["id"] if row else "","name":DEMO_NAME}
def avatar(color,seed=0):
    from PIL import Image,ImageDraw
    size=192
    image=Image.new("RGB",(size,size),color)
    draw=ImageDraw.Draw(image)
    for step in range(size):
        shade=tuple(max(0,min(255,int(channel*(1.18-step/size*0.5)))) for channel in color)
        draw.line([(0,step),(size,step)],fill=shade)
    light=(236,240,246)
    draw.ellipse((62+seed%3*2,40,130+seed%3*2,108),fill=light)
    draw.ellipse((30,116,162,260),fill=light)
    buffer=io.BytesIO()
    image.save(buffer,format="PNG")
    return buffer.getvalue()
def _image_file(name):
    import os
    root=os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    path=os.path.join(root,*IMAGE_FOLDER,name)
    try:
        if os.path.isfile(path) and 0<os.path.getsize(path)<=10*1024*1024:
            with open(path,"rb") as handle:return handle.read()
    except OSError:pass
    return None
def _attach(store,target_id,raw,name,ref=""):
    try:return _studio.image_attach(store,target_id,raw,name,ref)
    except ValueError:return None
def _photos(store,target_id,refs):
    made=0
    for position,(key,name,_title,_department,color) in enumerate(PEOPLE):
        if key not in refs:continue
        raw=_image_file("person-"+str(position+1)+".png")
        if raw is None and key in AVATARS:raw=avatar(color,AVATARS.index(key))
        if raw is not None and _attach(store,target_id,raw,"demo "+name.split()[0].lower()+" photo.png",refs[key]):made+=1
    for file_name,title,owner,place in EXTRA_IMAGES:
        raw=_image_file(file_name)
        if raw is None or (owner and owner not in refs):continue
        answer=_attach(store,target_id,raw,title,refs.get(owner,""))
        if not answer:continue
        made+=1
        image_ref=(answer.get("entity") or {}).get("ref")
        if image_ref:refs["image_"+file_name.split(".")[0]]=image_ref
        if place and place in refs and image_ref:
            try:_actions.link_add(store,target_id,image_ref,refs[place],"located_at","high","Fictional demo picture of this place.")
            except ValueError:pass
    return made
def _scan(store,target_id,refs):
    from Cores.Services.profiles import ingest as _ingest
    from Cores.Services.osint import view as _view
    hosts=[{"match":{"ipv4_addresses":address},"fields":dict({"host_name":address,"ipv4_addresses":[address],"hostnames":[name],"operating_system":system,"mac_addresses":[mac],"host_status":"Up"},**({"os_version":version} if version else {}))} for _key,address,name,system,version,mac in SCAN_HOSTS]
    segments=[{"match":{"segment_name":name},"fields":{"segment_name":name,"ipv4_cidrs":[cidr],"vlan_id":vlan}} for name,cidr,vlan in SCAN_SEGMENTS]
    ports=[{"port":port,"protocol":protocol,"status":"open","service":service,"product":product,"version":version,"host_address":address,"host_match":{"ipv4_addresses":address}} for address,port,protocol,service,product,version in SCAN_PORTS]
    _ingest.commit(store,target_id,{"source":SCAN_SOURCE,"format":"demo","label":SCAN_LABEL,"records":{"hosts":hosts,"segments":segments},"ports":ports})
    projection=_view.project(store.get_target(target_id),store.profile_id)
    by_label={entity["label"]:ref for ref,entity in projection.entities.items() if entity["type"]=="host" and ref.startswith("rec:hosts:")}
    for key,address,_name,_system,_version,_mac in SCAN_HOSTS:
        if address in by_label:refs[key]=by_label[address]
    title,severity,address=SCAN_FINDING
    if address in by_label:
        try:_ingest.commit(store,target_id,{"source":"manual","format":"demo","label":SCAN_LABEL,"records":{"findings":[{"match":{"title":title},"fields":{"title":title,"severity":severity,"affected_hosts":[by_label[address].rsplit(":",1)[-1]]}}]}})
        except ValueError:pass
    return len(ports)
def _library_demo(store,target_id,refs):
    from Cores.Services.osint import library as _library
    from Cores.Services.osint import sources as _sources
    workspace_id=store.profile_id
    folders={"":""};layers=0
    for key,name,parent in LIBRARY_FOLDERS:folders[key]=_library.folder_save(workspace_id,target_id,"",name,folders.get(parent,""),"demo")["folder"]["uid"]
    _library.set_show_scan_data(workspace_id,target_id,True)
    _sources.forget_cache()
    found=_sources.catalog(store,target_id,True)
    for name,folder,keys,with_ports,category,view_mode in LIBRARY_LAYERS:
        items=[refs[key] for key in keys if key in refs and refs[key] in found.nodes]
        if with_ports:items+=[edge["to"] for edge in found.edges if edge["relation"]=="runs_service" and edge["from"] in items]
        if not items:continue
        _library.layer_save(store,target_id,{"name":name,"folder_uid":folders.get(folder,""),"items":list(dict.fromkeys(items)),"category":category,"view_mode":view_mode},"demo")
        layers+=1
    return len(folders)-1,layers
def _project(workspace_id):
    from Cores.Services.projects import store as _projects
    for project in _projects.list_projects(False,False):
        if project.get("name")==DEMO_PROJECT:return project
    return _projects.create({"name":DEMO_PROJECT,"client":"Northwind Labs (fictional)","end_date":_future(365)})
def create(store):
    _model.require_unlocked()
    if find(store) is not None:raise ValueError("The demo profile already exists. Remove it first to load it again.")
    ok,message,row=store.create_profile_target(DEMO_NAME,"organization")
    if not ok:raise ValueError(str(message or "The demo profile could not be created."))
    target_id=row["id"];workspace_id=store.profile_id
    try:
        project=_project(workspace_id)
        _policy.authorize(workspace_id,target_id,project["uid"],DEMO_REFERENCE,_future(180),"operator")
        refs={"ROOT":_actions._known_refs(store,target_id)[1].root}
        made=0
        for key,name,title,department,_color in PEOPLE:
            answer=_studio.node_create(store,target_id,"person",name,{"job_title":title} if department else None)
            if answer.get("entity"):
                refs[key]=answer["entity"]["ref"];made+=1
        for key,type_name,value,fields in NODES:
            answer=_studio.node_create(store,target_id,type_name,value,fields,None,None,"ai" if key=="note" else "operator")
            if answer.get("entity"):
                refs[key]=answer["entity"]["ref"];made+=1
        port_count=_scan(store,target_id,refs)
        made+=_photos(store,target_id,refs)
        from Cores.Services.osint import view as _view
        known={frozenset((link["from"],link["to"])) for link in _view.project(store.get_target(target_id),workspace_id).links}
        linked=0
        staff=[(key,"ROOT","works_for","low" if key=="sam" else "high","Contract mentioned in a public post, not confirmed." if key=="sam" else "Listed as staff on the fictional team page.") for key,_name,_title,_department,_color in PEOPLE]
        for by,rows in (("operator",tuple(staff)+LINKS),("ai",AI_LINKS)):
            for source,target,relation,confidence,note in rows:
                if source not in refs or target not in refs or frozenset((refs[source],refs[target])) in known:continue
                _actions.link_add(store,target_id,refs[source],refs[target],relation,confidence,note,by);linked+=1
        held=_held.add_many(workspace_id,target_id,[{"reason":reason,"kind":kind,"type":type_name,"label":label,"detail":detail,"batch":{"fields":{},"records":{}}} for reason,kind,type_name,label,detail in HELD],"manual","")
        folder_count,layer_count=_library_demo(store,target_id,refs)
    except Exception:
        _remove_row(store,store.get_target(target_id))
        raise
    _audit("add",target_id,made)
    return {"ok":True,"target_id":target_id,"name":DEMO_NAME,"entities":made,"links":linked,"held":int(held.get("held",0)),"ports":port_count,"folders":folder_count,"layers":layer_count,"note":DEMO_NOTE}
def _remove_row(store,row):
    from Cores.Services.osint import erase as _erase
    if row is None:return False
    target_id=row["id"]
    try:_erase.erase(store,target_id,row.get("name"))
    except ValueError:pass
    ok,_message=store.delete_target(target_id)[:2]
    try:
        from Cores.Services.osint import library as _library
        from Cores.Services.osint import sources as _sources
        _library.delete_target(store.profile_id,target_id)
        _sources.forget_cache()
    except Exception:pass
    return bool(ok)
def remove(store):
    _model.require_unlocked()
    row=find(store)
    if row is None or not is_demo(row):return {"ok":True,"removed":False}
    target_id=row["id"]
    removed=_remove_row(store,row)
    try:
        from Cores.Services.projects import store as _projects
        for project in _projects.list_projects(False,False):
            if project.get("name")==DEMO_PROJECT:_projects.delete(project["id"])
    except Exception:pass
    _audit("remove",target_id,1)
    return {"ok":True,"removed":removed,"target_id":target_id}
