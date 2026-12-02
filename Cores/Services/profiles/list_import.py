import csv,io,os
from Cores.Services.profiles import catalog as _catalog
from Cores.Services.profiles import values as _values
FILE_MAX=5*1024*1024
FILE_EXTENSIONS=(".txt",".lst",".csv")
KINDS={"ipv4":("network.ipv4_addresses","IPv4 addresses"),"ipv6":("network.ipv6_addresses","IPv6 addresses"),"cidr":("network.ipv4_ranges","CIDR ranges"),"hostnames":("network.hostnames","Host names"),"subdomains":("network.subdomains","Subdomains"),"domains":("online.domains","Domains"),"urls":("online.websites","URLs"),"emails":("company.business_emails","Email addresses"),"employees_csv":("","Employees (CSV)")}
EMPLOYEE_COLUMNS=("full_name","work_email","job_title","department","phone")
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
def _cidr_fields(text):
    out={"network.ipv4_ranges":[],"network.ipv6_ranges":[]}
    for item in _values.split_bulk("cidr_list",text):out["network.ipv6_ranges" if ":" in item else "network.ipv4_ranges"].append(item)
    return {path:items for path,items in out.items() if items}
def batch(kind,text,label="",source="list_import",is_csv=False):
    kind=_norm(kind).lower()
    if kind not in KINDS:raise ValueError("Choose what the list holds.")
    text=str(text or "")
    if not text.strip():raise ValueError("The list is empty.")
    out={"source":source,"format":kind,"label":_norm(label)[:200] or KINDS[kind][1],"fields":{},"records":{},"ports":[]}
    if kind=="employees_csv":
        employees,departments=_employees(text)
        if not employees:raise ValueError("No employees found. Use the columns full_name, work_email, job_title, department, phone.")
        if departments:out["records"]["departments"]=departments
        out["records"]["employees"]=employees
        return out
    path=KINDS[kind][0]
    field_type=_catalog.field(path)["type"]
    if is_csv:text=first_column(text,field_type)
    if kind=="cidr":out["fields"]=_cidr_fields(text)
    else:out["fields"][path]=_values.split_bulk(field_type,text)
    if not any(out["fields"].values()):raise ValueError("The list is empty.")
    return out
