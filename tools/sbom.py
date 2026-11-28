#!/usr/bin/env python3
import argparse,base64,datetime,hashlib,importlib.metadata,json,os,platform,re,sqlite3,ssl,sys,uuid
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REQUIREMENTS_PATH=os.path.join(ROOT,"Requirements.json")
SBOM_PATH=os.path.join(ROOT,"Docs","SBOM.json")
VENDOR_ROOT=os.path.join(ROOT,"UI","vendor")
WORKFLOW_PATH=os.path.join(ROOT,".github","workflows","tests.yml")
VERSION_PATH=os.path.join(ROOT,"Cores","Update","CurrentVersion.info")
SPEC_VERSION="1.6"
INSTALLER_PACKAGES={"pip","setuptools","wheel"}
PLATFORM_MARKERS={"windows":{"sys_platform":"win32","platform_system":"Windows","os_name":"nt","platform_machine":"AMD64"},"linux":{"sys_platform":"linux","platform_system":"Linux","os_name":"posix","platform_machine":"x86_64"}}
VERSION_MARKERS={"python_version","python_full_version","implementation_version","platform_release"}
NATIVE_LIBRARIES=[
    ("cryptography_openssl","cryptography","OpenSSL (inside the cryptography wheel)","openssl:openssl","Apache-2.0"),
    ("sqlcipher_openssl","sqlcipher3","OpenSSL (inside the sqlcipher3 wheel)","openssl:openssl","Apache-2.0"),
    ("sqlcipher_sqlite","sqlcipher3","SQLite (inside the sqlcipher3 wheel)","sqlite:sqlite","blessing"),
    ("libxml2","lxml","libxml2 (inside the lxml wheel)","xmlsoft:libxml2","MIT"),
    ("libxslt","lxml","libxslt (inside the lxml wheel)","xmlsoft:libxslt","MIT"),
    ("freetype2","pillow","FreeType (inside the pillow wheel)","freetype:freetype","FTL OR GPL-2.0-or-later"),
    ("littlecms2","pillow","Little CMS (inside the pillow wheel)","littlecms:little_cms_color_engine","MIT"),
    ("webp","pillow","libwebp (inside the pillow wheel)","webmproject:libwebp","BSD-3-Clause"),
    ("avif","pillow","libavif (inside the pillow wheel)","aomedia:libavif","BSD-2-Clause"),
    ("jpg_2000","pillow","OpenJPEG (inside the pillow wheel)","uclouvain:openjpeg","BSD-2-Clause"),
    ("libtiff","pillow","LibTIFF (inside the pillow wheel)","libtiff:libtiff","libtiff"),
    ("libjpeg_turbo","pillow","libjpeg-turbo (inside the pillow wheel)","libjpeg-turbo:libjpeg-turbo","IJG AND BSD-3-Clause AND Zlib"),
    ("zlib_ng","pillow","zlib-ng (inside the pillow wheel)","zlib-ng:zlib-ng","Zlib"),
    ("harfbuzz","pillow","HarfBuzz (inside the pillow wheel)","harfbuzz_project:harfbuzz","MIT"),
    ("fribidi","pillow","GNU FriBidi (inside the pillow wheel)","gnu:fribidi","LGPL-2.1-or-later"),
    ("raqm","pillow","libraqm (inside the pillow wheel)","","MIT"),
]
BUNDLED_POSTGRES_LIBRARIES=(
    ("postgresql","PostgreSQL server","postgresql:postgresql","PostgreSQL"),
    ("openssl","OpenSSL","openssl:openssl","Apache-2.0"),
    ("icu","ICU","unicode:international_components_for_unicode","Unicode-3.0"),
    ("libxml2","libxml2","xmlsoft:libxml2","MIT"),
    ("zstd","Zstandard","facebook:zstandard","BSD-3-Clause OR GPL-2.0-only"),
    ("lz4","LZ4","lz4_project:lz4","BSD-2-Clause"),
    ("zlib","zlib","zlib:zlib","Zlib"),
    ("curl","libcurl","haxx:libcurl","curl"),
    ("gettext","GNU gettext libintl","gnu:gettext","LGPL-2.1-or-later"),
    ("libiconv","GNU libiconv","gnu:libiconv","LGPL-2.1-or-later"),
)
FONT_FAMILIES={
    "LoyaSans":("LOYA Report Sans","subset of Lato 2.0","OFL-1.1","https://www.latofonts.com/"),
    "LoyaText":("LOYA Report Text","subset of Noto Sans","OFL-1.1","https://fonts.google.com/noto/specimen/Noto+Sans"),
    "LoyaSerif":("LOYA Report Serif","subset of Noto Serif","OFL-1.1","https://fonts.google.com/noto/specimen/Noto+Serif"),
    "LoyaMono":("LOYA Report Mono","subset of DejaVu Sans Mono","Bitstream-Vera","https://dejavu-fonts.github.io/"),
}
REQUIREMENT_PATTERN=re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)\s*(?:\[([^\]]*)\])?\s*([^;]*?)\s*(?:;\s*(.*?))?\s*$")
MARKER_TOKEN=re.compile(r"\s*(?:(\()|(\))|(and|or)(?![A-Za-z0-9_])|(not\s+in(?![A-Za-z0-9_])|in(?![A-Za-z0-9_])|===|==|!=|~=|<=|>=|<|>)|'([^']*)'|\"([^\"]*)\"|([A-Za-z_][A-Za-z0-9_.]*))")
def normalize_name(name):
    return re.sub(r"[-_.]+","-",str(name or "")).lower()
