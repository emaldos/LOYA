import argparse,os,re,subprocess,sys
SECRET_PATTERNS=(
("Anthropic API key",r"sk-ant-[A-Za-z0-9_-]{20,}"),
("OpenAI API key",r"sk-(?:proj-|svcacct-|admin-)?[A-Za-z0-9_-]{32,}"),
("GitHub token",r"gh[pousr]_[A-Za-z0-9]{30,}"),
("GitHub fine grained token",r"github_pat_[A-Za-z0-9_]{30,}"),
("GitLab token",r"glpat-[A-Za-z0-9_-]{20,}"),
("AWS access key id",r"(?:AKIA|ASIA)[0-9A-Z]{16}"),
("Slack token",r"xox[abprs]-[0-9A-Za-z-]{20,}"),
("Slack webhook",r"hooks\.slack\.com/services/T[0-9A-Z]{6,}/B[0-9A-Z]{6,}/[0-9A-Za-z]{20,}"),
("Discord webhook",r"discord(?:app)?\.com/api/webhooks/[0-9]{15,}/[0-9A-Za-z_-]{40,}"),
("Google API key",r"AIza[0-9A-Za-z_-]{35}"),
("Stripe live key",r"(?:sk|rk)_live_[0-9A-Za-z]{20,}"),
("npm token",r"npm_[A-Za-z0-9]{36}"),
("Hugging Face token",r"hf_[A-Za-z0-9]{34,}"),
("Service account private key",r"\"private_key\": *\"-----BEGIN"),
)
PRIVATE_KEY_RE=re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY")
FAKE_MARKER_RE=re.compile(r"test|example|fake|dummy|redact|sample|x{8,}|0{8,}|abcdefgh",re.I)
SENSITIVE_PATH_RES=(
("user data folder",re.compile(r"^(?:Data|Logs|Backups)/")),
("environment file",re.compile(r"(?:^|/)\.env(?:\.[^/]*)?$")),
("Claude local settings",re.compile(r"(?:^|/)settings\.local\.json$")),
("key or certificate file",re.compile(r"\.(?:pem|p12|pfx|key|keystore|jks|ppk)$",re.I)),
("SSH private key",re.compile(r"(?:^|/)id_(?:rsa|dsa|ecdsa|ed25519)(?:_[^/]*)?$")),
("encrypted LOYA backup",re.compile(r"\.loyabak$",re.I)),
("credential helper file",re.compile(r"(?:^|/)(?:\.git-credentials|\.netrc|\.pypirc|\.npmrc)$")),
("agent credential or session file",re.compile(r"(?:^|/)(?:\.credentials\.json|auth\.json|\.mcp\.json|usage\.json|sessions\.json)$")),
)
ALLOWED_PATHS=(re.compile(r"^tests/fixtures/"),)
BINARY_EXTENSIONS=(".png",".jpg",".jpeg",".gif",".ico",".icns",".webp",".bmp",".woff",".woff2",".ttf",".otf",".eot",".gz",".xz",".zip",".7z",".pdf",".db",".sqlite",".pyc",".exe",".dll",".so",".dylib",".mp3",".mp4",".wav",".webm")
QUOTED_ESCAPES={"a":7,"b":8,"t":9,"n":10,"v":11,"f":12,"r":13,'"':34,"\\":92}
COMPILED=[(name,re.compile(pattern)) for name,pattern in SECRET_PATTERNS]
def run_git(arguments):
    result=subprocess.run(["git","-c","core.quotePath=false"]+arguments,capture_output=True)
    if result.returncode!=0:raise SystemExit("secret scan: git "+" ".join(arguments)+" failed: "+result.stderr.decode("utf-8","replace").strip())
    return result.stdout.decode("utf-8","replace")
def mask(value):
    return value[:8]+"..." if len(value)>8 else value
def is_test_path(path):
    return path.startswith("tests/")
def scan_line(path,line):
    findings=[]
    for name,pattern in COMPILED:
        for match in pattern.finditer(line):
            value=match.group(0)
            if FAKE_MARKER_RE.search(value):continue
            findings.append((name,mask(value)))
    if PRIVATE_KEY_RE.search(line) and not is_test_path(path) and not re.search(r"redact",line,re.I):
        findings.append(("private key block",PRIVATE_KEY_RE.search(line).group(0)))
    return findings
