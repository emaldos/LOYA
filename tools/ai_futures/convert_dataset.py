import os,sys
if __name__=="__main__":sys.path[:]=[entry for entry in sys.path if entry and os.path.abspath(entry)!=os.path.dirname(os.path.abspath(__file__))]
import argparse,importlib.util,json,tempfile,zipfile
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
TARGET_FORMATS=("jsonl","json","md","parquet")
SOURCE_FORMATS={".jsonl":"jsonl",".json":"json",".parquet":"parquet"}
PACKAGE_EXTENSIONS=(validator.PACKAGE_ZIP_EXTENSION,validator.PACKAGE_ENCRYPTED_EXTENSION)
TITLE_FIELDS=("title","name","heading")
BODY_FIELDS=("content","text","markdown","document","body")
METADATA_FIELDS=(("id","Id"),("record_type","Record type"),("record_ids","Records"),("entity_id","Entity"),("category_path","Category"),("tags","Tags"),("platform","Platform"),("technology","Technology"),("severity","Severity"),("confidence","Confidence"),("assessment","Assessment"),("split","Split"),("token_estimate","Tokens (estimated)"))
PARQUET_MISSING="Parquet needs the optional pyarrow package (pip install pyarrow). JSONL, JSON and Markdown work without it."
EXIT_CODE_HELP="""exit codes:
  0       converted
  2       wrong command line, or a conversion that is not supported (Markdown back to rows, same format)
  3       the source cannot be read
  3 to 8  a package did not pass validate_dataset.py (same codes; --no-verify skips that check)
  7       a row is not valid JSON or cannot be written in the target format
  9       Parquet was asked for but pyarrow is not installed
  10      the output exists (use --force), lies inside the package, or cannot be written
Rows are copied as data: nothing in the dataset is ever executed or evaluated."""
class ConversionError(Exception):
    def __init__(self,message,exit_code):
        super().__init__(message)
        self.exit_code=exit_code
def parquet_modules():
    try:
        import pyarrow
        import pyarrow.parquet as parquet
    except ImportError:raise ConversionError(PARQUET_MISSING,validator.EXIT_MISSING_DEPENDENCY)
    return pyarrow,parquet
def parquet_available():
    try:return importlib.util.find_spec("pyarrow") is not None
    except (ImportError,ValueError):return False
def source_format(name):
    extension=os.path.splitext(str(name))[1].lower()
    if extension==".md":raise ConversionError("Markdown cannot be turned back into dataset rows.",validator.EXIT_USAGE)
    if extension not in SOURCE_FORMATS:raise ConversionError("Only .jsonl, .json and .parquet files can be converted.",validator.EXIT_USAGE)
    return SOURCE_FORMATS[extension]
def compact(value):
    try:return json.dumps(value,ensure_ascii=False,separators=(",",":"),allow_nan=False,default=str)
    except ValueError:raise ConversionError("A row holds NaN or infinite numbers, which JSON cannot hold.",validator.EXIT_CONTENT)
def jsonl_rows(handle,label):
    for number,row,problem in validator.parse_jsonl_lines(enumerate(handle,1)):
        if problem in ("not_utf8","bad_json","line_too_long"):raise ConversionError(f"{validator.safe_text(label)} line {number}: {validator.LINE_MESSAGES[problem]}",validator.EXIT_CONTENT)
        if problem!="blank_line":yield row
def read_rows(handle,file_format,label):
    if file_format=="jsonl":return jsonl_rows(handle,label)
    data=handle.read()
    if file_format=="json":
        try:value=validator.parse_json(data.decode("utf-8"))
        except (ValueError,UnicodeDecodeError,RecursionError):raise ConversionError(validator.safe_text(label)+" is not valid JSON.",validator.EXIT_CONTENT)
        return iter(value if isinstance(value,list) else [value])
    pyarrow,parquet=parquet_modules()
    try:return iter(parquet.read_table(pyarrow.BufferReader(data)).to_pylist())
    except (ValueError,OSError,TypeError):raise ConversionError(validator.safe_text(label)+" is not a readable Parquet file.",validator.EXIT_CONTENT)
def one_line(value):return " ".join(str(value).split())
def fence(text,language=""):
    longest=run=0
    for character in text:
        run=run+1 if character=="`" else 0
        longest=max(longest,run)
    marker="`"*max(3,longest+1)
    return marker+language+"\n"+text+"\n"+marker
def first_text(row,fields):
    for field in fields:
        value=validator.row_field(row,field)
        if isinstance(value,str) and value.strip():return value
    return None
def as_text(value):return value if isinstance(value,str) else compact(value)
def cell(field,value):
    if isinstance(value,list):text=(" / " if field=="category_path" else ", ").join(as_text(item) for item in value)
    else:text=as_text(value)
    return one_line(text).replace("|","\\|")
