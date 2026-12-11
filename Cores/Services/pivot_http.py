import base64,functools,http.client,ipaddress,socket,struct,urllib.request
SOCKS5_ERRORS={1:"general failure",2:"connection not allowed by the proxy rules",3:"network unreachable",4:"host unreachable",5:"connection refused",6:"TTL expired",7:"command not supported",8:"address type not supported"}
SOCKS4_ERRORS={91:"request rejected or failed",92:"the proxy could not reach identd on this computer",93:"identd reported a different user"}
class PivotProxyError(OSError):pass
def _nodes():
    from Cores.Services import flow_nodes as _flow_nodes
    return _flow_nodes
def _receive(sock,size):
    data=b""
    while len(data)<size:
        chunk=sock.recv(size-len(data))
        if not chunk:raise PivotProxyError("the pivot proxy closed the connection")
        data+=chunk
    return data
def _address_of(host):
    try:return ipaddress.ip_address(str(host).strip("[]").split("%")[0])
    except ValueError:return None
def _socks5(sock,proxy,host,port):
    login=bool(proxy.get("username"))
    sock.sendall(b"\x05\x02\x00\x02" if login else b"\x05\x01\x00")
    version,method=_receive(sock,2)
    if version!=5:raise PivotProxyError("the pivot proxy did not answer as SOCKS5")
    if method==2 and login:
        name=str(proxy.get("username") or "").encode("utf-8");secret=str(proxy.get("password") or "").encode("utf-8")
        if len(name)>255 or len(secret)>255:raise PivotProxyError("the pivot login is too long for SOCKS5")
        sock.sendall(b"\x01"+bytes([len(name)])+name+bytes([len(secret)])+secret)
        if _receive(sock,2)[1]!=0:raise PivotProxyError("the pivot proxy refused the login")
    elif method!=0:raise PivotProxyError("the pivot proxy accepts none of the offered sign-in methods")
    address=_address_of(host)
    if address is None:
        name=str(host).encode("idna")
        if not 0<len(name)<256:raise PivotProxyError("the host name is too long for SOCKS5")
        target=b"\x03"+bytes([len(name)])+name
    else:target=(b"\x01" if address.version==4 else b"\x04")+address.packed
    sock.sendall(b"\x05\x01\x00"+target+struct.pack(">H",port))
    version,code,_reserved,kind=_receive(sock,4)
    if version!=5:raise PivotProxyError("the pivot proxy did not answer as SOCKS5")
    if code!=0:raise PivotProxyError("the pivot proxy could not connect: "+SOCKS5_ERRORS.get(code,"error %d"%code))
    _receive(sock,(4 if kind==1 else 16 if kind==4 else _receive(sock,1)[0])+2)
def _socks4(sock,proxy,host,port):
    address=_address_of(host)
    if address is not None and address.version!=4:raise PivotProxyError("SOCKS4 reaches IPv4 addresses only")
    user=str(proxy.get("username") or "").encode("utf-8")+b"\x00"
    if address is None:request=b"\x04\x01"+struct.pack(">H",port)+b"\x00\x00\x00\x01"+user+str(host).encode("idna")+b"\x00"
    else:request=b"\x04\x01"+struct.pack(">H",port)+address.packed+user
    sock.sendall(request)
    answer=_receive(sock,8)
    if answer[1]!=90:raise PivotProxyError("the pivot proxy could not connect: "+SOCKS4_ERRORS.get(answer[1],"error %d"%answer[1]))
def socks_connect(proxy,host,port,timeout=None):
    try:sock=socket.create_connection((proxy["host"],int(proxy["port"])),timeout)
    except OSError as error:raise PivotProxyError("the pivot proxy %s is not reachable: %s"%(proxy.get("endpoint") or proxy["host"],str(getattr(error,"strerror",None) or error)[:160])) from None
    try:
        if proxy["type"]=="socks5":_socks5(sock,proxy,host,int(port))
        else:_socks4(sock,proxy,host,int(port))
    except BaseException:
        sock.close()
        raise
    return sock
def _refused_name(host):
    from Cores.Services import pivot_profiles as _profiles
    return str(host or "").lower().rstrip(".") in _profiles.REFUSED_HOSTS
def remote_name(guard,proxy):
    destination,url=guard
    _scheme,host,port=_nodes()._url_origin(url)
    return bool(proxy.get("proxy_dns")) and _address_of(host) is None and bool(getattr(destination,"named",False)) and (host,port)==tuple(getattr(destination,"origin",()))
def _name_check(host):
    if _refused_name(host):raise _nodes().DestinationRefused("refused: %s is a cloud metadata name"%host[:120])
def checked_destination(guard,proxy):
    nodes=_nodes()
    destination,url=guard
    _scheme,host,port=nodes._url_origin(url)
    if remote_name(guard,proxy):
        _name_check(host)
        return host,port
    try:addresses=[str(entry[4][0]) for entry in socket.getaddrinfo(host,port,proto=socket.IPPROTO_TCP)]
    except OSError:raise nodes.DestinationRefused("refused: %s could not be resolved on this computer, so its address cannot be checked. Use the IP address in the URL."%host[:120]) from None
    for address in addresses:
        why=destination.refusal(host,port,address)
        if why:raise nodes.DestinationRefused("refused: "+why)
    if _address_of(host) is not None or proxy.get("proxy_dns"):return host,port
    wanted=[address for address in addresses if proxy["type"]!="socks4" or ":" not in address]
    if not wanted:raise PivotProxyError("SOCKS4 reaches IPv4 addresses only")
    return wanted[0].split("%")[0],port