def parse_version(text):
    match=re.match(r"\s*v?(\d+(?:\.\d+)*)",str(text or ""))
    if not match:return ()
    parts=[int(part) for part in match.group(1).split(".")]
    while len(parts)>1 and parts[-1]==0:parts.pop()
    return tuple(parts)
def version_satisfies(installed,specifier):
    for clause in [part.strip() for part in str(specifier or "").split(",") if part.strip()]:
        match=re.match(r"(===|==|!=|~=|<=|>=|<|>)\s*(.+)$",clause)
        if not match:return False
        operator,wanted=match.groups()
        if operator in ("==","===") and wanted.endswith(".*"):
            prefix=parse_version(wanted[:-2])
            if parse_version(installed)[:len(prefix)]!=prefix:return False
            continue
        if operator=="!=" and wanted.endswith(".*"):
            prefix=parse_version(wanted[:-2])
            if parse_version(installed)[:len(prefix)]==prefix:return False
            continue
        if not compare_versions(installed,operator,wanted):return False
    return True
def compare_versions(left,operator,right):
    if operator=="===":return str(left)==str(right)
    left_version,right_version=parse_version(left),parse_version(right)
    if operator=="~=":
        prefix=right_version[:-1] if len(right_version)>1 else right_version
        return left_version>=right_version and left_version[:len(prefix)]==prefix
    return {"==":left_version==right_version,"!=":left_version!=right_version,"<":left_version<right_version,"<=":left_version<=right_version,">":left_version>right_version,">=":left_version>=right_version}[operator]
def tokenize_marker(text):
    tokens=[]
    text=str(text or "").strip()
    position=0
    while position<len(text):
        match=MARKER_TOKEN.match(text,position)
        if not match or match.end()==position:raise ValueError("unreadable marker: "+text)
        position=match.end()
        open_paren,close_paren,boolean,operator,single,double,name=match.groups()
        if open_paren:tokens.append(("(",None))
        elif close_paren:tokens.append((")",None))
        elif boolean:tokens.append(("bool",boolean))
        elif operator:tokens.append(("op",re.sub(r"\s+"," ",operator)))
        elif single is not None:tokens.append(("value",single))
        elif double is not None:tokens.append(("value",double))
        else:tokens.append(("name",name))
    return tokens
def evaluate_marker(marker,environment):
    tokens=tokenize_marker(marker)
    position=[0]
    def peek():
        return tokens[position[0]] if position[0]<len(tokens) else (None,None)
    def take():
        token=peek()
        position[0]+=1
        return token
    def operand():
        kind,value=take()
        if kind=="value":return value,False
        if kind=="name":return str(environment.get(value,"")),value in VERSION_MARKERS
        raise ValueError("unexpected token in marker: "+str(marker))
    def comparison():
        if peek()[0]=="(":
            take()
            result=disjunction()
            if take()[0]!=")":raise ValueError("unbalanced marker: "+str(marker))
            return result
        left,left_is_version=operand()
        kind,operator=take()
        if kind!="op":raise ValueError("missing operator in marker: "+str(marker))
        right,right_is_version=operand()
        if operator=="in":return left in right
        if operator=="not in":return left not in right
        if left_is_version or right_is_version:return compare_versions(left,operator,right)
        if operator in ("==","==="):return left==right
        if operator=="!=":return left!=right
        return compare_versions(left,operator,right)
    def conjunction():
        result=comparison()
        while peek()==("bool","and"):
            take()
            right=comparison()
            result=result and right
        return result
    def disjunction():
        result=conjunction()
        while peek()==("bool","or"):
            take()
            right=conjunction()
            result=result or right
        return result
    result=disjunction()
    if position[0]!=len(tokens):raise ValueError("trailing tokens in marker: "+str(marker))
    return result
def parse_requirement(text):
    match=REQUIREMENT_PATTERN.match(str(text or ""))
    if not match:raise ValueError("unreadable requirement: "+str(text))
    name,extras,specifier,marker=match.groups()
    return {"name":normalize_name(name),"extras":sorted(normalize_name(extra) for extra in (extras or "").split(",") if extra.strip()),"specifier":(specifier or "").strip(),"marker":(marker or "").strip()}
def marker_environment(platform_name):
    environment={"python_version":"%d.%d"%sys.version_info[:2],"python_full_version":platform.python_version(),"implementation_name":sys.implementation.name,"implementation_version":platform.python_version(),"platform_python_implementation":platform.python_implementation(),"platform_release":"","platform_version":"","extra":""}
    environment.update(PLATFORM_MARKERS[platform_name])
    return environment
def requirement_applies(requirement,environment,extras):
    if not requirement["marker"]:return True
    return any(evaluate_marker(requirement["marker"],dict(environment,extra=extra)) for extra in [""]+sorted(extras))
def load_requirements(path=REQUIREMENTS_PATH):
    with open(path,"r",encoding="utf-8") as handle:return json.load(handle)
