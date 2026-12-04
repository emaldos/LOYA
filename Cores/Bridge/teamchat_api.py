import os,time
from Cores.Services.teamchat import files as _files
from Cores.Services.teamchat import service as _service
from Cores.Services.teamchat import staging as _staging
def _bridge():
    from Cores.Bridge import api as _api
    return _api
def _dict(value):return value if isinstance(value,dict) else {}
def _list(value):return value if isinstance(value,list) else []
def _text(value):return str(value if value is not None else "").strip()
def _native_drop_paths():
    api=_bridge()
    state=api._dropped_state
    fresh=time.monotonic()-state["at"]<=api.DROP_KEEP_SECONDS
    paths=list(state["paths"]) if fresh else []
    state["paths"]=[]
    return paths
class TeamChatAPI:
    def __init__(self,chat=None):
        self._window=None
        self._chat=chat
        self._staging=_staging.Staging()
    def bind(self,window):self._window=window
    def _service(self):return self._chat if self._chat is not None else _service.default()
    def available(self):return self._service().available()
    def status(self):return self._service().status()
    def poll(self,cursor=0,focused=True):return self._service().poll(cursor,focused is not False)
    def settings_get(self):return self._service().settings_get()
    def settings_set(self,patch):return self._service().settings_set(_dict(patch))
    def interfaces(self):return self._service().interfaces()
    def firewall_help(self):return self._service().firewall_help()
    def enable(self,options=None):return self._service().enable(_dict(options))
    def disable(self):
        self._staging.clear()
        return self._service().disable()
    def panic(self,options=None):
        self._staging.clear()
        return self._service().panic(_dict(options))
    def identity(self):return self._service().identity_view()
    def set_label(self,label):return self._service().set_label(_text(label))
    def rotate_identity(self,confirm):return self._service().rotate_identity(_text(confirm))
    def peers(self):return self._service().peers()
    def peer_update(self,device_id,patch):return self._service().peer_update(_text(device_id),_dict(patch))
    def revoke(self,device_id,notify_rooms=False):return self._service().revoke(_text(device_id),notify_rooms is True)
    def pair_listen_start(self):return self._service().pair_listen_start()
    def pair_listen_stop(self,pair_id):return self._service().pair_listen_stop(_text(pair_id))
    def pair_connect(self,address,port):return self._service().pair_connect(_text(address),port)
    def pair_state(self,pair_id):return self._service().pair_state(_text(pair_id))
    def pair_confirm(self,pair_id,match):return self._service().pair_confirm(_text(pair_id),match is True)
    def discovered(self):return self._service().discovered()
    def rooms(self):return self._service().rooms()
    def room(self,uid):return self._service().room_view(_text(uid))
    def room_for_project(self,project_uid):return self._service().room_for_project(_text(project_uid))
    def room_create(self,kind,name="",project_uid="",members=None):return self._service().room_create(_text(kind),_text(name),_text(project_uid),_list(members))
    def room_update(self,uid,patch):return self._service().room_update(_text(uid),_dict(patch))
    def room_members(self,uid,add=None,remove=None):return self._service().room_members(_text(uid),_list(add),_list(remove))
    def room_leave(self,uid):return self._service().room_leave(_text(uid))
    def direct_room(self,device_id):return self._service().direct_room(_text(device_id))
    def messages(self,room_uid,before_id=None,limit=50):return self._service().messages(_text(room_uid),before_id,limit)
    def send(self,room_uid,text,reply_to=""):return self._service().send(_text(room_uid),text if isinstance(text,str) else "",_text(reply_to))
    def mark_read(self,room_uid,up_to_id):return self._service().mark_read(_text(room_uid),up_to_id)
    def search(self,room_uid,query):return self._service().search(_text(room_uid),query if isinstance(query,str) else "")
    def delete_local(self,message_uid):return self._service().delete_local(_text(message_uid))
    def presence_set(self,state):return self._service().presence_set(_text(state))
    def activity(self):return self._service().activity()
    def share_offer(self,room_uid,kind,refs,options=None):return self._service().share_offer(_text(room_uid),_text(kind),_list(refs),_dict(options))
    def share_preview(self,share_uid):return self._service().share_preview(_text(share_uid))
    def share_apply(self,share_uid,decisions=None):return self._service().share_apply(_text(share_uid),_dict(decisions))
    def share_dismiss(self,share_uid):return self._service().share_dismiss(_text(share_uid))
    def file_offer(self,room_uid):
        api=_bridge()
        if self._window is None:raise ValueError("The file dialog is not available.")
        path=api._first_path(self._window.create_file_dialog(api.webview.FileDialog.OPEN,directory=api._dialog_dir()))
        if not path:return None
        api._remember_dialog_dir(os.path.dirname(path))
        return self._service().file_offer(_text(room_uid),path)
    def _drop_target(self,room_uid):
        service=self._service()
        if not (service.status() or {}).get("enabled"):raise ValueError("Team chat is off. Turn it on to send files.")
        uid=_text(room_uid)
        if not uid:raise ValueError("Open a room first.")
        room=service.room_view(uid)
        if not isinstance(room,dict) or room.get("left") or room.get("left_at"):raise ValueError("You are no longer in this room.")
        return uid,_files.max_bytes(service.settings_get() or {})
    def file_stage_open(self,room_uid,name,size):
        uid,cap=self._drop_target(room_uid)
        return self._staging.open(uid,_text(name),size,cap)
    def file_stage_write(self,token,b64):return self._staging.write(_text(token),b64)
    def file_stage_close(self,token):return self._staging.close(_text(token))
    def file_stage_dropped(self,room_uid):
        uid,cap=self._drop_target(room_uid)
        items=[];refused=[]
        for path in _native_drop_paths():
            try:items.append(self._staging.stage_path(uid,path,cap))
            except _staging.StagingError as error:refused.append({"name":_files.clean_name(path),"reason":str(error)})
        return {"items":items,"refused":refused}
    def file_stage_paste(self,room_uid,b64):
        uid,cap=self._drop_target(room_uid)
        data=_staging.decode(b64,cap)
        _staging.check_png(data)
        return self._staging.stage_bytes(uid,_staging.paste_name(),data,cap)
    def file_send_staged(self,room_uid,tokens):
        wanted=[token for token in _list(tokens) if isinstance(token,str)]
        if not wanted:raise ValueError("Nothing to send.")
        uid,_cap=self._drop_target(room_uid)
        sent=[];failed=[]
        for token in wanted:
            try:entry=self._staging.take(token,uid)
            except _staging.StagingError as error:
                failed.append({"name":"","reason":str(error)})
                continue
            try:sent.append(self._service().file_offer(uid,entry["path"]))
            except Exception as error:failed.append({"name":entry["name"],"reason":str(error) or "The file was not offered."})
            finally:self._staging.release(entry)
        if failed and not sent:raise ValueError(failed[0]["reason"])
        return {"sent":sent,"failed":failed}
    def file_discard_staged(self,tokens):return {"removed":self._staging.discard(_list(tokens))}
    def file_accept(self,uid):return self._service().file_accept(_text(uid))
    def file_cancel(self,uid):return self._service().file_cancel(_text(uid))
    def file_save(self,uid):
        api=_bridge()
        record,_data=self._service().file_bytes(_text(uid))
        if self._window is None:raise ValueError("The save dialog is not available.")
        path=api._first_path(self._window.create_file_dialog(api.webview.FileDialog.SAVE,directory=api._dialog_dir(),save_filename=record["name"]))
        if not path:return None
        api._remember_dialog_dir(os.path.dirname(path))
        return self._service().file_save_to(_text(uid),path)
    def file_preview(self,uid):return self._service().file_preview(_text(uid))
