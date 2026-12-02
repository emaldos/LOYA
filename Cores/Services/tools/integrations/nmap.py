FORMATS=("nmap","nmap_grep","nmap_xml")
WRONG_FORMAT="This is not nmap output. Use the normal (-oN), grepable (-oG) or XML (-oX) output of nmap."
def parse_output(text,config):
    from Cores.Services import scan_import as _scan_import
    try:found=_scan_import.detect(text)
    except ValueError:raise ValueError(WRONG_FORMAT)
    if found not in FORMATS:raise ValueError(WRONG_FORMAT)
    return _scan_import.parse(text,found)
INTEGRATION={"contract":1,"key":"nmap","label":"Nmap output","version":1,"description":"Reads nmap normal, grepable or XML output and imports hosts, ports and services into a profile.","formats":FORMATS,"parse_output":parse_output}