def pinned_packages(requirements):
    return [package for package in requirements.get("pip",{}).get("packages",[]) if isinstance(package,dict) and package.get("name")]
def optional_groups(requirements):
    groups=[]
    for group_name,group in sorted(requirements.get("optional",{}).items()):
        if group_name.startswith("_") or not isinstance(group,dict):continue
        groups.append((group_name,group.get("description",""),[package for package in group.get("packages",[]) if isinstance(package,dict) and package.get("name")]))
    return groups
def installed_distributions():
    found={}
    for distribution in importlib.metadata.distributions():
        name=normalize_name(distribution.metadata["Name"] if "Name" in distribution.metadata else "")
        if name and name not in found:found[name]=distribution
    return found
def resolve_dependency_graph(root_names,installed,environment):
    edges={}
    visited={}
    missing=[]
    queue=[(normalize_name(name),frozenset(),"Requirements.json") for name in root_names]
    while queue:
        name,extras,parent=queue.pop(0)
        known=visited.get(name)
        if known is not None and extras<=known:continue
        visited[name]=(known or frozenset())|extras
        distribution=installed.get(name)
        if distribution is None:
            missing.append((parent,name))
            continue
        edges.setdefault(name,set())
        for requirement_text in distribution.requires or []:
            requirement=parse_requirement(requirement_text)
            if not requirement_applies(requirement,environment,visited[name]):continue
            edges[name].add(requirement["name"])
            queue.append((requirement["name"],frozenset(requirement["extras"]),name))
    return edges,sorted(set(missing))
def license_entries(distribution):
    metadata=distribution.metadata
    expression=(metadata.get("License-Expression") or "").strip()
    if expression:return [{"expression":expression}]
    declared=(metadata.get("License") or "").strip().splitlines()
    if declared and declared[0].strip() and len(declared[0])<=80 and (len(declared)==1 or "license" in declared[0].lower()):return [{"license":{"name":declared[0].strip()}}]
    classifiers=[classifier.split("::")[-1].strip() for classifier in (metadata.get_all("Classifier") or []) if classifier.startswith("License ::")]
    return [{"license":{"name":classifier}} for classifier in classifiers]
def sha256_of(path):
    digest=hashlib.sha256()
    with open(path,"rb") as handle:
        for block in iter(lambda:handle.read(1<<20),b""):digest.update(block)
    return digest.hexdigest()
def relative_path(path):
    return os.path.relpath(path,ROOT).replace(os.sep,"/")
def file_component(path,description=""):
    component={"type":"file","bom-ref":"file:"+relative_path(path),"name":relative_path(path),"hashes":[{"alg":"SHA-256","content":sha256_of(path)}]}
    if description:component["description"]=description
    return component
def properties(**values):
    return [{"name":"loya:"+key.replace("_","-"),"value":str(value)} for key,value in values.items() if value not in (None,"",[])]
def is_inside_environment(distribution):
    try:location=os.path.realpath(str(distribution.locate_file("")))
    except Exception:return False
    prefix=os.path.realpath(sys.prefix)
    return os.path.normcase(location).startswith(os.path.normcase(prefix)+os.sep) or os.path.normcase(location)==os.path.normcase(prefix)
def host_platform():
    return "windows" if os.name=="nt" else "linux"
def python_components(requirements):
    installed=installed_distributions()
    pins={normalize_name(package["name"]):package for package in pinned_packages(requirements)}
    graphs={}
    missing={}
    for platform_name in PLATFORM_MARKERS:
        graphs[platform_name],missing[platform_name]=resolve_dependency_graph(list(pins),installed,marker_environment(platform_name))
    host=host_platform()
    if missing[host]:raise SystemExit("this interpreter is not a LOYA venv, missing for "+host+": "+", ".join(parent+" needs "+name for parent,name in missing[host]))
    reachable={}
    for platform_name,edges in graphs.items():
        for name in edges:reachable.setdefault(name,set()).add(platform_name)
    optional_names={normalize_name(package["name"]) for _,_,packages in optional_groups(requirements) for package in packages}
    components=[]
    dependencies=[]
    for name in sorted(reachable):
        distribution=installed[name]
        pin=pins.get(name)
        component={"type":"library","bom-ref":"pypi:"+name,"name":distribution.metadata["Name"],"version":distribution.version,"scope":"required","purl":"pkg:pypi/"+name+"@"+distribution.version}
        licenses=license_entries(distribution)
        if licenses:component["licenses"]=licenses
        hashes={}
        if pin:hashes=pin.get("sha256") or {}
        component["properties"]=properties(direct="true" if pin else "false",pin=pin.get("version","") if pin else "",platforms=",".join(sorted(reachable[name])),license_files=",".join(distribution.metadata.get_all("License-File") or []),license="" if licenses else "not declared in the package metadata")+[{"name":"loya:wheel-sha256:"+tag,"value":value} for tag,value in sorted(hashes.items())]
        components.append(component)
        depends_on=sorted(set().union(*[graphs[platform_name].get(name,set()) for platform_name in graphs]))
        dependencies.append({"ref":"pypi:"+name,"dependsOn":["pypi:"+dependency for dependency in depends_on if dependency in reachable]})
    for name in sorted(installed):
        if name in reachable or name in optional_names or not is_inside_environment(installed[name]):continue
        distribution=installed[name]
        role="installer" if name in INSTALLER_PACKAGES else "installed in the venv but not required by Requirements.json"
        components.append({"type":"library","bom-ref":"pypi:"+name,"name":distribution.metadata["Name"],"version":distribution.version,"scope":"excluded","purl":"pkg:pypi/"+name+"@"+distribution.version,"properties":properties(role=role)})
    unresolved=sorted("%s: %s needs %s"%(platform_name,parent,name) for platform_name,items in missing.items() for parent,name in items)
    return components,dependencies,unresolved
