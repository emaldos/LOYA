from Cores import common_db as _common_db
from Cores.Services import ui_prefs as _ui_prefs
class UiPrefsAPI:
    def get(self,keys=None):return _ui_prefs.read(keys,_common_db.is_locked())
    def set(self,key,value):
        if _common_db.is_locked():raise ValueError(_common_db.LOCKED_MESSAGE)
        return {"key":key,"value":_ui_prefs.write(key,value)}