def sensitive_path(path):
    if any(allowed.search(path) for allowed in ALLOWED_PATHS):return ""
    return next((reason for reason,pattern in SENSITIVE_PATH_RES if pattern.search(path)),"")
def unquote_path(target):
    if not (len(target)>=2 and target.startswith('"') and target.endswith('"')):return target
    body=target[1:-1]
    data=bytearray()
    index=0
    while index<len(body):
        character=body[index]
        if character=="\\" and index+1<len(body):
            following=body[index+1]
            octal=body[index+1:index+4]
            if len(octal)==3 and all(digit in "01234567" for digit in octal):
                data.append(int(body[index+1:index+4],8)&255)
                index+=4
                continue
            data.append(QUOTED_ESCAPES.get(following,ord(following) if ord(following)<128 else 63))
            index+=2
            continue
        data.extend(character.encode("utf-8"))
        index+=1
    return data.decode("utf-8","replace")
def is_binary_path(path):
    return path.lower().endswith(BINARY_EXTENSIONS)
def added_lines(diff_text):
    path=""
    number=0
    in_header=False
    for raw in diff_text.split("\n"):
        if raw.startswith("diff --git "):
            in_header=True
            path=""
            continue
        if raw.startswith("@@"):
            in_header=False
            header=re.search(r"\+(\d+)",raw)
            number=int(header.group(1)) if header else 0
            continue
        if in_header:
            if raw.startswith("+++ "):
                target=unquote_path(raw[4:])
                path=target[2:] if target.startswith("b/") else target
            continue
        if raw.startswith("+") and path and not is_binary_path(path):
            yield path,number,raw[1:]
            number+=1
def scan_diff(diff_arguments,name_arguments):
    problems=[]
    for path in [line for line in run_git(name_arguments).split("\0") if line]:
        reason=sensitive_path(path)
        if reason:problems.append((path,0,"sensitive file ("+reason+")",""))
    for path,number,line in added_lines(run_git(diff_arguments)):
        for name,value in scan_line(path,line):problems.append((path,number,name,value))
    return problems
def scan_tree():
    problems=[]
    for path in [line for line in run_git(["ls-files","-z"]).split("\0") if line]:
        reason=sensitive_path(path)
        if reason:problems.append((path,0,"sensitive file ("+reason+")",""));continue
        try:
            with open(path,"rb") as handle:data=handle.read()
        except OSError:continue
        if b"\0" in data[:8000] and is_binary_path(path):continue
        for number,line in enumerate(data.decode("utf-8","replace").split("\n"),1):
            for name,value in scan_line(path,line):problems.append((path,number,name,value))
    return problems
def main(arguments=None):
    parser=argparse.ArgumentParser(description="Refuse commits that add secrets, keys or sensitive files.")
    group=parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--staged",action="store_true",help="scan what is staged for the next commit")
    group.add_argument("--range",help="scan the changes in a commit range such as origin/main..HEAD")
    group.add_argument("--all",action="store_true",help="scan every tracked file")
    options=parser.parse_args(arguments)
    if options.staged:problems=scan_diff(["diff","--cached","-U0","--no-color","--text","--diff-filter=ACMR"],["diff","--cached","--name-only","-z","--diff-filter=ACMR"])
    elif options.range:problems=scan_diff(["diff","-U0","--no-color","--text","--diff-filter=ACMR",options.range],["diff","--name-only","-z","--diff-filter=ACMR",options.range])
    else:problems=scan_tree()
    if not problems:
        print("secret scan: nothing found")
        return 0
    print("secret scan: refused, "+str(len(problems))+" problem(s):")
    for path,number,name,value in problems:print("  "+path+(":"+str(number) if number else "")+"  "+name+("  "+value if value else ""))
    print("Remove the secret (rotate it if it was real), or unstage the file. Fake test values must say test, example or fake.")
    return 1
if __name__=="__main__":
    os.chdir(run_git(["rev-parse","--show-toplevel"]).strip())
    sys.exit(main())
