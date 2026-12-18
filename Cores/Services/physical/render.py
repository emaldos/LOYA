import html,math
from Cores.Services.physical import kinds as _kinds
from Cores.Services.physical import model as _model
KIND_TONES={"room":"blue","zone":"green","device":"teal","camera":"red","furniture":"grey","entry":"amber","pin":"violet","label":"grey","note":"amber","wall":"accent","door":"amber","window":"teal","measure":"grey"}
ZONE_TONES={"public":"green","staff":"blue","restricted":"amber","secure":"red"}
PRINT_COLORS={"accent":"#2563eb","blue":"#1d4ed8","green":"#15803d","amber":"#b45309","red":"#b91c1c","violet":"#7e22ce","teal":"#0f766e","grey":"#4b5563"}
LAYERS={"zone":0,"room":1,"measure":2,"window":3,"door":3,"wall":4,"furniture":5,"entry":5,"device":6,"camera":7,"label":8,"note":8,"pin":9}
def tone(item):
    data=item.get("data") or {}
    if data.get("color") in _kinds.COLORS:return data["color"]
    if item["kind"]=="zone":return ZONE_TONES.get(data.get("type",""),"green")
    return KIND_TONES.get(item["kind"],"accent")
def color(item):
    found=(item.get("data") or {}).get("color","")
    if _model.COLOR_RX.match(found):return found
    return PRINT_COLORS[tone(item)]
def escape(value):return html.escape(str(value if value is not None else ""),quote=True)
def _number(value):return ("%.3f"%float(value)).rstrip("0").rstrip(".")
def corners(item):
    center_x=item["x"]+item["w"]/2;center_y=item["y"]+item["h"]/2;angle=math.radians(item.get("rotation") or 0)
    out=[]
    for dx,dy in ((-item["w"]/2,-item["h"]/2),(item["w"]/2,-item["h"]/2),(item["w"]/2,item["h"]/2),(-item["w"]/2,item["h"]/2)):out.append((center_x+dx*math.cos(angle)-dy*math.sin(angle),center_y+dx*math.sin(angle)+dy*math.cos(angle)))
    return out
def cone(item):
    data=item.get("data") or {}
    reach=float(data.get("range") or _model.RANGE_DEFAULT);view=min(360.0,float(data.get("fov") or _model.FOV_DEFAULT))
    steps=max(6,int(round(view/8)));start=float(item.get("rotation") or 0)-view/2
    out=[] if view>=360 else [(item["x"],item["y"])]
    for step in range(steps+1):
        angle=math.radians(start+view*step/steps)
        out.append((item["x"]+math.cos(angle)*reach,item["y"]+math.sin(angle)*reach))
    return out
def _points(found):return " ".join(_number(x)+","+_number(y) for x,y in found)
def _text(x,y,value,size=0.34,fill="#12172a",weight="600"):
    if not value:return ""
    return '<text x="'+_number(x)+'" y="'+_number(y)+'" font-size="'+_number(size)+'" font-weight="'+weight+'" fill="'+fill+'" text-anchor="middle" dominant-baseline="central" font-family="Loya Sans,Segoe UI,Arial,sans-serif">'+escape(str(value)[:28])+"</text>"
def initials(value):
    words=str(value or "").split()
    return ((words[0][:1]+words[1][:1]) if len(words)>1 else str(value or "")[:2]).upper()
