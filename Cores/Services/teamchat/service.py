import collections,importlib,ipaddress,os,sys,threading
from Cores.Services.sync import crypto as _crypto
from Cores.Services.teamchat import audit as _audit
from Cores.Services.teamchat import files as _files
from Cores.Services.teamchat import messages as _messages
from Cores.Services.teamchat import outbox as _outbox
from Cores.Services.teamchat import presence as _presence
from Cores.Services.teamchat import rooms as _rooms
from Cores.Services.teamchat import shares as _shares
from Cores.Services.teamchat import store as _store
from Cores.Services.teamchat import tasks as _tasks
FRAME=_messages.FRAME
SHARE_CONFIRM="SHARE SECRETS"
PERSONAL_CONFIRM="SHARE PERSONAL DATA"
VPN_CONFIRM="BIND VPN"
IDENTITY_CONFIRM="NEW IDENTITY"
HISTORY_CONFIRM="DELETE CHAT"
DISCOVERY_MODES=("off","paired","paired_and_pairing")
RETENTION_UNITS=_store.RETENTION_UNITS
RETENTION_HOURS_MAX=_store.RETENTION_HOURS_MAX
RETENTION_RANGE_TEXT="Pick a history length from 1 hour to 3650 days."
VIEW_MODES=_store.VIEW_MODES
PORT_MIN=1024
PORT_MAX=65534
BOOL_SETTINGS=("same_subnet","notify_text","read_receipts","outbox","resume")
NETWORK_SETTINGS=("bind_address","bind_interface","port","same_subnet","discovery")
INSTALL_MARKER_KEY="teamchat_install_marker"
EVENTS_KEPT=2000
NOTIFY_PREVIEW_CHARS=140
READ_EVENT_MAX=200
class Unavailable(ValueError):pass
class EventLog:
    def __init__(self,size=EVENTS_KEPT):
        self.lock=threading.Lock()
        self.items=collections.deque(maxlen=size)
        self.cursor=0
    def push(self,kind,**fields):
        with self.lock:
            self.cursor+=1
            item=dict(fields,type=kind,cursor=self.cursor)
            self.items.append(item)
        return item
    def since(self,cursor):
        try:cursor=int(cursor or 0)
        except (TypeError,ValueError):cursor=0
        with self.lock:
            items=[item for item in self.items if item["cursor"]>cursor]
            reset=bool(self.items) and cursor and self.items[0]["cursor"]>cursor+1
            return self.cursor,items,bool(reset)
class SettingsView(dict):
    def __init__(self,database,values):
        super().__init__(values)
        self.database=database
    def __setitem__(self,key,value):
        super().__setitem__(key,value)
        self.database.run(_store.put_setting,key,value)
    def set(self,key,value):self[key]=value
def fingerprint(spki_hex):
    text=str(spki_hex or "").lower()
    return " ".join(text[index:index+4] for index in range(0,len(text),4))
def short_fingerprint(spki_hex):return " ".join(fingerprint(spki_hex).split(" ")[:4])
def _bool(value):return value in (True,1,"1","true","yes","on")
def _whole_number(value):
    if isinstance(value,bool):return None
    if isinstance(value,int):return value
    if isinstance(value,float):return int(value) if value.is_integer() else None
    text=str(value if value is not None else "").strip()
    return int(text) if text.isdigit() else None
def _text(value,cap=200):return " ".join(str(value if value is not None else "").replace("\x00","").split())[:cap]
def _maybe_call(function,*arguments):
    try:return function(*arguments)
    except Exception:return None
