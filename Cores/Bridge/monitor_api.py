from Cores.Services import monitor_feed as _feed
class MonitorAPI:
    def feed(self,project_id=None,filters=None):return _feed.feed(project_id,filters if isinstance(filters,dict) else None)
    def summary(self,project_id=None,days=_feed.SUMMARY_DAYS):return _feed.summary(project_id,days)
    def meta(self):return _feed.meta()
