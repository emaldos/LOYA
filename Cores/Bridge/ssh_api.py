from Cores.Services import ssh_connections as _ssh
def _text(value,limit=200):return ("" if value is None else str(value)).strip()[:limit]
def _number(value):
    try:return max(0,min(1000,int(value or 0)))
    except (TypeError,ValueError):return 0
class SshAPI:
    def describe(self):return _ssh.describe()
    def list(self):return _ssh.list_connections()
    def get(self,connection_id):return _ssh.get(_text(connection_id,40))
    def save(self,payload):return _ssh.save(payload if isinstance(payload,dict) else {})
    def delete(self,connection_id):return _ssh.delete(_text(connection_id,40))
    def connect(self,connection_id,cols=0,rows=0,emulator=True):return _ssh.connect(_text(connection_id,40),_number(cols),_number(rows),bool(emulator))
    def test(self,connection_id="",payload=None):return _ssh.test(_text(connection_id,40),payload if isinstance(payload,dict) else None)
    def prefill(self,target_id="",host="",project_uid=""):return _ssh.prefill(_text(target_id,120),_text(host,260),_text(project_uid,60))
