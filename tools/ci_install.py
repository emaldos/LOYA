#!/usr/bin/env python3
import os,subprocess,sys
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:sys.path.insert(0,ROOT)
def requirement_specs():
    from Cores import launcher
    python_requirement,specs=launcher._read_requirements(os.path.join(ROOT,"Requirements.json"))
    if not launcher._py_ok(python_requirement):
        raise SystemExit("Python "+".".join(map(str,sys.version_info[:3]))+" does not meet Requirements.json "+python_requirement)
    if not specs:raise SystemExit("Requirements.json lists no pip packages")
    return specs
def install_command(specs):
    return [sys.executable,"-m","pip","install","--disable-pip-version-check","--upgrade","--upgrade-strategy","only-if-needed","--prefer-binary"]+list(specs)
def main(argv=None):
    argv=sys.argv[1:] if argv is None else argv
    command=install_command(requirement_specs())
    print(" ".join(command),flush=True)
    if "--dry-run" in argv:return 0
    return subprocess.call(command)
if __name__=="__main__":
    sys.exit(main())
