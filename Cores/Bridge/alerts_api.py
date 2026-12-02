from Cores.Services import alerts_service as _alerts
class AlertsAPI:
    def poll(self,focused=True):return _alerts.poll(focused is not False)
    def settings(self):return _alerts.get_settings()
    def save_settings(self,patch):return _alerts.update_settings(patch)
