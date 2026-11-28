import contextlib,datetime,itertools,json,os,re,sqlite3,threading
from functools import lru_cache
from Cores import db_driver
SQLITE="sqlite"
POSTGRES="postgres"
ENGINES=(SQLITE,POSTGRES)
DEFAULT_ENGINE=SQLITE
ENGINE_NAMES={"sqlite":SQLITE,"sqlite3":SQLITE,"sqlcipher":SQLITE,"postgres":POSTGRES,"postgresql":POSTGRES,"pg":POSTGRES}
REQUIREMENTS_GROUP="postgres"
POOL_SIZE=4
STATEMENT_SAVEPOINT="loya_statement"
POSTGRES_SETTING_KEYS=(("host","host"),("port","port"),("database","dbname"),("user","user"),("sslmode","sslmode"),("sslrootcert","sslrootcert"),("connect_timeout","connect_timeout"))
TRANSACTION_CONTROL=frozenset(("begin","commit","rollback","end","abort","savepoint","release","start"))
Error=db_driver.Error
DatabaseError=db_driver.DatabaseError
IntegrityError=db_driver.IntegrityError
OperationalError=db_driver.OperationalError
ProgrammingError=db_driver.ProgrammingError
DataError=db_driver.DataError
InterfaceError=db_driver.InterfaceError
InternalError=db_driver.InternalError
NotSupportedError=db_driver.NotSupportedError
ANY_ERROR=db_driver.ANY_ERROR
class DatabaseLocked(RuntimeError):pass
class EngineUnavailable(db_driver.OperationalError):pass
class SchemaUnavailable(db_driver.OperationalError):pass
class PostgresDatabaseError(db_driver.DatabaseError):pass
class PostgresIntegrityError(db_driver.IntegrityError):pass
class PostgresOperationalError(db_driver.OperationalError):pass
class PostgresProgrammingError(db_driver.ProgrammingError):pass
class PostgresDataError(db_driver.DataError):pass
class PostgresInterfaceError(db_driver.InterfaceError):pass
class PostgresInternalError(db_driver.InternalError):pass
class PostgresNotSupportedError(db_driver.NotSupportedError):pass
SQLSTATE_ERRORS=(("23",PostgresIntegrityError),("08",PostgresOperationalError),("25",PostgresOperationalError),("40",PostgresOperationalError),("42",PostgresOperationalError),("53",PostgresOperationalError),("54",PostgresOperationalError),("55",PostgresOperationalError),("57",PostgresOperationalError),("58",PostgresOperationalError),("22",PostgresDataError),("0A",PostgresNotSupportedError),("XX",PostgresInternalError))
IDENTIFIER=re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
QUALIFIED_IDENTIFIER=re.compile(r"^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)?$")
STATEMENT_WORD=re.compile(r"\s*([A-Za-z]+)")
INSERT_OR_IGNORE=re.compile(r"(\s*)INSERT\s+OR\s+IGNORE\s+INTO\b",re.I)
RETURNING_CLAUSE=re.compile(r"\bRETURNING\b",re.I)
_PSYCOPG={"module":None,"error":None,"checked":False}
_SAVEPOINT_NUMBERS=itertools.count(1)
def normalize_engine(value):
    return ENGINE_NAMES.get(str(value or "").strip().lower(),DEFAULT_ENGINE)
def psycopg_module():
    if not _PSYCOPG["checked"]:
        try:
            import psycopg
            _PSYCOPG["module"]=psycopg
        except Exception as error:
            _PSYCOPG["error"]=error
        _PSYCOPG["checked"]=True
    if _PSYCOPG["module"] is None:raise EngineUnavailable("the PostgreSQL driver (psycopg 3) is not installed: %s"%(_PSYCOPG["error"],))
    return _PSYCOPG["module"]
def psycopg_available():
    try:
        psycopg_module()
        return True
    except EngineUnavailable:
        return False
def requirements_path():
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),"Requirements.json")
def postgres_requirements(path=None):
    with open(path or requirements_path(),"r",encoding="utf-8") as handle:document=json.load(handle)
    optional=document.get("optional") if isinstance(document,dict) else None
    group=optional.get(REQUIREMENTS_GROUP) if isinstance(optional,dict) else None
    packages=group.get("packages") if isinstance(group,dict) else None
    return [str(package["name"])+str(package.get("version") or "") for package in packages or [] if isinstance(package,dict) and package.get("name")]
