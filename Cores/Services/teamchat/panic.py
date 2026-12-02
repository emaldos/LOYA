import time
from Cores.Services.teamchat import audit as _audit
from Cores.Services.teamchat import store as _store
HISTORY_CONFIRM="DELETE CHAT"
def run(chat,options):
    started=time.monotonic()
    counts=chat.stop("panic",audit=False)
    closed_ms=int(counts["closed_ms"] if "closed_ms" in counts else (time.monotonic()-started)*1000)
    chat.identity=None
    result={"closed":True,"closed_ms":closed_ms,"sessions":int(counts.get("sessions",0)),"transfers":int(counts.get("transfers",0)),"identity_forgotten":False,"history_deleted":False,"messages":[]}
    if not _store.encryption_ready():
        result["messages"].append("The database is locked: Team chat stopped, the settings were not changed.")
        _audit.log("teamchat_panic",options=[],sessions=result["sessions"],transfers=result["transfers"])
        return result
    chat.db(_store.put_setting,"enabled","0")
    chosen=[]
    if options.get("forget_identity") is True:
        chat.forget_identity()
        result["identity_forgotten"]=True;chosen.append("forget identity")
    if options.get("delete_history") is True:
        if str(options.get("confirm") or "").strip().upper()==HISTORY_CONFIRM:
            chat.db(_store.delete_history)
            result["history_deleted"]=True;chosen.append("delete history")
        else:result["messages"].append(f"Chat history was kept: type {HISTORY_CONFIRM} to delete it.")
    _audit.log("teamchat_panic",options=chosen,sessions=result["sessions"],transfers=result["transfers"])
    chat.push("status",enabled=False,listening=False,panic=True)
    return result
