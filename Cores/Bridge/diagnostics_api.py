from Cores import diagnostics as _diagnostics
class DiagnosticsAPI:
    def __init__(self):
        self._window=None
    def bind(self,window):self._window=window
    def summary(self):return _diagnostics.summary()
    def copy_text(self):return _diagnostics.report_text()
    def open_logs(self):return _diagnostics.open_logs()
    def dismiss_notice(self):return _diagnostics.dismiss_notice()