def optional_components(requirements):
    installed=installed_distributions()
    components=[]
    for group_name,description,packages in optional_groups(requirements):
        for package in packages:
            name=normalize_name(package["name"])
            distribution=installed.get(name)
            pinned=re.match(r"^==\s*(\S+)$",package.get("version",""))
            version=distribution.version if distribution is not None else (pinned.group(1) if pinned else "")
            component={"type":"library","bom-ref":"pypi:"+name,"name":package["name"],"version":version,"scope":"optional","purl":"pkg:pypi/"+name+("@"+version if version else "")}
            component["properties"]=properties(group=group_name,group_description=description,pin=package.get("version",""),resolved="installed in the build venv" if distribution is not None else "pin only, the group is not installed in the build venv")
            components.append(component)
    return components
def postgres_server_pins(requirements):
    section=requirements.get("postgres_server")
    return section if isinstance(section,dict) else {}
def postgres_server_components(requirements):
    section=postgres_server_pins(requirements)
    windows=section.get("windows") if isinstance(section.get("windows"),dict) else {}
    linux=section.get("linux") if isinstance(section.get("linux"),dict) else {}
    components=[]
    if windows:
        bundled=windows.get("bundled") or {}
        nested=[]
        for key,title,cpe_product,license_expression in BUNDLED_POSTGRES_LIBRARIES:
            version=str(bundled.get(key) or "")
            if not version:continue
            nested.append({"type":"application" if key=="postgresql" else "library","bom-ref":"native:zonky-windows-"+key,"name":title+" (inside the Zonky Windows build)","version":version,"scope":"optional","cpe":"cpe:2.3:a:"+cpe_product+":"+version+":*:*:*:*:*:*:*","licenses":[{"expression":license_expression}],"properties":properties(bundled_in=windows["artifact"],platforms="windows",version_source="the FileVersion of the Windows binaries, recorded in Requirements.json")})
        purl="pkg:maven/"+windows["group"]+"/"+windows["artifact"]+"@"+windows["version"]
        components.append({"type":"application","bom-ref":"maven:"+windows["artifact"],"group":windows["group"],"name":windows["artifact"],"version":windows["version"],"scope":"optional","purl":purl,"hashes":[{"alg":"SHA-256","content":windows["jar_sha256"]}],"licenses":[{"expression":"Apache-2.0 AND PostgreSQL"}],"externalReferences":[{"type":"distribution","url":windows.get("url","")}],"properties":properties(platforms="windows",used_when="storage.engine is postgres and encryption at rest is off",shipped_as="Assets/pg/"+windows["archive"]+" in the release zip, not in git",archive_sha256=windows["archive_sha256"],unpacked_into="Runtime/pg/ at the first PostgreSQL start, after the SHA-256 is checked again (Cores/pg_runtime.py)",fetched_by="tools/fetch_postgres.py",published=windows.get("published","")),"components":nested})
    if linux:
        components.append({"type":"platform","bom-ref":"runtime:postgresql-distribution","name":"PostgreSQL server (distribution package)","scope":"optional","properties":properties(platforms="linux",provided_by="the distro package "+str(linux.get("package") or "postgresql")+" (initdb, pg_ctl and postgres under "+", ".join(linux.get("search") or [])+")",minimum_major=str(linux.get("minimum_major") or ""),used_when="storage.engine is postgres and encryption at rest is off",note="the Zonky Linux build is not shipped: it bundles OpenSSL 1.1 (SA-86); the distro server links the distro OpenSSL and gets its security updates")})
    return components
def vendored_packages():
    vendor_text_path=os.path.join(VENDOR_ROOT,"xterm","VENDOR.md")
    with open(vendor_text_path,"r",encoding="utf-8") as handle:text=handle.read()
    packages={}
    for package_name,version,tarball,integrity in re.findall(r"^\|\s*(@xterm/[a-z0-9-]+)\s*\|\s*([0-9][^|\s]*)\s*\|\s*(\S+)\s*\|\s*(\S+)\s*\|\s*$",text,re.M):
        packages[package_name]={"version":version,"tarball":tarball,"integrity":integrity}
    return packages,text