def conninfo_from_settings(storage_settings):
    section=storage_settings.get("pg") if isinstance(storage_settings,dict) else None
    if not isinstance(section,dict):return ""
    parts={keyword:str(section[setting]) for setting,keyword in POSTGRES_SETTING_KEYS if section.get(setting) not in (None,"")}
    if not parts.get("host"):return ""
    return psycopg_module().conninfo.make_conninfo("",**parts)
def driver_error_class(psycopg,error):
    for driver_class,mapped_class in ((psycopg.IntegrityError,PostgresIntegrityError),(psycopg.OperationalError,PostgresOperationalError),(psycopg.ProgrammingError,PostgresProgrammingError),(psycopg.DataError,PostgresDataError),(psycopg.NotSupportedError,PostgresNotSupportedError),(psycopg.InternalError,PostgresInternalError),(psycopg.InterfaceError,PostgresInterfaceError)):
        if isinstance(error,driver_class):return mapped_class
    return PostgresDatabaseError
def translate_error(error):
    sqlstate=str(getattr(error,"sqlstate",None) or "")
    mapped_class=next((candidate for prefix,candidate in SQLSTATE_ERRORS if sqlstate.startswith(prefix)),None) or driver_error_class(psycopg_module(),error)
    mapped=mapped_class(str(error).strip() or type(error).__name__)
    mapped.sqlstate=sqlstate or None
    mapped.driver_error=error
    return mapped
def blank_range(characters,start,end):
    for position in range(start,min(end,len(characters))):characters[position]=" "
@lru_cache(maxsize=4096)
def literal_mask(sql):
    characters=list(sql)
    length=len(sql)
    index=0
    while index<length:
        character=sql[index]
        if character in "'\"":
            end=index+1
            while end<length:
                if sql[end]==character:
                    if end+1<length and sql[end+1]==character:
                        end+=2
                        continue
                    break
                end+=1
            blank_range(characters,index+1,end)
            index=end+1
        elif sql.startswith("--",index):
            end=sql.find("\n",index)
            end=length if end<0 else end
            blank_range(characters,index,end)
            index=end
        elif sql.startswith("/*",index):
            end=sql.find("*/",index+2)
            end=length if end<0 else end+2
            blank_range(characters,index,end)
            index=end
        else:
            index+=1
    return "".join(characters)
def placeholder_count(sql):
    return literal_mask(sql).count("?")
@lru_cache(maxsize=4096)
def statement_verb(sql):
    match=STATEMENT_WORD.match(literal_mask(sql))
    return match.group(1).lower() if match else ""
@lru_cache(maxsize=4096)
def translate_sql(sql,with_parameters=True):
    masked=literal_mask(sql)
    match=INSERT_OR_IGNORE.match(masked)
    if match:
        head=match.group(1)+"INSERT INTO"
        sql=head+sql[match.end():]
        masked=head+masked[match.end():]
        returning=RETURNING_CLAUSE.search(masked)
        cut=returning.start() if returning else len(masked.rstrip(" \t\r\n;"))
        clause="ON CONFLICT DO NOTHING " if returning else " ON CONFLICT DO NOTHING"
        sql=sql[:cut]+clause+sql[cut:]
        masked=masked[:cut]+clause+masked[cut:]
    if not with_parameters:return sql
    output=[]
    for index,character in enumerate(sql):
        if masked[index]=="?":output.append("%s")
        elif character=="%":output.append("%%")
        else:output.append(character)
    return "".join(output)
def clean_parameter(value):
    if isinstance(value,str):return value.replace("\x00","") if "\x00" in value else value
    if isinstance(value,bool):return int(value)
    if isinstance(value,(bytearray,memoryview)):return bytes(value)
    if isinstance(value,datetime.datetime):return value.isoformat(" ")
    if isinstance(value,datetime.date):return value.isoformat()
    return value
def prepare_parameters(parameters):
    if parameters is None:return None
    if isinstance(parameters,dict):raise PostgresProgrammingError("named parameters are not supported, use ? placeholders")
    return tuple(clean_parameter(value) for value in parameters)
