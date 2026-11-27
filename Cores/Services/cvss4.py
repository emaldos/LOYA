import json,math,os,re,threading
PREFIX="CVSS:4.0"
BASE_METRICS=("AV","AC","AT","PR","UI","VC","VI","VA","SC","SI","SA")
METRIC_VALUES=(("AV",("N","A","L","P")),("AC",("L","H")),("AT",("N","P")),("PR",("N","L","H")),("UI",("N","P","A")),("VC",("H","L","N")),("VI",("H","L","N")),("VA",("H","L","N")),("SC",("H","L","N")),("SI",("H","L","N")),("SA",("H","L","N")),
    ("E",("X","A","P","U")),("CR",("X","H","M","L")),("IR",("X","H","M","L")),("AR",("X","H","M","L")),("MAV",("X","N","A","L","P")),("MAC",("X","L","H")),("MAT",("X","N","P")),("MPR",("X","N","L","H")),("MUI",("X","N","P","A")),
    ("MVC",("X","H","L","N")),("MVI",("X","H","L","N")),("MVA",("X","H","L","N")),("MSC",("X","H","L","N")),("MSI",("X","S","H","L","N")),("MSA",("X","S","H","L","N")),
    ("S",("X","N","P")),("AU",("X","N","Y")),("R",("X","A","U","I")),("V",("X","D","C")),("RE",("X","L","M","H")),("U",("X","Clear","Green","Amber","Red")))
METRIC_ORDER=tuple(k for k,_ in METRIC_VALUES)
_ALLOWED=dict(METRIC_VALUES)
_POSITION={k:i for i,k in enumerate(METRIC_ORDER)}
_LEVELS={"AV":{"N":0.0,"A":0.1,"L":0.2,"P":0.3},"PR":{"N":0.0,"L":0.1,"H":0.2},"UI":{"N":0.0,"P":0.1,"A":0.2},"AC":{"L":0.0,"H":0.1},"AT":{"N":0.0,"P":0.1},
    "VC":{"H":0.0,"L":0.1,"N":0.2},"VI":{"H":0.0,"L":0.1,"N":0.2},"VA":{"H":0.0,"L":0.1,"N":0.2},"SC":{"H":0.1,"L":0.2,"N":0.3},"SI":{"S":0.0,"H":0.1,"L":0.2,"N":0.3},"SA":{"S":0.0,"H":0.1,"L":0.2,"N":0.3},
    "CR":{"H":0.0,"M":0.1,"L":0.2},"IR":{"H":0.0,"M":0.1,"L":0.2},"AR":{"H":0.0,"M":0.1,"L":0.2}}
_DISTANCE_METRICS=("AV","PR","UI","AC","AT","VC","VI","VA","SC","SI","SA","CR","IR","AR")
_DATA_PATH=os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),"Assets","cvss","cvss-v4-lookup.json")
_data=None
_data_lock=threading.Lock()
def data():
    global _data
    with _data_lock:
        if _data is None:
            with open(_DATA_PATH,encoding="utf-8") as handle:loaded=json.load(handle)
            if len(loaded.get("lookup") or {})!=270:raise ValueError("The CVSS 4.0 lookup table is damaged.")
            _data=loaded
        return _data
def is_v4(vector):return str(vector or "").strip().upper().startswith(PREFIX+"/")
def parse(vector):
    text=re.sub(r"\s+","",str(vector if isinstance(vector,str) else ""))
    if not text:return None,"Vector is empty."
    if not text.startswith(PREFIX+"/"):return None,"A CVSS 4.0 vector starts with CVSS:4.0/."
    metrics={};last=-1
    for part in text[len(PREFIX)+1:].split("/"):
        if ":" not in part:return None,f"Malformed metric \"{part[:20]}\"."
        key,value=part.split(":",1)
        if key not in _ALLOWED:return None,f"Unknown metric \"{key[:10]}\"."
        if key in metrics:return None,f"Metric {key} is repeated."
        if _POSITION[key]<last:return None,f"Metric {key} is out of order. CVSS 4.0 metrics must follow the order of the specification."
        if value not in _ALLOWED[key]:return None,f"Invalid value for {key}."
        metrics[key]=value;last=_POSITION[key]
    missing=[k for k in BASE_METRICS if k not in metrics]
    if missing:return None,"Missing metric"+("s" if len(missing)>1 else "")+": "+", ".join(missing)+"."
    return metrics,""
def build(metrics):return PREFIX+"".join(f"/{k}:{metrics[k]}" for k in METRIC_ORDER if metrics.get(k) and metrics[k]!="X")
def _effective(metrics,key):
    selected=metrics.get(key,"X")
    if key=="E" and selected=="X":return "A"
    if key in ("CR","IR","AR") and selected=="X":return "H"
    modified=metrics.get("M"+key)
    if modified and modified!="X":return modified
    return selected
def macro_vector(metrics):
    m=lambda key:_effective(metrics,key)
    if m("AV")=="N" and m("PR")=="N" and m("UI")=="N":eq1=0
    elif (m("AV")=="N" or m("PR")=="N" or m("UI")=="N") and m("AV")!="P":eq1=1
    else:eq1=2
    eq2=0 if m("AC")=="L" and m("AT")=="N" else 1
    if m("VC")=="H" and m("VI")=="H":eq3=0
    elif m("VC")=="H" or m("VI")=="H" or m("VA")=="H":eq3=1
    else:eq3=2
    if m("MSI")=="S" or m("MSA")=="S":eq4=0
    elif m("SC")=="H" or m("SI")=="H" or m("SA")=="H":eq4=1
    else:eq4=2
    eq5={"A":0,"P":1,"U":2}[m("E")]
    eq6=0 if (m("CR")=="H" and m("VC")=="H") or (m("IR")=="H" and m("VI")=="H") or (m("AR")=="H" and m("VA")=="H") else 1
    return f"{eq1}{eq2}{eq3}{eq4}{eq5}{eq6}"
