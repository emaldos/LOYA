import csv,io,os,re
from Cores.Services.profiles import catalog as _catalog
from Cores.Services.profiles import values as _values
from Cores.Services.profiles.importers import csv_records as _csv_records
FILE_MAX=5*1024*1024
FILE_EXTENSIONS=(".txt",".lst",".csv")
KINDS={"ipv4":("network.ipv4_addresses","IPv4 addresses"),"ipv6":("network.ipv6_addresses","IPv6 addresses"),"cidr":("network.ipv4_ranges","CIDR ranges"),"hostnames":("network.hostnames","Host names"),"subdomains":("network.subdomains","Subdomains"),"domains":("online.domains","Domains"),"urls":("online.websites","URLs"),"emails":("company.business_emails","Email addresses"),"employees_csv":("","Employees (CSV)"),"csv_records":("","Records (CSV with a header row)")}
EMPLOYEE_COLUMNS=("full_name","work_email","job_title","department","phone")
WILDCARD_KINDS=("subdomains","domains")
WILDCARD_REASON="A wildcard name, not a single name: it was not imported"
def _norm(value):return (str(value) if value is not None else "").strip()
def kinds():return [{"id":kind,"label":label,"field":path} for kind,(path,label) in KINDS.items()]
def read_file(path):
    name=os.path.basename(str(path or ""))
    if not name.lower().endswith(FILE_EXTENSIONS):raise ValueError("Use a .txt, .lst or .csv file.")
    if os.path.getsize(path)>FILE_MAX:raise ValueError("The file is larger than 5 MB.")
    with open(path,"rb") as handle:data=handle.read()
    return data.decode("utf-8-sig","replace"),name.lower().endswith(".csv")
def _csv_rows(text):
    try:return [row for row in csv.reader(io.StringIO(text)) if any(_norm(cell) for cell in row)]
    except csv.Error as error:raise ValueError(f"The CSV file could not be read ({error}).") from None
def first_column(text,field_type):
    rows=_csv_rows(text)
    cells=[_norm(row[0]) for row in rows if row and _norm(row[0])]
    if cells and field_type in _values.FIELD_TYPES:
        _value,error,_warning=_values.normalize(field_type,cells[0])
        if error:cells=cells[1:]
    return "\n".join(cells)
def csv_columns(text):return _csv_records.columns(text)
def mapping_fields(section_id):return _csv_records.mapping_fields(section_id)
def _employees(text):
    rows=_csv_rows(text)
    if not rows:return [],[]
    header=[_norm(cell).lower().replace(" ","_") for cell in rows[0]]
    if "full_name" in header:body=rows[1:]
    else:
        header=list(EMPLOYEE_COLUMNS);body=rows
    employees=[];departments=[]
    for row in body:
        cells={header[index]:_norm(cell) for index,cell in enumerate(row) if index<len(header)}
        name=cells.get("full_name","")
        email=cells.get("work_email","") or cells.get("email","")
        if not name and not email:continue
        fields={}
        if name:fields["full_name"]=name
        if email:fields["work_emails"]=[email]
        if cells.get("job_title"):fields["job_title"]=cells["job_title"]
        if cells.get("phone"):fields["work_phones"]=[cells["phone"]]
        department=cells.get("department","")
        if department:
            if department.lower() not in [item.lower() for item in departments]:departments.append(department)
            fields["department"]={"match":{"department_name":department}}
        match={"work_emails":email} if email else {"full_name":name}
        employees.append({"match":match,"fields":fields})
    return employees,[{"match":{"department_name":name},"fields":{"department_name":name}} for name in departments]
def lines(text):
    out=[]
    for line in str(text or "").replace("\r\n","\n").replace("\r","\n").split("\n"):
        for part in re.split(r"[,;]",line):
            value=" ".join(part.split())
            if value:out.append(value)
    return out
def _cidr_fields(items):
    out={"network.ipv4_ranges":[],"network.ipv6_ranges":[]}
    for item in items:out["network.ipv6_ranges" if ":" in item else "network.ipv4_ranges"].append(item)
    return {path:values for path,values in out.items() if values}
def _split_wildcards(kind,path,items):
    if kind not in WILDCARD_KINDS:return items,[]
    kept=[];warnings=[]
    for item in items:
        if item.startswith("*"):warnings.append({"path":path,"value":item[:300],"reason":WILDCARD_REASON})
        else:kept.append(item)
    return kept,warnings
def batch(kind,text,label="",source="list_import",is_csv=False,mapping=None,section=""):
    kind=_norm(kind).lower()
    if kind not in KINDS:raise ValueError("Choose what the list holds.")
    text=str(text or "")
    if not text.strip():raise ValueError("The list is empty.")
    out={"source":source,"format":kind,"label":_norm(label)[:200] or KINDS[kind][1],"fields":{},"records":{},"ports":[],"warnings":[]}
    if kind=="csv_records":
        section_id,records=_csv_records.records(text,mapping,section)
        if not records:raise ValueError("No rows name a record. Check the mapped columns.")
        out["records"][section_id]=records
        return out
    if kind=="employees_csv":
        employees,departments=_employees(text)
        if not employees:raise ValueError("No employees found. Use the columns full_name, work_email, job_title, department, phone.")
        if departments:out["records"]["departments"]=departments
        out["records"]["employees"]=employees
        return out
    path=KINDS[kind][0]
    field_type=_catalog.field(path)["type"]
    if is_csv:text=first_column(text,field_type)
    items,out["warnings"]=_split_wildcards(kind,path,lines(text))
    if kind=="cidr":out["fields"]=_cidr_fields(items)
    elif items:out["fields"][path]=items
    if not any(out["fields"].values()) and not out["warnings"]:raise ValueError("The list is empty.")
    return out
