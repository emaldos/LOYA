import http.client,ipaddress,itertools,json,os,socket,threading,time
from _isolate import IsolatedData
from Cores import common_db
from Cores.Services import ai_service
from Cores.Services import mcp_local_service
PROTOCOL_VERSION="2025-06-18"
DENY_MARKERS=("is set to Deny","not covered by AI Roles")
VALIDATION_MARKERS=("validation error","Input should be","Field required","Invalid arguments","Unknown tool")
LOOPBACK_NAMES=("localhost","127.0.0.1","::1")
def read_text(path,errors="strict"):
    with open(path,encoding="utf-8",errors=errors) as handle:return handle.read()
def free_port():
    probe=socket.socket(socket.AF_INET,socket.SOCK_STREAM)
    try:
        probe.bind(("127.0.0.1",0))
        return probe.getsockname()[1]
    finally:
        probe.close()
def is_loopback_address(host):
    host=str(host or "").strip("[]").lower()
    if host in LOOPBACK_NAMES:return True
    try:return ipaddress.ip_address(host).is_loopback
    except ValueError:return False
class OutboundNetworkBlocked(OSError):pass
class NetworkGuard:
    def __init__(self):
        self.original_connect=None
        self.original_connect_ex=None
        self.original_getaddrinfo=None
        self.refused=[]
    def start(self):
        guard=self
        self.original_connect=socket.socket.connect
        self.original_connect_ex=socket.socket.connect_ex
        self.original_getaddrinfo=socket.getaddrinfo
        def allowed(address):
            if not isinstance(address,tuple):return True
            return is_loopback_address(address[0])
        def guarded_connect(sock,address):
            if not allowed(address):
                guard.refused.append(address)
                raise OutboundNetworkBlocked(f"test harness blocks outbound network to {address}")
            return guard.original_connect(sock,address)
        def guarded_connect_ex(sock,address):
            if not allowed(address):
                guard.refused.append(address)
                return 111
            return guard.original_connect_ex(sock,address)
        def guarded_getaddrinfo(host,*arguments,**keywords):
            if host is not None and not is_loopback_address(host if isinstance(host,str) else host.decode("ascii","replace")):
                guard.refused.append(host)
                raise socket.gaierror(socket.EAI_NONAME,f"test harness blocks name lookups for {host}")
            return guard.original_getaddrinfo(host,*arguments,**keywords)
        socket.socket.connect=guarded_connect
        socket.socket.connect_ex=guarded_connect_ex
        socket.getaddrinfo=guarded_getaddrinfo
        return self
    def stop(self):
        if self.original_connect is not None:
            socket.socket.connect=self.original_connect
            socket.socket.connect_ex=self.original_connect_ex
            socket.getaddrinfo=self.original_getaddrinfo
            self.original_connect=None
def parse_messages(content_type,text):
    content_type=(content_type or "").lower()
    if "text/event-stream" in content_type:
        messages=[]
        data_lines=[]
        for line in text.replace("\r\n","\n").split("\n"):
            if line.startswith("data:"):data_lines.append(line[5:].lstrip(" "))
            elif line=="" and data_lines:
                messages.extend(decode_json_messages("\n".join(data_lines)))
                data_lines=[]
        if data_lines:messages.extend(decode_json_messages("\n".join(data_lines)))
        return messages
    if "application/json" in content_type and text.strip():return decode_json_messages(text)
    return []
def decode_json_messages(text):
    try:decoded=json.loads(text)
    except ValueError:return []
    return decoded if isinstance(decoded,list) else [decoded]
class HttpReply:
    def __init__(self,status,headers,body):
        self.status=status
        self.headers={str(name).lower():value for name,value in headers}
        self.body=body or b""
        self.text=self.body.decode("utf-8","replace")
        self.messages=parse_messages(self.headers.get("content-type",""),self.text)
    def header(self,name,default=""):
        return self.headers.get(name.lower(),default)
    def message_for(self,request_id):
        for message in self.messages:
            if isinstance(message,dict) and message.get("id")==request_id and ("result" in message or "error" in message):return message
        return None
    def notifications(self):
        return [message for message in self.messages if isinstance(message,dict) and "method" in message and "id" not in message]