def _round_half_up(value):
    scaled=value*10
    floor=math.floor(scaled)
    return (floor+1 if scaled-floor>=0.5 else floor)/10
def _vector_parts(text):return dict(part.split(":",1) for part in text.split("/") if part)
def score(metrics):
    if all(_effective(metrics,k)=="N" for k in ("VC","VI","VA","SC","SI","SA")):return 0.0
    tables=data();lookup=tables["lookup"];composed=tables["max_composed"];max_severity=tables["max_severity"]
    macro=macro_vector(metrics)
    value=lookup[macro]
    eq1,eq2,eq3,eq4,eq5,eq6=(int(c) for c in macro)
    code=lambda a,b,c,d,e,f:f"{a}{b}{c}{d}{e}{f}"
    lower_eq1=lookup.get(code(eq1+1,eq2,eq3,eq4,eq5,eq6))
    lower_eq2=lookup.get(code(eq1,eq2+1,eq3,eq4,eq5,eq6))
    if eq3==0 and eq6==0:
        left=lookup.get(code(eq1,eq2,eq3,eq4,eq5,eq6+1));right=lookup.get(code(eq1,eq2,eq3+1,eq4,eq5,eq6))
        lower_eq3eq6=left if left is not None and right is not None and left>right else right
    elif eq3==1 and eq6==0:lower_eq3eq6=lookup.get(code(eq1,eq2,eq3,eq4,eq5,eq6+1))
    elif eq6==1 and eq3 in (0,1):lower_eq3eq6=lookup.get(code(eq1,eq2,eq3+1,eq4,eq5,eq6))
    else:lower_eq3eq6=lookup.get(code(eq1,eq2,eq3+1,eq4,eq5,eq6+1))
    lower_eq4=lookup.get(code(eq1,eq2,eq3,eq4+1,eq5,eq6))
    lower_eq5=lookup.get(code(eq1,eq2,eq3,eq4,eq5+1,eq6))
    max_vectors=[a+b+c+d+e for a in composed["eq1"][str(eq1)] for b in composed["eq2"][str(eq2)] for c in composed["eq3"][str(eq3)][str(eq6)] for d in composed["eq4"][str(eq4)] for e in composed["eq5"][str(eq5)]]
    distances={}
    for max_vector in max_vectors:
        parts=_vector_parts(max_vector)
        distances={k:_LEVELS[k][_effective(metrics,k)]-_LEVELS[k][parts[k]] for k in _DISTANCE_METRICS}
        if any(distances[k]<0 for k in _DISTANCE_METRICS):continue
        break
    current_eq1=distances["AV"]+distances["PR"]+distances["UI"]
    current_eq2=distances["AC"]+distances["AT"]
    current_eq3eq6=distances["VC"]+distances["VI"]+distances["VA"]+distances["CR"]+distances["IR"]+distances["AR"]
    current_eq4=distances["SC"]+distances["SI"]+distances["SA"]
    step=0.1
    depth_eq1=max_severity["eq1"][str(eq1)]*step
    depth_eq2=max_severity["eq2"][str(eq2)]*step
    depth_eq3eq6=max_severity["eq3eq6"][str(eq3)][str(eq6)]*step
    depth_eq4=max_severity["eq4"][str(eq4)]*step
    existing=0;normalized=[0,0,0,0,0]
    for index,(lower,current,depth) in enumerate(((lower_eq1,current_eq1,depth_eq1),(lower_eq2,current_eq2,depth_eq2),(lower_eq3eq6,current_eq3eq6,depth_eq3eq6),(lower_eq4,current_eq4,depth_eq4),(lower_eq5,0,None))):
        if lower is None:continue
        existing+=1
        available=value-lower
        normalized[index]=available*(current/depth if depth is not None else 0)
    mean=0 if existing==0 else (normalized[0]+normalized[1]+normalized[2]+normalized[3]+normalized[4])/existing
    value-=mean
    if value<0:value=0.0
    if value>10:value=10.0
    return _round_half_up(value)
def nomenclature(metrics):
    threat=metrics.get("E","X")!="X"
    environmental=any(metrics.get(k,"X")!="X" for k in METRIC_ORDER[12:26])
    return "CVSS-B"+("T" if threat else "")+("E" if environmental else "")
def severity(value):
    if value is None:return ""
    if value>=9.0:return "critical"
    if value>=7.0:return "high"
    if value>=4.0:return "medium"
    if value>=0.1:return "low"
    return "info"
def calc(vector):
    raw=str(vector if isinstance(vector,str) else "").strip()[:300]
    try:
        metrics,error=parse(vector)
        if not metrics:return {"valid":False,"score":None,"severity":"","vector":raw[:200],"error":error,"version":"4.0"}
        value=score(metrics)
        return {"valid":True,"score":value,"severity":severity(value),"vector":build(metrics),"error":"","version":"4.0","nomenclature":nomenclature(metrics),"macro_vector":macro_vector(metrics)}
    except Exception as exc:
        return {"valid":False,"score":None,"severity":"","vector":raw[:200],"error":str(exc) or "Invalid vector.","version":"4.0"}
