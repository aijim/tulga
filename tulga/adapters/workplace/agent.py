"""Adapt the frozen A3.1 planner to workplace capabilities and runtime lifecycle."""
import json
from datetime import datetime,timezone,timedelta
from copy import deepcopy
from tulga.runtime.unified.events import EventManager,Event
from pydantic import ConfigDict, create_model
from tau2.data_model.message import UserMessage,ToolMessage
from tulga.adapters.tau2.adaptive_agent import AdaptiveTauAgent
from tulga.adapters.workplace.broker import WorkplaceBroker
from tulga.adapters.workplace.decision_client import DecisionClient
from tulga.runtime.unified import TaskRuntime

class Capability:
    def __init__(self, spec):
        self.name=spec['name']
        fields={k:(str,...) for k in spec['inputs']}
        self.params=create_model(self.name+'_parameters',__config__=ConfigDict(extra='forbid'),**fields)
        self.openai_schema={'type':'function','function':{'name':self.name,'description':spec['description'],'parameters':self.params.model_json_schema()}}

class WorkplaceAgent:
    def __init__(self,client,backend,instruction,policy=None,completion_contract=None,wait_timeout_seconds=120,semantic_verifier=None,require_semantic=False,agent_class=AdaptiveTauAgent):
        if wait_timeout_seconds is not None and (type(wait_timeout_seconds) not in (int,float) or not 0<=wait_timeout_seconds<=86400):raise ValueError('invalid wait timeout')
        self.backend=backend;self.instruction=instruction;self.policy=policy;self.completion_contract=completion_contract;self.wait_timeout_seconds=wait_timeout_seconds;self.semantic_verifier=semantic_verifier;self.require_semantic=require_semantic
        capabilities=backend.list_capabilities();self.decision_client=DecisionClient(client,[c['name'] for c in capabilities])
        self.agent=agent_class([Capability(c) for c in capabilities],
            policy or 'Use only available workplace capabilities; do not access benchmark evaluator or private grading files.',self.decision_client)
        self.state=self.agent.get_init_state();self.state.runtime.frames['tau'].goal=instruction
        self.broker=WorkplaceBroker(self.state.runtime,backend)
        self.next_message=UserMessage(role='user',content=instruction);self.events=[];self.steps_used=0;self.step_budget=100

    def _complete(self,response_text):
        """Require declared structural evidence; a final response is only a proposal."""
        r=self.state.runtime; contract=self.completion_contract
        if not isinstance(contract,dict) or 'required_actions' not in contract or set(contract)-{'required_actions','evidence_bindings'} or not isinstance(contract['required_actions'],list) or not isinstance(contract.get('evidence_bindings',[]),list) or len(contract.get('evidence_bindings',[]))>10 or any(not isinstance(x,str) for x in contract.get('evidence_bindings',[])):
            raise ValueError('a declared completion contract is required')
        frame=self.state.active_frame
        if frame is None or r.frames[frame].status!='active':raise ValueError('active frame required')
        if any(f.parent==frame and f.status not in ('completed','cancelled') for f in r.frames.values()):raise ValueError('active child tasks remain')
        if any(f.parent=='tau' and f.id!=frame and f.status not in ('completed','cancelled') for f in r.frames.values()):raise ValueError('other active frames remain')
        selected=[]
        pending=r.agent_state.get('__skills__',{}).get('pending',{})
        for spec in contract['required_actions']:
            if not isinstance(spec,dict) or not {'action','arguments'} <= set(spec) or set(spec)-{'action','arguments','result_fields'} or not isinstance(spec['arguments'],dict) or not isinstance(spec.get('result_fields',{}),dict):raise ValueError('invalid completion requirement')
            matches=[]
            for p in pending.values():
                if p.get('action')!=spec['action'] or p.get('status')!='completed':continue
                if any(p.get('arguments',{}).get(k)!=v for k,v in spec['arguments'].items()):continue
                try:b=r.retrieve_binding(frame,p['binding'])
                except (KeyError,PermissionError):continue
                if b.validity=='valid' and b.resolution=='resolved' and b.scope in (frame,'tau') and all(isinstance(b.value,dict) and k in b.value and type(b.value[k]) is type(v) and b.value[k]==v for k,v in spec.get('result_fields',{}).items()):matches.append(b)
            if not matches:raise ValueError('required action output missing: '+str(spec['action']))
            bid=matches[-1].id
            if bid not in selected:selected.append(bid)
        local=[bid for bid in selected if r.store.get_binding(bid).scope==frame]
        f=r.frames[frame];root=r.frames['tau']
        if root.status!='active':raise ValueError('root task is not active')
        if f.outputs and set(f.outputs)!=set(local):raise ValueError('frame output contract mismatch')
        if root.outputs and set(root.outputs)!=set(selected):raise ValueError('root output contract mismatch')
        assessment={'status':'not_assessed'}
        if self.semantic_verifier is None and self.require_semantic:raise ValueError('semantic verification required but unavailable')
        if self.semantic_verifier is not None:
            evidence=[]
            for bid in contract.get('evidence_bindings',[]):
                b=r.retrieve_binding(frame,bid)
                if b.validity!='valid' or b.resolution!='resolved':raise ValueError('semantic evidence unavailable')
                evidence.append({'id':bid,'value':deepcopy(b.value),'source':deepcopy(b.provenance)})
            output_evidence=[]
            for bid in selected:
                b=r.store.get_binding(bid);p=next((v for v in pending.values() if v.get('binding')==bid),{})
                output_evidence.append({'id':bid,'value':deepcopy(b.value),'action':p.get('action'),'arguments':deepcopy(p.get('arguments',{}))})
            context={'goal':root.goal,'constraints':deepcopy(root.constraints),'response':response_text,'output_evidence':output_evidence,'relevant_evidence':evidence}
            if getattr(self.semantic_verifier,'uses_model',False):
                if self.steps_used>=self.step_budget:raise ValueError('semantic verification budget exhausted')
                self.steps_used+=1
            try:assessment=self.semantic_verifier.verify(context)
            except Exception as exc:raise ValueError('semantic verification failed: '+str(exc)) from exc
            finally:
                if hasattr(self.semantic_verifier,'traces'):r.agent_state['__semantic_verifier_traces__']=deepcopy(self.semantic_verifier.traces)
            if not isinstance(assessment,dict) or assessment.get('status') not in ('supported','uncertain','rejected'):raise ValueError('invalid semantic assessment')
            r.agent_state.setdefault('__semantic_assessments__',[]).append(deepcopy(assessment))
            if assessment['status']!='supported':raise ValueError('semantic completion not supported')
        local_history=self.state.local_messages[frame]
        for bid in local:r.store._bindings[bid].visibility='descendants'
        r.complete_task(frame,local);self.state.archived_messages[frame]=local_history;self.state.local_messages[frame]=[]
        self.agent.lifecycle.append({'event':'completed','frame':frame,'outputs':local,'source':'workplace_completion'})
        self.state.active_frame=None;self.state.a3_memory['active_frame']=None
        r.complete_task('tau',selected)
        return selected,assessment

    def advance(self):
        if self.next_message is None:raise ValueError('agent is waiting or already stopped')
        if self.steps_used>=self.step_budget:return {'status':'blocked','reason':'execution budget exhausted'}
        self.steps_used+=1
        previous_errors=len(self.agent.errors)
        message,self.state=self.agent.generate_next_message(self.next_message,self.state)
        self.events.append(message.model_dump(mode='json',exclude_none=True))
        if not message.tool_calls:
            self.next_message=None
            if len(self.agent.errors)>previous_errors:return {'status':'blocked','reason':'planner or runtime error','text':message.content}
            try:outputs,assessment=self._complete(message.content)
            except (ValueError,KeyError,PermissionError) as exc:return {'status':'blocked','reason':str(exc),'text':message.content}
            return {'status':'completed','text':message.content,'outputs':outputs,'semantic_completion':assessment['status']}
        if len(message.tool_calls)!=1:raise ValueError('expected one delegated action')
        call=message.tool_calls[0]
        pending=self.state.runtime.agent_state['__skills__']['pending'].get(call.id)
        if not pending or pending['status']!='waiting':raise ValueError('missing delegated action')
        # A timed-out request has already been sent. Require a different
        # continuation rather than silently sending the identical request again.
        prior=self.state.runtime.agent_state['__skills__']['pending']
        duplicate=any(eid!=call.id and item.get('status')=='timed_out' and item.get('frame')==pending['frame'] and item.get('action')==call.name and item.get('arguments')==pending['arguments'] for eid,item in prior.items())
        if duplicate:
            self.receive_result(call.id,{'status':'failed','error':'Identical request already timed out; choose an alternative source, clarification, or a partial result.'})
            return {'status':'running','execution_id':call.id}
        try: result=self.backend.execute(call.name,call.arguments,call.id)
        except Exception as exc: result={'status':'failed','error':f'{type(exc).__name__}: {exc}'}
        if result.get('status')=='waiting':
            pending['continuation']=result.get('continuation',{})
            if self.wait_timeout_seconds is not None:
                timer='workplace:'+call.id;due=(datetime.now(timezone.utc)+timedelta(seconds=self.wait_timeout_seconds)).isoformat()
                EventManager(self.state.runtime).add_timer(timer,pending['frame'],due);pending['timeout_timer']=timer
            self.next_message=None
            return {'status':'waiting','execution_id':call.id}
        self.receive_result(call.id,result)
        return {'status':'running','execution_id':call.id}

    def run_until_idle(self, snapshot_path=None):
        if self.next_message is None and hasattr(self.backend,'poll_pending'):
            pending=self.state.runtime.agent_state.get('__skills__',{}).get('pending',{})
            for eid,item in pending.items():
                if item.get('status')!='waiting':continue
                try:outcome=self.backend.poll_pending(eid,item)
                except Exception as exc:outcome={'status':'failed','error':f'{type(exc).__name__}: {exc}'}
                if outcome.get('status')!='waiting':
                    self.receive_result(eid,outcome);break
                timer=item.get('timeout_timer')
                if timer:
                    manager=EventManager(self.state.runtime);now=datetime.now(timezone.utc).isoformat();manager.fire_due(now)
                    if manager.state['timers'][timer]['fired']:
                        frame=item['frame'];content=json.dumps({'type':'timeout','message':'No reply arrived before the deadline. Inspect available evidence and consider alternatives, clarification or a partial result if allowed.'})
                        self.state.runtime.resume_task(frame,{'id':'timeout:'+eid,'execution_id':eid,'type':'timeout'})
                        self.state.runtime.invalidate_binding(frame,item['binding'],'reply timeout')
                        item.update(status='timed_out',content=content,error=True)
                        manager.state['inbox']['timer:'+timer]['status']='delivered'
                        self.next_message=ToolMessage(id=eid,role='tool',content=content,error=True);break
            if self.next_message is not None and snapshot_path:self.save(snapshot_path)
        while self.next_message is not None:
            outcome=self.advance()
            if snapshot_path:self.save(snapshot_path)
            if outcome['status']!='running':return outcome
        if self.state.runtime.frames['tau'].status=='completed':return {'status':'completed'}
        pending=self.state.runtime.agent_state.get('__skills__',{}).get('pending',{})
        return {'status':'waiting' if any(x.get('status')=='waiting' for x in pending.values()) else 'blocked'}

    def receive_result(self,execution_id,result):
        if result.get('status') not in ('completed','failed'):raise ValueError('invalid result status')
        item=self.state.runtime.agent_state.get('__skills__',{}).get('pending',{}).get(execution_id)
        if item and item.get('status')=='timed_out':
            self.state.runtime.receive_observation({'id':'late:'+execution_id,'execution_id':execution_id,'result':deepcopy(result)})
            return False
        if not self.broker.deliver(execution_id,result):return False
        if item and item.get('timeout_timer'):
            timer=EventManager(self.state.runtime).state['timers'][item['timeout_timer']];timer['fired']=True;timer['cancelled']=True
        content=json.dumps(result.get('value') if result['status']=='completed' else result.get('error'),ensure_ascii=False,sort_keys=True)
        self.next_message=ToolMessage(id=execution_id,role='tool',content=content,error=result['status']=='failed')
        return True

    def receive_event(self,event):
        # An external producer supplies only the execution correlation and result.
        if not isinstance(event,dict) or event.get('type')!='action_result' or not isinstance(event.get('execution_id'),str):raise ValueError('invalid action result event')
        return self.receive_result(event['execution_id'],event.get('result') or {})

    def save(self,path):
        r=self.state.runtime
        r.agent_state['__workplace_driver__']={'instruction':self.instruction,'policy':self.policy,'completion_contract':self.completion_contract,'next_message':self.next_message.model_dump(mode='json',exclude_none=True) if self.next_message else None,'events':self.events,'calls':self.agent.calls,'errors':self.agent.errors,'lifecycle':self.agent.lifecycle,'skills':self.agent.skills,'queued_action':self.agent.queued_action,'next_goal':self.agent.next_goal,'last_decision':self.agent.last_decision,'steps_used':self.steps_used,'step_budget':self.step_budget,'backend_state':self.backend.snapshot_state() if hasattr(self.backend,'snapshot_state') else None,'normalizations':self.decision_client.normalizations,'wait_timeout_seconds':self.wait_timeout_seconds,'require_semantic':self.require_semantic}
        r.save(path)

    @classmethod
    def restore(cls,path,client,backend,semantic_verifier=None):
        template=cls(client,backend,'restoring')
        runtime=TaskRuntime.load(path,registry=template.state.runtime.registry)
        d=runtime.agent_state['__workplace_driver__'];template.instruction=d['instruction'];template.policy=d['policy'];template.completion_contract=d['completion_contract'];template.agent.domain_policy=d['policy'] or 'Use only available workplace capabilities; do not access benchmark evaluator or private grading files.'
        template.state=template.agent.attach_runtime(runtime);template.broker=WorkplaceBroker(runtime,backend);template.events=d['events'];
        if d.get('backend_state') is not None:backend.restore_state(d['backend_state'])
        template.steps_used=d.get('steps_used',0);template.step_budget=d.get('step_budget',100);template.decision_client.normalizations=d.get('normalizations',[]);template.wait_timeout_seconds=d.get('wait_timeout_seconds');template.require_semantic=d.get('require_semantic',False);template.semantic_verifier=semantic_verifier
        for k in ('calls','errors','lifecycle','skills','queued_action','next_goal','last_decision'):setattr(template.agent,k,d[k])
        message=d['next_message'];template.next_message=(ToolMessage if message and message['role']=='tool' else UserMessage).model_validate(message) if message else None
        return template