class McpProtocolError(AssertionError):pass
class McpClient:
    def __init__(self,harness,token,name):
        self.harness=harness
        self.token=token
        self.name=name
        self.session_id=None
        self.protocol_version=None
        self.server_info=None
        self.request_counter=itertools.count(1)
        self.counter_lock=threading.Lock()
    def next_id(self):
        with self.counter_lock:return next(self.request_counter)
    def headers(self,extra=None,token=None,session_id=None):
        headers={"Content-Type":"application/json","Accept":"application/json, text/event-stream"}
        token=self.token if token is None else token
        if token:headers["Authorization"]="Bearer "+token
        session_id=self.session_id if session_id is None else session_id
        if session_id:headers["Mcp-Session-Id"]=session_id
        if self.protocol_version:headers["MCP-Protocol-Version"]=self.protocol_version
        headers.update(extra or {})
        return headers
    def post(self,message,extra_headers=None,token=None,session_id=None,timeout=60):
        body=message if isinstance(message,bytes) else json.dumps(message).encode("utf-8")
        return self.harness.http("POST","/mcp",self.headers(extra_headers,token,session_id),body,timeout=timeout)
    def initialize(self,client_name=None):
        request_id=self.next_id()
        reply=self.post({"jsonrpc":"2.0","id":request_id,"method":"initialize","params":{"protocolVersion":PROTOCOL_VERSION,"capabilities":{},"clientInfo":{"name":client_name or self.name,"version":"1.0-test"}}})
        message=reply.message_for(request_id)
        if reply.status!=200 or message is None or "result" not in message:raise McpProtocolError(f"initialize failed: HTTP {reply.status} {reply.text[:300]}")
        self.session_id=reply.header("mcp-session-id") or None
        self.protocol_version=message["result"].get("protocolVersion")
        self.server_info=message["result"].get("serverInfo")
        self.notify("notifications/initialized")
        return message["result"]
    def notify(self,method,params=None):
        message={"jsonrpc":"2.0","method":method}
        if params is not None:message["params"]=params
        return self.post(message)
    def send(self,method,params=None,request_id=None,timeout=60):
        request_id=self.next_id() if request_id is None else request_id
        message={"jsonrpc":"2.0","id":request_id,"method":method}
        if params is not None:message["params"]=params
        reply=self.post(message,timeout=timeout)
        return reply,reply.message_for(request_id)
    def request(self,method,params=None,request_id=None,timeout=60):
        reply,message=self.send(method,params,request_id,timeout)
        if reply.status!=200 or message is None:raise McpProtocolError(f"{method} failed: HTTP {reply.status} {reply.text[:300]}")
        if "error" in message:raise McpProtocolError(f"{method} returned a JSON-RPC error: {message['error']}")
        return message["result"]
    def list_tools(self):
        tools=[]
        cursor=None
        while True:
            result=self.request("tools/list",{"cursor":cursor} if cursor else {})
            tools.extend(result.get("tools") or [])
            cursor=result.get("nextCursor")
            if not cursor:return tools
    def call_tool(self,name,arguments=None,request_id=None,timeout=60):
        return self.request("tools/call",{"name":name,"arguments":arguments or {}},request_id,timeout)
    def cancel(self,request_id,reason="cancelled by the test client"):
        return self.notify("notifications/cancelled",{"requestId":request_id,"reason":reason})
    def ping(self):
        return self.request("ping")
    def listen(self,seconds=2.0,token=None,session_id=None):
        connection=http.client.HTTPConnection("127.0.0.1",self.harness.port,timeout=seconds)
        headers=self.headers({"Accept":"text/event-stream"},token,session_id)
        headers.pop("Content-Type",None)
        try:
            connection.putrequest("GET","/mcp",skip_host=True,skip_accept_encoding=True)
            connection.putheader("Host",f"127.0.0.1:{self.harness.port}")
            for name,value in headers.items():connection.putheader(name,value)
            connection.endheaders()
            response=connection.getresponse()
            if "text/event-stream" not in (response.getheader("content-type") or ""):return HttpReply(response.status,response.getheaders(),response.read())
            chunks=[]
            try:
                while True:
                    line=response.fp.readline()
                    if not line:break
                    chunks.append(line)
            except (socket.timeout,TimeoutError,OSError):pass
            return HttpReply(response.status,response.getheaders(),b"".join(chunks))
        finally:
            connection.close()
    def close(self):
        if not self.session_id:return None
        reply=self.harness.http("DELETE","/mcp",self.headers(),b"")
        self.session_id=None
        return reply
