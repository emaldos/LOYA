import os,sys
if __name__=="__main__":sys.path[:]=[entry for entry in sys.path if entry and os.path.abspath(entry)!=os.path.dirname(os.path.abspath(__file__))]
import argparse,collections,hashlib,importlib.util,json,re,zipfile
def load_validator():
    path=os.path.join(os.path.dirname(os.path.abspath(__file__)),"validate_dataset.py")
    existing=sys.modules.get("validate_dataset")
    if existing is not None and os.path.abspath(getattr(existing,"__file__","") or "")==path:return existing
    spec=importlib.util.spec_from_file_location("validate_dataset",path)
    module=importlib.util.module_from_spec(spec)
    previous=sys.dont_write_bytecode
    sys.dont_write_bytecode=True
    try:spec.loader.exec_module(module)
    finally:sys.dont_write_bytecode=previous
    sys.modules["validate_dataset"]=module
    return module
validator=load_validator()
DEFAULT_TOP=20
CHARACTERS_PER_TOKEN=4
DOCUMENT_EXTENSIONS=(".md",".json",".txt",".yaml",".yml",".parquet")
SPLIT_ORDER=validator.SPLITS+(validator.EVALUATION_SPLIT,)
EXIT_CODE_HELP="""exit codes:
  0   statistics printed
  2   wrong command line
  3   the package cannot be read (missing, not a folder or ZIP, encrypted, damaged)
Rows are counted from the JSONL files of each profile; JSON, Markdown, text and Parquet files count as documents.
Token numbers are estimates. Duplicates are counted inside each file. This tool does not check the package:
run validate_dataset.py for that. Nothing in the dataset is ever executed."""
def string_characters(value):
    if isinstance(value,str):return len(value)
    if isinstance(value,dict):return sum(string_characters(item) for item in value.values())
    if isinstance(value,list):return sum(string_characters(item) for item in value)
    return 0
def estimate_tokens(row):return (string_characters(row)+CHARACTERS_PER_TOKEN-1)//CHARACTERS_PER_TOKEN
def row_record_type(row):
    declared=validator.row_field(row,"record_type")
    if isinstance(declared,str) and declared:return declared
    for candidate in validator.row_record_ids(row):
        if re.match(validator.RECORD_ID_PATTERN,candidate):return candidate.split(":",1)[0]
    return "unknown"
def ranked(counter,top=0):
    items=sorted(counter.items(),key=lambda item:(-item[1],item[0]))
    return dict(items[:top] if top>0 else items)
def count_file(package,name,profile,totals,splits,record_types,tags,tokens,duplicates):
    split=validator.split_for_path(name)
    seen_rows=set();seen_ids=set();seen_hashes=set()
    for _,row,problem in validator.iter_jsonl(package,name):
        if problem=="blank_line":continue
        if problem:totals["invalid_lines"]+=1;continue
        profile["rows"]+=1;totals["rows"]+=1
        if split:profile["splits"][split]=profile["splits"].get(split,0)+1;splits[split]+=1
        record_types[row_record_type(row)]+=1
        row_tags=validator.row_field(row,"tags")
        for tag in row_tags if isinstance(row_tags,list) else ():
            if isinstance(tag,str):tags[tag]+=1
        declared=validator.row_field(row,"token_estimate")
        if validator.is_integer(declared) and declared>=0:tokens["declared_rows"]+=declared;tokens["rows_with_estimate"]+=1
        tokens["computed"]+=estimate_tokens(row)
        fingerprint=hashlib.sha256(validator.canonical_json(row).encode("utf-8")).hexdigest()
        if fingerprint in seen_rows:duplicates["exact_rows"]+=1
        seen_rows.add(fingerprint)
        for value,seen,key in ((row.get("id"),seen_ids,"ids"),(row.get("content_hash"),seen_hashes,"content_hashes")):
            if not isinstance(value,str):continue
            if value in seen:duplicates[key]+=1
            seen.add(value)
