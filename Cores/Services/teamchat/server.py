import asyncio,functools,logging,threading,time
from Cores.Services.teamchat import audit as _audit
from Cores.Services.teamchat import messages as _messages
from Cores.Services.teamchat import outbox as _outbox
from Cores.Services.teamchat import presence as _presence
from Cores.Services.teamchat import store as _store
FRAME=_messages.FRAME
ALPN_CHAT="loya-chat/1"
ALPN_PAIR="loya-pair/1"
STARTUP_SECONDS=10
SHUTDOWN_SECONDS=1.0
GRACEFUL_SECONDS=2.5
OUTBOX_EXPIRE_SECONDS=60
DEFAULT_LABEL="LOYA device"
class EofWarningFilter(logging.Filter):
    def filter(self,record):return "eof_received" not in record.getMessage()
_asyncio_logger=logging.getLogger("asyncio")
if not any(isinstance(item,EofWarningFilter) for item in _asyncio_logger.filters):_asyncio_logger.addFilter(EofWarningFilter())
class Refused(Exception):
    def __init__(self,reason):
        super().__init__(reason)
        self.reason=reason
def _reason(error,default):return str(getattr(error,"reason",None) or default)
class Link:
    def __init__(self,device,session,writer,dialer,address):
        self.device=device
        self.session=session
        self.writer=writer
        self.dialer=dialer
        self.address=address
        self.pump_lock=asyncio.Lock()
        self.outbox_cursor=0
        self.closed=False
        self.finished=False
class Pairing:
    def __init__(self,pair_id,role,expires_at,address,port,window=None):
        self.pair_id=pair_id
        self.role=role
        self.expires_at=expires_at
        self.address=address
        self.port=port
        self.window=window
        self.state="waiting"
        self.machine=None
        self.server=None
        self.tls_context=None
        self.task=None
        self.timer=None
        self.device=""
        self.error=""
        self.attempts=0