def vendored_components():
    folders=sorted(entry for entry in os.listdir(VENDOR_ROOT) if os.path.isdir(os.path.join(VENDOR_ROOT,entry)))
    if folders!=["xterm"]:raise SystemExit("UI/vendor holds folders sbom.py does not describe: "+", ".join(folder for folder in folders if folder!="xterm"))
    packages,_=vendored_packages()
    if not packages:raise SystemExit("no package table in UI/vendor/xterm/VENDOR.md")
    files_by_package={package_name:[] for package_name in packages}
    folder=os.path.join(VENDOR_ROOT,"xterm")
    for file_name in sorted(os.listdir(folder)):
        path=os.path.join(folder,file_name)
        if not os.path.isfile(path) or file_name=="VENDOR.md":continue
        stem=os.path.splitext(file_name)[0]
        stem=stem[len("LICENSE-"):] if stem.startswith("LICENSE-") else stem
        package_name="@xterm/"+stem
        if package_name not in files_by_package:raise SystemExit("UI/vendor/xterm/"+file_name+" belongs to no package listed in VENDOR.md")
        files_by_package[package_name].append(file_component(path))
    components=[]
    for package_name,info in sorted(packages.items()):
        scope_name,package=package_name[1:].split("/",1)
        component={"type":"library","bom-ref":"npm:"+package_name,"group":"@"+scope_name,"name":package,"version":info["version"],"scope":"required","purl":"pkg:npm/%40"+scope_name+"/"+package+"@"+info["version"],"licenses":[{"expression":"MIT"}]}
        component["hashes"]=[{"alg":"SHA-512","content":integrity_hex(info["integrity"])}] if info["integrity"].startswith("sha512-") else []
        component["externalReferences"]=[{"type":"distribution","url":info["tarball"]}]
        component["properties"]=properties(path="UI/vendor/xterm",record="UI/vendor/xterm/VENDOR.md",platforms="linux,windows")
        component["components"]=files_by_package[package_name]
        components.append(component)
    return components
def integrity_hex(integrity):
    return base64.b64decode(integrity.split("-",1)[1]).hex()
def data_components():
    components=[]
    attack_path=os.path.join(ROOT,"Assets","attack","attack-enterprise.json")
    with open(attack_path,"r",encoding="utf-8") as handle:attack=json.load(handle)
    components.append({"type":"data","bom-ref":"data:attack-enterprise","name":"MITRE ATT&CK Enterprise techniques","version":str(attack.get("attack_version","")),"scope":"required","licenses":[{"license":{"name":"MITRE ATT&CK Terms of Use"}}],"externalReferences":[{"type":"distribution","url":attack.get("source","")}],"properties":properties(builder="tools/build_attack_index.py",license_file="Assets/attack/LICENSE.txt",modified=attack.get("modified","")),"components":[file_component(attack_path),file_component(os.path.join(ROOT,"Assets","attack","LICENSE.txt"))]})
    cvss_path=os.path.join(ROOT,"Assets","cvss","cvss-v4-lookup.json")
    with open(cvss_path,"r",encoding="utf-8") as handle:cvss=json.load(handle)
    commit=re.search(r"commit ([0-9a-f]{40})",cvss.get("source",""))
    components.append({"type":"data","bom-ref":"data:cvss-v4-lookup","name":"CVSS v4.0 MacroVector lookup tables","version":commit.group(1) if commit else "","scope":"required","licenses":[{"expression":"BSD-2-Clause"}],"externalReferences":[{"type":"vcs","url":"https://github.com/FIRSTdotorg/cvss-v4-calculator"},{"type":"documentation","url":cvss.get("specification","")}],"properties":properties(source=cvss.get("source",""),license_file="Assets/cvss/LICENSE.txt"),"components":[file_component(cvss_path),file_component(os.path.join(ROOT,"UI","js","pages","reporting_cvss4_data.js")),file_component(os.path.join(ROOT,"Assets","cvss","LICENSE.txt"))]})
    fonts_folder=os.path.join(ROOT,"Assets","fonts")
    font_files={}
    for file_name in sorted(os.listdir(fonts_folder)):
        if not file_name.lower().endswith(".ttf"):continue
        family=file_name.split("-",1)[0]
        if family not in FONT_FAMILIES:raise SystemExit("Assets/fonts/"+file_name+" has no family entry in sbom.py")
        font_files.setdefault(family,[]).append(file_component(os.path.join(fonts_folder,file_name)))
    for family,files in sorted(font_files.items()):
        title,origin,license_id,url=FONT_FAMILIES[family]
        components.append({"type":"data","bom-ref":"data:font-"+family.lower(),"name":title,"description":origin,"scope":"required","licenses":[{"expression":license_id}],"externalReferences":[{"type":"website","url":url}],"properties":properties(license_file="Assets/fonts/LICENSE.txt"),"components":files+[file_component(os.path.join(fonts_folder,"LICENSE.txt"))] if family=="LoyaSans" else files})
    components.append({"type":"data","bom-ref":"data:cve-index","name":"Offline CVE index (Assets/cve/cve-index.sqlite.xz)","scope":"optional","licenses":[{"license":{"name":"CVE Program Terms of Use"}}],"externalReferences":[{"type":"distribution","url":"https://github.com/CVEProject/cvelistV5/releases"}],"properties":properties(builder="tools/build_cve_index.py",shipped="release asset and release zip only, not in git",kev_source="https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json",record="Assets/cve/cve-index.json in the release zip holds its SHA-256, sizes and build date")})
    return components