def result_text(result):
    return "\n".join(str(item.get("text","")) for item in (result or {}).get("content") or [] if isinstance(item,dict))
def is_denied(result):
    return bool((result or {}).get("isError")) and any(marker in result_text(result) for marker in DENY_MARKERS)
def is_validation_error(result):
    return bool((result or {}).get("isError")) and any(marker in result_text(result) for marker in VALIDATION_MARKERS)
def schema_types(schema):
    if not isinstance(schema,dict):return []
    if "type" in schema:
        value=schema["type"]
        return value if isinstance(value,list) else [value]
    found=[]
    for option in schema.get("anyOf") or schema.get("oneOf") or []:found.extend(schema_types(option))
    return found
NAME_SAMPLES={"query":"test","kind":"notes","fmt":"markdown","format":"auto","mode":"merge","status":"draft","severity":"low","template_id":"blank","category":"Test","sub_category":"Test","command":"echo test-harness","content":"<p>test harness</p>","text":"10.0.0.99 test-host","name":"Test harness item","title":"Test harness item","key":"TestHarnessKey","old_key":"TestHarnessKey","new_key":"TestHarnessKeyRenamed","tag":"test","new_tag":"test-renamed","filename":"test.txt","data_base64":"dGVzdA==","cve_id":"CVE-2024-3400","secret":"fake-secret-test-harness","username":"test-user","group":"Test","old_name":"Test","new_name":"Test renamed","note_name":"Test harness","reason":"test harness","shell":"","entity_type":"","event":"","level":"","state":"","trigger":"","source":"","note":"test","description":"test","type":"start","node_id":"node-test","from_node":"node-test-a","to_node":"node-test-b","port":"","after":"","uid":"test-uid","since":0,"limit":5,"offset":0,"priority":0,"max_chars":200}
TOOL_ARGUMENT_OVERRIDES={"chain_runs_delete":{"run_ids":["test-run-id"]}}
def sample_value(name,schema,samples):
    if name in samples:return samples[name]
    types=[value for value in schema_types(schema) if value!="null"] or ["string"]
    kind=types[0]
    if "enum" in (schema or {}):return schema["enum"][0]
    if kind=="integer":return NAME_SAMPLES.get(name,1) if isinstance(NAME_SAMPLES.get(name),int) else 1
    if kind=="number":return 1.0
    if kind=="boolean":return False
    if kind=="array":return ["test"] if name in ("tags","names","uids") else []
    if kind=="object":return {}
    value=NAME_SAMPLES.get(name)
    if isinstance(value,str):return value
    if name.endswith("_id") or name=="id":return "test-id"
    return "test"
def arguments_for(tool,samples=None,include_optional=False):
    schema=tool.get("inputSchema") or tool.get("input_schema") or {}
    properties=schema.get("properties") or {}
    required=set(schema.get("required") or [])
    merged=dict(samples or {})
    overrides=TOOL_ARGUMENT_OVERRIDES.get(tool.get("name"),{})
    arguments={name:sample_value(name,property_schema,merged) for name,property_schema in properties.items() if name in required or include_optional}
    arguments.update({name:value for name,value in overrides.items() if name in properties})
    return arguments
