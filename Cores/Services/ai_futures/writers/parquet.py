import json,os
from Cores.Services.ai_futures import contracts as _contracts
from Cores.Services.ai_futures import layout as _layout
from Cores.Services.ai_futures.writers import base as _base
MISSING_LIBRARY="Parquet output needs pyarrow, which is not installed. Choose JSONL instead or install pyarrow."
BATCH_ROWS=1000
def load_pyarrow():
    try:
        import pyarrow
        import pyarrow.parquet as parquet
    except ImportError:raise ValueError(MISSING_LIBRARY)
    return pyarrow,parquet
def flatten(payload):
    value=_base.json_value(payload)
    if not isinstance(value,dict):raise ValueError("A Parquet row must be an object.")
    return {str(key):(json.dumps(item,ensure_ascii=False,sort_keys=True,separators=(",",":")) if isinstance(item,(dict,list)) else item) for key,item in value.items()}
def column_type(pyarrow,values):
    present=[value for value in values if value is not None]
    if present and all(isinstance(value,bool) for value in present):return pyarrow.bool_()
    if present and all(isinstance(value,int) and not isinstance(value,bool) for value in present):return pyarrow.int64()
    if present and all(isinstance(value,(int,float)) and not isinstance(value,bool) for value in present):return pyarrow.float64()
    return pyarrow.string()
class ParquetWriter(_contracts.Writer):
    file_format="parquet"
    suspendable=False
    def open(self,staging_root,relative_path):
        pyarrow,parquet=load_pyarrow()
        if not str(relative_path).endswith(_layout.file_extension(self.file_format)):raise ValueError("The file name does not end with the extension of its format.")
        handle=_base.FileHandle(staging_root,relative_path,self.file_format,open_stream=False)
        if os.path.exists(handle.full_path):raise ValueError("This dataset file was already written.")
        handle.state.update(pyarrow=pyarrow,parquet=parquet,batch=[],writer=None,schema=None,columns=None)
        return handle
    def _flush(self,handle):
        batch=handle.state["batch"]
        if not batch:return
        pyarrow=handle.state["pyarrow"]
        if handle.state["schema"] is None:
            columns=[]
            for row in batch:
                for key in row:
                    if key not in columns:columns.append(key)
            handle.state["columns"]=columns
            handle.state["schema"]=pyarrow.schema([(name,column_type(pyarrow,[row.get(name) for row in batch])) for name in columns])
            handle.state["writer"]=handle.state["parquet"].ParquetWriter(handle.full_path,handle.state["schema"])
        columns=handle.state["columns"]
        for row in batch:
            if any(key not in columns for key in row):raise ValueError("Parquet rows in one file must share the same fields.")
        try:table=pyarrow.Table.from_pylist([{name:row.get(name) for name in columns} for row in batch],schema=handle.state["schema"])
        except (TypeError,ValueError) as error:raise ValueError("A Parquet row does not match the column types of the first rows.") from error
        except Exception as error:
            if type(error).__module__.startswith("pyarrow"):raise ValueError("A Parquet row does not match the column types of the first rows.") from error
            raise
        handle.state["writer"].write_table(table)
        handle.state["batch"]=[]
    def write(self,handle,payload):
        handle.state["batch"].append(flatten(payload))
        handle.rows+=1
        if len(handle.state["batch"])>=BATCH_ROWS:self._flush(handle)
    def close(self,handle):
        if handle.rows==0:raise ValueError("A Parquet file needs at least one row.")
        self._flush(handle)
        handle.state["writer"].close()
        handle.closed=True
        handle.state.clear()
        return handle.entry(_base.file_sha256(handle.full_path),os.path.getsize(handle.full_path))