def ci_python_versions():
    try:
        with open(WORKFLOW_PATH,"r",encoding="utf-8") as handle:text=handle.read()
    except OSError:return ""
    match=re.search(r"python:\s*\[([^\]]*)\]",text)
    return ", ".join(part.strip().strip('"') for part in match.group(1).split(",")) if match else ""
def binary_openssl_version(package_name):
    try:distribution=importlib.metadata.distribution(package_name)
    except importlib.metadata.PackageNotFoundError:return ""
    for entry in distribution.files or []:
        if not str(entry).lower().endswith((".pyd",".so",".dll")) and ".so." not in str(entry):continue
        try:
            with open(distribution.locate_file(entry),"rb") as handle:data=handle.read()
        except OSError:continue
        match=re.search(rb"OpenSSL (\d+\.\d+\.\d+[a-z]?) ",data)
        if match:return match.group(1).decode("ascii")
    return ""
def probe_native_libraries():
    found={}
    try:
        from cryptography.hazmat.backends.openssl.backend import backend
        match=re.search(r"OpenSSL\s+(\S+)",backend.openssl_version_text())
        if match:found["cryptography_openssl"]=match.group(1)
    except Exception:pass
    try:
        import sqlcipher3
        connection=sqlcipher3.connect(":memory:")
        try:
            found["sqlcipher_sqlite"]=connection.execute("SELECT sqlite_version()").fetchone()[0]
            cipher=connection.execute("PRAGMA cipher_version").fetchone()
            if cipher:found["sqlcipher"]=str(cipher[0])
        finally:connection.close()
    except Exception:pass
    openssl=binary_openssl_version("sqlcipher3")
    if openssl:found["sqlcipher_openssl"]=openssl
    try:
        from lxml import etree
        found["libxml2"]=".".join(str(part) for part in etree.LIBXML_VERSION)
        found["libxslt"]=".".join(str(part) for part in etree.LIBXSLT_VERSION)
    except Exception:pass
    try:
        from PIL import features
        for name in ("freetype2","littlecms2","webp","avif"):
            version=features.version_module(name)
            if version:found[name]=version
        for name in ("jpg_2000","libtiff"):
            version=features.version_codec(name)
            if version:found[name]=version
        for name in ("libjpeg_turbo","zlib_ng","harfbuzz","fribidi","raqm"):
            version=features.version_feature(name)
            if version:found[name]=version
    except Exception:pass
    return found
def native_components(versions):
    nested={}
    for key,package_name,title,cpe_product,license_expression in NATIVE_LIBRARIES:
        version=versions.get(key,"")
        if not version:continue
        component={"type":"library","bom-ref":"native:"+key.replace("_","-"),"name":title,"version":version,"scope":"required","licenses":[{"expression":license_expression}],"properties":properties(bundled_in=package_name,version_source="read from the installed "+package_name+" package")}
        if cpe_product:component["cpe"]="cpe:2.3:a:"+cpe_product+":"+version+":*:*:*:*:*:*:*"
        nested.setdefault("pypi:"+normalize_name(package_name),[]).append(component)
    return nested
def runtime_components(requirements,versions):
    sqlcipher_version=re.match(r"\S+",versions.get("sqlcipher","") or "")
    if not sqlcipher_version:raise SystemExit("sqlcipher3 does not report a SQLCipher version, so this is not a LOYA venv")
    sqlcipher_version=sqlcipher_version.group(0)
    openssl=re.search(r"OpenSSL\s+(\S+)",ssl.OPENSSL_VERSION)
    python_version=platform.python_version()
    components=[
        {"type":"platform","bom-ref":"runtime:cpython","name":"CPython","version":python_version,"scope":"required","cpe":"cpe:2.3:a:python:python:"+python_version+":*:*:*:*:*:*:*","licenses":[{"expression":"PSF-2.0"}],"properties":properties(requires=requirements.get("python",{}).get("requires",""),ci_versions=ci_python_versions(),version_source="the interpreter that built this SBOM",platforms="linux,windows")},
        {"type":"library","bom-ref":"runtime:openssl-cpython","name":"OpenSSL (linked by CPython ssl)","version":openssl.group(1) if openssl else "","scope":"required","cpe":"cpe:2.3:a:openssl:openssl:"+(openssl.group(1) if openssl else "*")+":*:*:*:*:*:*:*","licenses":[{"expression":"Apache-2.0"}],"properties":properties(used_by="HTTPS for updates, CVE sources and AI providers",version_source="ssl.OPENSSL_VERSION of the build interpreter; on Linux the distro build is used")},
        {"type":"library","bom-ref":"runtime:sqlite-stdlib","name":"SQLite (stdlib sqlite3)","version":sqlite3.sqlite_version,"scope":"required","cpe":"cpe:2.3:a:sqlite:sqlite:"+sqlite3.sqlite_version+":*:*:*:*:*:*:*","licenses":[{"expression":"blessing"}],"properties":properties(used_by="only a database opened while sqlcipher3 is not importable, the CVE index included (Cores/db_driver.py); with sqlcipher3 every database and the CVE index use the SQLite inside sqlcipher3 (SA-85)",version_source="sqlite3.sqlite_version of the build interpreter")},
        {"type":"library","bom-ref":"runtime:sqlcipher","name":"SQLCipher","version":sqlcipher_version,"scope":"required","cpe":"cpe:2.3:a:zetetic:sqlcipher:"+sqlcipher_version+":*:*:*:*:*:*:*","licenses":[{"expression":"BSD-3-Clause"}],"properties":properties(edition=versions.get("sqlcipher",""),bundled_in="sqlcipher3 wheel",sqlite_version=versions.get("sqlcipher_sqlite",""),openssl_version=versions.get("sqlcipher_openssl",""),version_source="PRAGMA cipher_version of the installed sqlcipher3")},
        {"type":"platform","bom-ref":"runtime:webview2","name":"Microsoft Edge WebView2 Runtime","scope":"required","properties":properties(platforms="windows",provided_by="the system (evergreen, updated with Microsoft Edge)",used_by="pywebview on Windows")},
        {"type":"platform","bom-ref":"runtime:webkitgtk","name":"WebKitGTK","scope":"required","properties":properties(platforms="linux",provided_by="the distro packages gir1.2-webkit2-4.1 (gir1.2-webkit2-4.0 on older distros) and libwebkit2gtk-4.1",used_by="pywebview on Linux")},
        {"type":"library","bom-ref":"runtime:pygobject","name":"PyGObject","scope":"required","properties":properties(platforms="linux",provided_by="the distro package python3-gi, seen through --system-site-packages",note="the pywebview[gtk] extra is not used")},
    ]
    return components