class RowColumns:
    __slots__=("names","positions")
    def __init__(self,names):
        self.names=tuple(names)
        self.positions={}
        for position,name in enumerate(self.names):self.positions.setdefault(name.lower(),position)
_LAST_DESCRIPTION=(None,None)
def row_columns(cursor):
    global _LAST_DESCRIPTION
    columns=getattr(cursor,"row_columns",None)
    if isinstance(columns,RowColumns):return columns
    description=cursor.description
    cached_description,cached_columns=_LAST_DESCRIPTION
    if cached_description is description and cached_columns is not None:return cached_columns
    columns=RowColumns(column[0] for column in description or ())
    _LAST_DESCRIPTION=(description,columns)
    return columns
class Row(tuple):
    def __new__(cls,cursor,values):
        row=super().__new__(cls,values)
        row.columns=row_columns(cursor)
        return row
    def __getitem__(self,key):
        if isinstance(key,str):
            position=self.columns.positions.get(key.lower())
            if position is None:raise IndexError("No item with that key")
            return tuple.__getitem__(self,position)
        return tuple.__getitem__(self,key)
    def keys(self):
        return list(self.columns.names)
    def __repr__(self):
        return "<Row %r>"%(dict(zip(self.columns.names,self)),)
SQLITE_ROW_FACTORIES=tuple({db_driver.Row,sqlite3.Row,Row})
class ConnectionPool:
    def __init__(self,size=POOL_SIZE):
        self.size=size
        self.idle={}
        self.lock=threading.Lock()
    def take(self,conninfo):
        with self.lock:
            connections=self.idle.get(conninfo) or []
            while connections:
                raw=connections.pop()
                if not raw.closed and not raw.broken:return raw
        return None
    def give(self,conninfo,raw):
        if raw.closed or raw.broken:return
        psycopg=psycopg_module()
        try:
            if raw.info.transaction_status!=psycopg.pq.TransactionStatus.IDLE:raw.rollback()
        except psycopg.Error:
            raw.close()
            return
        with self.lock:
            connections=self.idle.setdefault(conninfo,[])
            if len(connections)<self.size:
                connections.append(raw)
                return
        raw.close()
    def close_all(self,conninfo=None):
        with self.lock:
            if conninfo is None:
                closing=[raw for connections in self.idle.values() for raw in connections]
                self.idle={}
            else:
                closing=self.idle.pop(conninfo,[])
        for raw in closing:
            with contextlib.suppress(Exception):raw.close()
        return len(closing)
    def idle_count(self,conninfo=None):
        with self.lock:
            if conninfo is None:return sum(len(connections) for connections in self.idle.values())
            return len(self.idle.get(conninfo) or [])
_POOL=ConnectionPool()
def close_pool(conninfo=None):
    return _POOL.close_all(conninfo)
def pool_idle_count(conninfo=None):
    return _POOL.idle_count(conninfo)
class PostgresCursor:
    def __init__(self,connection):
        self.connection=connection
        self.raw=connection.raw.cursor()
        self.row_factory=connection.row_factory
        self.row_columns=None
        self.arraysize=1
        self.lastrowid=None
    def execute(self,sql,parameters=None):
        self.connection.run(self.raw,sql,parameters,False)
        self.remember_columns()
        return self
    def executemany(self,sql,sequence_of_parameters):
        self.connection.run(self.raw,sql,sequence_of_parameters,True)
        self.remember_columns()
        return self
    def remember_columns(self):
        description=self.raw.description
        self.row_columns=RowColumns(column.name for column in description) if description else None
    @property
    def description(self):
        if self.row_columns is None:return None
        return tuple((name,None,None,None,None,None,None) for name in self.row_columns.names)
    @property
    def rowcount(self):
        return self.raw.rowcount
    def make_row(self,values):
        factory=self.row_factory
        if factory is None:return tuple(values)
        if factory in SQLITE_ROW_FACTORIES:return Row(self,values)
        return factory(self,tuple(values))
    def fetch(self,method,*arguments):
        psycopg=psycopg_module()
        try:
            return method(*arguments)
        except psycopg.Error as error:
            raise translate_error(error) from error
    def fetchone(self):
        if self.row_columns is None:return None
        values=self.fetch(self.raw.fetchone)
        return None if values is None else self.make_row(values)
    def fetchmany(self,size=None):
        if self.row_columns is None:return []
        return [self.make_row(values) for values in self.fetch(self.raw.fetchmany,size or self.arraysize)]
    def fetchall(self):
        if self.row_columns is None:return []
        return [self.make_row(values) for values in self.fetch(self.raw.fetchall)]
    def __iter__(self):
        while True:
            row=self.fetchone()
            if row is None:return
            yield row
    def close(self):
        with contextlib.suppress(Exception):self.raw.close()