class Runtime:
    def __init__(self,chat):
        self.chat=chat
        self.worker=_store.StorageWorker(chat.database)
        self.loop=None
        self.thread=None
        self.links={}
        self.links_lock=threading.Lock()
        self.listening=False
        self.server=None
        self.server_context=None
        self.pairings={}
        self.discovery=None
        self.window=None
        self.tasks=set()
        self.dialers={}
        self.candidate_dialers={}
        self.candidates=None
        self.writers=set()
        self.peer_cache={}
        self.settings={}
        self.bound=None
        self.allow_cgnat=False
        self.started=threading.Event()
        self.start_error=None
        self.stopping=False
        self.cancelled_streams=set()
        self.active_streams=set()
        self.peer_semaphores={}
        self.total_semaphore=None
        self.discovered={}
        self.limiter=None
        self.timer_seconds=5
        self.last_expire=0.0
        self.last_prune=time.monotonic()
    def module(self,name):return self.chat.module(name)
    def _offload(self,function,*arguments,**keywords):
        if self.loop is not None and self.loop.is_running():
            try:
                self.loop.run_in_executor(None,functools.partial(function,*arguments,**keywords))
                return
            except RuntimeError:pass
        function(*arguments,**keywords)
    def audit_log(self,event,success=True,**fields):self._offload(_audit.log,event,success,**fields)
    def audit_refused(self,address,reason):self._offload(_audit.refused,address,reason)
    def alive(self):return self.thread is not None and self.thread.is_alive() and not self.stopping
    def start(self,settings):
        self.settings=dict(settings)
        self.worker.start()
        self.loop=asyncio.new_event_loop()
        self.thread=threading.Thread(target=self._main,name="loya-teamchat",daemon=True)
        self.thread.start()
        if not self.started.wait(STARTUP_SECONDS):
            self.shutdown(False)
            raise ValueError("Team chat did not start in time.")
        if self.start_error is not None:
            self.shutdown(False)
            raise ValueError(self.start_error)
    def _main(self):
        asyncio.set_event_loop(self.loop)
        try:self.loop.run_until_complete(self._startup())
        except Exception as error:
            self.start_error=str(error) or error.__class__.__name__
            self.started.set()
        else:
            self.started.set()
            self.loop.run_forever()
        try:
            pending=[task for task in asyncio.all_tasks(self.loop) if not task.done()]
            for task in pending:task.cancel()
            if pending:self.loop.run_until_complete(asyncio.gather(*pending,return_exceptions=True))
        except Exception:pass
        finally:
            try:self.loop.close()
            except Exception:pass
    def spawn(self,coroutine):
        task=self.loop.create_task(coroutine)
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)
        return task
    async def _startup(self):
        self.total_semaphore=asyncio.Semaphore(_messages.limit("TRANSFERS_TOTAL"))
        address=self.settings.get("bind_address","")
        port=int(self.settings.get("port") or 0)
        entry=next((item for item in await self.loop.run_in_executor(None,self.chat.interfaces) if item.get("address")==address),None)
        if entry is None:raise ValueError("Not listening: address gone. Pick the address again in Settings, Team chat.")
        policy=self.module("netpolicy")
        try:policy.bind_check(entry["address"],entry.get("prefix"),None,policy.CONFIRM_TEXT)
        except policy.NetPolicyError as error:raise ValueError(str(error)) from None
        self.bound={"address":entry["address"],"prefix":entry.get("prefix"),"scope":entry.get("scope") or ""}
        self.allow_cgnat=bool(entry.get("cgnat"))
        self.limiter=self.module("netpolicy").Limiter()
        await self._reload_trust()
        host=entry["address"]+("%"+entry["scope"] if entry.get("scope") else "")
        self.server=await asyncio.start_server(self._accept,host=host,port=port,backlog=_messages.limit("LISTEN_BACKLOG"))
        self.listening=True
        self.spawn(self._timers())
        for device in list(self.peer_cache):self._ensure_dialer(device)
        if self.settings.get("discovery","off")!="off":
            try:await self._start_discovery()
            except Exception:self.discovery=None
    async def _reload_trust(self):
        peers=await self.worker.call(_store.peers,"active")
        self.peer_cache={peer["device_id"]:peer for peer in peers}
        self.server_context=await self.loop.run_in_executor(None,self.module("tls").server_context,self.chat.identity,[peer["cert_pem"] for peer in peers])
    def _peer_by_spki(self,spki):
        spki=str(spki or "").lower()
        return next((peer for peer in self.peer_cache.values() if peer["spki_sha256"]==spki),None) if spki else None
    def _policy(self,address):
        try:return bool(self.module("netpolicy").allowed(str(address),self.bound,self.settings.get("same_subnet","1")=="1",self.allow_cgnat))
        except Exception:return False
    def _abort_writer(self,writer):
        try:writer.transport.abort()
        except Exception:pass
        self.writers.discard(writer)
    def _refuse(self,address,reason,writer,failed=True):
        if failed:
            try:self.limiter.failed(address)
            except Exception:pass
        self.audit_refused(str(address),str(reason))
        self._abort_writer(writer)
    async def _accept(self,reader,writer):
        peer=writer.get_extra_info("peername") or ("",0)
        address=str(peer[0])
        if self.stopping:return self._abort_writer(writer)
        if not self._policy(address):return self._refuse(address,"address policy",writer,False)
        verdict=self.limiter.admit(address)
        if verdict:return self._refuse(address,"rate limited",writer,False)
        self.writers.add(writer)
        try:link=await asyncio.wait_for(self._authenticate_inbound(reader,writer,address),_messages.limit("HANDSHAKE_SECONDS")+1)
        except asyncio.TimeoutError:
            self._refuse(address,"timeout",writer);return
        except asyncio.CancelledError:
            self._abort_writer(writer);raise
        except Exception as error:
            self._refuse(address,_reason(error,"handshake"),writer);return
        finally:self.limiter.release(address)
        await self._run_link(link)
    async def _authenticate_inbound(self,reader,writer,address):
        tls=self.module("tls")
        ssl_object=await tls.accept_tls(reader,writer,self.server_context)
        tls.check_negotiated(ssl_object,ALPN_CHAT)
        pinned=self._peer_by_spki(tls.peer_spki(ssl_object))
        if pinned is None:raise Refused("unpaired")
        session=await self.module("handshake").server(reader,writer,self.chat.identity,lambda device:self.peer_cache.get(str(device)))
        device=str(session.peer_device)
        if device not in self.peer_cache or pinned["device_id"]!=device:
            session.abort("pin_mismatch")
            raise Refused("pin mismatch")
        return Link(device,session,writer,device,address)
    async def _dial(self,peer):
        tls=self.module("tls")
        if not self._policy(peer["address"]):raise Refused("address policy")
        context=await self.loop.run_in_executor(None,tls.client_context,self.chat.identity,peer["cert_pem"])
        reader,writer=await tls.connect_tls(peer["address"],int(peer["port"]),context)
        self.writers.add(writer)
        try:
            session=await self.module("handshake").client(reader,writer,self.chat.identity,peer)
            if str(session.peer_device)!=peer["device_id"]:
                session.abort("pin_mismatch")
                raise Refused("pin mismatch")
        except BaseException:
            self._abort_writer(writer)
            raise
        return Link(peer["device_id"],session,writer,self.chat.identity.device_id,peer["address"])
    def _ensure_dialer(self,device):
        peer=self.peer_cache.get(device)
        if not peer or not peer.get("address") or not peer.get("port"):return
        current=self.dialers.get(device)
        if current is not None and not current.done():return
        self.dialers[device]=self.spawn(self._dial_loop(device))
    def _redial(self,device):
        if device in self.links:return
        current=self.dialers.pop(device,None)
        if current is not None and not current.done():current.cancel()
        self._ensure_dialer(device)
    async def _dial_loop(self,device):
        delay=_messages.limit("RECONNECT_MIN_SECONDS")
        while not self.stopping and device in self.peer_cache:
            if device in self.links:
                await asyncio.sleep(min(self.timer_seconds,1));continue
            peer=self.peer_cache.get(device)
            if not peer or not peer.get("address") or not peer.get("port"):return
            try:link=await asyncio.wait_for(self._dial(peer),_messages.limit("HANDSHAKE_SECONDS")+5)
            except asyncio.CancelledError:raise
            except Exception as error:
                if isinstance(error,Refused) or getattr(error,"reason",None) not in (None,"handshake","closed"):self.audit_refused(peer["address"],_reason(error,"handshake"))
                await asyncio.sleep(delay)
                delay=min(delay*2,_messages.limit("RECONNECT_MAX_SECONDS"))
                continue
            delay=_messages.limit("RECONNECT_MIN_SECONDS")
            await self._run_link(link)
    def _register(self,link):
        own=self.chat.identity.device_id
        with self.links_lock:
            existing=self.links.get(link.device)
            replaced=None
            if existing is not None and not existing.closed:
                if existing.dialer!=link.dialer and link.dialer!=min(own,link.device):return False,None
                replaced=existing
            elif not self.limiter.session_opened():return False,None
            self.links[link.device]=link
        return True,replaced
    async def _run_link(self,link):
        ok,replaced=self._register(link)
        if not ok:
            await self._close_link(link,"duplicate",registered=False)
            return
        if replaced is not None:
            replaced.closed=True
            self.spawn(self._close_session(replaced,"duplicate"))
        self.writers.discard(link.writer)
        peer=self.peer_cache.get(link.device,{})
        self.audit_log("teamchat_connect",peer=peer.get("label",""),device=link.device,address=link.address,direction="outbound" if link.dialer!=link.device else "inbound",result="connected")
        if self.chat.presence.peer_state(link.device,"online"):self.chat.push("presence",device=link.device,state="online")
        try:
            actions=await self.worker.call(self.chat.session_opened,link.device)
            await self._run_actions(actions)
            self.spawn(self._pump(link.device))
            await self._read_loop(link)
        except asyncio.CancelledError:raise
        except Exception:pass
        finally:await self._close_link(link,"closed")
    async def _read_loop(self,link):
        while not link.closed and not self.stopping:
            try:frame_type,body=await link.session.recv()
            except asyncio.CancelledError:raise
            except Exception:return
            try:actions=await self.worker.call(self.chat.handle_frame,link.device,frame_type,body)
            except asyncio.CancelledError:raise
            except Exception as error:
                try:link.session.drop(_reason(error,"invalid"))
                except Exception:return
                continue
            await self._run_actions(actions)
    async def _run_actions(self,actions):
        for action in actions or []:
            kind=action[0]
            if kind=="send":await self._send_to(action[1],action[2],action[3])
            elif kind=="stream_share":self.spawn(self._stream_share(action[1],action[2]))
            elif kind=="stream_file":self.spawn(self._stream_file(action[1],action[2],action[3],action[4]))
            elif kind=="cancel_stream":self.cancelled_streams.add((action[1],action[2]))
            elif kind=="kick":
                for device in action[1]:self.spawn(self._pump(device))
    async def _send(self,link,frame_type,body):
        if link is None or link.closed:return False
        try:
            await link.session.send(frame_type,body)
            return True
        except asyncio.CancelledError:raise
        except Exception:
            self.spawn(self._close_link(link,"send failed"))
            return False
    async def _send_to(self,device,frame_type,body):return await self._send(self.links.get(device),frame_type,body)
    async def _pump(self,device):
        link=self.links.get(device)
        if link is None:return
        async with link.pump_lock:
            while not link.closed:
                rows=await self.worker.call(_outbox.pending,device,link.outbox_cursor)
                if not rows:return
                sent=[]
                for row in rows:
                    if not await self._send(link,row["frame_type"],row["body"]):break
                    link.outbox_cursor=row["id"];sent.append(row)
                if sent:await self.worker.call(self.chat.mark_sent,sent)
                if len(sent)<len(rows):return
    async def _stream_share(self,device,uid):
        payload=await self.worker.call(_store.share_payload,uid)
        link=self.links.get(device)
        if payload is None or link is None:return
        size=_messages.limit("CHUNK_BYTES")
        key=(device,uid)
        self.active_streams.add(key)
        try:
            for index,start in enumerate(range(0,len(payload),size)):
                if self.stopping or not await self._send(link,FRAME["SHARE_CHUNK"],_messages.chunk_body(uid,index,payload[start:start+size])):return
        finally:self.active_streams.discard(key)
    async def _stream_file(self,device,uid,start,total):
        semaphore=self.peer_semaphores.setdefault(device,asyncio.Semaphore(_messages.limit("TRANSFERS_PER_PEER")))
        key=(device,uid)
        self.cancelled_streams.discard(key)
        async with semaphore,self.total_semaphore:
            self.active_streams.add(key)
            try:
                for index in range(int(start),int(total)):
                    if key in self.cancelled_streams or ("*",uid) in self.cancelled_streams or self.stopping:return
                    link=self.links.get(device)
                    if link is None:return
                    data=await self.worker.call(_store.chunk,uid,index)
                    if data is None:return
                    if not await self._send(link,FRAME["FILE_CHUNK"],_messages.chunk_body(uid,index,data)):return
                await self._send_to(device,FRAME["FILE_DONE"],_messages.encode({"uid":uid}))
            finally:self.active_streams.discard(key)
    async def _close_session(self,link,reason):
        try:await asyncio.wait_for(link.session.close(reason),GRACEFUL_SECONDS)
        except Exception:link.session.abort(reason)
        self._abort_writer(link.writer)
    async def _close_link(self,link,reason,registered=True):
        mine=False
        if registered:
            with self.links_lock:
                mine=self.links.get(link.device) is link
                if mine:self.links.pop(link.device,None)
            if mine:self.limiter.session_closed()
        if link.finished:return
        link.finished=True
        link.closed=True
        if reason in ("closed","send failed"):link.session.abort(reason)
        else:await self._close_session(link,reason)
        self._abort_writer(link.writer)
        if mine and link.device not in self.links and self.chat.presence.peer_state(link.device,"offline"):self.chat.push("presence",device=link.device,state="offline")
    async def _timers(self):
        while not self.stopping:
            await asyncio.sleep(self.timer_seconds)
            now=time.monotonic()
            for link in list(self.links.values()):
                try:alive=await link.session.tick()
                except Exception:alive=False
                if not alive:self.spawn(self._close_link(link,"closed"))
            if self.chat.presence.idle_check():self.spawn(self.announce())
            if now-self.last_expire>=OUTBOX_EXPIRE_SECONDS:
                self.last_expire=now
                try:
                    for uid,room_uid in await self.worker.call(_outbox.expire_states):self.chat.push("message_state",uid=uid,room=room_uid,state="failed")
                except Exception:pass
            if now-self.last_prune>=_messages.limit("PRUNE_EVERY_SECONDS"):
                self.last_prune=now
                try:await self.worker.call(_store.prune,_store.retention_hours(self.settings))
                except Exception:pass
    async def announce(self,devices=None):
        state=self.chat.presence.own_state()
        for device in list(devices if devices is not None else self.links):
            try:body=await self.worker.call(_presence.body,self.chat.identity,device,state)
            except Exception:continue
            await self._send_to(device,FRAME["PRESENCE"],_messages.encode(body))
    def _threadsafe(self,coroutine,wait=None):
        if self.loop is None or not self.alive():
            coroutine.close()
            return None
        future=asyncio.run_coroutine_threadsafe(coroutine,self.loop)
        return future.result(wait) if wait else future
    def online(self):
        with self.links_lock:return set(device for device,link in self.links.items() if not link.closed)
    def kick(self,devices):
        async def pump_all():
            for device in devices:self.spawn(self._pump(device))
        self._threadsafe(pump_all())
    def send_live(self,device,frame_type,body):return self._threadsafe(self._send_to(device,frame_type,body))
    def cancel_transfer(self,uid):self.cancelled_streams.add(("*",uid))
    def settings_changed(self,settings):self.settings=dict(settings)
    def peers_changed(self):
        async def refresh():
            await self._reload_trust()
            for device in list(self.peer_cache):self._ensure_dialer(device)
        try:self._threadsafe(refresh(),10)
        except Exception:pass
    def drop_peer(self,device):
        async def drop():
            await self._reload_trust()
            dialer=self.dialers.pop(device,None)
            if dialer is not None:dialer.cancel()
            candidate=self.candidate_dialers.pop(device,None)
            if candidate is not None:candidate.cancel()
            if self.candidates is not None:self.candidates.reject(device)
            link=self.links.get(device)
            if link is not None:await self._close_link(link,"revoked")
        try:self._threadsafe(drop(),10)
        except Exception:pass
    def shutdown(self,graceful=True):
        started=time.monotonic()
        counts={"sessions":len(self.online()),"transfers":len(self.active_streams),"closed_ms":0}
        if self.loop is None or self.thread is None:
            self.worker.stop()
            return counts
        if graceful and self.alive():
            try:asyncio.run_coroutine_threadsafe(self._graceful(),self.loop).result(GRACEFUL_SECONDS+0.5)
            except Exception:pass
        self.stopping=True
        closed=threading.Event()
        def close_now():
            try:self._close_everything()
            finally:
                counts["closed_ms"]=int((time.monotonic()-started)*1000)
                closed.set()
        try:
            self.loop.call_soon_threadsafe(close_now)
            closed.wait(SHUTDOWN_SECONDS)
            self.loop.call_soon_threadsafe(self.loop.stop)
        except RuntimeError:pass
        self.thread.join(3)
        self.worker.stop()
        self.listening=False
        return counts
    async def _graceful(self):
        links=list(self.links.values())
        await asyncio.gather(*(self._close_link(link,"exit") for link in links),return_exceptions=True)
    def _close_everything(self):
        self.listening=False
        if self.server is not None:
            try:self.server.close()
            except Exception:pass
        for pairing in list(self.pairings.values()):
            self._close_pairing_server(pairing)
            if pairing.machine is not None:
                try:pairing.machine.cancel()
                except Exception:pass
        if self.discovery is not None:
            try:self.discovery.stop()
            except Exception:pass
            self.discovery=None
        with self.links_lock:
            links=list(self.links.values())
            self.links.clear()
        for link in links:
            link.closed=True
            try:link.session.abort("panic")
            except Exception:pass
            self._abort_writer(link.writer)
        for writer in list(self.writers):self._abort_writer(writer)
        for task in list(self.tasks):task.cancel()
        self.peer_cache={}
    def pair_listen_start(self):return self._threadsafe(self._pair_listen(),10)
    def pair_connect(self,address,port):return self._threadsafe(self._pair_connect(address,port),5)
    def pair_stop(self,pair_id):return self._threadsafe(self._pair_stop(str(pair_id or ""),"cancelled"),5)
    def pair_confirm(self,pair_id,match):return self._threadsafe(self._pair_confirm(str(pair_id or ""),bool(match)),5)
    def pair_state(self,pair_id):
        pairing=self.pairings.get(str(pair_id or ""))
        if pairing is None:return {"state":"gone","sas":""}
        snapshot=pairing.machine.snapshot() if pairing.machine is not None else {}
        state=pairing.state
        if state=="waiting" and snapshot.get("state") in ("compare","confirmed"):state=snapshot["state"]
        identity=self.chat.identity
        return {"pair_id":pairing.pair_id,"role":pairing.role,"state":state,"sas":snapshot.get("sas","") if state in ("compare","confirmed") else "","peer_label":snapshot.get("peer_label",""),"peer_fingerprint":snapshot.get("peer_fingerprint",""),"peer_short_fingerprint":snapshot.get("peer_short_fingerprint",""),"own_fingerprint":identity.fingerprint if identity is not None else "","own_label":self._label(),"address":pairing.address,"port":pairing.port,"expires_at":pairing.expires_at,"attempts":pairing.attempts,"error":pairing.error,"device_id":pairing.device}
    def discovered_list(self):
        now=time.time()
        return [dict(item) for item in self.discovered.values() if now-item["seen"]<=_messages.limit("PAIR_WINDOW_SECONDS")]
    def _label(self):return self.settings.get("label") or DEFAULT_LABEL
    def _chat_port(self):return int(self.settings.get("port") or 0)
    def _new_pairing(self,role,address,port,window=None):
        if window is not None:pair_id=window.pair_id
        else:
            import secrets
            pair_id="pr_"+secrets.token_hex(8)
        pairing=Pairing(pair_id,role,_store.later(seconds=_messages.limit("PAIR_WINDOW_SECONDS")),address,port,window)
        self.pairings[pair_id]=pairing
        pairing.timer=self.loop.call_later(_messages.limit("PAIR_WINDOW_SECONDS"),lambda:self.spawn(self._pair_stop(pair_id,"timeout")))
        return pairing
    async def _pair_listen(self):
        for item in [item for item in self.pairings.values() if item.role=="responder" and item.state=="waiting"]:await self._pair_stop(item.pair_id,"cancelled")
        tls_context=await self.loop.run_in_executor(None,self.module("tls").pairing_server_context,self.chat.identity)
        pairing_module=self.module("pairing")
        window=pairing_module.PairingWindow()
        window.open()
        self.window=window
        address=self.bound["address"]
        port=self._chat_port()+1
        pairing=self._new_pairing("responder",address,port,window)
        pairing.tls_context=tls_context
        host=address+("%"+self.bound["scope"] if self.bound.get("scope") else "")
        pairing.server=await asyncio.start_server(lambda reader,writer:self._pair_accept(pairing,reader,writer),host=host,port=port,backlog=4)
        self.audit_log("teamchat_pair_started",role="responder",address=address,port=port)
        return {"pair_id":pairing.pair_id,"address":address,"port":port,"expires_at":pairing.expires_at}
    async def _pair_accept(self,pairing,reader,writer):
        peer=writer.get_extra_info("peername") or ("",0)
        address=str(peer[0])
        if pairing.state!="waiting" or not self._policy(address) or not pairing.window.admit():return self._abort_writer(writer)
        pairing.attempts+=1
        self.writers.add(writer)
        tls=self.module("tls")
        try:
            await tls.accept_tls(reader,writer,pairing.tls_context)
        except Exception as error:
            pairing.window.finish()
            self._abort_writer(writer)
            self.audit_log("teamchat_pair_failed",False,reason=_reason(error,"handshake"))
            return
        pairing.machine=self.module("pairing").Responder(self.chat.identity,self._label(),self._chat_port())
        await self._run_machine(pairing,reader,writer)
    async def _pair_connect(self,address,port):
        pairing=self._new_pairing("initiator",address,port)
        self.audit_log("teamchat_pair_started",role="initiator",address=address,port=port)
        pairing.task=self.spawn(self._pair_dial(pairing,address,port))
        return {"pair_id":pairing.pair_id}
    async def _pair_dial(self,pairing,address,port):
        tls=self.module("tls")
        try:
            if not self._policy(address):raise Refused("address policy")
            reader,writer=await tls.connect_tls(address,port,tls.pairing_client_context(self.chat.identity))
            self.writers.add(writer)
        except asyncio.CancelledError:raise
        except Exception as error:
            pairing.state="failed";pairing.error="The other device did not answer on that address and port."
            self.audit_log("teamchat_pair_failed",False,reason=_reason(error,"connect"))
            return
        pairing.machine=self.module("pairing").Initiator(self.chat.identity,self._label(),self._chat_port())
        await self._run_machine(pairing,reader,writer)
    async def _run_machine(self,pairing,reader,writer):
        machine=pairing.machine
        try:peer_address=str((writer.get_extra_info("peername") or ("",))[0])
        except Exception:peer_address=""
        try:
            if self.chat.test_auto_confirm:machine.confirm(True)
            record=await machine.run(reader,writer)
            if not record:raise Refused(machine.failure or "proof")
            record=dict(record)
            if not record.get("address"):record["address"]=peer_address
            stored=await self.loop.run_in_executor(None,self.chat.store_paired,record)
            pairing.state="paired";pairing.device=stored["device_id"]
            self._forgive(stored.get("address"),peer_address)
            await self._reload_trust()
            self._redial(stored["device_id"])
        except asyncio.CancelledError:raise
        except Exception as error:
            reason=_reason(error,"proof")
            if pairing.state not in ("timeout","cancelled"):
                pairing.state="mismatch" if reason=="codes_differ" else "failed"
                pairing.error=reason
                self.audit_log("teamchat_pair_failed",False,reason=reason)
        finally:
            self._abort_writer(writer)
            if pairing.window is not None:
                pairing.window.finish()
                if pairing.state=="paired" or not pairing.window.is_open():self._close_pairing_server(pairing)
                elif pairing.state in ("failed","mismatch"):
                    pairing.machine=None
                    pairing.state="waiting"
            if pairing.timer is not None and pairing.state=="paired":pairing.timer.cancel()
    def _forgive(self,*addresses):
        if self.limiter is None:return
        for address in addresses:
            if address:self.limiter.forgive(str(address))
    async def _pair_confirm(self,pair_id,match):
        pairing=self.pairings.get(pair_id)
        if pairing is None or pairing.machine is None:raise ValueError("This pairing is no longer open.")
        pairing.machine.confirm(bool(match))
        return self.pair_state(pair_id)
    async def _pair_stop(self,pair_id,state):
        pairing=self.pairings.get(pair_id)
        if pairing is None:return {"state":"gone"}
        if pairing.state=="paired":
            self._close_pairing_server(pairing)
            return self.pair_state(pair_id)
        previous=pairing.state
        pairing.state=state
        if pairing.machine is not None:
            try:pairing.machine.cancel()
            except Exception:pass
        if pairing.task is not None:pairing.task.cancel()
        if pairing.window is not None:pairing.window.close()
        self._close_pairing_server(pairing)
        if previous not in ("failed","mismatch"):self.audit_log("teamchat_pair_failed",False,reason=state)
        return self.pair_state(pair_id)
    def _close_pairing_server(self,pairing):
        if pairing.server is not None:
            try:pairing.server.close()
            except Exception:pass
            pairing.server=None
    async def _start_discovery(self):
        discovery=self.module("discovery")
        identity=self.chat.identity
        key=await self.loop.run_in_executor(None,identity.beacon_key)
        port=self._chat_port()
        window_holder=self
        class WindowView:
            def is_open(self):return window_holder.window is not None and window_holder.window.is_open()
        beacon=discovery.Beacon(key,port,window=WindowView())
        mode=self.settings.get("discovery")
        receiver=discovery.Receiver(beacon,self.bound,lambda:{device:peer.get("beacon_key","") for device,peer in self.peer_cache.items() if peer.get("beacon_key")},self.settings.get("same_subnet","1")=="1",self.allow_cgnat,mode=="paired_and_pairing",identity.short_fingerprint)
        announce=(lambda:(self._label(),identity.short_fingerprint) if WindowView().is_open() else None) if mode=="paired_and_pairing" else None
        scope=self.bound.get("scope") or ""
        self.discovery=discovery.Discovery(beacon,receiver,self.bound,port,self.found,announce=announce,scope_id=int(scope) if str(scope).isdigit() else 0)
        await self.discovery.start()
    def _candidates(self):
        if self.candidates is None:self.candidates=self.module("discovery").AddressCandidates()
        return self.candidates
    def _ensure_candidate_dialer(self,device):
        current=self.candidate_dialers.get(device)
        if current is not None and not current.done():return
        self.candidate_dialers[device]=self.spawn(self._dial_candidate(device))
    async def _dial_candidate(self,device):
        candidates=self._candidates()
        candidate=candidates.candidate(device)
        peer=self.peer_cache.get(device)
        if candidate is None or peer is None or self.stopping:return
        if device in self.links:
            candidates.reject(device,candidate["address"],candidate["port"])
            return
        trial=dict(peer,address=candidate["address"],port=candidate["port"])
        try:link=await asyncio.wait_for(self._dial(trial),_messages.limit("HANDSHAKE_SECONDS")+5)
        except asyncio.CancelledError:raise
        except Exception as error:
            candidates.reject(device,candidate["address"],candidate["port"])
            self.audit_refused(candidate["address"],_reason(error,"handshake"))
            return
        confirmed=candidates.confirm(device,link.session,candidate["address"],candidate["port"])
        if confirmed is not None:
            live=self.peer_cache.get(device)
            if live is not None:live["address"]=confirmed["address"];live["port"]=confirmed["port"]
            try:await self.worker.call(lambda cur:_store.update_peer(cur,device,address=confirmed["address"],port=confirmed["port"]))
            except Exception:pass
        await self._run_link(link)
    def found(self,result):
        if result.get("kind")=="paired":
            device=result.get("device_id")
            peer=self.peer_cache.get(device)
            if peer is None:return
            host=result.get("address","");port=int(result.get("port") or 0)
            if self._candidates().offer(device,host,port,peer):self._ensure_candidate_dialer(device)
            else:self._ensure_dialer(device)
        elif result.get("kind")=="pairing":
            key=str(result.get("address"))+"|"+str(result.get("short_fingerprint") or "")
            self.discovered[key]={"address":str(result.get("address")),"port":int(result.get("port") or 0),"label":str(result.get("label") or "")[:_messages.limit("LABEL_MAX")],"short_fingerprint":str(result.get("short_fingerprint") or "")[:40],"seen":time.time()}
