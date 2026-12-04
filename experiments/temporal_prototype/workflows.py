"""Temporal owns durable waiting; TULGA activities own task state and interpretation."""
import asyncio
from datetime import timedelta
from temporalio import workflow
from temporalio.common import RetryPolicy

@workflow.defn
class ReplyWait:
    def __init__(self):self.value=None
    @workflow.signal
    def reply(self,event):
        if self.value is None:self.value=event
    @workflow.run
    async def run(self,request):
        try:await workflow.wait_condition(lambda:self.value is not None,timeout=request['timeout_seconds'])
        except asyncio.TimeoutError:return {'kind':'timeout','correlation_id':request['correlation_id']}
        return {'kind':'reply',**self.value}

@workflow.defn
class TULGACollection:
    def __init__(self):self.queue=[];self.pending=[];self.seen={};self.finished=False;self.stage='starting';self.dispatched=[];self.results=[];self.conflicts=[];self.unmatched=[]
    @workflow.signal
    def deliver(self,event):
        prior=self.seen.get(event['id'])
        if prior is not None:
            if prior!=event:self.conflicts.append(event['id'])
            return
        self.seen[event['id']]=event;self.queue.append(event)
    @workflow.query
    def status(self):return {'pending':self.pending,'finished':self.finished,'stage':self.stage,'queued':len(self.queue),'dispatched':self.dispatched,'results':self.results,'conflicts':self.conflicts,'unmatched':self.unmatched}
    @workflow.run
    async def run(self,request):
        timeout=request['timeout_seconds'];recipients=request['recipients']
        if type(timeout) not in (int,float) or not 0<timeout<=86400 or not isinstance(recipients,list) or not 0<len(recipients)<=50 or any(not isinstance(x,str) or not x for x in recipients) or len(set(recipients))!=len(recipients):raise ValueError('invalid prototype request')
        deadline_time=workflow.now()+timedelta(seconds=timeout);deadline=deadline_time.isoformat()
        options={'start_to_close_timeout':timedelta(seconds=30),'retry_policy':RetryPolicy(maximum_attempts=1)}
        state=await workflow.execute_activity('tulga.prototype.start',{'recipients':request['recipients'],'deadline':deadline},**options)
        self.pending=state['pending'];handles={}
        for index,cid in enumerate(self.pending):
            remaining=max(0.001,(deadline_time-workflow.now()).total_seconds())
            handles[cid]=await workflow.start_child_workflow(ReplyWait.run,{'correlation_id':cid,'timeout_seconds':remaining},id=workflow.info().workflow_id+':reply:'+str(index))
        self.stage='waiting'
        while not state['complete']:
            await workflow.wait_condition(lambda:bool(self.queue) or any(h.done() for h in handles.values()))
            while self.queue:
                event=self.queue.pop(0);handle=handles.get(event['correlation_id'])
                if handle is not None and not handle.done():await handle.signal(ReplyWait.reply,event);self.dispatched.append(event['id'])
                else:self.unmatched.append(event['id'])
            for cid,handle in list(handles.items()):
                if not handle.done():continue
                event=await handle;del handles[cid];self.results.append(cid)
                if event['kind']=='reply':event['timestamp']=workflow.now().isoformat()
                state=await workflow.execute_activity('tulga.prototype.deliver',{'snapshot':state['snapshot'],'event':event,'deadline':deadline},**options)
                self.pending=state['pending']
                if state['complete']:break
        for handle in handles.values():handle.cancel()
        self.finished=True;return {'result':state['result'],'snapshot':state['snapshot'],'conflicts':self.conflicts,'unmatched':self.unmatched}