def application_version():
    try:
        with open(VERSION_PATH,"r",encoding="utf-8") as handle:return handle.read().strip()
    except OSError:return ""
def build_sbom(requirements=None,timestamp=None):
    requirements=load_requirements() if requirements is None else requirements
    python_list,dependencies,unresolved=python_components(requirements)
    versions=probe_native_libraries()
    nested=native_components(versions)
    for component in python_list:
        if component["bom-ref"] in nested:component["components"]=nested[component["bom-ref"]]
    components=python_list+optional_components(requirements)+postgres_server_components(requirements)+vendored_components()+data_components()+runtime_components(requirements,versions)
    version=application_version()
    root={"type":"application","bom-ref":"loya-ng","name":"LOYA NG","version":version,"licenses":[{"license":{"name":"LOYA Note Community License (Honor-Based)"}}],"externalReferences":[{"type":"vcs","url":"https://github.com/emaldos/LOYA"}]}
    direct=["pypi:"+normalize_name(package["name"]) for package in pinned_packages(requirements)]
    top=sorted(set(direct+[component["bom-ref"] for component in components if component["bom-ref"].startswith(("npm:","data:","runtime:","maven:"))]))
    dependencies=[{"ref":"loya-ng","dependsOn":top}]+dependencies
    stamp=timestamp or datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00","Z")
    metadata={"timestamp":stamp,"tools":{"components":[{"type":"application","name":"tools/sbom.py","version":version}]},"component":root,"properties":properties(build_platform=host_platform(),build_python=platform.python_version(),environments="windows and linux, markers evaluated for Python "+"%d.%d"%sys.version_info[:2],unresolved="; ".join(unresolved),scope_meaning="required: ships with every install; optional: optional groups and the PostgreSQL server, used only with storage.engine postgres; excluded: in the venv but not used by LOYA")}
    document={"bomFormat":"CycloneDX","specVersion":SPEC_VERSION,"version":1,"metadata":metadata,"components":components,"dependencies":dependencies}
    digest=hashlib.sha256(json.dumps(components,sort_keys=True).encode("utf-8")).hexdigest()
    document["serialNumber"]="urn:uuid:"+str(uuid.uuid5(uuid.NAMESPACE_URL,"loya-ng-sbom:"+digest))
    return document
def all_components(document):
    stack=list(document.get("components",[]))
    while stack:
        component=stack.pop(0)
        yield component
        stack.extend(component.get("components",[]))
def component_index(document):
    index={}
    for component in all_components(document):
        index[component.get("bom-ref","")]=component
    return index