class PostgresConnection:
    engine=POSTGRES
    def __init__(self,raw,conninfo,pool=None,statement_savepoints=True):
        self.raw=raw
        self.conninfo=conninfo
        self.pool=pool
        self.statement_savepoints=bool(statement_savepoints)
        self.row_factory=None
        self.closed=False
    @property
    def autocommit(self):
        return bool(self.raw.autocommit)
    @property
    def isolation_level(self):
        return None if self.raw.autocommit else ""
    @property
    def in_transaction(self):
        if self.closed:return False
        return self.raw.info.transaction_status!=psycopg_module().pq.TransactionStatus.IDLE
    def require_open(self):
        if self.closed:raise PostgresProgrammingError("Cannot operate on a closed database.")
    def cursor(self):
        self.require_open()
        return PostgresCursor(self)
    def execute(self,sql,parameters=None):
        return self.cursor().execute(sql,parameters)
    def executemany(self,sql,sequence_of_parameters):
        return self.cursor().executemany(sql,sequence_of_parameters)
    def run(self,raw_cursor,sql,parameters,many):
        self.require_open()
        psycopg=psycopg_module()
        if many:
            arguments=[prepare_parameters(row) for row in parameters]
            statement=translate_sql(sql,True)
        else:
            arguments=prepare_parameters(parameters)
            if arguments is not None and not arguments and not placeholder_count(sql):arguments=None
            statement=translate_sql(sql,arguments is not None)
        guarded=self.statement_savepoints and not self.raw.autocommit and statement_verb(sql) not in TRANSACTION_CONTROL
        try:
            if guarded:self.raw.execute("SAVEPOINT "+STATEMENT_SAVEPOINT)
            if many:raw_cursor.executemany(statement,arguments)
            else:raw_cursor.execute(statement,arguments)
            if guarded:self.raw.execute("RELEASE SAVEPOINT "+STATEMENT_SAVEPOINT)
        except psycopg.Error as error:
            if guarded:self.recover_statement(psycopg)
            raise translate_error(error) from error
    def recover_statement(self,psycopg):
        try:
            self.raw.execute("ROLLBACK TO SAVEPOINT "+STATEMENT_SAVEPOINT)
            self.raw.execute("RELEASE SAVEPOINT "+STATEMENT_SAVEPOINT)
        except psycopg.Error:
            pass
    def commit(self):
        self.require_open()
        psycopg=psycopg_module()
        try:
            self.raw.commit()
        except psycopg.Error as error:
            raise translate_error(error) from error
    def rollback(self):
        if self.closed:return
        psycopg=psycopg_module()
        try:
            self.raw.rollback()
        except psycopg.Error as error:
            raise translate_error(error) from error
    def close(self):
        if self.closed:return
        self.closed=True
        db_driver.untrack(self)
        if self.pool is None:
            with contextlib.suppress(Exception):self.raw.close()
        else:
            self.pool.give(self.conninfo,self.raw)
    def __enter__(self):
        return self
    def __exit__(self,error_type,error,traceback):
        if error_type is None:self.commit()
        else:self.rollback()
        return False
def connect_postgres(conninfo,autocommit=False,statement_savepoints=True,connect_timeout=10,pooled=True):
    psycopg=psycopg_module()
    raw=_POOL.take(conninfo) if pooled else None
    if raw is None:
        try:
            raw=psycopg.connect(conninfo,autocommit=bool(autocommit),connect_timeout=max(2,int(connect_timeout or 0)),application_name="LOYA NG")
        except psycopg.Error as error:
            raise translate_error(error) from error
    else:
        raw.autocommit=bool(autocommit)
    return db_driver.track(PostgresConnection(raw,conninfo,_POOL if pooled else None,statement_savepoints))
def engine_of(connection):
    return POSTGRES if isinstance(connection,(PostgresConnection,PostgresCursor)) else SQLITE
