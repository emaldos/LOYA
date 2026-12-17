import argparse,datetime,hashlib,os,shutil,subprocess,sys,tempfile,zipfile,zlib
DOS_EPOCH=315532800
DOS_LAST=4354819198
FILE_MODE=0o100644
EXECUTABLE_MODE=0o100755
DIRECTORY_MODE=0o40755
UNIX_SYSTEM=3
DIRECTORY_FLAG=0x10
COMPRESSION_LEVEL=9
COMPRESSIONS=("deflate","stored")
STORED_SUFFIXES=(".xz",".zip",".gz",".bz2",".7z",".png",".jpg",".jpeg",".gif",".webp",".ico",".woff",".woff2",".bloom")
CHUNK=1024*1024
class BuildError(Exception):pass
def run_git(repository,*arguments,input_bytes=None):
    result=subprocess.run(["git","-C",repository,*arguments],input=input_bytes,capture_output=True,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    if result.returncode!=0:raise BuildError("git "+" ".join(arguments[:3])+" failed: "+result.stderr.decode("utf-8","replace").strip()[:400])
    return result.stdout
def resolve_commit(repository,commit):return run_git(repository,"rev-parse","--verify",commit+"^{commit}").decode("ascii").strip()
def commit_epoch(repository,commit):return int(run_git(repository,"log","-1","--format=%ct",commit).decode("ascii").strip())
def source_epoch(repository,commit,environment=None):
    environment=os.environ if environment is None else environment
    value=str(environment.get("SOURCE_DATE_EPOCH") or "").strip()
    epoch=int(value) if value.isdigit() else commit_epoch(repository,commit)
    return min(max(epoch,DOS_EPOCH),DOS_LAST)
def zip_time(epoch):
    moment=datetime.datetime.fromtimestamp(min(max(int(epoch),DOS_EPOCH),DOS_LAST),datetime.timezone.utc)
    return (moment.year,moment.month,moment.day,moment.hour,moment.minute,moment.second-moment.second%2)
def tree_entries(repository,commit):
    entries=[]
    for record in run_git(repository,"-c","core.quotepath=false","ls-tree","-r","-z","--full-tree",commit).split(b"\0"):
        if not record:continue
        header,_tab,path=record.partition(b"\t")
        mode,kind,object_id=header.decode("ascii").split()
        if kind!="blob":continue
        entries.append((path.decode("utf-8"),int(mode,8),object_id))
    return entries
def read_blobs(repository,object_ids):
    if not object_ids:return {}
    output=run_git(repository,"cat-file","--batch",input_bytes=("\n".join(object_ids)+"\n").encode("ascii"))
    blobs={};position=0
    while position<len(output):
        line_end=output.index(b"\n",position)
        object_id,kind,size=output[position:line_end].decode("ascii").split()
        if kind!="blob":raise BuildError(object_id+" is a "+kind+", not a blob")
        start=line_end+1;end=start+int(size)
        blobs[object_id]=output[start:end]
        position=end+1
    return blobs
def entry_mode(path,git_mode):
    if git_mode==0o120000:raise BuildError(path+" is a symbolic link: the updater refuses links in a package")
    return EXECUTABLE_MODE if git_mode&0o111 else FILE_MODE
def safe_name(name):
    parts=name.split("/")
    if not name or name.startswith("/") or "\\" in name or ":" in parts[0] or any(part in ("",".","..") for part in parts):raise BuildError("unsafe path in the package: "+name)
    return name
def compression_for(name,compression):
    if compression=="stored" or name.lower().endswith(STORED_SUFFIXES):return zipfile.ZIP_STORED
    return zipfile.ZIP_DEFLATED
def directory_names(names):
    folders=set()
    for name in names:
        parts=name.split("/")[:-1]
        for depth in range(1,len(parts)+1):folders.add("/".join(parts[:depth])+"/")
    return folders
def make_info(name,mode,date_time,compress_type):
    info=zipfile.ZipInfo(name,date_time)
    info.create_system=UNIX_SYSTEM
    info.external_attr=(mode<<16)|(DIRECTORY_FLAG if name.endswith("/") else 0)
    info.compress_type=compress_type
    return info
def read_file(path):
    with open(path,"rb") as handle:return handle.read()
def package_members(repository,commit,prefix,extras):
    prefix=prefix.strip("/")+"/" if prefix.strip("/") else ""
    members={}
    entries=tree_entries(repository,commit)
    blobs=read_blobs(repository,sorted({object_id for _path,_mode,object_id in entries}))
    for path,git_mode,object_id in entries:members[safe_name(prefix+path)]=(entry_mode(path,git_mode),blobs[object_id])
    for relative,source in sorted((extras or {}).items()):
        name=safe_name(prefix+safe_name(relative))
        if name in members:raise BuildError(name+" is already in the commit, an extra file cannot replace it")
        members[name]=(FILE_MODE,read_file(source))
    for folder in directory_names(members):members.setdefault(folder,(DIRECTORY_MODE,b""))
    return members
def write_members(output_path,members,epoch,compression="deflate"):
    if compression not in COMPRESSIONS:raise BuildError("compression must be one of "+", ".join(COMPRESSIONS))
    date_time=zip_time(epoch)
    folder=os.path.dirname(os.path.abspath(output_path))
    os.makedirs(folder,exist_ok=True)
    descriptor,temporary=tempfile.mkstemp(prefix=".reproducible-",suffix=".zip",dir=folder)
    os.close(descriptor)
    try:
        with zipfile.ZipFile(temporary,"w",allowZip64=True) as archive:
            for name in sorted(members):
                mode,data=members[name]
                kind=zipfile.ZIP_STORED if name.endswith("/") else compression_for(name,compression)
                archive.writestr(make_info(name,mode,date_time,kind),data,compress_type=kind,compresslevel=COMPRESSION_LEVEL if kind==zipfile.ZIP_DEFLATED else None)
        os.replace(temporary,output_path)
    finally:
        if os.path.exists(temporary):os.remove(temporary)
    return file_sha256(output_path)
def file_sha256(path):
    digest=hashlib.sha256()
    with open(path,"rb") as handle:
        for chunk in iter(lambda:handle.read(CHUNK),b""):digest.update(chunk)
    return digest.hexdigest()
def toolchain():return {"python":sys.version.split()[0],"zlib":getattr(zlib,"ZLIB_RUNTIME_VERSION",zlib.ZLIB_VERSION)}
def build(repository,commit,prefix,output_path,extras=None,compression="deflate",epoch=None):
    commit=resolve_commit(repository,commit)
    epoch=source_epoch(repository,commit) if epoch is None else int(epoch)
    sha256=write_members(output_path,package_members(repository,commit,prefix,extras),epoch,compression)
    return {"path":os.path.abspath(output_path),"sha256":sha256,"size":os.path.getsize(output_path),"commit":commit,"epoch":epoch,"compression":compression,**toolchain()}
def copy_with_new_time(source,target,offset):
    shutil.copyfile(source,target)
    stamp=os.path.getmtime(source)+offset
    os.utime(target,(stamp,stamp))
    return target
def check(repository,commit,prefix,extras=None,compression="deflate",work=None):
    work=os.path.abspath(work) if work else tempfile.mkdtemp(prefix="loya-reproducible-")
    os.makedirs(work,exist_ok=True)
    name=(prefix.strip("/") or "package")+".zip"
    results=[]
    try:
        for round_number,offset in ((1,0),(2,86400*3)):
            folder=os.path.join(work,"build-"+str(round_number))
            if os.path.isdir(folder):shutil.rmtree(folder)
            os.makedirs(os.path.join(folder,"extras"))
            copies={relative:copy_with_new_time(source,os.path.join(folder,"extras",str(index)+"-"+os.path.basename(source)),offset) for index,(relative,source) in enumerate(sorted((extras or {}).items()))}
            results.append(build(repository,commit,prefix,os.path.join(folder,name),copies,compression))
        same=results[0]["sha256"]==results[1]["sha256"]
        return {"same":same,"sha256":results[0]["sha256"],"second_sha256":results[1]["sha256"],"size":results[0]["size"],"commit":results[0]["commit"],"epoch":results[0]["epoch"],"compression":compression,"work":work,**toolchain()}
    finally:
        for round_number in (1,2):
            folder=os.path.join(work,"build-"+str(round_number),"extras")
            if os.path.isdir(folder):shutil.rmtree(folder,ignore_errors=True)
def parse_extras(values):
    extras={}
    for value in values or []:
        relative,separator,source=value.partition("=")
        if not separator or not relative.strip() or not source.strip():raise BuildError("--extra takes NAME=PATH, for example Assets/cve/cve-index.json=D:/cve/cve-index.json")
        if not os.path.isfile(source):raise BuildError("--extra file not found: "+source)
        extras[relative.strip()]=os.path.abspath(source)
    return extras
def main(arguments=None):
    parser=argparse.ArgumentParser(description="Build the LOYA NG release zip so the same commit and files always give the same bytes, or build it twice and compare.")
    parser.add_argument("mode",choices=("build","check"),help="build: write one zip. check: build twice in separate folders and compare the SHA-256")
    parser.add_argument("--repo",default=os.path.dirname(os.path.dirname(os.path.abspath(__file__))),help="git checkout (default: this one)")
    parser.add_argument("--commit",default="HEAD",help="commit, branch or tag (default HEAD)")
    parser.add_argument("--prefix",default="",help="top folder inside the zip, for example LOYA-NG-v3.1.0")
    parser.add_argument("--out",default="",help="build: zip path. check: work folder (default a new temp folder)")
    parser.add_argument("--extra",action="append",default=[],help="NAME=PATH, a file outside git to add under the prefix (repeatable)")
    parser.add_argument("--compression",choices=COMPRESSIONS,default="deflate",help="deflate (default, same bytes with the same zlib) or stored (same bytes on every machine)")
    options=parser.parse_args(arguments)
    try:
        extras=parse_extras(options.extra)
        if options.mode=="build":
            if not options.out:raise BuildError("build needs --out")
            result=build(options.repo,options.commit,options.prefix,options.out,extras,options.compression)
            print(result["sha256"]+"  "+str(result["size"])+"  "+result["path"])
            print("commit "+result["commit"]+", time "+str(result["epoch"])+", "+result["compression"]+", python "+result["python"]+", zlib "+result["zlib"])
            return 0
        result=check(options.repo,options.commit,options.prefix,extras,options.compression,options.out or None)
        print("first  "+result["sha256"])
        print("second "+result["second_sha256"])
        print(("SAME: the zip is reproducible" if result["same"] else "DIFFERENT: the zip is not reproducible")+" ("+str(result["size"])+" bytes, commit "+result["commit"][:12]+", "+result["compression"]+", python "+result["python"]+", zlib "+result["zlib"]+")")
        return 0 if result["same"] else 1
    except BuildError as error:
        print("error: "+str(error),file=sys.stderr)
        return 2
if __name__=="__main__":sys.exit(main())
