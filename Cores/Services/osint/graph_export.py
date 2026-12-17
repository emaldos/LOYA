import base64,html,json,math,os,re,shutil,tempfile
from datetime import datetime
from Cores.Services.osint import actions as _actions
from Cores.Services.osint import images as _images
from Cores.Services.osint import layers as _layers
from Cores.Services.osint import merged as _merged
from Cores.Services.osint import model as _model
from Cores.Services.osint import view as _view
ROOT=os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
NODES_MAX=2000
PHOTOS_MAX=240
POSITIONS_MAX=5000
COORDINATE_MAX=1000000
PILL_EDGES=80
OPTION_KEYS=("include_photos","unmask","positions","theme")
THEMES=("dark","light")
SCRIPTS=(("UI","js","components","osint-graph-core.js"),("UI","js","components","osint-graph-layers-core.js"),("UI","js","components","osint-graph-planes.js"),("UI","export","osint_graph_viewer.js"))
STYLES=(("UI","css","pages","osint_planes.css"),("UI","export","osint_graph_viewer.css"))
PRINT_STYLE=("UI","export","osint_graph_print.css")
FONTS=(("LoyaSans","400","LoyaSans-Regular.ttf"),("LoyaSans","700","LoyaSans-Bold.ttf"),("LoyaMono","400","LoyaMono-Regular.ttf"))
CSP="default-src 'none'; img-src data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'; font-src data:"
LAYER_COLORS={"identity":"#0e8fb3","infrastructure":"#2f9e58","organisation":"#8a5cd6","location":"#c98a16","evidence":"#d24a5f","network":"#2f6fd6","other":"#7b8794"}
TYPE_COLORS={"organization":"#7c5cd6","target":"#7c5cd6","person":"#2f9e58","email":"#1492a8","account":"#3f7fd6","username":"#18a3a3","phone":"#4aa83a","domain":"#b98a12","host":"#3567c9","service":"#6f86b3","segment":"#9a62b8","asn":"#a070b0","certificate":"#b39a2a","document":"#6b7480","image":"#b05fb0","breach":"#d23b3b","credential":"#c9861a","finding":"#cf4a3a","text":"#6b7480","other":"#7b8794"}
TYPE_ICONS={"target":"scope"}
TYPE_LABELS={"organization":"Organization","target":"Target","person":"Person","email":"Email","account":"Account","username":"Username","phone":"Phone","domain":"Domain","host":"Host","service":"Service","segment":"Segment","asn":"ASN","certificate":"Certificate","document":"Document","image":"Image","breach":"Breach","credential":"Credential","finding":"Finding","text":"Text","other":"Other"}
PRINT_UNAVAILABLE="The PDF needs the print engine of the app, which is not available here. Export as HTML instead."
def _read(parts):
    with open(os.path.join(ROOT,*parts),"r",encoding="utf-8") as handle:return handle.read()
def clean_options(options):
    options=options if isinstance(options,dict) else {}
    unknown=[key for key in options if key not in OPTION_KEYS]
    if unknown:raise ValueError("Unknown export option "+_model.text(unknown[0],40)+".")
    theme=_model.text(options.get("theme"),10).lower() or "dark"
    if theme not in THEMES:raise ValueError("Choose the dark or the light theme.")
    return {"include_photos":options.get("include_photos") is True,"unmask":options.get("unmask") is True,"positions":clean_positions(options.get("positions")),"theme":theme}
def clean_positions(raw):
    out={}
    if not isinstance(raw,dict):return out
    for ref,point in raw.items():
        if len(out)>=POSITIONS_MAX:break
        if not isinstance(ref,str) or len(ref)>200 or not isinstance(point,(list,tuple)) or len(point)!=2:continue
        if any(isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or abs(value)>COORDINATE_MAX for value in point):continue
        out[ref]=[round(float(point[0]),1),round(float(point[1]),1)]
    return out