def conversation_text(messages):return "\n\n".join("**"+one_line(message.get("role") or "message")+":** "+as_text(message.get("content","")) for message in messages if isinstance(message,dict))
def row_body(row):
    body=first_text(row,BODY_FIELDS)
    if body is None and isinstance(row.get("messages"),list):body=conversation_text(row["messages"])
    if body is None and all(field in row for field in validator.DPO_FIELDS):body="\n\n".join("**"+field.capitalize()+":** "+(conversation_text(row[field]) if isinstance(row[field],list) else as_text(row[field])) for field in validator.DPO_FIELDS)
    return body if body is not None else fence(json.dumps(row,ensure_ascii=False,indent=2,sort_keys=True,default=str),"json")
def metadata_rows(row):
    lines=[]
    for field,label in METADATA_FIELDS:
        value=validator.row_field(row,field)
        if value not in (None,"",[],{}):lines.append("| "+label+" | "+cell(field,value)+" |")
    source=validator.row_field(row,"source")
    if isinstance(source,dict) and source.get("key"):lines.append("| Source | "+cell("source",source["key"])+" |")
    references=validator.row_field(row,"references")
    if isinstance(references,list) and references:lines.append("| References | "+cell("references",[item.get("url") or item.get("value") or "" if isinstance(item,dict) else item for item in references])+" |")
    return lines
def markdown_section(row,position):
    if not isinstance(row,dict):return f"## Row {position}\n\n"+fence(json.dumps(row,ensure_ascii=False,indent=2,default=str),"json")+"\n"
    parts=["## "+one_line(first_text(row,TITLE_FIELDS) or f"Row {position}"),row_body(row).strip("\n")]
    lines=metadata_rows(row)
    if lines:parts.append("| Field | Value |\n|---|---|\n"+"\n".join(lines))
    return "\n\n".join(parts)+"\n"
def write_jsonl(rows,handle,label):
    count=0
    for row in rows:handle.write(compact(row)+"\n");count+=1
    return count
def write_json(rows,handle,label):
    count=0
    for row in rows:handle.write(("," if count else "[")+"\n"+compact(row));count+=1
    handle.write("\n]\n" if count else "[]\n")
    return count
def write_markdown(rows,handle,label):
    handle.write("# "+one_line(label)+"\n")
    count=0
    for row in rows:
        count+=1
        handle.write("\n"+markdown_section(row,count))
    return count
TEXT_WRITERS={"jsonl":write_jsonl,"json":write_json,"md":write_markdown}
def write_output(output_path,target,rows,label):
    folder=os.path.dirname(os.path.abspath(output_path))
    os.makedirs(folder,exist_ok=True)
    descriptor,temporary=tempfile.mkstemp(prefix=".convert-",suffix=".part",dir=folder)
    try:
        if target=="parquet":
            os.close(descriptor)
            pyarrow,parquet=parquet_modules()
            items=list(rows)
            try:table=pyarrow.Table.from_pylist(items)
            except (ValueError,TypeError):raise ConversionError("These rows do not fit one Parquet table.",validator.EXIT_CONTENT)
            parquet.write_table(table,temporary)
            count=len(items)
        else:
            with os.fdopen(descriptor,"w",encoding="utf-8",newline="\n") as handle:count=TEXT_WRITERS[target](rows,handle,label)
        os.replace(temporary,output_path)
        return count
    except BaseException:
        try:os.remove(temporary)
        except OSError:pass
        raise
def is_package(path):return os.path.isdir(path) or str(path).lower().endswith(PACKAGE_EXTENSIONS)
def convert_file(source,target,output,force=False):
    file_format=source_format(source)
    if file_format==target:raise ConversionError("The file is already "+target+".",validator.EXIT_USAGE)
    if os.path.isdir(output):raise ConversionError("The output is a folder; give a file name.",validator.EXIT_OUTPUT)
    if os.path.exists(output):
        if os.path.samefile(source,output):raise ConversionError("The output cannot be the source file.",validator.EXIT_OUTPUT)
        if not force:raise ConversionError("The output already exists; use --force to replace it.",validator.EXIT_OUTPUT)
    try:handle=open(source,"rb")
    except OSError:raise ConversionError("Cannot read the source file.",validator.EXIT_UNREADABLE)
    label=os.path.basename(source)
    with handle:return [(output,write_output(output,target,read_rows(handle,file_format,label),label))],[]
