"""In-process event inbox, deterministic subscriptions and hybrid task scheduler."""
from copy import deepcopy
from dataclasses import asdict,dataclass
from datetime import datetime,timezone
import uuid
from tulga.runtime.unified.agent import HybridAgent

EVENT_TYPES={'user_instruction','message_received','tool_result','timer','task_completion','state_change','execution_failure','user_correction'}
@dataclass
class Event:
    id:str
    type:str
    timestamp:str
    source:str
    payload:dict
    sender:str|None=None
    correlation_id:str|None=None
    task_id:str|None=None
    def __post_init__(self):
        if not self.id or not self.source or self.type not in EVENT_TYPES or not isinstance(self.payload,dict):raise ValueError('invalid event')
        t=datetime.fromisoformat(self.timestamp.replace('Z','+00:00'))
        if t.tzinfo is None:raise ValueError('timestamp must include timezone')

class EventManager:
    def __init__(self,runtime,planners=None,semantic_router=None,frame_hook=None,on_step=None):
        self.runtime=runtime;self.planners=planners or {};self.semantic_router=semantic_router;self.frame_hook=frame_hook;self.on_step=on_step
        self.state=runtime.agent_state.setdefault('__event_manager__',{'inbox':{},'subscriptions':{},'timers':{},'decisions':[],'failures':[]})
        self.state.setdefault('blocked',{})
    def subscribe(self,subscription_id,frame_id,event_type,match=None,intention_binding=None):
        if subscription_id in self.state['subscriptions'] or event_type not in EVENT_TYPES:raise ValueError('invalid subscription')
        if self.runtime.frames[frame_id].status!='active':raise ValueError('frame must be active')
        match=deepcopy(match or {})
        if any(k not in {'sender','correlation_id','task_id','source'} for k in match):raise ValueError('unsupported match field')
        self.state['subscriptions'][subscription_id]={'frame_id':frame_id,'event_type':event_type,'match':match,'status':'waiting','intention_binding':intention_binding}
        self.runtime.suspend_task(frame_id,{'subscription_id':subscription_id})
    def send_and_subscribe(self,frame_id,action,arguments,subscription_id,reply_type='message_received',output_binding=None):
        """Action result must contain a stable message_id; external adapter must deduplicate key."""
        result=self.runtime.execute_action(frame_id,action,arguments,output_binding,idempotency_key=subscription_id)
        if not isinstance(result,dict) or not isinstance(result.get('message_id'),str):raise ValueError('asynchronous action must return message_id')
        self.subscribe(subscription_id,frame_id,reply_type,{'correlation_id':result['message_id']});return result
    def add_timer(self,timer_id,frame_id,due):
        dt=datetime.fromisoformat(due.replace('Z','+00:00'))
        if dt.tzinfo is None or timer_id in self.state['timers']:raise ValueError('invalid timer')
        self.state['timers'][timer_id]={'frame_id':frame_id,'due':due,'fired':False}
    def fire_due(self,now):
        current=datetime.fromisoformat(now.replace('Z','+00:00'))
        if current.tzinfo is None:raise ValueError('timestamp must include timezone')
        for tid,t in self.state['timers'].items():
            if not t['fired'] and not t.get('cancelled') and datetime.fromisoformat(t['due'].replace('Z','+00:00'))<=current:
                self.receive(Event('timer:'+tid,'timer',now,'scheduler',{'timer_id':tid},task_id=t['frame_id']));t['fired']=True
    def receive(self,event):
        e=asdict(event) if isinstance(event,Event) else asdict(Event(**event));inbox=self.state['inbox'];eid=e['id']
        if eid in inbox:
            if inbox[eid]['event']!=e:raise ValueError('event id collision')
            return False
        inbox[eid]={'event':e,'status':'pending','matches':[]};return True
    def route(self,event_id):
        entry=self.state['inbox'][event_id];e=entry['event']
        if entry['status']=='delivered':return entry['matches']
        matches=[(sid,s) for sid,s in self.state['subscriptions'].items() if s['status']=='waiting' and s['event_type']==e['type'] and all(e.get(k)==v for k,v in s['match'].items()) and self.runtime.frames[s['frame_id']].status=='waiting' and not (e['type']=='tool_result' and e.get('task_id') and s['frame_id']!=e['task_id'])]
        if len(matches)>1:entry['status']='ambiguous';entry['matches']=[s[0] for s in matches];return []
        if not matches:
            entry['status']='unmatched';return []
        sid,s=matches[0];observation={'id':e['id'],'subscription_id':sid,'event':deepcopy(e),'intention_binding':s.get('intention_binding')}
        self.runtime.resume_task(s['frame_id'],observation);s['status']='delivered';entry['status']='delivered';entry['matches']=[sid]
        return [s['frame_id']]
    def process_pending(self):
        for eid,entry in list(self.state['inbox'].items()):
            if entry['status'] in ('pending','unmatched','ambiguous'):self.route(eid)
    def unblock(self,frame_id):
        self.state['blocked'].pop(frame_id,None)
    def run(self,max_steps=50,deadline_at=None):
        """Round-robin active frames; waiting and clarification do not spin."""
        deadline=datetime.fromisoformat(deadline_at.replace('Z','+00:00')) if deadline_at is not None else None
        if deadline is not None and deadline.tzinfo is None:raise ValueError('deadline must include timezone')
        def expired():return deadline is not None and datetime.now(timezone.utc)>=deadline
        if expired():return {'steps':0,'blocked':[],'deadline_reached':True}
        self.process_pending();blocked=set();steps=0;failures_by_frame={}
        while steps<max_steps:
            progressed=False
            for root,planner in self.planners.items():
                if expired():return {'steps':steps,'blocked':sorted(blocked),'deadline_reached':True}
                agent=HybridAgent(self.runtime,planner,root)
                if self.runtime.frames[root].status in ('completed','cancelled','blocked'):continue
                agent.schedule();state=agent.state
                if state['plan'] and agent.complete_root_if_ready():progressed=True;continue
                for fid in list(state['task_frames'].values()):
                    if expired():return {'steps':steps,'blocked':sorted(blocked),'deadline_reached':True}
                    if steps>=max_steps:break
                    if fid in blocked or fid in self.state['blocked'] or self.runtime.frames[fid].status!='active':continue
                    try:
                        if self.frame_hook:self.frame_hook(fid)
                        result=agent.select_action(fid)
                        trace=deepcopy(planner.traces[-1]) if getattr(planner,'traces',None) else None
                        self.state['decisions'].append({'id':'inference_'+uuid.uuid4().hex,'frame':fid,'result':deepcopy(result),'trace':trace})
                        frame=self.runtime.frames[fid]
                        if isinstance(result,dict) and 'subscribe' in result:
                            sub=result['subscribe'];sid=f'auto:{fid}:{agent.state["steps"]}'
                            self.subscribe(sid,fid,sub['event_type'],{'correlation_id':sub['correlation_id']},sub['intention_binding'])
                        if frame.status=='waiting':
                            condition=frame.wait or {};event_type=condition.get('event_type')
                            match={k:v for k,v in condition.items() if k in {'sender','correlation_id','task_id','source'}}
                            if event_type in EVENT_TYPES and set(condition)<=set(match)|{'event_type'}:
                                sid=f'auto:{fid}:{agent.state["steps"]}';frame.status='active';self.subscribe(sid,fid,event_type,match)
                        if isinstance(result,dict) and 'clarification' in result:
                            if state.get('require_event_subscription'):
                                sid=f'clarification:{fid}:{state["steps"]}'
                                self.subscribe(sid,fid,'user_correction',{'correlation_id':sid})
                                self.state['decisions'][-1]['clarification_subscription']=sid
                            else:blocked.add(fid)
                    except Exception as exc:
                        error=str(exc);code='OUTPUT_TYPE_MISMATCH' if 'output type incompatible' in error else 'INVALID_DECISION'
                        trace=deepcopy(planner.traces[-1]) if getattr(planner,'traces',None) else None
                        detail={'code':code,'message':error}
                        if code=='OUTPUT_TYPE_MISMATCH':
                            detail['guidance']='The immediate action result has the registered output type; future reply information is a separate binding.'
                            proposal=(trace or {}).get('proposal') or {};action=self.runtime.registry.actions.get(proposal.get('name'))
                            detail['action']=proposal.get('name');detail['expected_type']=action.output_type if action else None
                            try:detail['proposed_type']=self.runtime.retrieve_binding(fid,proposal.get('output_binding')).data_type
                            except (KeyError,PermissionError,TypeError):detail['proposed_type']=None
                        self.state['failures'].append({'frame':fid,'error':f'{type(exc).__name__}: {exc}','validation_error':detail,'trace':trace})
                        self.runtime._event(fid,'validation_error',detail)
                        failures_by_frame[fid]=failures_by_frame.get(fid,0)+1
                        if failures_by_frame[fid]>=3:
                            blocked.add(fid);self.state['blocked'][fid]={'reason':'decision repair exhausted','error':detail}
                    steps+=1;progressed=True
                    if self.on_step:self.on_step()
            if not progressed:break
        return {'steps':steps,'blocked':sorted(blocked),'deadline_reached':expired()}
