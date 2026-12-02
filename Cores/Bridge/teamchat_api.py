import os
from Cores.Services.teamchat import service as _service
def _bridge():
    from Cores.Bridge import api as _api
    return _api
def _dict(value):return value if isinstance(value,dict) else {}
def _list(value):return value if isinstance(value,list) else []
def _text(value):return str(value if value is not None else "").strip()
class TeamChatAPI:
    def __init__(self,chat=None):
        self._window=None
        self._chat=chat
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
    def disable(self):return self._service().disable()
    def panic(self,options=None):return self._service().panic(_dict(options))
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