def fallback_positions(nodes,root):
    groups={}
    for node in nodes:groups.setdefault("" if node["id"]==root else node["type"],[]).append(node["id"])
    names=sorted(groups)
    limit=max(3,math.ceil(math.sqrt(len(nodes)*1.9)))
    out={};column=0;top=0.0;tall=0
    for name in names:
        members=groups[name]
        columns=min(3,len(members));rows=math.ceil(len(members)/columns)
        if column and column+columns>limit:
            column=0;top+=tall*92.0+70.0;tall=0
        for index,ref in enumerate(members):out[ref]=[round((column+index%columns)*160.0,1),round(top+(index//columns)*92.0,1)]
        column+=columns+0.5;tall=max(tall,rows)
    return out
def build(store,target_id,options=None):
    from Cores.Services import osint_ai as _osint_ai
    clean=clean_options(options)
    row=_actions.row_of(store,target_id)
    workspace_id=store.profile_id
    found=_merged.target_graph(workspace_id,row,{"reveal":clean["unmask"],"max_nodes":NODES_MAX},True)
    projection=_view.project(row,workspace_id)
    masker=None if clean["unmask"] else _osint_ai.masker_for(row,"never")
    scrub=(lambda value:masker.text(str(value or ""))) if masker else (lambda value:str(value or ""))
    known={node["id"] for node in found["nodes"]}
    personal={node["id"] for node in found["nodes"] if node.get("personal")}
    near=set()
    degree={}
    for edge in found["edges"]:
        degree[edge["from"]]=degree.get(edge["from"],0)+1;degree[edge["to"]]=degree.get(edge["to"],0)+1
        if edge["from"] in personal:near.add(edge["to"])
        if edge["to"] in personal:near.add(edge["from"])
    positions=fallback_positions(found["nodes"],found["root"])
    positions.update({ref:point for ref,point in clean["positions"].items() if ref in known})
    short={};nodes=[];photos=0;placed={}
    for index,node in enumerate(found["nodes"]):
        ref=node["id"];name="n"+str(index+1);short[ref]=name
        entity=projection.entities.get(ref)
        detail=node.get("detail") if isinstance(node.get("detail"),dict) else {}
        sub=str(node.get("handle") or "") or (_view.key_field(entity,not clean["unmask"]) if entity else str(detail.get("sub") or ""))
        if ref in personal and not clean["unmask"] and node.get("handle"):sub=_view.mask_text(node["handle"])
        photo=""
        if clean["include_photos"] and node.get("thumbnail") and photos<PHOTOS_MAX and (clean["unmask"] or (ref not in personal and ref not in near)):
            photo=_images.thumbnail(workspace_id,ref,target_id).get("data_uri") or ""
            if photo:photos+=1
        label=str(node.get("label") or "")
        item={"id":name,"type":node["type"],"text":label if node.get("masked") or clean["unmask"] else scrub(label),"sub":scrub(sub)[:120],"degree":degree.get(ref,0),"review":bool(node.get("review")),"root":ref==found["root"],"suggested":"ai" in (node.get("sources") or [])}
        if isinstance(node.get("completeness"),(int,float)) and not isinstance(node.get("completeness"),bool):item["completeness"]=int(node["completeness"])
        if photo:item["photo"]=photo
        nodes.append(item)
        placed[name]=positions.get(ref,[0.0,0.0])
    edges=[]
    for index,edge in enumerate(found["edges"]):
        if edge["from"] not in short or edge["to"] not in short:continue
        category=edge.get("category") or _layers.category(edge.get("relation"))
        suggested=bool(edge.get("suggested") or edge.get("created_by")=="ai")
        edges.append({"id":"e"+str(index+1),"source":short[edge["from"]],"target":short[edge["to"]],"relation":str(edge.get("relation") or ""),"label":str(edge.get("label") or edge.get("relation") or ""),"category":category,"origin":str(edge.get("origin") or "stored"),"confidence":str(edge.get("confidence") or "unrated"),"note":scrub(edge.get("note"))[:2000],"suggested":suggested})
    name=str(row.get("name") or "Profile")
    return {"title":name,"generated":datetime.now().strftime("%Y-%m-%d %H:%M"),"masked":not clean["unmask"],"photos":photos,"theme":clean["theme"],"truncated":bool(found.get("truncated")),"nodes":nodes,"edges":edges,"positions":placed,"layers":_layers.counts(edges),"layer_colors":dict(LAYER_COLORS)}
def font_css():
    parts=[]
    for family,weight,name in FONTS:
        path=os.path.join(ROOT,"Assets","fonts",name)
        if not os.path.isfile(path):continue
        with open(path,"rb") as handle:encoded=base64.b64encode(handle.read()).decode("ascii")
        parts.append("@font-face{font-family:\""+family+"\";font-weight:"+weight+";font-style:normal;src:url(data:font/ttf;base64,"+encoded+") format(\"truetype\")}")
    return "\n".join(parts)
def _json(data):return json.dumps(data,ensure_ascii=False,separators=(",",":")).replace("<","\\u003c").replace(">","\\u003e").replace("&","\\u0026").replace("\u2028","\\u2028").replace("\u2029","\\u2029")
def html_document(data):
    scripts=";\n".join(_read(parts).rstrip() for parts in SCRIPTS).replace("</script","<\\/script")
    styles=font_css()+"\n"+"\n".join(_read(parts) for parts in STYLES)
    title=html.escape(data["title"]+" - OSINT graph")
    return "<!DOCTYPE html>\n<html lang=\"en\" data-theme=\""+data["theme"]+"\">\n<head>\n<meta charset=\"utf-8\">\n<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">\n<meta http-equiv=\"Content-Security-Policy\" content=\""+CSP+"\">\n<meta name=\"generator\" content=\"LOYA NG\">\n<title>"+title+"</title>\n<style>\n"+styles.replace("</style","<\\/style")+"\n</style>\n</head>\n<body>\n<div id=\"app\"></div>\n<script type=\"application/json\" id=\"loya-osint-data\">"+_json(data)+"</script>\n<script>\n"+scripts+"\n</script>\n</body>\n</html>\n"
def _icon(type_name):
    name=TYPE_ICONS.get(type_name,type_name)
    path=os.path.join(ROOT,"Assets","icons","osint",name+".svg")
    if not re.match(r"^[a-z-]{1,40}\Z",name) or not os.path.isfile(path):path=os.path.join(ROOT,"Assets","icons","osint","other.svg")
    with open(path,"r",encoding="utf-8") as handle:text=handle.read()
    inner=re.sub(r"^<svg[^>]*>|</svg>\s*$","",text.strip())
    return "" if re.search(r"script|href|<image|foreignObject|on[a-z]+=",inner,re.I) else inner
def _fit(text,limit):
    text=str(text or "")
    return text if len(text)<=limit else text[:limit-1].rstrip()+"\u2026"
def svg(data,layer="",width=1040,height=640):
    edges=[edge for edge in data["edges"] if not layer or edge["category"]==layer]
    touched={edge["source"] for edge in edges}|{edge["target"] for edge in edges}
    nodes=[node for node in data["nodes"] if not layer or node["id"] in touched]
    if not nodes:return ""
    points=[data["positions"][node["id"]] for node in nodes]
    left=min(point[0] for point in points);right=max(point[0] for point in points);top=min(point[1] for point in points);bottom=max(point[1] for point in points)
    pad=70
    scale=min((width-pad*2)/max(1.0,right-left),(height-pad*2)/max(1.0,bottom-top),1.6)
    def at(name):
        point=data["positions"][name]
        return (width/2+(point[0]-(left+right)/2)*scale,height/2+(point[1]-(top+bottom)/2)*scale)
    out=["<svg xmlns=\"http://www.w3.org/2000/svg\" class=\"graph\" viewBox=\"0 0 "+str(width)+" "+str(height)+"\" role=\"img\" aria-label=\""+html.escape((_layers.CATEGORY_LABELS.get(layer,"All layers"))+" of "+data["title"],quote=True)+"\">"]
    pills=[]
    for edge in edges:
        start=at(edge["source"]);end=at(edge["target"])
        dx=end[0]-start[0];dy=end[1]-start[1];length=math.hypot(dx,dy) or 1.0
        push=(1 if edge["source"]<edge["target"] else -1)*min(40.0,length*0.14)
        control=((start[0]+end[0])/2-dy/length*push,(start[1]+end[1])/2+dx/length*push)
        color=LAYER_COLORS.get(edge["category"],LAYER_COLORS["other"])
        dashed=edge["origin"]=="derived" or edge["suggested"] or edge["confidence"]=="low"
        out.append("<path d=\"M%.1f %.1fQ%.1f %.1f %.1f %.1f\" fill=\"none\" stroke=\"%s\" stroke-width=\"1.3\" stroke-opacity=\"0.75\"%s/>"%(start[0],start[1],control[0],control[1],end[0],end[1],color," stroke-dasharray=\"5 4\"" if dashed else ""))
        if len(edges)<=PILL_EDGES and length>70:
            label=_fit(edge["label"],22);wide=len(label)*5.2+12
            middle=(start[0]*0.25+control[0]*0.5+end[0]*0.25,start[1]*0.25+control[1]*0.5+end[1]*0.25)
            pills.append("<g transform=\"translate(%.1f %.1f)\"><rect x=\"%.1f\" y=\"-7\" width=\"%.1f\" height=\"14\" rx=\"7\" fill=\"#ffffff\" stroke=\"%s\" stroke-width=\"0.8\"/><text y=\"3\" text-anchor=\"middle\" class=\"pill\">%s</text></g>"%(middle[0],middle[1],-wide/2,wide,color,html.escape(label)))
    out.extend(pills)
    for index,node in enumerate(nodes):
        x,y=at(node["id"])
        color=TYPE_COLORS.get(node["type"],TYPE_COLORS["other"])
        size=(17 if node["root"] else 11)+min(5.0,math.sqrt(max(0,node["degree"]))*1.1)
        out.append("<g transform=\"translate(%.1f %.1f)\">"%(x,y))
        out.append("<circle r=\"%.1f\" fill=\"%s\" fill-opacity=\"0.10\"/><circle r=\"%.1f\" fill=\"#ffffff\" stroke=\"%s\" stroke-width=\"1.6\"%s/>"%(size+6,color,size,color," stroke-dasharray=\"3 3\"" if node["review"] or node["suggested"] else ""))
        if node.get("photo"):
            clip="c"+(layer or "all")+str(index)
            out.append("<clipPath id=\"%s\"><circle r=\"%.1f\"/></clipPath><image href=\"%s\" x=\"%.1f\" y=\"%.1f\" width=\"%.1f\" height=\"%.1f\" preserveAspectRatio=\"xMidYMid slice\" clip-path=\"url(#%s)\"/>"%(clip,size-1.5,html.escape(node["photo"],quote=True),-(size-1.5),-(size-1.5),(size-1.5)*2,(size-1.5)*2,clip))
        else:
            side=size*1.1
            out.append("<g transform=\"translate(%.1f %.1f) scale(%.3f)\" fill=\"none\" stroke=\"%s\" stroke-width=\"2\" stroke-linecap=\"round\" stroke-linejoin=\"round\">%s</g>"%(-side/2,-side/2,side/24,color,_icon(node["type"])))
        out.append("<text y=\"%.1f\" text-anchor=\"middle\" class=\"name\">%s</text>"%(size+13,html.escape(_fit(node["text"],26))))
        if node["sub"] and len(nodes)<=120:out.append("<text y=\"%.1f\" text-anchor=\"middle\" class=\"sub\">%s</text>"%(size+24,html.escape(_fit(node["sub"],30))))
        out.append("</g>")
    out.append("</svg>")
    return "".join(out)
def print_document(data):
    escape=html.escape
    names={node["id"]:node["text"] for node in data["nodes"]}
    legend="".join("<span class=\"key\"><i class=\"dot-"+layer["id"]+"\"></i>"+escape(layer["label"])+" "+str(layer["count"])+"</span>" for layer in data["layers"])
    head="<header><h1>"+escape(data["title"])+"</h1><p>OSINT graph, "+escape(data["generated"])+". "+("Personal data is masked." if data["masked"] else "Personal data is shown in full: handle with care.")+" "+str(len(data["nodes"]))+" nodes, "+str(len(data["edges"]))+" links.</p></header>"
    pages=["<section class=\"page\">"+head+"<div class=\"legend\">"+legend+"</div>"+svg(data)+"</section>"]
    for layer in data["layers"]:
        pages.append("<section class=\"page\"><header><h2><i class=\"dot-"+layer["id"]+"\"></i>"+escape(layer["label"])+" layer</h2><p>"+escape(layer["hint"])+". "+str(layer["count"])+" links.</p></header>"+svg(data,layer["id"])+"</section>")
    rows="".join("<tr><td>"+escape(TYPE_LABELS.get(node["type"],node["type"]))+"</td><td>"+escape(node["text"])+"</td><td>"+escape(node["sub"])+"</td><td>"+(str(node["completeness"])+"%" if "completeness" in node else "")+"</td><td>"+str(node["degree"])+"</td></tr>" for node in data["nodes"])
    links="".join("<tr><td>"+escape(names.get(edge["source"],""))+"</td><td>"+escape(edge["label"])+"</td><td>"+escape(names.get(edge["target"],""))+"</td><td>"+escape(_layers.CATEGORY_LABELS.get(edge["category"],"Other"))+("<br><em>AI suggested</em>" if edge["suggested"] else "")+"</td><td>"+escape(edge["note"])+"</td></tr>" for edge in data["edges"])
    pages.append("<section class=\"page tables\"><h2>Nodes</h2><table><thead><tr><th>Type</th><th>Name</th><th>Detail</th><th>Complete</th><th>Links</th></tr></thead><tbody>"+rows+"</tbody></table><h2>Links</h2><table><thead><tr><th>From</th><th>Relation</th><th>To</th><th>Layer</th><th>Explanation</th></tr></thead><tbody>"+links+"</tbody></table></section>")
    return "<!DOCTYPE html>\n<html lang=\"en\">\n<head>\n<meta charset=\"utf-8\">\n<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; img-src data:; style-src 'unsafe-inline'; font-src data:\">\n<title>"+escape(data["title"]+" - OSINT graph")+"</title>\n<style>\n"+font_css()+"\n"+_read(PRINT_STYLE)+"\n</style>\n</head>\n<body>\n"+"\n".join(pages)+"\n</body>\n</html>\n"
def _audit(data,kind):
    try:
        from Cores.Services import security_service as _security
        _security.log_osint_event("osint_export",True,mode="masked" if data["masked"] else "full",format=kind,kind="view",values=len(data["nodes"]))
    except Exception:pass
def _write(path,raw):
    from Cores import crypto_store as _crypto_store
    with _crypto_store.atomic_write(path) as handle:handle.write(raw)
def default_name(row,data,extension):
    safe="".join(char if char.isalnum() or char in "-_" else "_" for char in _model.text(row.get("name"),60)) or "profile"
    return "osint_graph_"+safe+("_masked" if data["masked"] else "_full")+"."+extension
def export_html(store,target_id,path,options=None):
    _model.require_unlocked()
    data=build(store,target_id,options)
    _write(path,html_document(data).encode("utf-8"))
    _audit(data,"html")
    return {"ok":True,"path":path,"nodes":len(data["nodes"]),"links":len(data["edges"]),"masked":data["masked"],"photos":data["photos"]}
def export_pdf(store,target_id,path,options=None):
    from Cores.Services import report_pdf_native as _native
    _model.require_unlocked()
    data=build(store,target_id,dict(options or {},theme="light"))
    engine=_native.engine()
    if not engine:raise ValueError(PRINT_UNAVAILABLE)
    folder=tempfile.mkdtemp(prefix="loya_osint_")
    try:
        try:os.chmod(folder,0o700)
        except OSError:pass
        job={"html":print_document(data),"pdf":os.path.join(folder,"graph.pdf"),"paper":(297.0,210.0),"margins":(10,10,10,10)}
        if engine=="chromium":
            job["file"]=os.path.join(folder,"graph.html")
            with open(job["file"],"w",encoding="utf-8",newline="\n") as handle:handle.write(job["html"])
        try:_native.print_jobs([job])
        except _native.NativeUnavailable:raise ValueError(PRINT_UNAVAILABLE) from None
        if not os.path.isfile(job["pdf"]) or os.path.getsize(job["pdf"])<100:raise ValueError("The PDF could not be made.")
        with open(job["pdf"],"rb") as handle:_write(path,handle.read())
    finally:shutil.rmtree(folder,ignore_errors=True)
    _audit(data,"pdf")
    return {"ok":True,"path":path,"nodes":len(data["nodes"]),"links":len(data["edges"]),"masked":data["masked"],"photos":data["photos"]}
