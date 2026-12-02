from Cores.Services.parsers import nessus as _nessus
MODULES={_nessus.FORMAT:_nessus}
GROUPS={"nessus":"Vulnerability scanners"}
def detect(head):return next((fmt for fmt,module in MODULES.items() if module.looks_like(head)),"")
def run(fmt,text,collector,options=None):return MODULES[fmt].parse(text,collector,options)
def formats():
    from Cores.Services import scan_import as _scan_import
    return [{"id":fmt,"label":_scan_import.FORMAT_LABELS.get(fmt,fmt),"group":GROUPS.get(fmt,"Recon")} for fmt in _scan_import.FORMATS]
def parse(text,fmt="auto"):
    from Cores.Services import scan_import as _scan_import
    return _scan_import.parse(text,fmt)
