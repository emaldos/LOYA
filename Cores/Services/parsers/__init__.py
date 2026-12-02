from Cores.Services.parsers import nessus as _nessus
from Cores.Services.parsers import burp as _burp
from Cores.Services.parsers import zap as _zap
from Cores.Services.parsers import openvas as _openvas
from Cores.Services.parsers import sslscan as _sslscan
from Cores.Services.parsers import testssl as _testssl
from Cores.Services.parsers import nikto as _nikto
from Cores.Services.parsers import feroxbuster as _feroxbuster
from Cores.Services.parsers import gobuster as _gobuster
from Cores.Services.parsers import nmap_nse as _nmap_nse
MODULES={module.FORMAT:module for module in (_burp,_zap,_openvas,_sslscan,_testssl,_nikto,_nessus,_feroxbuster,_gobuster)}
GROUPS={"nessus":"Vulnerability scanners","openvas":"Vulnerability scanners","nuclei":"Vulnerability scanners","burp":"Web","zap":"Web","nikto":"Web","ffuf":"Web","httpx":"Web","gobuster":"Web","feroxbuster":"Web","testssl":"TLS","sslscan":"TLS"}
def detect(head):return next((fmt for fmt,module in MODULES.items() if module.looks_like(head)),"")
def run(fmt,text,collector,options=None):return MODULES[fmt].parse(text,collector,options)
def nmap_scripts(text,collector):return _nmap_nse.extend(text,collector)
def formats():
    from Cores.Services import scan_import as _scan_import
    return [{"id":fmt,"label":_scan_import.FORMAT_LABELS.get(fmt,fmt),"group":GROUPS.get(fmt,"Recon")} for fmt in _scan_import.FORMATS]
def parse(text,fmt="auto"):
    from Cores.Services import scan_import as _scan_import
    return _scan_import.parse(text,fmt)