def select_files(package,target,requested):
    if requested:
        for name in requested:
            if not validator.is_safe_relative_path(name) or name not in package.entries:raise ConversionError("The package has no file "+validator.safe_text(name)+".",validator.EXIT_USAGE)
            if source_format(name)==target:raise ConversionError(validator.safe_text(name)+" is already "+target+".",validator.EXIT_USAGE)
        return list(requested),[]
    chosen=[];skipped=[]
    for name in package.names():
        extension=os.path.splitext(name)[1].lower()
        if not validator.is_safe_relative_path(name) or validator.profile_for_path(name) is None or extension not in SOURCE_FORMATS or SOURCE_FORMATS[extension]==target:continue
        if SOURCE_FORMATS[extension]=="parquet" and not parquet_available():skipped.append(name);continue
        chosen.append(name)
    return chosen,skipped
def output_plan(names,target):
    plan=[];used=set()
    for name in names:
        relative=os.path.splitext(name)[0]+validator.FILE_EXTENSIONS[target]
        if relative in used:relative=name+validator.FILE_EXTENSIONS[target]
        used.add(relative)
        plan.append((name,relative))
    return plan
def convert_package(source,target,output,files=(),force=False,verify=True):
    if verify:
        report=validator.validate_package(source)
        if report.exit_code:raise ConversionError(f"The package did not pass validation (exit code {report.exit_code}: {', '.join(report.codes())}). Run validate_dataset.py on it for details, or pass --no-verify.",report.exit_code)
    output=os.path.abspath(output)
    root=os.path.abspath(source)
    if os.path.isdir(root) and (output==root or output.startswith(root.rstrip(os.sep)+os.sep)):raise ConversionError("Write the output outside the package folder.",validator.EXIT_OUTPUT)
    if os.path.isfile(output):raise ConversionError("The output for a package is a folder, not a file.",validator.EXIT_OUTPUT)
    if os.path.isdir(output) and os.listdir(output) and not force:raise ConversionError("The output folder is not empty; use --force to write into it.",validator.EXIT_OUTPUT)
    with validator.Package(source) as package:
        names,skipped=select_files(package,target,files)
        if not names:raise ConversionError("Nothing in the package converts to "+target+".",validator.EXIT_USAGE)
        results=[]
        for name,relative in output_plan(names,target):
            destination=os.path.join(output,*relative.split("/"))
            with package.open(name) as handle:results.append((destination,write_output(destination,target,read_rows(handle,source_format(name),name),name)))
        return results,skipped
def convert(source,target,output,files=(),force=False,verify=True):
    if target not in TARGET_FORMATS:raise ConversionError("Unknown target format.",validator.EXIT_USAGE)
    if target=="parquet":parquet_modules()
    if not os.path.exists(source):raise ConversionError("Nothing found at "+str(source)+".",validator.EXIT_UNREADABLE)
    if is_package(source):return convert_package(source,target,output,files,force,verify)
    if files:raise ConversionError("--file only works with a dataset package.",validator.EXIT_USAGE)
    return convert_file(source,target,output,force)
def build_parser():
    parser=argparse.ArgumentParser(prog="convert_dataset.py",description="Convert LOYA AI Futures dataset files without LOYA: JSONL to JSON and back, JSONL or JSON to Markdown for RAG, and to or from Parquet when pyarrow is installed. The source is one .jsonl, .json or .parquet file, or a dataset package (folder or ZIP), which is validated first. Python standard library only, pyarrow is optional.",epilog=EXIT_CODE_HELP,formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("source",help="a .jsonl, .json or .parquet file, or a dataset folder or .zip")
    parser.add_argument("--to",required=True,choices=TARGET_FORMATS,help="target format")
    parser.add_argument("--output","-o",required=True,help="output file for a file source, output folder for a package")
    parser.add_argument("--file",action="append",default=[],help="package path to convert, like knowledge/chunks.jsonl (repeat it for more; default every profile data file)")
    parser.add_argument("--force",action="store_true",help="replace existing output")
    parser.add_argument("--no-verify",action="store_true",help="convert a package even when validate_dataset.py rejects it")
    return parser
def main(argv=None):
    arguments=build_parser().parse_args(argv)
    validator.prepare_output()
    try:results,skipped=convert(arguments.source,arguments.to,arguments.output,arguments.file,arguments.force,not arguments.no_verify)
    except (ConversionError,validator.PackageError) as error:
        print(str(error),file=sys.stderr)
        return error.exit_code
    except (zipfile.BadZipFile,EOFError):
        print("The package could not be read to the end.",file=sys.stderr)
        return validator.EXIT_UNREADABLE
    except OSError as error:
        print("Cannot write the output: "+validator.safe_text(error,200),file=sys.stderr)
        return validator.EXIT_OUTPUT
    for path,count in results:print(f"Wrote {path} ({count} rows)")
    for name in skipped:print(f"Skipped {name}: {PARQUET_MISSING}")
    return validator.EXIT_OK
if __name__=="__main__":sys.exit(main())