def compute_statistics(path,top=DEFAULT_TOP):
    with validator.Package(path) as package:
        manifest,manifest_problem=validator.load_manifest(package)
        manifest=manifest if isinstance(manifest,dict) else {}
        entries=validator.manifest_file_entries(manifest)
        profiles={};splits=collections.Counter();record_types=collections.Counter();tags=collections.Counter();formats=collections.Counter()
        totals={"files":0,"bytes":0,"rows":0,"invalid_lines":0,"skipped_unsafe":len(package.problems)}
        tokens={"label":validator.TOKEN_ESTIMATE_LABEL,"declared_rows":0,"rows_with_estimate":0,"computed":0,"characters_per_token":CHARACTERS_PER_TOKEN,"manifest":manifest.get("token_estimates")}
        duplicates={"exact_rows":0,"ids":0,"content_hashes":0}
        for name in package.names():
            if not validator.is_safe_relative_path(name):totals["skipped_unsafe"]+=1;continue
            extension=os.path.splitext(name)[1].lower()
            totals["files"]+=1;totals["bytes"]+=package.size(name);formats[extension.lstrip(".") or "none"]+=1
            profile_id=validator.profile_for_path(name,entries.get(name))
            if profile_id is None:continue
            profile=profiles.setdefault(profile_id,{"files":0,"rows":0,"documents":0,"splits":{}})
            profile["files"]+=1
            if extension==".jsonl":count_file(package,name,profile,totals,splits,record_types,tags,tokens,duplicates)
            elif extension in DOCUMENT_EXTENSIONS:profile["documents"]+=1
        for profile in profiles.values():profile["splits"]={split:profile["splits"][split] for split in SPLIT_ORDER if split in profile["splits"]}
        return {"package":{"source":str(path),"kind":package.kind,"manifest":manifest_problem or "ok","format":manifest.get("format"),"format_version":manifest.get("format_version"),"dataset_name":manifest.get("dataset_name"),"dataset_version":manifest.get("dataset_version"),"profiles":manifest.get("profiles")},"totals":totals,"formats":dict(sorted(formats.items())),"profiles":{key:profiles[key] for key in sorted(profiles)},"splits":{split:splits[split] for split in SPLIT_ORDER if split in splits},"record_types":ranked(record_types),"tags":ranked(tags,top),"distinct_tags":len(tags),"tokens":tokens,"duplicates":duplicates}
def joined(mapping):return ", ".join(validator.safe_text(key,60)+" "+str(value) for key,value in mapping.items()) or "none"
def format_statistics(statistics,top=DEFAULT_TOP):
    package=statistics["package"];totals=statistics["totals"];tokens=statistics["tokens"];duplicates=statistics["duplicates"]
    name=validator.safe_text(package["dataset_name"] or "unnamed dataset")
    version=validator.safe_text(package["dataset_version"] or "unknown version")
    lines=[f"Dataset {name} {version} ({validator.safe_text(package['format'] or 'no format')} format {package['format_version']}, {package['kind']}, manifest {package['manifest']})"]
    lines.append(f"Files: {totals['files']} ({totals['bytes']} bytes), rows: {totals['rows']}, invalid lines: {totals['invalid_lines']}, unsafe entries skipped: {totals['skipped_unsafe']}")
    lines.append("Formats: "+joined(statistics["formats"]))
    lines.append("Profiles:" if statistics["profiles"] else "Profiles: none")
    for profile_id,profile in statistics["profiles"].items():lines.append(f"  {profile_id}: {profile['files']} files, {profile['rows']} rows, {profile['documents']} documents"+(" ("+joined(profile["splits"])+")" if profile["splits"] else ""))
    lines.append("Splits: "+joined(statistics["splits"]))
    lines.append("Record types: "+joined(statistics["record_types"]))
    lines.append(f"Tags (top {top} of {statistics['distinct_tags']}): "+joined(statistics["tags"]) if top>0 else f"Tags ({statistics['distinct_tags']}): "+joined(statistics["tags"]))
    lines.append(f"Tokens ({tokens['label']}): {tokens['declared_rows']} declared by {tokens['rows_with_estimate']} rows, {tokens['computed']} computed from text length ({tokens['characters_per_token']} characters per token)")
    if tokens["manifest"] is not None:lines.append("Manifest token estimates: "+json.dumps(tokens["manifest"],ensure_ascii=False,sort_keys=True))
    lines.append(f"Duplicates inside files: {duplicates['exact_rows']} exact rows, {duplicates['ids']} ids, {duplicates['content_hashes']} content hashes")
    return "\n".join(lines)
def build_parser():
    parser=argparse.ArgumentParser(prog="dataset_statistics.py",description="Show statistics of a LOYA AI Futures dataset package (folder or ZIP) without LOYA: counts per profile, split, record type and tag, token estimates and duplicates. Python standard library only.",epilog=EXIT_CODE_HELP,formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("package",help="dataset folder or .zip file")
    parser.add_argument("--json",action="store_true",help="print the statistics as JSON")
    parser.add_argument("--top",type=int,default=DEFAULT_TOP,help="tags to show (default 20, 0 for all)")
    return parser
def main(argv=None):
    arguments=build_parser().parse_args(argv)
    validator.prepare_output()
    try:statistics=compute_statistics(arguments.package,arguments.top)
    except validator.PackageError as error:
        print(str(error),file=sys.stderr)
        return error.exit_code
    except (zipfile.BadZipFile,OSError,EOFError):
        print("The package could not be read to the end.",file=sys.stderr)
        return validator.EXIT_UNREADABLE
    print(json.dumps(statistics,indent=2,ensure_ascii=False) if arguments.json else format_statistics(statistics,arguments.top))
    return validator.EXIT_OK
if __name__=="__main__":sys.exit(main())