class SocksHTTPConnection(http.client.HTTPConnection):
    def __init__(self,*arguments,loya_guard=None,loya_pivot=None,**keywords):
        super().__init__(*arguments,**keywords)
        self.loya_guard=loya_guard
        self.loya_pivot=loya_pivot
    def connect(self):
        host,port=checked_destination(self.loya_guard,self.loya_pivot)
        self.sock=socks_connect(self.loya_pivot,host,port,self.timeout)
class SocksHTTPSConnection(http.client.HTTPSConnection):
    def __init__(self,*arguments,loya_guard=None,loya_pivot=None,**keywords):
        super().__init__(*arguments,**keywords)
        self.loya_guard=loya_guard
        self.loya_pivot=loya_pivot
    def connect(self):
        host,port=checked_destination(self.loya_guard,self.loya_pivot)
        plain=socks_connect(self.loya_pivot,host,port,self.timeout)
        try:self.sock=self._context.wrap_socket(plain,server_hostname=self.host)
        except BaseException:
            plain.close()
            raise
class SocksHTTPHandler(urllib.request.HTTPHandler):
    def __init__(self,destination,proxy):
        super().__init__()
        self.destination=destination
        self.proxy=proxy
    def http_open(self,req):
        return self.do_open(functools.partial(SocksHTTPConnection,loya_guard=(self.destination,req.full_url),loya_pivot=self.proxy),req)
class SocksHTTPSHandler(urllib.request.HTTPSHandler):
    def __init__(self,destination,context,proxy):
        super().__init__(context=context)
        self.destination=destination
        self.proxy=proxy
    def https_open(self,req):
        return self.do_open(functools.partial(SocksHTTPSConnection,loya_guard=(self.destination,req.full_url),loya_pivot=self.proxy),req,context=self._context)
class PivotProxyHandler(urllib.request.ProxyHandler):
    def __init__(self,proxy):
        host="["+proxy["host"]+"]" if ":" in proxy["host"] else proxy["host"]
        self.authority="%s:%d"%(host,int(proxy["port"]))
        super().__init__({"http":"http://"+self.authority,"https":"http://"+self.authority})
        login=proxy.get("username") or ""
        self.authorization="Basic "+base64.b64encode((login+":"+str(proxy.get("password") or "")).encode("utf-8")).decode("ascii") if login else ""
    def proxy_open(self,req,proxy,type):
        if self.authorization:req.add_header("Proxy-authorization",self.authorization)
        req.set_proxy(self.authority,"http")
        return None
def _proxied_peer_check(connection):
    if remote_name(connection.loya_guard,connection.loya_pivot):
        try:_name_check(_nodes()._url_origin(connection.loya_guard[1])[1])
        except BaseException:
            connection.close()
            raise
        return
    _nodes()._check_peer(connection)
class ProxiedHTTPConnection(http.client.HTTPConnection):
    def __init__(self,*arguments,loya_guard=None,loya_pivot=None,**keywords):
        super().__init__(*arguments,**keywords)
        self.loya_guard=loya_guard
        self.loya_pivot=loya_pivot
    def connect(self):
        super().connect()
        _proxied_peer_check(self)
class ProxiedHTTPSConnection(http.client.HTTPSConnection):
    def __init__(self,*arguments,loya_guard=None,loya_pivot=None,**keywords):
        super().__init__(*arguments,**keywords)
        self.loya_guard=loya_guard
        self.loya_pivot=loya_pivot
    def connect(self):
        super().connect()
        _proxied_peer_check(self)
class ProxiedHTTPHandler(urllib.request.HTTPHandler):
    def __init__(self,destination,proxy):
        super().__init__()
        self.destination=destination
        self.proxy=proxy
    def http_open(self,req):
        return self.do_open(functools.partial(ProxiedHTTPConnection,loya_guard=(self.destination,req.full_url),loya_pivot=self.proxy),req)
class ProxiedHTTPSHandler(urllib.request.HTTPSHandler):
    def __init__(self,destination,context,proxy):
        super().__init__(context=context)
        self.destination=destination
        self.proxy=proxy
    def https_open(self,req):
        return self.do_open(functools.partial(ProxiedHTTPSConnection,loya_guard=(self.destination,req.full_url),loya_pivot=self.proxy),req,context=self._context)
def handlers(proxy,destination,context):
    if proxy["type"]=="http":return (PivotProxyHandler(proxy),ProxiedHTTPHandler(destination,proxy),ProxiedHTTPSHandler(destination,context,proxy))
    return (urllib.request.ProxyHandler({}),SocksHTTPHandler(destination,proxy),SocksHTTPSHandler(destination,context,proxy))