class TeamChat:
    def __init__(self,database_path=None,core=None,install_marker_reader=None,install_marker_writer=None):
        self.database=_store.Database(database_path)
        self.core=dict(core or {})
        self.lock=threading.RLock()
        self.identity=None
        self.runtime=None
        self.presence=_presence.Presence()
        self.events=EventLog()
        self.last_error=""
        self.platform=None
        self.share_buffers={}
        self.share_plans={}
        self.os_cursor=0
        self.marker_reader=install_marker_reader or _read_install_marker
        self.marker_writer=install_marker_writer or _write_install_marker
        self.test_auto_confirm=False
        self.secret_cache={}
    def module(self,name):
        if name in self.core:return self.core[name]
        try:return importlib.import_module("Cores.Services.teamchat."+name)
        except ImportError:raise Unavailable("The team chat core is not installed yet.") from None
    def db(self,function,*arguments):return self.database.run(function,*arguments)
    def settings(self):return self.db(_store.settings) if _store.encryption_ready() else dict(_store.SETTINGS_DEFAULTS)
    def running(self):return self.runtime is not None and self.runtime.alive()
    def online(self):return self.runtime.online() if self.running() else set()
    def own_devices(self,cur,identity):return {identity.device_id,*_store.past_devices(cur)}
    def labels(self,cur):return {peer["device_id"]:peer["label"] or short_fingerprint(peer["spki_sha256"]) for peer in _store.peers(cur)}
    def require_identity(self):
        if self.identity is None:
            self.load_identity()
        if self.identity is None:raise ValueError("Switch Team chat on first.")
        return self.identity
    def platform_check(self):
        if self.platform is None:
            try:self.platform=dict(self.module("tls").check_platform())
            except Unavailable as error:return {"ok":False,"message":str(error),"suites":[],"openssl":"","python":sys.version.split()[0]}
            except Exception as error:self.platform={"ok":False,"message":f"The TLS check failed: {error}","suites":[],"openssl":"","python":sys.version.split()[0]}
        return dict(self.platform)
    def secret_get(self,name):
        if name in self.secret_cache:return self.secret_cache[name]
        value=self.db(_store.get_secret,name)
        if value and name in _store.SECRET_NAMES:self.secret_cache[name]=value
        return value
    def secret_put(self,name,value):
        self.db(_store.put_secret,name,value)
        self.secret_cache[name]=value
    def forget_secret_cache(self):self.secret_cache.clear()
    def load_identity(self,create=False):
        current=self.settings()
        if not create and not current.get("device_id"):return None
        identity_module=self.module("identity")
        view=SettingsView(self.database,current)
        existed=bool(current.get("device_id"))
        try:identity=identity_module.load_or_create(self.secret_get,self.secret_put,view,self.marker_reader() if existed else None)
        except identity_module.IdentityError as error:raise ValueError(str(error)) from None
        if identity.install_marker and identity.install_marker!=self.marker_reader():self.marker_writer(identity.install_marker)
        self.identity=identity
        return identity
    def available(self):
        check=self.platform_check()
        return {"encryption":_store.encryption_ready(),"tls_ok":bool(check.get("ok")),"tls_message":check.get("message",""),"suites":list(check.get("suites") or []),"python":check.get("python") or sys.version.split()[0],"openssl":check.get("openssl",""),"confirm_secrets":SHARE_CONFIRM,"confirm_vpn":VPN_CONFIRM,"confirm_identity":IDENTITY_CONFIRM,"confirm_history":HISTORY_CONFIRM}
    def status(self):
        current=self.settings()
        listening=self.running() and self.runtime.listening
        unread=0
        if self.identity is not None and _store.encryption_ready():unread=sum(self.db(_store.unread,self.identity.device_id).values())
        return {"enabled":_bool(current.get("enabled")),"running":self.running(),"listening":bool(listening),"address":current.get("bind_address",""),"port":int(current.get("port") or 0),"pair_port":int(current.get("port") or 0)+1,"discovery":current.get("discovery","off"),"sessions":len(self.online()),"unread":unread,"presence":self.presence.own_state(),"last_error":self.last_error,"has_identity":bool(current.get("device_id"))}
    def push(self,kind,**fields):return self.events.push(kind,**fields)
    def poll(self,cursor=0,focused=True):
        cursor,items,reset=self.events.since(cursor)
        unread={};presence_map=self.presence.snapshot()
        if self.identity is not None and _store.encryption_ready():unread=self.db(_store.unread,self.identity.device_id)
        if not focused:self.notify_os(items)
        else:self.os_cursor=max(self.os_cursor,cursor)
        events=[{key:value for key,value in item.items() if value is not None} for item in items]
        return {"cursor":cursor,"reset":reset,"events":events,"unread":unread,"presence":presence_map,"own_presence":self.presence.own_state(),"running":self.running()}
    def notify_os(self,items):
        try:
            from Cores.Services import settings_service as _settings_service
            if not _settings_service.get_notification_settings().get("os_enabled"):return 0
            from Cores import os_toast as _os_toast
        except Exception:return 0
        sent=0
        for item in items:
            if item["cursor"]<=self.os_cursor or not item.get("notify"):continue
            try:_os_toast.send_async(item["notify"]["title"],item["notify"]["body"]);sent+=1
            except Exception:pass
        if items:self.os_cursor=max(self.os_cursor,items[-1]["cursor"])
        return sent
    def notice(self,cur,room,sender,kind_text,text=""):
        if room["muted"]:return None
        current=_store.settings(cur)
        label=self.labels(cur).get(sender,"A teammate")
        where=room["name"] if room["kind"]!="direct" else "a direct message"
        if kind_text=="message" and _bool(current.get("notify_text")) and text:body=f"{label} in {where}: {' '.join(text.split())[:NOTIFY_PREVIEW_CHARS]}"
        elif kind_text=="message":body=f"New message from {label} in {where}"
        else:body=f"{label} shared {kind_text} in {where}"
        return {"title":"Team chat","body":body}
    def settings_get(self):
        current=self.settings()
        out={key:value for key,value in current.items() if key not in _store.PRIVATE_SETTINGS}
        for key in BOOL_SETTINGS+("enabled",):out[key]=_bool(current.get(key))
        for key in ("port","pair_port","file_max_mb"):
            try:out[key]=int(current.get(key) or 0)
            except (TypeError,ValueError):out[key]=int(_store.SETTINGS_DEFAULTS[key])
        out["pair_port"]=out["port"]+1
        out["retention_hours"]=_store.retention_hours(current)
        out["retention_unit"]=current.get("retention_unit") if current.get("retention_unit") in RETENTION_UNITS else _store.SETTINGS_DEFAULTS["retention_unit"]
        out["retention_units"]=list(RETENTION_UNITS)
        out["retention_hours_max"]=RETENTION_HOURS_MAX
        out["view_mode"]=current.get("view_mode") if current.get("view_mode") in VIEW_MODES else _store.SETTINGS_DEFAULTS["view_mode"]
        out["view_modes"]=list(VIEW_MODES)
        out["discovery_modes"]=list(DISCOVERY_MODES)
        out["file_max_mb_limit"]=_messages.limit("FILE_MAX_MB")
        out["mcp_port"]=min(self._mcp_port())
        out["mcp_ports"]=sorted(self._mcp_port())
        return out
    def interfaces(self):
        try:raw=list(self.module("netif").interfaces())
        except Unavailable:return []
        except Exception as error:raise ValueError(f"The network adapters could not be read: {error}") from None
        keys=("name","description","address","prefix","family","scope","vpn","cgnat","allowed","profile","assumed_prefix")
        policy=self.module("netpolicy")
        return [dict({key:entry.get(key) for key in keys},**policy.bind_class(str(entry.get("address") or ""),entry)) for entry in raw]
    def bind_allowed(self,entry):
        try:return bool(self.module("netpolicy").allowed(str(entry.get("address") or "")))
        except Unavailable:return False
    def _mcp_port(self):
        try:
            from Cores.Services import mcp_local_service as _mcp
            return {int(_mcp.status().get("port") or _mcp.DEFAULT_PORT),int(_mcp.DEFAULT_PORT)}
        except Exception:return {8765}
    def settings_set(self,patch):
        if not isinstance(patch,dict):raise ValueError("The team chat settings are not valid.")
        current=self.settings()
        clean={}
        if "label" in patch:clean["label"]=_text(patch["label"],_messages.limit("LABEL_MAX"))
        if "port" in patch:
            try:port=int(patch["port"])
            except (TypeError,ValueError):raise ValueError(f"Pick a port from {PORT_MIN} to {PORT_MAX}.") from None
            if port<PORT_MIN or port>PORT_MAX:raise ValueError(f"Pick a port from {PORT_MIN} to {PORT_MAX}.")
            if port in self._mcp_port() or port+1 in self._mcp_port():raise ValueError("The chat port must differ from the MCP port.")
            clean["port"]=str(port);clean["pair_port"]=str(port+1)
        if "bind_address" in patch:
            address=_text(patch["bind_address"],80)
            entry=next((item for item in self.interfaces() if item["address"]==address),None)
            if entry is None:raise ValueError("Pick one of the listed addresses.")
            policy=self.module("netpolicy")
            try:checked=policy.bind_check(address,entry.get("prefix"),entry,str(patch.get("confirm") or "").strip().upper())
            except policy.NetPolicyError as error:raise ValueError(str(error)) from None
            if checked.get("override"):_audit.log("teamchat_override",what=checked["override"]+" bind",address=address,interface=entry.get("name"))
            clean["bind_address"]=address;clean["bind_interface"]=_text(entry.get("name"),80)
        if "discovery" in patch:
            if patch["discovery"] not in DISCOVERY_MODES:raise ValueError("Pick a discovery mode.")
            clean["discovery"]=patch["discovery"]
        for key in BOOL_SETTINGS:
            if key in patch:clean[key]="1" if _bool(patch[key]) else "0"
        if "retention_unit" in patch:
            if patch["retention_unit"] not in RETENTION_UNITS:raise ValueError("Pick hours or days for the history length.")
            clean["retention_unit"]=patch["retention_unit"]
        if "retention_hours" in patch:
            hours=_whole_number(patch["retention_hours"])
            if hours is None or hours<0 or hours>RETENTION_HOURS_MAX:raise ValueError(RETENTION_RANGE_TEXT)
            unit=clean.get("retention_unit") or current.get("retention_unit")
            if hours and unit=="days" and hours%24:raise ValueError("A history length in days must be whole days.")
            clean["retention_hours"]=str(hours)
        if "view_mode" in patch:
            if patch["view_mode"] not in VIEW_MODES:raise ValueError("Pick sidebar or full tab for the chat view.")
            clean["view_mode"]=patch["view_mode"]
        if "file_max_mb" in patch:
            try:size=int(patch["file_max_mb"])
            except (TypeError,ValueError):raise ValueError("Type a file size in MB.") from None
            if size<1 or size>_messages.limit("FILE_MAX_MB"):raise ValueError(f"Pick a file size from 1 to {_messages.limit('FILE_MAX_MB')} MB.")
            clean["file_max_mb"]=str(size)
        def write(cur):
            for key,value in clean.items():_store.put_setting(cur,key,value)
            if "retention_hours" in clean:_store.delete_setting(cur,_store.LEGACY_RETENTION_KEY)
        self.db(write)
        if "retention_hours" in clean:self.prune_history()
        if self.running() and any(key in clean and clean[key]!=current.get(key) for key in NETWORK_SETTINGS):
            self.stop("restart",audit=False)
            self.start_if_enabled()
        elif self.running():self.runtime.settings_changed(self.settings())
        return self.settings_get()
    def firewall_help(self):
        current=self.settings_get()
        port=current["port"];address=current.get("bind_address") or "<address>"
        subnet=_subnet(address,next((item.get("prefix") for item in self.interfaces() if item.get("address")==address),None)) if current.get("bind_address") else "<subnet>"
        venv=os.path.join(os.path.dirname(sys.executable),"pythonw.exe" if os.name=="nt" else os.path.basename(sys.executable))
        windows=[f'New-NetFirewallRule -DisplayName "LOYA NG team chat" -Direction Inbound -Action Allow -Protocol TCP -LocalPort {port},{port+1} -RemoteAddress LocalSubnet -Profile Private -Program "{venv}"',f'New-NetFirewallRule -DisplayName "LOYA NG team chat" -Direction Inbound -Action Allow -Protocol UDP -LocalPort {port} -RemoteAddress LocalSubnet -Profile Private -Program "{venv}"','Remove-NetFirewallRule -DisplayName "LOYA NG team chat"']
        linux=[f"sudo ufw allow from {subnet} to {address} port {port}:{port+1} proto tcp",f"sudo ufw allow from {subnet} to any port {port} proto udp",f"sudo firewall-cmd --add-rich-rule='rule family=ipv4 source address={subnet} port port={port}-{port+1} protocol=tcp accept'",f"nft add rule inet filter input ip saddr {subnet} tcp dport {{ {port}, {port+1} }} accept"]
        blocks=[{"title":"Windows (elevated PowerShell)","shell":"powershell","text":"\n".join(windows)},{"title":"Linux (ufw, firewalld or nftables)","shell":"bash","text":"\n".join(linux)}]
        return {"blocks":blocks,"port":port,"pair_port":port+1,"address":address,"subnet":subnet,"program":venv,"windows":windows,"linux":linux,"notes":["Windows asks about pythonw.exe the first time Team chat listens: allow Private networks only, never Public.","The UDP rule is needed only when discovery is on.","Kali has no firewall active by default: turn one on when the network is shared.","Close the ports again when Team chat is off. LOYA never changes the firewall itself."]}
    def enable(self,options=None):
        options=options if isinstance(options,dict) else {}
        if options.get("confirm") is not True:raise ValueError("Confirm what Team chat opens on this network first.")
        _store.require_encryption()
        check=self.platform_check()
        if not check.get("ok"):raise ValueError(check.get("message") or "The TLS check failed.")
        current=self.settings()
        if not current.get("bind_address"):raise ValueError("Pick the address Team chat listens on.")
        with self.lock:
            self.load_identity(create=True)
            self.db(_store.put_setting,"enabled","1")
        _audit.log("teamchat_enabled",address=current.get("bind_address"),port=current.get("port"),discovery=current.get("discovery"))
        self.start_if_enabled()
        return self.status()
    def disable(self):
        current=self.settings()
        self.stop("disabled",audit=False)
        self.db(_store.put_setting,"enabled","0")
        _audit.log("teamchat_disabled",address=current.get("bind_address"),port=current.get("port"),discovery=current.get("discovery"))
        self.push("status",enabled=False)
        return self.status()
    def start_if_enabled(self):
        with self.lock:
            if not _store.encryption_ready():return False
            current=self.settings()
            if not _bool(current.get("enabled")):
                self.prune_history()
                return False
            if self.running():return True
            try:
                if not self.platform_check().get("ok"):raise ValueError(self.platform_check().get("message") or "The TLS check failed.")
                self.load_identity(create=True)
                self.prune()
                from Cores.Services.teamchat import server as _server
                runtime=_server.Runtime(self)
                runtime.start(current)
                self.runtime=runtime
                self.last_error=""
            except Exception as error:
                self.runtime=None
                self.last_error=str(error)[:300]
                self.push("error",message=self.last_error)
                return False
        _audit.log("teamchat_listen",address=current.get("bind_address"),port=current.get("port"))
        self.push("status",enabled=True,listening=True)
        return True
    def stop(self,reason="exit",audit=True):
        with self.lock:
            runtime=self.runtime
            self.runtime=None
        counts={"sessions":0,"transfers":0}
        if runtime is not None:counts=runtime.shutdown(graceful=reason in ("exit","disabled","restart"))
        self.presence.clear()
        self.share_buffers.clear()
        if reason in ("locked","panic"):
            self.identity=None
            self.forget_secret_cache()
        if audit and runtime is not None and reason=="locked":
            current=self.settings() if _store.encryption_ready() else {}
            _audit.log("teamchat_paused",address=current.get("bind_address",""),port=current.get("port",""),reason=reason)
        self.push("status",enabled=reason not in ("disabled",),listening=False)
        return counts
    def panic(self,options=None):
        from Cores.Services.teamchat import panic as _panic
        return _panic.run(self,options if isinstance(options,dict) else {})
    def prune_history(self,moment=None):
        if not _store.encryption_ready():return {"messages":0,"shares":0,"files":0}
        try:removed=self.db(_store.prune,_store.retention_hours(self.settings()),moment)
        except Exception:return {"messages":0,"shares":0,"files":0}
        return removed
    def prune(self):
        removed=self.db(_store.prune,_store.retention_hours(self.settings()))
        for uid,room_uid in self.db(_outbox.expire_states):self.push("message_state",uid=uid,room=room_uid,state="failed")
        return removed
    def identity_view(self):
        if self.identity is None and _store.encryption_ready() and self.settings().get("device_id"):
            try:self.load_identity()
            except Exception:return None
        if self.identity is None:return None
        return {"device_id":self.identity.device_id,"label":self.settings().get("label") or "","fingerprint":fingerprint(self.identity.spki_sha256),"short_fingerprint":short_fingerprint(self.identity.spki_sha256)}
    def set_label(self,label):
        self.db(_store.put_setting,"label",_text(label,_messages.limit("LABEL_MAX")))
        return self.identity_view()
    def rotate_identity(self,confirm):
        if str(confirm or "").strip().upper()!=IDENTITY_CONFIRM:raise ValueError(f"Type {IDENTITY_CONFIRM} to create a new identity.")
        _store.require_encryption()
        was_running=self.running()
        self.stop("restart",audit=False)
        identity_module=self.module("identity")
        self.db(_store.remember_device,self.settings().get("device_id"))
        view=SettingsView(self.database,self.settings())
        rotate=getattr(identity_module,"rotate",None)
        self.forget_secret_cache()
        self.identity=rotate(self.secret_get,self.secret_put,view) if callable(rotate) else None
        reset=self.reset_peers()
        if self.identity is not None and self.identity.install_marker:self.marker_writer(self.identity.install_marker)
        _audit.log("teamchat_identity_rotated",device=self.identity.device_id if self.identity else "",peers_reset=reset)
        if was_running:self.start_if_enabled()
        return self.identity_view()
    def reset_peers(self):
        def write(cur):
            count=0
            for peer in _store.peers(cur):
                if peer["state"]=="active":
                    _store.update_peer(cur,peer["device_id"],state="needs_pairing");count+=1
                _store.outbox_clear(cur,peer["device_id"])
            return count
        return self.db(write)
    def forget_identity(self):
        def write(cur):
            _store.remember_device(cur,_store.setting(cur,"device_id"))
            _store.delete_secrets(cur)
            for key in ("device_id","cert_pem","created_at","install_marker"):_store.delete_setting(cur,key)
        self.db(write)
        self.identity=None
        self.forget_secret_cache()
        return self.reset_peers()
    def peer_view(self,peer,online):
        return {"device_id":peer["device_id"],"label":peer["label"],"fingerprint":fingerprint(peer["spki_sha256"]),"short_fingerprint":short_fingerprint(peer["spki_sha256"]),"state":peer["state"],"address":peer["address"],"port":peer["port"],"allow_secrets":peer["allow_secrets"],"peer_allows_secrets":peer["peer_allows_secrets"],"paired_at":peer["paired_at"],"paired_method":peer["paired_method"],"revoked_at":peer["revoked_at"],"last_seen_at":peer["last_seen_at"],"online":peer["device_id"] in online,"presence":self.presence.snapshot().get(peer["device_id"],"offline")}
    def peers(self):
        if not _store.encryption_ready():return []
        online=self.online()
        return [self.peer_view(peer,online) for peer in self.db(_store.peers)]
    def peer_update(self,device_id,patch):
        if not isinstance(patch,dict):raise ValueError("Nothing to change.")
        peer=self.db(_store.peer,device_id)
        if peer is None:raise ValueError("Device not found.")
        fields={}
        if "label" in patch:fields["label"]=_text(patch["label"],_messages.limit("LABEL_MAX"))
        if "address" in patch:
            address=_text(patch["address"],80)
            if address and not self.bind_allowed({"address":address}):raise ValueError("Team chat only connects to private and link local addresses.")
            fields["address"]=address
        if "port" in patch:
            try:port=int(patch["port"] or 0)
            except (TypeError,ValueError):raise ValueError(f"Pick a port from {PORT_MIN} to {PORT_MAX}.") from None
            if port and (port<PORT_MIN or port>PORT_MAX):raise ValueError(f"Pick a port from {PORT_MIN} to {PORT_MAX}.")
            fields["port"]=port
        optin=None
        if "allow_secrets" in patch:
            wanted=_bool(patch["allow_secrets"])
            if wanted and not peer["allow_secrets"] and str(patch.get("confirm") or "").strip().upper()!=SHARE_CONFIRM:raise ValueError(f"To share Loot and secret values with this device, type {SHARE_CONFIRM} to confirm.")
            fields["allow_secrets"]=1 if wanted else 0
            optin=wanted if wanted!=peer["allow_secrets"] else None
        self.db(lambda cur:_store.update_peer(cur,device_id,**fields))
        if optin is not None:
            _audit.log("teamchat_secrets_optin",scope="device",name=peer["label"] or device_id,state="on" if optin else "off")
            self.announce_presence([device_id])
        if self.running():self.runtime.peers_changed()
        self.push("peer",device=device_id)
        return self.peer_view(self.db(_store.peer,device_id),self.online())
    def revoke(self,device_id,notify_rooms=False):
        peer=self.db(_store.peer,device_id)
        if peer is None:raise ValueError("Device not found.")
        identity=self.identity
        notice_targets=[]
        def write(cur):
            _store.update_peer(cur,device_id,state="revoked",revoked_at=_store.now())
            _store.outbox_clear(cur,device_id)
            if notify_rooms:
                for room_uid in _store.rooms_of(cur,device_id):
                    for item in _store.members(cur,room_uid):
                        if item["device_id"] not in (device_id,getattr(identity,"device_id","")) and item["device_id"] not in notice_targets:notice_targets.append(item["device_id"])
        self.db(write)
        if self.running():
            self.runtime.drop_peer(device_id)
            if notify_rooms and identity is not None:
                body=self.revoke_notice(peer)
                for target in notice_targets:self.runtime.send_live(target,FRAME["REVOKE_NOTICE"],_messages.encode(body))
        _audit.log("teamchat_revoked",peer=peer["label"],device=device_id,notified_rooms=bool(notify_rooms))
        self.push("peer",device=device_id,state="revoked")
        return self.peer_view(self.db(_store.peer,device_id),self.online())
    def revoke_notice(self,peer):
        body={"device":peer["device_id"],"spki":peer["spki_sha256"],"reason":"revoked by operator"}
        body["sig"]=_crypto.b64(self.identity.sign(b"LOYA-CHAT/1 revoke"+_crypto.canonical(body)))
        return body
    def pair_listen_start(self):return self.require_runtime().pair_listen_start()
    def pair_listen_stop(self,pair_id):return self.require_runtime().pair_stop(pair_id)
    def pair_connect(self,address,port):
        address=_text(address,80)
        if not self.bind_allowed({"address":address}):raise ValueError("Team chat only pairs with private and link local addresses.")
        try:port=int(port)
        except (TypeError,ValueError):raise ValueError("Type the pairing port shown on the other device.") from None
        if port<PORT_MIN or port>PORT_MAX+1:raise ValueError("Type the pairing port shown on the other device.")
        return self.require_runtime().pair_connect(address,port)
    def pair_state(self,pair_id):return self.require_runtime().pair_state(pair_id)
    def pair_confirm(self,pair_id,match):return self.require_runtime().pair_confirm(pair_id,bool(match))
    def discovered(self):return self.runtime.discovered_list() if self.running() else []
    def require_runtime(self):
        if not self.running():raise ValueError("Team chat is not running. Switch it on in Settings, Extensions.")
        return self.runtime
    def store_paired(self,record):
        if self.db(_store.count_peers)>=_messages.limit("PEERS_MAX") and not self.db(_store.active_peer,record.get("device_id")):raise ValueError("Team chat holds at most %d paired devices."%_messages.limit("PEERS_MAX"))
        clean={"device_id":_text(record.get("device_id"),64),"label":_text(record.get("label"),_messages.limit("LABEL_MAX")),"public_key":str(record.get("public_key") or record.get("public_key_b64") or ""),"spki_sha256":str(record.get("spki_sha256") or "").lower(),"cert_pem":str(record.get("cert_pem") or ""),"beacon_key":str(record.get("beacon_key") or ""),"address":_text(record.get("address"),80),"port":int(record.get("port") or 0),"paired_method":_text(record.get("paired_method") or "sas",16)}
        if not clean["device_id"] or not clean["public_key"] or len(clean["spki_sha256"])!=64 or not clean["cert_pem"]:raise ValueError("The pairing result is incomplete.")
        self.db(_store.upsert_peer,clean)
        _audit.log("teamchat_paired",peer=clean["label"],fingerprint=short_fingerprint(clean["spki_sha256"]),method=clean["paired_method"])
        self.push("peer",device=clean["device_id"],state="active")
        return clean
    def rooms(self):
        if not _store.encryption_ready() or self.identity is None:return []
        identity=self.identity
        presence_map=self.presence.snapshot()
        def read(cur):
            unread=_store.unread(cur,identity.device_id);labels=self.labels(cur);activity=_store.last_activity(cur)
            return [_rooms.view(cur,identity,room,unread,presence_map,labels,activity) for room in _store.rooms(cur)]
        return self.db(read)
    def room_view(self,room_uid):
        identity=self.require_identity()
        presence_map=self.presence.snapshot()
        def read(cur):
            room=_store.room(cur,room_uid)
            if room is None:raise ValueError("Room not found.")
            return _rooms.view(cur,identity,room,_store.unread(cur,identity.device_id),presence_map,self.labels(cur),_store.last_activity(cur))
        return self.db(read)
    def room_for_project(self,project_uid):
        if not _store.encryption_ready() or self.identity is None:return None
        room=self.db(_store.room_by_project,_text(project_uid,80))
        return self.room_view(room["uid"]) if room else None
    def broadcast_state(self,cur,room,extra_devices=()):
        identity=self.identity
        member_list=_store.members(cur,room["uid"])
        body=_rooms.state_body(identity,room,member_list)
        _store.update_room(cur,room["uid"],state_sig=body["sig"])
        targets=sorted({item["device_id"] for item in member_list if item["device_id"]!=identity.device_id}|set(extra_devices))
        queued,_dropped=_outbox.enqueue(cur,targets,FRAME["ROOM_STATE"],f"room:{room['uid']}:{room['version']}",body,self.online(),_bool(_store.setting(cur,"outbox")))
        return queued
    def _member_ids(self,cur,devices):
        out=[]
        for device in devices if isinstance(devices,(list,tuple)) else []:
            device=_text(device,64)
            if device==self.identity.device_id or device in out:continue
            if not _store.active_peer(cur,device):raise ValueError("Pick paired devices only.")
            out.append(device)
        return out
    def room_create(self,kind,name,project_uid="",members=None):
        identity=self.require_identity()
        if kind not in ("project","adhoc"):raise ValueError("Pick a project room or a room with a name.")
        project_uid=_text(project_uid,80)
        if kind=="project":
            if not project_uid:raise ValueError("Pick the project for this room.")
            project=_project(project_uid)
            name=name or project.get("name") or "Project"
        name=_rooms.clean_name(name)
        uid=_rooms.new_room_uid()
        def write(cur):
            if _store.count_rooms(cur)>=_messages.limit("ROOMS_MAX"):raise ValueError("Team chat holds at most %d rooms."%_messages.limit("ROOMS_MAX"))
            if kind=="project":
                existing=_store.room_by_project(cur,project_uid)
                if existing and not existing["left_at"]:raise ValueError("This project already has a room.")
            others=self._member_ids(cur,members)
            if len(others)+1>_messages.limit("MEMBERS_MAX"):raise ValueError("A room holds at most %d members."%_messages.limit("MEMBERS_MAX"))
            _store.insert_room(cur,uid,kind,name,project_uid if kind=="project" else "",identity.device_id)
            _store.put_member(cur,uid,identity.device_id,"owner")
            for device in others:_store.put_member(cur,uid,device,"member")
            room=_store.room(cur,uid)
            queued=self.broadcast_state(cur,room)
            labels=self.labels(cur)
            return queued,[labels.get(device,device) for device in others],_rooms.member_lines(cur,identity,room,others,[],labels)
        queued,labels,lines=self.db(write)
        _audit.log("teamchat_room",action="created",room=name,labels=labels)
        self.kick(queued)
        self.push("room",room=uid,action="created")
        self.push_lines(lines)
        return self.room_view(uid)
    def push_lines(self,lines):
        for room_uid,uid in lines:self.push("message",room=room_uid,uid=uid,own=True,message=self.db(self.message_row,uid))
    def direct_room(self,device_id):
        identity=self.require_identity()
        def write(cur):
            peer=_store.active_peer(cur,device_id)
            if peer is None:raise ValueError("Pair this device first.")
            return _rooms.ensure_direct(cur,identity,peer)["uid"]
        uid=self.db(write)
        return self.room_view(uid)
    def _owned_room(self,cur,room_uid):
        room=_store.room(cur,room_uid)
        if room is None:raise ValueError("Room not found.")
        if room["left_at"]:raise ValueError("You are no longer in this room.")
        if room["kind"]=="direct":raise ValueError("Direct messages have no members to change.")
        if room["owner_device"]!=self.identity.device_id:raise ValueError("Only the room owner can change this room.")
        return room
    def room_update(self,room_uid,patch):
        identity=self.require_identity()
        if not isinstance(patch,dict):raise ValueError("Nothing to change.")
        result={"queued":[],"optin":None,"personal":None,"room":None}
        def write(cur):
            room=_store.room(cur,room_uid)
            if room is None:raise ValueError("Room not found.")
            result["room"]=room
            if "muted" in patch:_store.update_room(cur,room_uid,muted=1 if _bool(patch["muted"]) else 0)
            if "allow_secrets" in patch:
                wanted=_bool(patch["allow_secrets"])
                current=_rooms.own_secret_flag(cur,identity,room)
                if wanted and not current and str(patch.get("confirm") or "").strip().upper()!=SHARE_CONFIRM:raise ValueError(f"To share Loot and secret values here, type {SHARE_CONFIRM} to confirm.")
                if room["kind"]=="direct":_store.update_peer(cur,_rooms.direct_peer(room,identity.device_id,cur),allow_secrets=1 if wanted else 0)
                else:_store.update_room(cur,room_uid,allow_secrets=1 if wanted else 0)
                if wanted!=current:result["optin"]=wanted
            if "allow_personal" in patch:
                wanted=_bool(patch["allow_personal"])
                current=_rooms.allows_personal(cur,room_uid)
                if wanted and not current and str(patch.get("confirm_personal") or patch.get("confirm") or "").strip().upper()!=PERSONAL_CONFIRM:raise ValueError(f"To share OSINT personal data here, type {PERSONAL_CONFIRM} to confirm.")
                _rooms.set_allows_personal(cur,room_uid,wanted)
                if wanted!=current:result["personal"]=wanted
            if "name" in patch and room["kind"]!="direct":
                owned=self._owned_room(cur,room_uid)
                name=_rooms.clean_name(patch["name"])
                if name!=owned["name"]:
                    _store.update_room(cur,room_uid,name=name)
                    result["queued"]=self.broadcast_state(cur,_rooms.bump(cur,room_uid))
        self.db(write)
        room=result["room"]
        if result["optin"] is not None:
            _audit.log("teamchat_secrets_optin",scope="direct message" if room["kind"]=="direct" else "room",name=room["name"],state="on" if result["optin"] else "off")
            self.announce_presence(self.db(_rooms.recipients,identity,room_uid))
        if result["personal"] is not None:_audit.log("teamchat_personal_optin",scope="direct message" if room["kind"]=="direct" else "room",name=room["name"],state="on" if result["personal"] else "off")
        self.kick(result["queued"])
        self.push("room",room=room_uid,action="updated")
        return self.room_view(room_uid)
    def room_members(self,room_uid,add=None,remove=None):
        identity=self.require_identity()
        def write(cur):
            room=self._owned_room(cur,room_uid)
            labels=self.labels(cur)
            added=self._member_ids(cur,add or [])
            removed=[_text(device,64) for device in (remove or []) if _text(device,64) and _text(device,64)!=identity.device_id]
            current={item["device_id"] for item in _store.members(cur,room_uid)}
            if len((current|set(added))-set(removed))>_messages.limit("MEMBERS_MAX"):raise ValueError("A room holds at most %d members."%_messages.limit("MEMBERS_MAX"))
            for device in added:_store.put_member(cur,room_uid,device,"member")
            for device in removed:_store.remove_member(cur,room_uid,device)
            queued=self.broadcast_state(cur,_rooms.bump(cur,room_uid),[device for device in removed if device in current])
            fresh=[device for device in added if device not in current]
            gone=[device for device in removed if device in current]
            return room,queued,[labels.get(device,device) for device in added],[labels.get(device,device) for device in removed],_rooms.member_lines(cur,identity,room,fresh,gone,labels)
        room,queued,added,removed,lines=self.db(write)
        if added:_audit.log("teamchat_room",action="member added",room=room["name"],labels=added)
        if removed:_audit.log("teamchat_room",action="member removed",room=room["name"],labels=removed)
        self.kick(queued)
        self.push("room",room=room_uid,action="members")
        self.push_lines(lines)
        return self.room_view(room_uid)
    def room_leave(self,room_uid):
        identity=self.require_identity()
        def write(cur):
            room=_store.room(cur,room_uid)
            if room is None:raise ValueError("Room not found.")
            if room["left_at"]:return room,[]
            queued=[]
            if room["kind"]!="direct":
                if room["owner_device"]==identity.device_id and len(_store.members(cur,room_uid))>1:raise ValueError("You own this room. Remove the other members first, then leave.")
                queued,_dropped=_outbox.enqueue(cur,_rooms.recipients(cur,identity,room_uid),FRAME["ROOM_LEAVE"],f"leave:{room_uid}",_rooms.leave_body(identity,room_uid),self.online(),_bool(_store.setting(cur,"outbox")))
                _store.remove_member(cur,room_uid,identity.device_id)
            _store.update_room(cur,room_uid,left_at=_store.now())
            return room,queued
        room,queued=self.db(write)
        _audit.log("teamchat_room",action="left",room=room["name"])
        self.kick(queued)
        self.push("room",room=room_uid,action="left")
        return {"left":True,"room":room_uid}
    def _message_extras(self,cur,item):
        if item["kind"]=="share":
            found=_store.share(cur,item["ref_uid"] or item["uid"])
            item["share"]=found
        elif item["kind"]=="file":
            found=_store.file(cur,item["ref_uid"] or item["uid"])
            item["file"]=_files.view(found) if found else None
        if item["own"]:
            item["receipts"]=_store.receipt_counts(cur,item["uid"])
        return item
    def message_row(self,cur,uid):
        row=_store.message(cur,uid)
        if row is None or self.identity is None:return None
        return self._message_extras(cur,_messages.view(row,self.own_devices(cur,self.identity),self.labels(cur)))
    def messages(self,room_uid,before_id=None,limit=50):
        identity=self.require_identity()
        try:limit=max(1,min(_messages.limit("PAGE_MAX"),int(limit or 50)))
        except (TypeError,ValueError):limit=50
        def read(cur):
            if _store.room(cur,room_uid) is None:raise ValueError("Room not found.")
            labels=self.labels(cur);own=self.own_devices(cur,identity)
            return [self._message_extras(cur,_messages.view(row,own,labels)) for row in _store.messages(cur,room_uid,before_id,limit)]
        return self.db(read)
    def _sendable_room(self,cur,room_uid):
        identity=self.identity
        room=_store.room(cur,room_uid)
        if room is None:raise ValueError("Room not found.")
        if room["left_at"]:raise ValueError("You are no longer in this room.")
        if room["kind"]!="direct" and not _store.member(cur,room_uid,identity.device_id):raise ValueError("You are not a member of this room.")
        return room
    def send(self,room_uid,text,reply_to=""):
        identity=self.require_identity()
        self.presence.activity()
        def write(cur):
            room=self._sendable_room(cur,room_uid)
            others=_rooms.recipients(cur,identity,room_uid)
            uid,body=_messages.send_text(cur,identity.device_id,room,text,reply_to,others)
            queued,dropped=_outbox.enqueue(cur,others,FRAME["MSG"],uid,body,self.online(),_bool(_store.setting(cur,"outbox")))
            if others and not queued:_store.set_message_state(cur,uid,"failed")
            elif not others:_store.set_message_state(cur,uid,"sent")
            return uid,queued,dropped
        uid,queued,dropped=self.db(write)
        self.kick(queued)
        self.push("message",room=room_uid,uid=uid,own=True,message=self.db(self.message_row,uid))
        row=self.db(_store.message,uid)
        out=self.db(lambda cur:self._message_extras(cur,_messages.view(row,self.own_devices(cur,identity),self.labels(cur))))
        out["unreachable"]=len(dropped)
        return out
    def mark_read(self,room_uid,up_to_id):
        identity=self.require_identity()
        self.presence.activity()
        try:up_to_id=int(up_to_id)
        except (TypeError,ValueError):raise ValueError("Nothing to mark as read.") from None
        def write(cur):
            room=_store.room(cur,room_uid)
            if room is None:raise ValueError("Room not found.")
            if up_to_id>int(room["last_read_id"]):_store.update_room(cur,room_uid,last_read_id=up_to_id)
            row=cur.execute("SELECT uid FROM TeamChatMessages WHERE room_uid=? AND id<=? AND sender_device<>? ORDER BY id DESC LIMIT 1",(room_uid,up_to_id,identity.device_id)).fetchone()
            send=_bool(_store.setting(cur,"read_receipts")) and row is not None and not room["left_at"]
            return (row[0] if row else ""),(_rooms.recipients(cur,identity,room_uid) if send else [])
        message_uid,targets=self.db(write)
        if targets and self.running():
            body=_messages.encode({"room":room_uid,"up_to":message_uid})
            for device in targets:self.runtime.send_live(device,FRAME["READ"],body)
        self.push("unread",room=room_uid)
        return {"room":room_uid,"last_read_id":up_to_id}
    def search(self,room_uid,query):
        identity=self.require_identity()
        query=str(query or "").replace("\x00","").strip()
        if not query:return []
        if len(query)>200:raise ValueError("Search for at most 200 characters.")
        def read(cur):
            if _store.room(cur,room_uid) is None:raise ValueError("Room not found.")
            labels=self.labels(cur);own=self.own_devices(cur,identity)
            return [_messages.view(row,own,labels) for row in _store.search_messages(cur,room_uid,query,_messages.limit("SEARCH_RESULTS_MAX"))]
        return self.db(read)
    def delete_local(self,message_uid):
        def write(cur):
            row=_store.message(cur,message_uid)
            if row is None:raise ValueError("Message not found.")
            if row["kind"]=="share":cur.execute("DELETE FROM TeamChatShares WHERE uid=?",(row["ref_uid"] or row["uid"],))
            if row["kind"]=="file":
                _store.delete_chunks(cur,row["ref_uid"] or row["uid"])
                cur.execute("DELETE FROM TeamChatFiles WHERE uid=?",(row["ref_uid"] or row["uid"],))
            _store.delete_message(cur,message_uid)
            return row["room_uid"]
        room_uid=self.db(write)
        self.push("message_deleted",room=room_uid,uid=message_uid)
        return {"deleted":True}
    def presence_set(self,state):
        if self.presence.set_own(state):self.announce_presence()
        return {"state":self.presence.own_state()}
    def activity(self):
        if self.presence.activity():self.announce_presence()
        return {"state":self.presence.own_state()}
    def announce_presence(self,devices=None):
        if not self.running() or self.identity is None:return 0
        targets=[device for device in (devices if devices is not None else self.online()) if device in self.online()]
        state=self.presence.own_state()
        for device in targets:
            body=self.db(_presence.body,self.identity,device,state)
            self.runtime.send_live(device,FRAME["PRESENCE"],_messages.encode(body))
        return len(targets)
    def share_offer(self,room_uid,kind,refs,options=None):
        identity=self.require_identity()
        options=options if isinstance(options,dict) else {}
        def check(cur):
            room=self._sendable_room(cur,room_uid)
            return room,_rooms.own_secret_flag(cur,identity,room),_rooms.everyone_allows_secrets(cur,identity,room),_rooms.allows_personal(cur,room_uid)
        room,own_flag,all_flag,personal=self.db(check)
        wanted=_bool(options.get("include_secrets")) or kind=="loot"
        allowed=own_flag and all_flag
        reason=""
        if wanted and not allowed:reason="You have not allowed Loot and secrets here." if not own_flag else "Not every member allowed Loot and secrets here."
        if kind=="loot" and not allowed:raise ValueError("Loot is shared only when you and every member allowed Loot and secrets here. "+reason)
        built=_shares.build(kind,refs,wanted and allowed,personal)
        uid=_messages.new_uid();sent_at=_store.now()
        body=_shares.offer_body(uid,room_uid,kind,built,sent_at)
        def write(cur):
            others=_rooms.recipients(cur,identity,room_uid)
            _store.insert_share(cur,uid,uid,"out",kind,built["label"],built["counts"],built["secret"],built["size"],built["sha256"],built["payload"],"offered")
            _store.insert_message(cur,uid,room_uid,identity.device_id,"share",built["label"],uid,"",sent_at,"queued")
            for device in others:_store.put_receipt(cur,uid,device)
            queued,_dropped=_outbox.enqueue(cur,others,FRAME["SHARE_OFFER"],uid,body,self.online(),_bool(_store.setting(cur,"outbox")))
            if others and not queued:_store.set_message_state(cur,uid,"failed")
            return queued
        queued=self.db(write)
        _audit.log("teamchat_share_sent",kind=kind,label=built["label"],counts=built["counts"],secret=built["secret"])
        self.kick(queued)
        self.push("message",room=room_uid,uid=uid,own=True,message=self.db(self.message_row,uid))
        return {"uid":uid,"label":built["label"],"counts":built["counts"],"secret":built["secret"],"size":built["size"],"secrets_left_out":reason,"personal_left_out":kind in ("profiles","notes","findings","loot") and not personal}
    def _share_and_sender(self,cur,share_uid):
        found=_store.share(cur,share_uid)
        if found is None:raise ValueError("Share not found.")
        row=_store.message(cur,found["message_uid"])
        return found,(row["sender_device"] if row else ""),(row["room_uid"] if row else "")
    def share_preview(self,share_uid):
        identity=self.require_identity()
        found,sender,room_uid=self.db(self._share_and_sender,share_uid)
        if found["direction"]!="in":raise ValueError("This is your own share.")
        if found["state"] in ("refused","dismissed"):raise ValueError("This share was dismissed.")
        self._check_secret_share(found,room_uid)
        payload=self.db(_store.share_payload,share_uid)
        if payload is None:
            if not self.running() or sender not in self.online():raise ValueError("The sender is offline. Try again when they are online.")
            self.db(lambda cur:_store.update_share(cur,share_uid,state="requested"))
            self.share_buffers[share_uid]=bytearray()
            self.runtime.send_live(sender,FRAME["SHARE_REQUEST"],_messages.encode({"uid":share_uid,"from":identity.device_id}))
            self.push("share_state",uid=share_uid,state="requested")
            return {"state":"requested","share":self.db(_store.share,share_uid),"kind":found["kind"],"plan":None,"sender_label":self.db(self.labels).get(sender,"a teammate")}
        sender_label=self.db(self.labels).get(sender,"a teammate")
        result=_shares.preview(found,payload,sender_label,self.db(_rooms.allows_personal,room_uid))
        return {"state":"ready","share":found,"kind":result["kind"],"plan":result["plan"],"sender_label":sender_label,"preview":result}
    def _check_secret_share(self,found,room_uid):
        if not found["secret"]:return
        def read(cur):
            room=_store.room(cur,room_uid)
            return bool(room) and _rooms.own_secret_flag(cur,self.identity,room)
        if not self.db(read):raise ValueError("This share holds Loot or secret values. Allow Loot and secrets here first.")
    def share_apply(self,share_uid,decisions=None):
        self.require_identity()
        found,sender,room_uid=self.db(self._share_and_sender,share_uid)
        if found["direction"]!="in":raise ValueError("This is your own share.")
        if found["state"] in ("refused","dismissed"):raise ValueError("This share was dismissed.")
        self._check_secret_share(found,room_uid)
        payload=self.db(_store.share_payload,share_uid)
        if payload is None:raise ValueError("Open the preview first.")
        sender_label=self.db(self.labels).get(sender,"a teammate")
        result=_shares.apply(found,payload,decisions,sender_label,self.db(_rooms.allows_personal,room_uid))
        self.db(lambda cur:_store.update_share(cur,share_uid,state="imported"))
        _audit.log("teamchat_share_imported",kind=found["kind"],label=found["label"],counts=found["counts"],secret=found["secret"])
        self.push("share_state",uid=share_uid,state="imported")
        return {"state":"imported","result":result}
    def share_dismiss(self,share_uid):
        found,_sender,_room=self.db(self._share_and_sender,share_uid)
        self.db(lambda cur:_store.update_share(cur,share_uid,state="dismissed",payload=None))
        self.share_buffers.pop(share_uid,None)
        self.push("share_state",uid=share_uid,state="dismissed")
        return {"state":"dismissed","uid":found["uid"]}
    def file_offer(self,room_uid,path):
        identity=self.require_identity()
        info=_files.read_outgoing(path,self.settings())
        uid=_messages.new_uid();sent_at=_store.now()
        body=_files.offer_body(uid,room_uid,info,sent_at)
        def write(cur):
            self._sendable_room(cur,room_uid)
            others=_rooms.recipients(cur,identity,room_uid)
            total=len(info["chunks"])
            _store.insert_file(cur,uid,uid,"out",info["name"],info["size"],info["sha256"],info["mime"],info["chunk_size"],total,total,"offered")
            for index,data in enumerate(info["chunks"]):_store.put_chunk(cur,uid,index,data)
            _store.insert_message(cur,uid,room_uid,identity.device_id,"file",info["name"],uid,"",sent_at,"queued")
            for device in others:_store.put_receipt(cur,uid,device)
            queued,_dropped=_outbox.enqueue(cur,others,FRAME["FILE_OFFER"],uid,body,self.online(),_bool(_store.setting(cur,"outbox")))
            if others and not queued:_store.set_message_state(cur,uid,"failed")
            _files.prune_storage(cur)
            return queued
        queued=self.db(write)
        _audit.log("teamchat_file_sent",name=info["name"],size=info["size"],sha256=_audit.short_hash(info["sha256"]))
        self.kick(queued)
        self.push("message",room=room_uid,uid=uid,own=True,message=self.db(self.message_row,uid))
        return _files.view(self.db(_store.file,uid))
    def _file_and_sender(self,cur,uid):
        record=_store.file(cur,uid)
        if record is None:raise ValueError("File not found.")
        row=_store.message(cur,record["message_uid"])
        return record,(row["sender_device"] if row else ""),(row["room_uid"] if row else "")
    def file_accept(self,uid):
        self.require_identity()
        record,sender,_room=self.db(self._file_and_sender,uid)
        if record["direction"]!="in":raise ValueError("This is your own file.")
        if record["state"]=="refused":raise ValueError("This file is larger than your limit.")
        if record["state"]=="done":return _files.view(record)
        self.db(lambda cur:_store.update_file(cur,uid,state="receiving"))
        if self.running() and sender in self.online():self.runtime.send_live(sender,FRAME["FILE_REQUEST"],_messages.encode({"uid":uid,"from":int(record["chunks_done"])}))
        self.push("file_progress",uid=uid,state="receiving",chunks_done=int(record["chunks_done"]),chunks_total=int(record["chunks_total"]))
        return _files.view(self.db(_store.file,uid))
    def file_cancel(self,uid):
        record,sender,room_uid=self.db(self._file_and_sender,uid)
        declined=record["direction"]=="in" and record["state"]=="offered"
        state="declined" if declined else "cancelled"
        def write(cur):
            _store.update_file(cur,uid,state=state)
            if record["direction"]=="in":_store.delete_chunks(cur,uid)
            return _rooms.recipients(cur,self.identity,room_uid) if record["direction"]=="out" else [sender]
        targets=self.db(write)
        if self.running():
            self.runtime.cancel_transfer(uid)
            body=_messages.encode({"uid":uid,"reason":state})
            for device in targets:self.runtime.send_live(device,FRAME["FILE_CANCEL"],body)
        self.push("file_progress",uid=uid,state=state)
        return _files.view(self.db(_store.file,uid))
    def file_bytes(self,uid):
        record=self.db(_store.file,uid)
        if record is None:raise ValueError("File not found.")
        if record["state"]!="done":raise ValueError("The file is not complete yet.")
        data=self.db(_files.assembled,uid)
        if len(data)!=int(record["size"]):raise ValueError("The stored file is incomplete.")
        return record,data
    def file_save_to(self,uid,path):
        record,data=self.file_bytes(uid)
        with open(path,"wb") as handle:handle.write(data)
        _audit.log("teamchat_file_saved",name=record["name"],size=record["size"],sha256=_audit.short_hash(record["sha256"]))
        return {"saved":True,"name":record["name"]}
    def file_preview(self,uid):
        record=self.db(_store.file,uid)
        if record is None or record["state"]!="done" or record["mime"] not in _files.PREVIEW_TYPES:return {"data_url":""}
        _record,data=self.file_bytes(uid)
        return {"data_url":_files.preview_data_url(data,record["mime"])}
    def summary(self):
        current=self.settings()
        out={"enabled":_bool(current.get("enabled")),"listening":bool(self.running() and self.runtime.listening),"paired_devices":0,"rooms":[],"pending_shares":{}}
        if not _store.encryption_ready():return out
        own=current.get("device_id","")
        def read(cur):
            unread=_store.unread(cur,own);activity=_store.last_activity(cur)
            rooms=[{"name":room["name"],"kind":room["kind"],"project_uid":room["project_uid"],"members":len(_store.members(cur,room["uid"])),"unread":int(unread.get(room["uid"],0)),"last_activity":activity.get(room["uid"]) or room["updated_at"]} for room in _store.rooms(cur,include_left=False)]
            return _store.count_peers(cur),rooms,_store.pending_share_counts(cur)
        out["paired_devices"],out["rooms"],out["pending_shares"]=self.db(read)
        return out
    def kick(self,devices):
        if devices and self.running():self.runtime.kick(devices)
    def session_opened(self,cur,device_id):
        actions=[]
        identity=self.identity
        _store.update_peer(cur,device_id,last_seen_at=_store.now())
        actions.append(("send",device_id,FRAME["PRESENCE"],_messages.encode(_presence.body(cur,identity,device_id,self.presence.own_state()))))
        if _bool(_store.setting(cur,"resume")):
            for record in _store.files_by_state(cur,"in","receiving"):
                row=_store.message(cur,record["message_uid"])
                if row and row["sender_device"]==device_id:actions.append(("send",device_id,FRAME["FILE_REQUEST"],_messages.encode({"uid":record["uid"],"from":int(record["chunks_done"])})))
        return actions
    def handle_frame(self,cur,sender,frame_type,body):
        identity=self.identity
        if frame_type==FRAME["MSG"]:return self.on_msg(cur,identity,sender,_messages.decode(frame_type,body))
        if frame_type==FRAME["ACK"]:return self.on_ack(cur,sender,_messages.check_ack(_messages.decode(frame_type,body)))
        if frame_type==FRAME["READ"]:return self.on_read(cur,identity,sender,_messages.decode(frame_type,body))
        if frame_type==FRAME["ROOM_STATE"]:return self.on_room_state(cur,identity,sender,_messages.decode(frame_type,body))
        if frame_type==FRAME["ROOM_LEAVE"]:return self.on_room_leave(cur,identity,sender,_messages.decode(frame_type,body))
        if frame_type==FRAME["REVOKE_NOTICE"]:return self.on_revoke_notice(cur,sender,_messages.decode(frame_type,body))
        if frame_type==FRAME["SHARE_OFFER"]:return self.on_share_offer(cur,identity,sender,_messages.decode(frame_type,body))
        if frame_type==FRAME["SHARE_REQUEST"]:return self.on_share_request(cur,identity,sender,_messages.decode(frame_type,body))
        if frame_type==FRAME["SHARE_CHUNK"]:return self.on_share_chunk(cur,sender,body)
        if frame_type==FRAME["FILE_OFFER"]:return self.on_file_offer(cur,identity,sender,_messages.decode(frame_type,body))
        if frame_type==FRAME["FILE_REQUEST"]:return self.on_file_request(cur,identity,sender,_messages.decode(frame_type,body))
        if frame_type==FRAME["FILE_CHUNK"]:return self.on_file_chunk(cur,sender,body)
        if frame_type==FRAME["FILE_DONE"]:return self.on_file_done(cur,sender,_messages.decode(frame_type,body))
        if frame_type==FRAME["FILE_CANCEL"]:return self.on_file_cancel(cur,sender,_messages.decode(frame_type,body))
        if frame_type==FRAME["PRESENCE"]:
            state=_presence.apply(cur,sender,_messages.decode(frame_type,body))
            if self.presence.peer_state(sender,state):self.push("presence",device=sender,state=state)
            return []
        raise _messages.Malformed("unknown frame")
    def ack(self,sender,ref):return [("send",sender,FRAME["ACK"],_messages.encode({"uids":[ref]}))]
    def on_msg(self,cur,identity,sender,data):
        clean=_messages.check_msg(data)
        room=_rooms.accepts_from(cur,identity,clean["room"],sender)
        if room is None:raise _messages.Malformed("room")
        if _store.insert_message(cur,clean["uid"],room["uid"],sender,"text",clean["body"],"",clean["reply_to"],clean["sent_at"],"received"):
            row=_store.message(cur,clean["uid"])
            self.push("message",room=room["uid"],uid=clean["uid"],id=row["id"],own=False,message=self.message_row(cur,clean["uid"]),notify=self.notice(cur,room,sender,"message",clean["body"]))
            task=_tasks.incoming(self,cur,identity,sender,room,data)
            if task:self.push("task",own=False,**task)
        return self.ack(sender,clean["uid"])
    def on_ack(self,cur,sender,refs):
        for uid in _outbox.acknowledged(cur,sender,refs):
            row=_store.message(cur,uid)
            self.push("receipt",uid=uid,room=row["room_uid"] if row else "",device=sender,state=row["state"] if row else "",receipts=_store.receipt_counts(cur,uid))
        return []
    def on_read(self,cur,identity,sender,data):
        if not _bool(_store.setting(cur,"read_receipts")):return []
        clean=_messages.check_read(data)
        room=_rooms.accepts_from(cur,identity,clean["room"],sender)
        target=_store.message(cur,clean["up_to"])
        if room is None or target is None or target["room_uid"]!=room["uid"]:raise _messages.Malformed("read")
        fresh=_store.unread_by(cur,room["uid"],sender,target["id"],READ_EVENT_MAX)
        if _store.mark_read_by(cur,room["uid"],sender,target["id"]):self.push("receipt",room=room["uid"],device=sender,read_up_to=target["id"],read=[{"uid":uid,"receipts":_store.receipt_counts(cur,uid)} for uid in fresh])
        return []
    def on_room_state(self,cur,identity,sender,data):
        ref=f"room:{data.get('room')}:{data.get('version')}"
        try:room_uid,action=_rooms.apply_state(cur,identity,data,sender)
        except (_rooms.Refused,_messages.Malformed,ValueError):
            return self.ack(sender,ref) if _messages.REF_RX.match(ref) else []
        room=_store.room(cur,room_uid)
        labels=self.labels(cur)
        _audit.log("teamchat_room",action="joined" if action=="created" else action,room=room["name"],labels=[labels.get(sender,sender)])
        self.push("room",room=room_uid,action=action)
        return self.ack(sender,ref)
    def on_room_leave(self,cur,identity,sender,data):
        room_uid=str(data.get("room") or "")
        try:room=_rooms.apply_leave(cur,identity,data,sender)
        except (_rooms.Refused,_messages.Malformed):return self.ack(sender,f"leave:{room_uid}") if _messages.REF_RX.match(f"leave:{room_uid}") else []
        actions=self.ack(sender,f"leave:{room_uid}")
        if room["owner_device"]==identity.device_id:
            queued=self.broadcast_state(cur,_rooms.bump(cur,room_uid),[sender])
            actions.append(("kick",queued))
        labels=self.labels(cur)
        _audit.log("teamchat_room",action="member left",room=room["name"],labels=[labels.get(sender,sender)])
        self.push("room",room=room_uid,action="member left")
        return actions
    def on_revoke_notice(self,cur,sender,data):
        device=_messages.text_field(data,"device",64)
        spki=_messages.text_field(data,"spki",64)
        reason=_messages.text_field(data,"reason",120,False)
        sig=_messages.text_field(data,"sig",200)
        peer=_store.active_peer(cur,sender)
        if peer is None:raise _messages.Malformed("sender")
        try:_crypto.verify(peer["public_key"],b"LOYA-CHAT/1 revoke"+_crypto.canonical({"device":device,"spki":spki,"reason":reason}),_crypto.unb64(sig))
        except _crypto.SyncCryptoError:raise _messages.Malformed("signature") from None
        target=_store.peer(cur,device)
        if target and target["state"]=="active":self.push("peer",device=device,revoke_notice=True,by=sender,label=target["label"])
        return []
    def on_share_offer(self,cur,identity,sender,data):
        clean=_shares.check_offer(data)
        room=_rooms.accepts_from(cur,identity,clean["room"],sender)
        if room is None:raise _messages.Malformed("room")
        if clean["secret"] and not _rooms.own_secret_flag(cur,identity,room):
            _audit.log("teamchat_share_refused",False,kind=clean["kind"],label=clean["label"],counts=clean["counts"],secret=True,reason="Loot and secrets not allowed here")
            return self.ack(sender,clean["uid"])
        if _store.insert_share(cur,clean["uid"],clean["uid"],"in",clean["kind"],clean["label"],clean["counts"],clean["secret"],clean["size"],clean["sha256"],None,"offered"):
            _store.insert_message(cur,clean["uid"],room["uid"],sender,"share",clean["label"],clean["uid"],"",clean["sent_at"],"received")
            _audit.log("teamchat_share_received",kind=clean["kind"],label=clean["label"],counts=clean["counts"],secret=clean["secret"])
            row=_store.message(cur,clean["uid"])
            self.push("share_offer",room=room["uid"],uid=clean["uid"],id=row["id"] if row else 0,message=self.message_row(cur,clean["uid"]),notify=self.notice(cur,room,sender,_shares.label_for([],clean["kind"],sum(clean["counts"].values()) or 1)))
        return self.ack(sender,clean["uid"])
    def on_share_request(self,cur,identity,sender,data):
        uid=_messages.uid_field(data,"uid")
        found=_store.share(cur,uid)
        if found is None or found["direction"]!="out":raise _messages.Malformed("share")
        row=_store.message(cur,found["message_uid"])
        room=_store.room(cur,row["room_uid"]) if row else None
        if room is None or not (_store.member(cur,room["uid"],sender) or (room["kind"]=="direct" and _rooms.direct_uid(identity.device_id,sender)==room["uid"])):raise _messages.Malformed("member")
        if found["secret"]:
            peer=_store.peer(cur,sender)
            member=_store.member(cur,room["uid"],sender)
            allowed=bool(peer and peer["peer_allows_secrets"]) if room["kind"]=="direct" else bool(member and member["allows_secrets"])
            if not allowed or not _rooms.own_secret_flag(cur,identity,room):
                _audit.log("teamchat_share_refused",False,kind=found["kind"],label=found["label"],counts=found["counts"],secret=True,reason="the receiver has not allowed Loot and secrets")
                return []
        return [("stream_share",sender,uid)]
    def on_share_chunk(self,cur,sender,body):
        uid,index,data=_messages.parse_chunk(body)
        found=_store.share(cur,uid)
        if found is None or found["direction"]!="in" or found["state"]!="requested":raise _messages.Malformed("share")
        row=_store.message(cur,found["message_uid"])
        if row is None or row["sender_device"]!=sender:raise _messages.Malformed("sender")
        buffer=self.share_buffers.setdefault(uid,bytearray())
        if index!=len(buffer)//_messages.limit("CHUNK_BYTES") or len(buffer)%_messages.limit("CHUNK_BYTES") or len(buffer)+len(data)>int(found["size"]):
            self.share_buffers.pop(uid,None)
            _store.update_share(cur,uid,state="offered")
            raise _messages.Malformed("chunk order")
        buffer.extend(data)
        if len(buffer)<int(found["size"]):return []
        self.share_buffers.pop(uid,None)
        try:payload=_shares.verify_payload(found,buffer)
        except _shares.ShareError:
            _store.update_share(cur,uid,state="failed")
            self.push("share_state",uid=uid,state="failed")
            return []
        _store.update_share(cur,uid,payload=payload,state="ready")
        self.push("share_state",uid=uid,state="ready")
        return []
    def on_file_offer(self,cur,identity,sender,data):
        clean=_files.check_offer(data)
        room=_rooms.accepts_from(cur,identity,clean["room"],sender)
        if room is None:raise _messages.Malformed("room")
        too_big=clean["size"]>_files.max_bytes(_store.settings(cur))
        chunk_size=_messages.limit("CHUNK_BYTES")
        if _store.insert_file(cur,clean["uid"],clean["uid"],"in",clean["name"],clean["size"],clean["sha256"],clean["mime"],chunk_size,_files.chunks_total(clean["size"],chunk_size),0,"refused" if too_big else "offered"):
            _store.insert_message(cur,clean["uid"],room["uid"],sender,"file",clean["name"],clean["uid"],"",clean["sent_at"],"received")
            row=_store.message(cur,clean["uid"])
            self.push("file_offer",room=room["uid"],uid=clean["uid"],id=row["id"] if row else 0,message=self.message_row(cur,clean["uid"]),notify=self.notice(cur,room,sender,"a file"))
        return self.ack(sender,clean["uid"])
    def on_file_request(self,cur,identity,sender,data):
        clean=_files.check_request(data)
        record=_store.file(cur,clean["uid"])
        if record is None or record["direction"]!="out" or record["state"] in ("cancelled","pruned"):raise _messages.Malformed("file")
        row=_store.message(cur,record["message_uid"])
        room=_store.room(cur,row["room_uid"]) if row else None
        if room is None or not (_store.member(cur,room["uid"],sender) or (room["kind"]=="direct" and _rooms.direct_uid(identity.device_id,sender)==room["uid"])):raise _messages.Malformed("member")
        if clean["from"]>=int(record["chunks_total"]):return [("send",sender,FRAME["FILE_DONE"],_messages.encode({"uid":record["uid"]}))]
        return [("stream_file",sender,record["uid"],clean["from"],int(record["chunks_total"]))]
    def on_file_chunk(self,cur,sender,body):
        uid,index,data=_messages.parse_chunk(body)
        record=_store.file(cur,uid)
        if record is None or record["direction"]!="in" or record["state"]!="receiving":return []
        row=_store.message(cur,record["message_uid"])
        if row is None or row["sender_device"]!=sender:raise _messages.Malformed("sender")
        done=int(record["chunks_done"]);total=int(record["chunks_total"]);size=int(record["chunk_size"])
        expected=size if index<total-1 else int(record["size"])-size*(total-1)
        if index!=done or len(data)!=expected:
            if index<done:return []
            raise _messages.Malformed("chunk order")
        _store.put_chunk(cur,uid,index,data)
        _store.update_file(cur,uid,chunks_done=done+1)
        if (done+1)%16==0 or done+1==total:self.push("file_progress",uid=uid,state="receiving",chunks_done=done+1,chunks_total=total)
        return []
    def on_file_done(self,cur,sender,data):
        uid=_messages.uid_field(data,"uid")
        record=_store.file(cur,uid)
        if record is None or record["direction"]!="in" or record["state"]!="receiving":return []
        row=_store.message(cur,record["message_uid"])
        if row is None or row["sender_device"]!=sender:raise _messages.Malformed("sender")
        if int(record["chunks_done"])==int(record["chunks_total"]) and _files.verify_complete(cur,record):
            _store.update_file(cur,uid,state="done")
            _audit.log("teamchat_file_received",name=record["name"],size=record["size"],sha256=_audit.short_hash(record["sha256"]))
            _files.prune_storage(cur)
            self.push("file_progress",uid=uid,state="done",chunks_done=int(record["chunks_total"]),chunks_total=int(record["chunks_total"]))
        else:
            _store.delete_chunks(cur,uid)
            _store.update_file(cur,uid,state="failed",chunks_done=0)
            self.push("file_progress",uid=uid,state="failed")
        return []
    def on_file_cancel(self,cur,sender,data):
        uid=_messages.uid_field(data,"uid")
        record=_store.file(cur,uid)
        if record is None:return []
        row=_store.message(cur,record["message_uid"])
        if record["direction"]=="in" and row and row["sender_device"]==sender and record["state"] not in ("done",):
            _store.delete_chunks(cur,uid)
            _store.update_file(cur,uid,state="cancelled")
            self.push("file_progress",uid=uid,state="cancelled")
            return []
        if record["direction"]=="out":return [("cancel_stream",sender,uid)]
        return []
    def mark_sent(self,cur,rows):
        changed=[];room_uids={}
        for row in rows:
            _store.outbox_attempt(cur,row["id"])
            if row["frame_type"] in (FRAME["MSG"],FRAME["SHARE_OFFER"],FRAME["FILE_OFFER"]) and _messages.valid_uid(row["ref_uid"]):
                found=_store.message(cur,row["ref_uid"])
                if found and found["state"]=="queued":
                    _store.set_message_state(cur,row["ref_uid"],"sent");changed.append(row["ref_uid"]);room_uids[row["ref_uid"]]=found["room_uid"]
        for uid in changed:self.push("message_state",uid=uid,room=room_uids[uid],state="sent")
        return changed
