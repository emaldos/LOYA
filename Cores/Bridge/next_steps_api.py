from Cores.Services import next_steps as _next_steps
class NextStepsAPI:
    def for_target(self,target_id):return _next_steps.for_target(target_id)
    def ai_status(self):return _next_steps.ai_status()
    def ai_preview(self,target_id):return _next_steps.ai_preview(target_id)
    def ai_run(self,target_id,digest=""):return _next_steps.ai_run(target_id,digest)
