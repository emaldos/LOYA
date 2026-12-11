from Cores.Services import notify_channels as _channels
def _dict(value):return value if isinstance(value,dict) else {}
class NotifyChannelsAPI:
    def list(self):return _channels.list_channels()
    def get(self,channel_id):return _channels.get(channel_id)
    def save(self,payload):return _channels.save(_dict(payload))
    def enable(self,channel_id,on=True):return _channels.enable(channel_id,on is True)
    def delete(self,channel_id):return _channels.delete(channel_id)
    def send_test(self,channel_id):return _channels.send_test(channel_id)