def _subnet(address,prefix):
    try:return str(ipaddress.ip_interface(f"{address.split('%')[0]}/{int(prefix)}").network)
    except (ValueError,TypeError):return "<subnet>"
def _project(project_uid):
    from Cores.Services.projects import store as _project_store
    found=_project_store.by_uid(project_uid)
    if not found:raise ValueError("Project not found.")
    return found
def _settings_file_path():
    from Cores.Update import health_check as _health_check
    return _health_check.settings_path()
def _read_install_marker():
    try:
        from Cores import settings_lock as _settings_lock
        data=_settings_lock.read_settings(_settings_file_path())
        return str(data.get(INSTALL_MARKER_KEY) or "") if isinstance(data,dict) else ""
    except Exception:return ""
def _write_install_marker(marker):
    from Cores import settings_lock as _settings_lock
    def mutate(data):data[INSTALL_MARKER_KEY]=marker
    _settings_lock.update_json(_settings_file_path(),mutate)
_DEFAULT=None
_DEFAULT_LOCK=threading.Lock()
def default():
    global _DEFAULT
    with _DEFAULT_LOCK:
        if _DEFAULT is None:_DEFAULT=TeamChat()
        return _DEFAULT
def start_if_enabled():
    try:return default().start_if_enabled()
    except Exception:return False
def stop(reason="exit"):
    try:return default().stop(reason)
    except Exception:return {"sessions":0,"transfers":0}
def panic(options=None):return default().panic(options)
