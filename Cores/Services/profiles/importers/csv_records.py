import csv,io,re
from Cores.Services.profiles import catalog as _catalog
from Cores.Services.profiles import values as _values
ROWS_MAX=20000
COLUMNS_MAX=200
SAMPLE_ROWS=5
CELL_SEPARATED_TYPES=("list","multi_select","record_ref_list")
def _norm(value):return (str(value) if value is not None else "").strip()
def rows_of(text):
    try:return [row for row in csv.reader(io.StringIO(str(text or ""))) if any(_norm(cell) for cell in row)]
    except csv.Error as error:raise ValueError(f"The CSV file could not be read ({error}).") from None
def columns(text):
    rows=rows_of(text)
    if not rows:raise ValueError("The CSV file is empty.")
    header=[_norm(cell) for cell in rows[0]][:COLUMNS_MAX]
    return {"columns":header,"sample":[[_norm(cell)[:200] for cell in row[:len(header)]] for row in rows[1:1+SAMPLE_ROWS]],"rows":len(rows)-1}
def mapping_fields(section_id):
    section=_catalog.section(section_id)
    if not section or not section.get("repeatable"):raise ValueError("Choose a section that holds records.")
    return [{"id":field["id"],"path":section["id"]+"."+field["id"],"label":field.get("label",field["id"]),"type":field["type"]} for field in section.get("fields") or []]
def _resolve_mapping(mapping,section_id,header):
    if not isinstance(mapping,dict) or not mapping:raise ValueError("Map at least one column to a field.")
    lower_header=[cell.lower() for cell in header]
    resolved=[];sections=set()
    for column,field_id in mapping.items():
        column=_norm(column);field_id=_norm(field_id)
        if not column or not field_id:continue
        if column.lower() not in lower_header:raise ValueError(f"The column {column} is not in the header row.")
        path=field_id if "." in field_id else _norm(section_id)+"."+field_id
        spec=_catalog.field(path)
        if not spec or not spec.get("repeatable"):raise ValueError(f"{field_id} is not a field of a record section.")
        if spec.get("type") not in _values.FIELD_TYPES:raise ValueError(f"{field_id} cannot be filled from a CSV column.")
        if any(item[1]["id"]==spec["id"] for item in resolved):raise ValueError(f"Two columns are mapped to {spec['id']}. Map each field once.")
        sections.add(spec["section"])
        resolved.append((lower_header.index(column.lower()),spec))
    if not resolved:raise ValueError("Map at least one column to a field.")
    if len(sections)>1:raise ValueError("Map the columns to fields of one section.")
    section=_catalog.section(sections.pop())
    mapped={spec["id"] for _position,spec in resolved}
    keys=[name for name in [section.get("title_field")]+list(section.get("match_fields") or []) if name]
    if not mapped & set(keys):
        labels=", ".join(_norm((_catalog.field(section["id"]+"."+name) or {}).get("label",name)) for name in keys)
        raise ValueError(f"Map a column to one of these fields so each row names its record: {labels}.")
    return section,resolved
def _split_cell(spec,cell):
    if spec["type"] in CELL_SEPARATED_TYPES:return [part.strip() for part in re.split(r"[;\n]+",cell) if part.strip()]
    if _values.is_list_type(spec["type"]):return _values.split_bulk(spec["type"],cell)
    return [cell]
def _cell_value(spec,cell):
    parts=_split_cell(spec,cell)
    if spec["type"] in ("record_ref","record_ref_list"):
        reference=_catalog.section(spec.get("ref",""))
        title=(reference or {}).get("title_field")
        if not title:return None
        parts=[{"match":{title:part}} for part in parts]
    if not parts:return None
    if _values.is_list_type(spec["type"]):return parts
    return parts[-1]
def _first(value):return value[0] if isinstance(value,list) else value
def records(text,mapping,section_id=""):
    rows=rows_of(text)
    if len(rows)<2:raise ValueError("The CSV file needs a header row and at least one row of values.")
    if len(rows)-1>ROWS_MAX:raise ValueError(f"A CSV import takes at most {ROWS_MAX} rows.")
    header=[_norm(cell) for cell in rows[0]]
    section,resolved=_resolve_mapping(mapping,section_id,header)
    match_fields=[name for name in section.get("match_fields") or []]
    out=[]
    for row in rows[1:]:
        fields={}
        for position,spec in resolved:
            cell=_norm(row[position]) if position<len(row) else ""
            if not cell:continue
            value=_cell_value(spec,cell)
            if value is not None:fields[spec["id"]]=value
        if not fields:continue
        match={name:_first(fields[name]) for name in match_fields if fields.get(name)}
        title=section.get("title_field")
        if not match and title and fields.get(title):match[title]=_first(fields[title])
        if not match:continue
        out.append({"match":match,"fields":fields})
    return section["id"],out
