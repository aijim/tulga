"""Serializable sequential capability continuation; does not change the frozen A1 adapter."""
from copy import deepcopy
from tulga.runtime.unified.skills import SkillExecutor

class CompositeExecution:
    def __init__(self,runtime,planner,validators):
        self.runtime=runtime;self.executor=SkillExecutor(runtime,planner);self.validators=validators
        self.state=runtime.agent_state.setdefault('__composite__',{})
    def start(self,id,frame,steps):
        if id in self.state:raise ValueError('duplicate composite execution')
        if not isinstance(steps,list) or not steps:raise ValueError('steps required')
        for step in steps:
            if step.get('kind') not in ('expression','external'):raise ValueError('unsupported composite step')
            if not isinstance(step.get('output'),str) or not step['output']:raise ValueError('output required')
            if step['kind']=='external' and step.get('name') not in self.validators:raise ValueError('unknown external action')
        self.state[id]={'frame':frame,'steps':deepcopy(steps),'next_step':0,'status':'active','pending':None,'delivered':[]}
    def advance(self,id):
        s=self.state[id];frame=s['frame']
        if s['status']=='waiting':return {'kind':'waiting','id':s['pending']}
        if s['status']=='failed':return {'kind':'failed','error':s.get('error')}
        if s['status']=='completed':return {'kind':'completed','outputs':s.get('outputs',[])}
        while s['next_step']<len(s['steps']):
            step=s['steps'][s['next_step']]
            if step['kind']=='expression':
                value=self.runtime.evaluate_expression(frame,step['expression']);bid=step['output']
                self.runtime.create_binding(frame,{'id':bid,'name':bid,'data_type':'json'});self.runtime.resolve_binding(frame,bid,value,{'operation':'expression'});s['next_step']+=1
            else:
                args=self.runtime._resolve(frame,step['arguments']);request=self.executor.delegate(frame,step['name'],args,self.validators[step['name']]);s['pending']=request['id'];s['status']='waiting';return {'kind':'external_action','request':request}
        s['status']='completed';s['outputs']=[x['output'] for x in s['steps']];return {'kind':'completed','outputs':s['outputs']}
    def finish(self,id,outputs):
        s=self.state[id]
        if s['status']!='completed' or any(x not in s['outputs'] for x in outputs):raise ValueError('composite outputs not ready')
        self.runtime.complete_task(s['frame'],outputs)
    def receive_result(self,id,execution_id,content,error=False):
        s=self.state[id]
        if execution_id in s.get('delivered',[]):
            self.executor.receive_delegated(execution_id,content,error);return False
        if s['status']!='waiting' or s['pending']!=execution_id:raise ValueError('correlation mismatch')
        self.executor.receive_delegated(execution_id,content,error);s.setdefault('delivered',[]).append(execution_id)
        if error:s['status']='failed';s['error']='external action failed';return
        step=s['steps'][s['next_step']];source=execution_id+':result';value=self.runtime.retrieve_binding(s['frame'],source).value
        self.runtime.create_binding(s['frame'],{'id':step['output'],'name':step['output'],'data_type':'json'});self.runtime.resolve_binding(s['frame'],step['output'],value,{'source_binding':source,'execution_id':execution_id})
        s['next_step']+=1;s['pending']=None;s['status']='active'
