import argparse,base64,getpass,json,os,sys
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:sys.path.insert(0,ROOT)
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from Cores.Services.plugins import manifest as plugin_manifest
PASSPHRASE_VARIABLE="LOYA_PLUGIN_SIGNING_PASSPHRASE"
AUTHOR_KEYS=("id","name","version","author","description","min_loya_version","kinds","permissions")
def read_passphrase(confirm=False):
    value=os.environ.get(PASSPHRASE_VARIABLE)
    if value is not None:return value.encode("utf-8")
    first=getpass.getpass("Plugin signing key passphrase: ")
    if confirm and getpass.getpass("Type the passphrase again: ")!=first:raise ValueError("The passphrases do not match.")
    return first.encode("utf-8")
def _inside(path,folder):return os.path.normcase(os.path.realpath(path)).startswith(os.path.normcase(os.path.realpath(folder))+os.sep)
def public_key_text(private_key):return base64.b64encode(private_key.public_key().public_bytes(serialization.Encoding.Raw,serialization.PublicFormat.Raw)).decode("ascii")
def fingerprint_of_key(private_key):return plugin_manifest.fingerprint_of(base64.b64decode(public_key_text(private_key)))
def create_key_pair(private_key_path,passphrase):
    if not passphrase:raise ValueError("A passphrase is required to protect the private key.")
    if _inside(private_key_path,ROOT):raise ValueError("Keep the private key outside the LOYA NG folder, so it can never be committed or packaged.")
    if os.path.exists(private_key_path):raise FileExistsError(private_key_path+" already exists, nothing was written.")
    key=Ed25519PrivateKey.generate()
    pem=key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.BestAvailableEncryption(passphrase))
    folder=os.path.dirname(os.path.abspath(private_key_path))
    if folder:os.makedirs(folder,mode=0o700,exist_ok=True)
    descriptor=os.open(private_key_path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,"O_BINARY",0),0o600)
    with os.fdopen(descriptor,"wb") as handle:handle.write(pem)
    return key
def load_private_key(private_key_path,passphrase=None):
    with open(private_key_path,"rb") as handle:data=handle.read()
    encrypted=b"ENCRYPTED" in data
    if encrypted and passphrase is None:passphrase=read_passphrase()
    key=serialization.load_pem_private_key(data,password=passphrase if encrypted else None)
    if not isinstance(key,Ed25519PrivateKey):raise ValueError("The key file does not hold an Ed25519 private key.")
    return key
def _draft(folder):
    path=os.path.join(folder,plugin_manifest.MANIFEST_NAME)
    if not os.path.isfile(path):raise ValueError("Write "+plugin_manifest.MANIFEST_NAME+" in the plugin folder first (id, name, version, author, description, min_loya_version, kinds, permissions).")
    with open(path,"r",encoding="utf-8") as handle:data=json.load(handle)
    if not isinstance(data,dict):raise ValueError(plugin_manifest.MANIFEST_NAME+" must hold a JSON object.")
    return {key:data[key] for key in AUTHOR_KEYS if key in data}
def sign_folder(folder,private_key,output=None):
    folder=os.path.abspath(folder)
    if not os.path.isdir(folder):raise ValueError("Pick the plugin folder.")
    for name in os.listdir(folder):
        if name.lower().endswith((".key",".pem")):raise ValueError("The plugin folder holds "+name+". Keep keys out of the plugin folder.")
    manifest=dict(_draft(folder),format=plugin_manifest.FORMAT,format_version=plugin_manifest.FORMAT_VERSION)
    files=[]
    for name in plugin_manifest.CONTENT_NAMES:
        path=os.path.join(folder,name)
        if os.path.islink(path):raise ValueError(name+" is a link. Put the real file in the plugin folder.")
        if not os.path.isfile(path):continue
        with open(path,"rb") as handle:data=handle.read()
        files.append({"path":name,"size":len(data),"sha256":plugin_manifest.sha256(data)})
    public=public_key_text(private_key)
    manifest["files"]=files
    manifest["signing"]={"algorithm":"Ed25519","public_key":public,"key_fingerprint":fingerprint_of_key(private_key)}
    manifest_bytes=plugin_manifest.canonical_bytes(manifest)
    signature=base64.b64encode(private_key.sign(plugin_manifest.signed_bytes(manifest_bytes))).decode("ascii")+"\n"
    with open(os.path.join(folder,plugin_manifest.MANIFEST_NAME),"wb") as handle:handle.write(manifest_bytes)
    with open(os.path.join(folder,plugin_manifest.SIGNATURE_NAME),"w",encoding="ascii",newline="\n") as handle:handle.write(signature)
    checked=plugin_manifest.verify(plugin_manifest.read_folder(folder))
    if output:
        if _inside(output,folder):raise ValueError("Write the package outside the plugin folder.")
        with open(output,"wb") as handle:handle.write(plugin_manifest.build_zip(checked["files"]))
    return checked
def verify_path(path):return plugin_manifest.verify(plugin_manifest.read_package(path))
def main(arguments=None):
    parser=argparse.ArgumentParser(description="Sign LOYA NG plugins with an Ed25519 key.")
    commands=parser.add_subparsers(dest="command",required=True)
    keygen=commands.add_parser("keygen",help="create a new plugin signing key pair")
    keygen.add_argument("--private-key",required=True,help="where to write the passphrase protected private key (keep it outside the plugin folder and the LOYA NG folder)")
    sign=commands.add_parser("sign",help="fill the file list of manifest.json, sign it and write manifest.sig")
    sign.add_argument("folder")
    sign.add_argument("--private-key",required=True)
    sign.add_argument("--output",help="also write a ."+plugin_manifest.EXTENSION+" package here")
    verify=commands.add_parser("verify",help="check the signature and file hashes of a plugin folder or package")
    verify.add_argument("path")
    options=parser.parse_args(arguments)
    try:
        if options.command=="keygen":
            key=create_key_pair(options.private_key,read_passphrase(confirm=True))
            print("Private key written to "+options.private_key)
            print("Public key: "+public_key_text(key))
            print("Fingerprint (give it to your users over another channel): "+plugin_manifest.fingerprint_text(fingerprint_of_key(key)))
        elif options.command=="sign":
            checked=sign_folder(options.folder,load_private_key(options.private_key),options.output)
            print("Signed %s %s with key %s"%(checked["manifest"]["id"],checked["manifest"]["version"],checked["key"]["fingerprint_text"]))
            if options.output:print("Package written to "+options.output)
        else:
            checked=verify_path(options.path)
            print("Signature OK: %s %s, key %s"%(checked["manifest"]["id"],checked["manifest"]["version"],checked["key"]["fingerprint_text"]))
    except (OSError,ValueError) as error:
        print("Error: "+str(error),file=sys.stderr)
        return 1
    return 0
if __name__=="__main__":
    sys.exit(main())
