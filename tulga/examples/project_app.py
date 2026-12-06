"""Host-operated project reporting using only the TULGA public API.

Authentication, polling, delivery, approval and secure snapshot storage belong to
an integrating application. This class does not create a background service.
"""
from pathlib import Path
from tulga.examples.project_reporting import project_report_workflow
from tulga import TulgaAgent


class ProjectReportingApp:
    def __init__(self,agent,snapshot,task_id):
        self.agent=agent;self.snapshot=Path(snapshot);self.task_id=task_id

    @classmethod
    def start(cls,agent,snapshot,task_id,*,inputs,contacts,approved,budget=20):
        if approved is not True:raise PermissionError('approval required to send contributor requests')
        agent.execute('Collect project progress and write a report',project_report_workflow,
                      inputs=inputs,contacts=contacts,task_id=task_id,budget=budget)
        app=cls(agent,snapshot,task_id);app.agent.save(app.snapshot);return app

    @classmethod
    def restore(cls,snapshot,task_id,model,tools):
        return cls(TulgaAgent.resume(snapshot,model,tools),snapshot,task_id)

    def advance(self,*,max_steps=50,deadline_at=None):
        return self.agent.advance(max_steps=max_steps,deadline_at=deadline_at,snapshot=self.snapshot)

    def status(self):return self.agent.inspect(self.task_id)

    def deliver_observation(self,execution_id,result):
        applied=self.agent.observe(execution_id,result);self.agent.save(self.snapshot);return applied

    def results(self):return self.agent.outputs(self.task_id,include_intermediate=True)

    def approve_and_deliver(self,recipient,send_fn,*,approved):
        """Host performs an approved report delivery; receipt must be saved by host.

        TULGA does not deduplicate this call or reconcile a crash during delivery.
        """
        if approved is not True:raise PermissionError('approval required for report delivery')
        if self.status()['status']!='completed':raise ValueError('report task is not complete')
        reports=[b['value'] for b in self.results() if b['name']=='report']
        if len(reports)!=1 or not isinstance(reports[0],str):raise ValueError('report output unavailable')
        if not isinstance(recipient,str) or not recipient or not callable(send_fn):raise ValueError('authorized recipient and delivery adapter required')
        return send_fn(recipient,reports[0])