def item_svg(item,title=""):
    kind=item["kind"];shape=_kinds.shape(kind);data=item.get("data") or {};paint=color(item)
    dash=' stroke-dasharray="0.16 0.12"' if item.get("source")=="ai" else ""
    name=data.get("name","")
    if shape=="box":
        area=kind in ("room","zone")
        out='<polygon points="'+_points(corners(item))+'" fill="'+paint+'" fill-opacity="'+("0.1" if area else "0.45")+'" stroke="'+paint+'" stroke-width="0.05"'+(' stroke-dasharray="0.3 0.2"' if kind=="zone" else dash)+"/>"
        if kind=="zone":return out+_text(item["x"]+item["w"]/2,item["y"]+0.45,name or _kinds.label(kind,data.get("type","")),0.3,paint,"700")
        if area:return out+_text(item["x"]+item["w"]/2,item["y"]+item["h"]/2,name or _kinds.label(kind),0.36)
        return out+_text(item["x"]+item["w"]/2,item["y"]+item["h"]+0.28,name,0.26,"#4f596a","400")
    if shape=="line":
        line='x1="'+_number(item["x"])+'" y1="'+_number(item["y"])+'" x2="'+_number(item["u"])+'" y2="'+_number(item["v"])+'"'
        if kind=="wall":return "<line "+line+' stroke="#1e3a8a" stroke-linecap="round" stroke-width="'+_number(item["w"] or 0.2)+'"'+dash+"/>"
        if kind=="measure":return "<line "+line+' stroke="#4f596a" stroke-width="0.04" stroke-dasharray="0.2 0.14"/>'+_text((item["x"]+item["u"])/2,(item["y"]+item["v"])/2-0.3,("%.2f m"%math.hypot(item["u"]-item["x"],item["v"]-item["y"])),0.28,"#4f596a","400")
        return "<line "+line+' stroke="'+("#b45309" if kind=="door" else "#0f766e")+'" stroke-width="0.16"'+(' stroke-dasharray="0.25 0.12"' if kind=="window" else "")+"/>"
    if kind=="camera":return '<polygon clip-path="url(#floorClip)" points="'+_points(cone(item))+'" fill="'+paint+'" fill-opacity="0.08" stroke="'+paint+'" stroke-width="0.03" stroke-dasharray="0.18 0.1"/><circle cx="'+_number(item["x"])+'" cy="'+_number(item["y"])+'" r="0.2" fill="'+paint+'"/>'+_text(item["x"],item["y"]+0.5,name,0.26,"#4f596a","400")
    if kind=="pin":
        shown=title or name
        return '<circle cx="'+_number(item["x"])+'" cy="'+_number(item["y"])+'" r="0.38" fill="#ffffff" stroke="'+paint+'" stroke-width="0.07"'+dash+"/>"+_text(item["x"],item["y"],initials(shown),0.3,paint,"700")+_text(item["x"],item["y"]+0.62,shown,0.26,"#4f596a","400")
    marker='<rect x="'+_number(item["x"]-0.22)+'" y="'+_number(item["y"]-0.22)+'" width="0.44" height="0.44" rx="0.08" fill="'+paint+'" fill-opacity="0.5"/>' if kind=="note" else ""
    return marker+_text(item["x"],item["y"]+(0.5 if kind=="note" else 0),name,0.34)
def outline(floor):
    found=_model.outline_of(floor)
    if len(found)>=3:return [(float(point[0]),float(point[1])) for point in found]
    width=float(floor["width_m"]);depth=float(floor["depth_m"])
    return [(0.0,0.0),(width,0.0),(width,depth),(0.0,depth)]
def floor_svg(floor,entries):
    width=float(floor["width_m"]);depth=float(floor["depth_m"])
    shape=_points(outline(floor))
    parts=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="-0.5 -0.5 '+_number(width+1)+" "+_number(depth+1)+'" role="img" aria-label="'+escape(floor["name"])+'">','<defs><clipPath id="floorClip"><polygon points="'+shape+'"/></clipPath></defs>','<polygon points="'+shape+'" fill="#f7f9fc" stroke="#9fb3c8" stroke-width="0.06"/>','<g clip-path="url(#floorClip)">']
    step=1 if max(width,depth)<=60 else 5
    for position in range(step,int(math.ceil(width)),step):parts.append('<line x1="'+str(position)+'" y1="0" x2="'+str(position)+'" y2="'+_number(depth)+'" stroke="#dde4ee" stroke-width="0.02"/>')
    for position in range(step,int(math.ceil(depth)),step):parts.append('<line x1="0" y1="'+str(position)+'" x2="'+_number(width)+'" y2="'+str(position)+'" stroke="#dde4ee" stroke-width="0.02"/>')
    parts.append("</g>")
    for entry in sorted(entries,key=lambda found:LAYERS.get(found["item"]["kind"],5)):parts.append(item_svg(entry["item"],(entry.get("card") or {}).get("title","")))
    parts.append("</svg>")
    return "".join(parts)
def legend(entries):
    seen={}
    for entry in entries:
        item=entry["item"]
        label=_kinds.label(item["kind"],(item.get("data") or {}).get("type",""))
        if label not in seen:seen[label]=color(item)
    return list(seen.items())