class McpHarness:
    def __init__(self,seed=True,block_network=True):
        self.seed_data=seed
        self.block_network=block_network
        self.isolated=None
        self.guard=None
        self.port=None
        self.data_dir=None
        self.issued_tokens=[]
        self.profiles={}
        self.saved_levels=None
    @property
    def url(self):return f"http://127.0.0.1:{self.port}/mcp"
    def start(self):
        self.isolated=IsolatedData()
        self.data_dir=self.isolated.start()
        if self.block_network:self.guard=NetworkGuard().start()
        if self.seed_data:self.profiles=seed_profiles()
        self.start_server()
        return self
    def start_server(self,port=None):
        self.port=port or free_port()
        mcp_local_service.start_server(self.port,register_provider=False)
        return self.port
    def restart(self):
        mcp_local_service.stop_server()
        return self.start_server()
    def stop(self):
        try:mcp_local_service.stop_server()
        finally:
            common_db.set_locked(False)
            ai_service.revoke_session_grant()
            self.issued_tokens=[]
            if self.guard is not None:self.guard.stop();self.guard=None
            if self.isolated is not None:self.isolated.stop();self.isolated=None
    def main_token(self):
        return mcp_local_service.token_info(reveal=True)["token"]
    def issue_token(self,label="Test client",provider="test",session_id=""):
        client_id="test-"+os.urandom(4).hex()
        token=mcp_local_service.issue_client_token({"id":client_id,"label":label,"provider":provider,"session_id":session_id})
        self.issued_tokens.append(token)
        return token
    def revoke_token(self,token):
        mcp_local_service.revoke_client_token(token)
    def client(self,name="test-client",token=None,initialize=True):
        client=McpClient(self,token if token is not None else self.issue_token(name,"test",name),name)
        if initialize:client.initialize()
        return client
    def lock(self):common_db.set_locked(True)
    def unlock(self):common_db.set_locked(False)
    def set_all_levels(self,level):
        return ai_service.set_permission_levels({key:level for key in ai_service.PERMISSION_TOOL_MAP})
    def set_levels(self,levels):
        return ai_service.set_permission_levels(dict(levels))
    def read_levels(self):
        levels={}
        for key,(entity,action) in ai_service.PERMISSION_LABELS.items():
            if action=="Read" and key not in ai_service._SHELL_PERMISSION_KEYS:levels[key]="allow"
            else:levels[key]="deny"
        return levels
    def samples(self,profile="A"):
        seeded=self.profiles.get(profile) or {}
        mapping={"note_id":seeded.get("note_id"),"cmd_id":seeded.get("command_id"),"command_id":seeded.get("command_id"),"target_id":seeded.get("target_id"),"report_id":seeded.get("report_id"),"finding_id":seeded.get("finding_id"),"profile_id":seeded.get("profile_id")}
        return {name:value for name,value in mapping.items() if value not in (None,"")}
    def connection(self,timeout=30):
        return http.client.HTTPConnection("127.0.0.1",self.port,timeout=timeout)
    def http(self,method,path="/mcp",headers=None,body=b"",timeout=60,host=None):
        connection=self.connection(timeout)
        try:
            connection.putrequest(method,path,skip_host=True,skip_accept_encoding=True)
            headers=dict(headers or {})
            if host is not False and not any(name.lower()=="host" for name in headers):connection.putheader("Host",host or f"127.0.0.1:{self.port}")
            for name,value in headers.items():connection.putheader(name,value)
            if body or method in ("POST","PUT"):connection.putheader("Content-Length",str(len(body or b"")))
            connection.endheaders(body or None)
            response=connection.getresponse()
            return HttpReply(response.status,response.getheaders(),response.read())
        finally:
            connection.close()
    def raw(self,data,timeout=10):
        sock=socket.create_connection(("127.0.0.1",self.port),timeout=timeout)
        chunks=[]
        deadline=time.time()+timeout
        def read_reply():
            while time.time()<deadline:
                try:chunk=sock.recv(65536)
                except (ConnectionResetError,ConnectionAbortedError,OSError):break
                if not chunk:break
                chunks.append(chunk)
                if raw_response_complete(b"".join(chunks)):break
        reader=threading.Thread(target=read_reply,daemon=True)
        reader.start()
        try:
            try:sock.sendall(data)
            except (ConnectionResetError,ConnectionAbortedError,BrokenPipeError):pass
            reader.join(max(0.0,deadline-time.time()))
            return b"".join(chunks)
        finally:
            sock.close()
    def authorized_headers(self,token=None,extra=None):
        headers={"Content-Type":"application/json","Accept":"application/json, text/event-stream","Authorization":"Bearer "+(token or self.main_token())}
        headers.update(extra or {})
        return headers
def windows_dacl(path):
    import ctypes
    from ctypes import wintypes
    advapi=ctypes.WinDLL("advapi32",use_last_error=True)
    kernel=ctypes.WinDLL("kernel32",use_last_error=True)
    descriptor=ctypes.c_void_p()
    dacl=ctypes.c_void_p()
    status=advapi.GetNamedSecurityInfoW(ctypes.c_wchar_p(path),1,4,None,None,ctypes.byref(dacl),None,ctypes.byref(descriptor))
    if status!=0:raise OSError(status,f"GetNamedSecurityInfoW failed for {path}")
    text=ctypes.c_wchar_p()
    length=wintypes.ULONG()
    try:
        if not advapi.ConvertSecurityDescriptorToStringSecurityDescriptorW(descriptor,1,4,ctypes.byref(text),ctypes.byref(length)):raise OSError(ctypes.get_last_error(),"ConvertSecurityDescriptorToStringSecurityDescriptorW failed")
        return text.value
    finally:
        if text:kernel.LocalFree(text)
        kernel.LocalFree(descriptor)
