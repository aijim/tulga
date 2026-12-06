"""Small host-facing interface for the existing hybrid/event runtime."""
from copy import deepcopy
import uuid
from tulga.runtime.unified.core import TaskRuntime,ActionRegistry
from tulga.runtime.unified.agent import HybridAgent
from tulga.runtime.unified.events import EventManager

class StatefulAgent:
    def __init__(self,planner_factory,registry=None,runtime=None):
        self.planner_factory=planner_factory;self.runtime=runtime or TaskRuntime(registry or ActionRegistry())
        self.planners={root:planner_factory() for root,frame in self.runtime.frames.items() if frame.parent is None and root in self.runtime.agent_state}
        self.manager=EventManager(self.runtime,self.planners)
    def submit_task(self,instruction,constraints=None,task_id=None,budget=30):
        root=self.runtime.create_task(instruction,constraints,task_id=task_id or 'task_'+uuid.uuid4().hex)
        planner=self.planner_factory();self.planners[root]=planner;self.manager.planners[root]=planner
        try:
            HybridAgent(self.runtime,planner,root,budget=budget).plan_task()
            self.manager.state['decisions'].append({'id':'inference_'+uuid.uuid4().hex,'frame':root,'phase':'planning','trace':deepcopy(planner.traces[-1]) if getattr(planner,'traces',None) else None})
        except Exception as exc:
            self.manager.state['failures'].append({'frame':root,'error':f'{type(exc).__name__}: {exc}','phase':'planning','trace':deepcopy(planner.traces[-1]) if getattr(planner,'traces',None) else None})
            raise
        return root
    def receive_event(self,event):return self.manager.receive(event)
    def run_until_idle(self,max_steps=50,now=None):
        if now:self.manager.fire_due(now)
        return self.manager.run(max_steps)
    def inspect(self):
        rt=self.runtime;s=self.manager.state
        usage=[(d.get('trace') or {}).get('usage') or {} for d in s['decisions']]
        token_usage={'input_tokens':sum(u.get('input_tokens') or 0 for u in usage),'output_tokens':sum(u.get('output_tokens') or 0 for u in usage),'records_with_usage':sum(bool(u.get('input_tokens') is not None) for u in usage)}
        return deepcopy({'token_usage':token_usage,'tasks':{k:{'goal':f.goal,'parent':f.parent,'status':f.status,'wait':f.wait,'outputs':f.outputs,'archived_history':f.archived_history} for k,f in rt.frames.items()},'bindings':[b.as_dict() for b in rt.store.find_bindings()],'archived_bindings':[b.as_dict() for b in rt.store._archived.values()],'blocked':s.get('blocked',{}),'subscriptions':s['subscriptions'],'inbox':s['inbox'],'timers':s['timers'],'decisions':s['decisions'],'failures':s['failures'],'state_transitions':rt.events,'budgets':{k:v.get('remaining') for k,v in rt.agent_state.items() if k!='__event_manager__'}})
    def save(self,path):self.runtime.save(path)
    @classmethod
    def restore(cls,path,planner_factory,registry=None):return cls(planner_factory,runtime=TaskRuntime.load(path,registry or ActionRegistry()))
