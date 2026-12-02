#!/usr/bin/env python3
import os,re,subprocess,sys
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VERSION_FILES=("Cores/Update/CurrentVersion.info","Cores/Update/CurentVersion.info")
VERSION_ASSIGNMENTS=(("Cores/Update/update_helpers.py",r'^DEFAULT_APP_VERSION\s*=\s*"([^"]+)"'),("Cores/launcher.py",r'^\s*_DEFAULT_APP_VERSION\s*=\s*"([^"]+)"'))
def read_text(relative_path):
    with open(os.path.join(ROOT,relative_path),"r",encoding="utf-8",newline="") as handle:return handle.read()
def crlf_files():
    listing=subprocess.run(["git","ls-files","--eol","-z"],cwd=ROOT,capture_output=True,check=True).stdout.decode("utf-8","replace")
    found=[]
    for entry in listing.split("\0"):
        if not entry.strip():continue
        info,_,path=entry.partition("\t")
        index_eol=info.split()[0] if info.split() else ""
        if index_eol in ("i/crlf","i/mixed"):found.append(path)
    return found
def version_values():
    values={}
    for relative_path in VERSION_FILES:values[relative_path]=read_text(relative_path).strip()
    for relative_path,pattern in VERSION_ASSIGNMENTS:
        match=re.search(pattern,read_text(relative_path),re.M)
        values[relative_path]=match.group(1) if match else ""
    return values
def check_line_endings():
    found=crlf_files()
    for path in found:print("CRLF in the index: "+path)
    print(str(len(found))+" tracked text files with CRLF")
    return 1 if found else 0
def check_version():
    values=version_values()
    for relative_path,value in values.items():print(relative_path+": "+(value or "missing"))
    distinct=set(values.values())
    if len(distinct)!=1 or "" in distinct:
        print("version references disagree")
        return 1
    print("version "+distinct.pop()+" everywhere")
    return 0
def main(argv=None):
    argv=sys.argv[1:] if argv is None else argv
    checks={"line-endings":check_line_endings,"version":check_version}
    names=argv or list(checks)
    unknown=[name for name in names if name not in checks]
    if unknown:
        print("unknown check: "+", ".join(unknown)+" (use "+", ".join(checks)+")")
        return 2
    return max(checks[name]() for name in names)
if __name__=="__main__":
    sys.exit(main())