def dacl_trustees(sddl):
    import re
    return {match.group(2) for match in re.finditer(r"\((A|D|OA|OD);[^;]*;[^;]*;[^;]*;[^;]*;([^;)]+)\)",sddl or "") if match.group(1) in ("A","OA")}
WINDOWS_OWNER_ONLY_TRUSTEES=("SY","BA","OW","S-1-5-18","S-1-5-32-544","S-1-3-4")
def current_user_sid():
    import subprocess
    from Cores.Services import security_service
    return security_service._win_user_sid(subprocess.run)
def current_user_trustees():
    sid=current_user_sid()
    trustees={sid}
    if sid and sid.startswith("S-1-5-21-") and sid.endswith("-500"):trustees.add("LA")
    return trustees
def raw_response_complete(data):
    head,separator,body=data.partition(b"\r\n\r\n")
    if not separator:return False
    for line in head.split(b"\r\n")[1:]:
        name,_,value=line.partition(b":")
        if name.strip().lower()==b"content-length":
            try:return len(body)>=int(value.strip())
            except ValueError:return False
    return False
def raw_status(data):
    try:return int(data.split(b"\r\n",1)[0].split(b" ")[1])
    except (IndexError,ValueError):return 0
def initialize_body(request_id=1):
    return json.dumps({"jsonrpc":"2.0","id":request_id,"method":"initialize","params":{"protocolVersion":PROTOCOL_VERSION,"capabilities":{},"clientInfo":{"name":"test-raw","version":"1.0-test"}}}).encode("utf-8")
def seed_profiles():
    from Cores.Bridge import api
    from Cores.Services import loot_service
    from Cores.Services import reports_service
    targets_api=api.TargetsAPI()
    notes_api=api.NotesAPI()
    commands_api=api.CommandsAPI()
    profiles={}
    existing={profile.get("name"):profile.get("id") for profile in targets_api.list_profiles()}
    for marker in ("A","B"):
        name=f"Test Profile {marker}"
        if name not in existing:
            targets_api.create_profile(name)
            existing={profile.get("name"):profile.get("id") for profile in targets_api.list_profiles()}
        profile_id=existing[name]
        targets_api.switch_profile(profile_id)
        for key in ("IP","Password"):
            try:targets_api.add_key(key,0)
            except ValueError:pass
        target_name=f"test-host-{marker.lower()}"
        targets=targets_api.upsert_target(None,target_name,"not_used",{"IP":f"10.0.0.{11 if marker=='A' else 22}","Password":f"FakePass-test-{marker}"})
        target_id=next(target["id"] for target in targets if target.get("name")==target_name)
        loot=loot_service.add({"secret":f"fake-loot-secret-test-{marker}","username":f"test-user-{marker.lower()}","kind":"password","target_id":target_id,"source":"test harness"})
        note=notes_api.save(None,f"Test note {marker}","Test",f"<p>test marker {marker}</p>",[],"test")
        command=commands_api.create(f"Test command {marker}","Test","Test",f"echo test-marker-{marker}","test","test harness")
        report=reports_service.create_report({"title":f"Test report {marker}","template_id":"blank","profile_id":profile_id,"meta":{"client":"Example Test Client"}})
        finding=reports_service.add_finding(report["id"],{"title":f"Test finding {marker}","description":f"test marker {marker}"})
        profiles[marker]={"marker":marker,"profile_id":profile_id,"target_id":target_id,"loot_id":(loot.get("item") or {}).get("id"),"note_id":note.get("id") or note.get("note_id"),"command_id":command.get("id"),"report_id":report.get("id"),"finding_id":(finding or {}).get("id"),"password":f"FakePass-test-{marker}","loot_secret":f"fake-loot-secret-test-{marker}"}
    targets_api.switch_profile(profiles["A"]["profile_id"])
    return profiles