def is_postgres(connection):
    return engine_of(connection)==POSTGRES
def connect(path=None,timeout=5,**keywords):
    from Cores import common_db
    return common_db.connect(path,timeout=timeout,**keywords)
def connection(path=None,timeout=5,row_factory=None,**keywords):
    from Cores import common_db
    return common_db.connection(path,timeout=timeout,row_factory=row_factory,**keywords)
def checked_identifier(name,pattern=IDENTIFIER):
    text=str(name)
    if not pattern.fullmatch(text):raise ValueError("not a plain SQL identifier: %r"%(name,))
    return text
def placeholders(count):
    return ",".join("?"*int(count))
def insert_returning_id(connection,sql,parameters=(),id_column="id"):
    if not is_postgres(connection):
        cursor=connection.execute(sql,parameters)
        return cursor.lastrowid if cursor.rowcount!=0 else None
    row=connection.execute(sql.rstrip().rstrip(";")+" RETURNING "+checked_identifier(id_column),parameters).fetchone()
    return None if row is None else row[0]
def upsert(connection,table,key_columns,values,update_columns=None):
    table_name=checked_identifier(table)
    names=[checked_identifier(name) for name in values]
    if not names:raise ValueError("upsert needs at least one column")
    keys=[checked_identifier(name) for name in key_columns]
    updates=[name for name in names if name not in keys] if update_columns is None else [checked_identifier(name) for name in update_columns]
    target="(%s)"%",".join(keys) if keys else ""
    action="DO UPDATE SET "+",".join("%s=excluded.%s"%(name,name) for name in updates) if keys and updates else "DO NOTHING"
    sql="INSERT INTO %s(%s) VALUES(%s) ON CONFLICT%s %s"%(table_name,",".join(names),placeholders(len(names)),target,action)
    return connection.execute(sql,tuple(values[name] for name in names)).rowcount
def needs_explicit_begin(connection):
    if connection.in_transaction:return False
    return connection.isolation_level is None or not is_postgres(connection)
@contextlib.contextmanager
def savepoint(connection):
    name="loya_savepoint_%d"%next(_SAVEPOINT_NUMBERS)
    began=needs_explicit_begin(connection)
    if began:connection.execute("BEGIN")
    connection.execute("SAVEPOINT "+name)
    try:
        yield connection
    except BaseException:
        with contextlib.suppress(*ANY_ERROR):
            connection.execute("ROLLBACK TO SAVEPOINT "+name)
            connection.execute("RELEASE SAVEPOINT "+name)
            if began and connection.isolation_level is None:connection.execute("ROLLBACK")
        raise
    connection.execute("RELEASE SAVEPOINT "+name)
    if began and connection.isolation_level is None:connection.execute("COMMIT")
@contextlib.contextmanager
def ignore_errors(connection,exceptions=ANY_ERROR):
    try:
        with savepoint(connection):
            yield connection
    except exceptions:
        pass
def try_execute(connection,sql,parameters=()):
    try:
        if is_postgres(connection) and not connection.statement_savepoints and not connection.autocommit:
            with savepoint(connection):return connection.execute(sql,parameters)
        return connection.execute(sql,parameters)
    except ANY_ERROR:
        return None
def table_exists(connection,table):
    name=checked_identifier(table)
    if is_postgres(connection):
        row=connection.execute("SELECT 1 FROM information_schema.tables WHERE table_schema=current_schema() AND table_name=?",(name.lower(),)).fetchone()
    else:
        row=connection.execute("SELECT 1 FROM sqlite_master WHERE type IN ('table','view') AND name=? COLLATE NOCASE",(name,)).fetchone()
    return row is not None
def columns(connection,table):
    name=checked_identifier(table)
    if is_postgres(connection):
        rows=connection.execute("SELECT column_name FROM information_schema.columns WHERE table_schema=current_schema() AND table_name=? ORDER BY ordinal_position",(name.lower(),)).fetchall()
        return [row[0] for row in rows]
    return [row[1] for row in connection.execute('PRAGMA table_info("%s")'%name).fetchall()]
def lower_order(connection,column):
    name=checked_identifier(column,QUALIFIED_IDENTIFIER)
    return "lower(%s)"%name if is_postgres(connection) else "%s COLLATE NOCASE"%name