def coverage_problems(document,requirements=None):
    requirements=load_requirements() if requirements is None else requirements
    problems=[]
    index=component_index(document)
    for package in pinned_packages(requirements):
        reference="pypi:"+normalize_name(package["name"])
        component=index.get(reference)
        if component is None:
            problems.append("Requirements.json package "+package["name"]+" is not in the SBOM")
            continue
        if component.get("scope")!="required":problems.append(package["name"]+" is in the SBOM with scope "+str(component.get("scope")))
        if not version_satisfies(component.get("version",""),package.get("version","")):problems.append(package["name"]+" "+component.get("version","")+" in the SBOM does not satisfy "+package.get("version",""))
    for group_name,_,packages in optional_groups(requirements):
        for package in packages:
            component=index.get("pypi:"+normalize_name(package["name"]))
            if component is None:
                problems.append("optional group "+group_name+" package "+package["name"]+" is not in the SBOM")
                continue
            if not version_satisfies(component.get("version",""),package.get("version","")):problems.append(package["name"]+" "+component.get("version","")+" in the SBOM does not satisfy "+package.get("version",""))
    for reference in [dependency for entry in document.get("dependencies",[]) for dependency in [entry.get("ref","")]+entry.get("dependsOn",[])]:
        if reference not in index and reference!="loya-ng":problems.append("dependency "+reference+" has no component")
    for component in all_components(document):
        if component.get("type")=="library" and component.get("purl","").startswith("pkg:pypi/") and component.get("scope")=="required" and not component.get("version"):problems.append(component.get("name","")+" has no version")
    expected_files=[]
    for folder,_,file_names in os.walk(VENDOR_ROOT):
        expected_files.extend(os.path.join(folder,file_name) for file_name in file_names if file_name!="VENDOR.md")
    packages,_=vendored_packages()
    for package_name,info in packages.items():
        component=index.get("npm:"+package_name)
        if component is None:problems.append("vendored package "+package_name+" is not in the SBOM")
        elif component.get("version")!=info["version"]:problems.append("vendored package "+package_name+" is "+info["version"]+" but the SBOM says "+str(component.get("version")))
    for path in expected_files+data_file_paths():
        reference="file:"+relative_path(path)
        component=index.get(reference)
        if component is None:
            problems.append(relative_path(path)+" is not in the SBOM")
            continue
        recorded=[entry.get("content") for entry in component.get("hashes",[]) if entry.get("alg")=="SHA-256"]
        if recorded!=[sha256_of(path)]:problems.append(relative_path(path)+" changed since the SBOM was built")
    section=postgres_server_pins(requirements)
    windows=section.get("windows") if isinstance(section.get("windows"),dict) else {}
    if windows:
        component=index.get("maven:"+str(windows.get("artifact","")))
        if component is None:problems.append("the PostgreSQL server pin "+str(windows.get("artifact",""))+" is not in the SBOM")
        else:
            if component.get("version")!=windows.get("version"):problems.append("the PostgreSQL server pin is "+str(windows.get("version"))+" but the SBOM says "+str(component.get("version")))
            if [entry.get("content") for entry in component.get("hashes",[]) if entry.get("alg")=="SHA-256"]!=[windows.get("jar_sha256")]:problems.append("the PostgreSQL server jar SHA-256 in the SBOM does not match Requirements.json")
            recorded={item.get("bom-ref","")[len("native:zonky-windows-"):]:item.get("version") for item in component.get("components",[])}
            for key,version in sorted((windows.get("bundled") or {}).items()):
                if recorded.get(key)!=version:problems.append("the PostgreSQL bundled "+key+" "+str(version)+" is not in the SBOM")
    if section.get("linux") and "runtime:postgresql-distribution" not in index:problems.append("the Linux distribution PostgreSQL server is not in the SBOM")
    for reference in ("runtime:cpython","runtime:webview2","runtime:webkitgtk","runtime:sqlcipher"):
        if reference not in index:problems.append("runtime requirement "+reference+" is not in the SBOM")
    return problems
def data_file_paths():
    paths=[os.path.join(ROOT,"Assets","attack","attack-enterprise.json"),os.path.join(ROOT,"Assets","attack","LICENSE.txt"),os.path.join(ROOT,"Assets","cvss","cvss-v4-lookup.json"),os.path.join(ROOT,"Assets","cvss","LICENSE.txt"),os.path.join(ROOT,"UI","js","pages","reporting_cvss4_data.js"),os.path.join(ROOT,"Assets","fonts","LICENSE.txt")]
    fonts_folder=os.path.join(ROOT,"Assets","fonts")
    paths.extend(os.path.join(fonts_folder,file_name) for file_name in sorted(os.listdir(fonts_folder)) if file_name.lower().endswith(".ttf"))
    return paths
def write_sbom(document,path):
    folder=os.path.dirname(os.path.abspath(path))
    if folder:os.makedirs(folder,exist_ok=True)
    with open(path,"w",encoding="utf-8",newline="\n") as handle:
        json.dump(document,handle,indent=1,ensure_ascii=False)
        handle.write("\n")
def load_sbom(path=SBOM_PATH):
    with open(path,"r",encoding="utf-8") as handle:return json.load(handle)
def main(argv=None):
    parser=argparse.ArgumentParser(description="Build the CycloneDX SBOM of LOYA NG from Requirements.json, the running venv, UI/vendor and the bundled data. Run it with the LOYA venv's Python.")
    parser.add_argument("--output",default=SBOM_PATH,help="where to write the SBOM (default Docs/SBOM.json)")
    parser.add_argument("--check",nargs="?",const=SBOM_PATH,default=None,metavar="SBOM",help="check that an SBOM covers Requirements.json, UI/vendor and the bundled data instead of building one")
    arguments=parser.parse_args(sys.argv[1:] if argv is None else argv)
    if arguments.check:
        problems=coverage_problems(load_sbom(arguments.check))
        for problem in problems:print("SBOM: "+problem)
        print(str(len(problems))+" coverage problems in "+arguments.check)
        return 1 if problems else 0
    document=build_sbom()
    problems=coverage_problems(document)
    for problem in problems:print("SBOM: "+problem)
    if problems:return 1
    write_sbom(document,arguments.output)
    print("wrote "+arguments.output+" with "+str(sum(1 for _ in all_components(document)))+" components ("+str(len(document["components"]))+" top level)")
    return 0
if __name__=="__main__":
    sys.exit(main())
