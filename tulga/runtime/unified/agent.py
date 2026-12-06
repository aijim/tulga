"""Validated model-proposal execution and dependency scheduling."""
from copy import deepcopy
import uuid
from tulga.agent.validator import validate_value
from tulga.runtime.unified.planner import TaskPlan, Decision, Interpretation

class HybridAgent:
    def __init__(self,runtime,planner,root_id,budget=30,allowed_actions=None):
        self.runtime=runtime;self.planner=planner;self.root=root_id;self.allowed_actions=set(allowed_actions) if allowed_actions is not None else set(runtime.registry.actions)
        state=runtime.agent_state.setdefault(root_id,{'remaining':budget,'plan':None,'task_frames':{},'steps':0,'context_results':[],'failure':None})
        self.state=state
    def _consume(self):
        if self.state['remaining']<=0:raise RuntimeError('agent execution budget exhausted')
        self.state['remaining']-=1;self.state['steps']+=1
    def context(self,frame_id,purpose, binding_ids=None, observation=None):
        ctx=self.runtime.build_context(frame_id,purpose)
        ctx['parent_goal']=self.runtime.frames[self.runtime.frames[frame_id].parent].goal if self.runtime.frames[frame_id].parent else None
        ctx['available_actions']=[a for a in ctx['available_actions'] if a['name'] in self.allowed_actions]
        if binding_ids is None and frame_id!=self.root:
            frame=self.runtime.frames[frame_id]
            binding_ids=set(frame.inputs+frame.outputs)|{b.id for b in self.runtime.find_bindings(frame_id) if b.scope==frame_id}
        if binding_ids is not None:ctx['bindings']=[b for b in ctx['bindings'] if b['id'] in binding_ids]
        ctx['unresolved_bindings']=[{'id':b.id,'name':b.name,'type':b.data_type} for b in self.runtime.find_bindings(frame_id) if b.resolution=='unresolved' and b.validity=='valid']
        ctx['active_history']=ctx['active_history'][-8:]
        observation_ids=[e.get('data',{}).get('observation_id') for e in ctx['active_history'] if e.get('data',{}).get('observation_id')]
        ctx['recent_observations']=[self.runtime.retrieve_observation(oid) for oid in list(dict.fromkeys(observation_ids))[-2:] if oid in self.runtime.observations]
        if observation is not None:ctx['observation']=deepcopy(observation)
        if purpose=='task_decomposition':ctx.pop('active_history',None);ctx.pop('unresolved_bindings',None);ctx.pop('recent_observations',None)
        if purpose=='observation_interpretation':ctx['available_actions']=[]
        ctx['retrieved_context']=deepcopy(self.state['context_results'][-2:])
        if self.state['plan']:
            tid=next((task_id for task_id,fid in self.state['task_frames'].items() if fid==frame_id),None)
            spec=next((t for t in self.state['plan']['tasks'] if t['id']==tid),None)
            if spec:ctx['task_contract']={'information_requirements':spec['information_requirements'],'completion_conditions':spec['completion_conditions'],'depends_on':spec['depends_on']}
        return ctx
    def validate_plan(self,plan):
        plan=TaskPlan.model_validate(plan) if isinstance(plan,dict) else plan
        tasks=plan.tasks;ids=[t.id for t in tasks]
        if len(set(ids))!=len(ids):raise ValueError('duplicate task IDs')
        producers={};output_ids=[]
        for t in tasks:
            if len(set(t.depends_on))!=len(t.depends_on) or t.id in t.depends_on or any(d not in ids for d in t.depends_on):raise ValueError('invalid dependency')
            for out in t.outputs:
                validate_value(out.data_type, [] if out.data_type.lower().startswith('list') else {'str':'','string':'','int':0,'integer':0,'float':0,'number':0,'bool':False,'boolean':False,'dict':{},'object':{},'json':None,'any':None}.get(out.data_type.lower()))
                if out.id in producers:raise ValueError('duplicate output binding')
                if out.id in self.runtime.store._bindings or out.id in self.runtime.store._archived:
                    current=self.state['task_frames'].get(t.id)
                    prior=next((x for x in (self.state.get('plan') or {}).get('tasks',[]) if x['id']==t.id),None)
                    if not current or not prior or out.id not in [x['id'] for x in prior['outputs']]:raise ValueError('output binding already exists')
                producers[out.id]=t.id;output_ids.append(out.id)
        deps={t.id:set(t.depends_on) for t in tasks}
        cache={}
        def closure(node,seen):
            if node in seen:raise ValueError('cyclic dependencies')
            if node in cache:return cache[node]
            result=set()
            for d in deps[node]:result.add(d);result.update(closure(d,seen|{node}))
            cache[node]=result;return result
        for t in tasks:
            inherited=closure(t.id,set())
            for bid in t.inputs:
                if bid in producers:
                    if producers[bid] not in inherited:raise ValueError('input producer is not a dependency')
                else:
                    b=self.runtime.retrieve_binding(self.root,bid)
                    if b.resolution!='resolved' or b.validity!='valid' or b.visibility not in ('descendants','global'):raise ValueError('initial input not available to child')
        if any(x not in output_ids for x in plan.final_outputs):raise ValueError('final output has no producer')
        return plan
    def install_plan(self,plan):
        plan=self.validate_plan(plan)
        if self.state['plan'] is not None:raise ValueError('use revise_plan for an existing plan')
        self.state['plan']=plan.model_dump(mode='json');self.runtime._event(self.root,'plan_installed',{'task_ids':[t.id for t in plan.tasks]});return self.schedule()
    def plan_task(self):
        self._consume();return self.install_plan(self.planner.plan_task(self.context(self.root,'task_decomposition')))
    def revise_plan(self,plan):
        plan=self.validate_plan(plan)
        # Existing started tasks are immutable; remaining unstarted tasks can be replaced.
        old={t['id']:t for t in (self.state['plan'] or {}).get('tasks',[])}
        new={t.id:t.model_dump(mode='json') for t in plan.tasks}
        for tid in self.state['task_frames']:
            if tid not in new or new[tid]!=old.get(tid):raise ValueError('cannot rewrite an already started task')
        self.state['plan']=plan.model_dump(mode='json');self.runtime._event(self.root,'plan_revised',{'task_ids':list(new)});return self.schedule()
    def schedule(self):
        if not self.state['plan']:return []
        created=[];tasks=self.state['plan']['tasks'];frames=self.state['task_frames']
        for t in tasks:
            if t['id'] in frames:continue
            if not all(d in frames and self.runtime.frames[frames[d]].status=='completed' for d in t['depends_on']):continue
            fid=self.root+'__'+t['id'];self.runtime.create_subtask(self.root,t['goal'],inputs=t['inputs'],outputs=[o['id'] for o in t['outputs']],task_id=fid)
            try:
                for out in t['outputs']:self.runtime.create_binding(fid,{**out,'visibility':'descendants'})
            except Exception:
                self.runtime.cancel_task(fid,'invalid output definition');raise
            frames[t['id']]=fid;created.append(fid)
        return created
    def interpret_observation(self,frame_id,observation_id,binding_ids=None):
        if not self._observation_visible(frame_id,observation_id):raise PermissionError('observation not associated with frame')
        observation=self.runtime.retrieve_observation(observation_id);self._consume()
        return self.planner.interpret_observation(observation,self.context(frame_id,'observation_interpretation',binding_ids))
    def apply_interpretation(self,frame_id,observation_id,proposal):
        proposal=Interpretation.model_validate(proposal) if isinstance(proposal,dict) else proposal
        if not self._observation_visible(frame_id,observation_id):raise PermissionError('observation not associated with frame')
        if proposal.status!='resolved' and proposal.binding_updates:raise ValueError('unresolved interpretation cannot update bindings')
        seen=set();checked=[]
        for u in proposal.binding_updates:
            b=self.runtime.retrieve_binding(frame_id,u.binding_id)
            if b.id in seen or b.scope!=frame_id or b.validity!='valid':raise ValueError('invalid interpretation target')
            if u.operation=='resolve' and b.resolution!='unresolved':raise ValueError('binding already resolved')
            if u.operation=='update' and (b.resolution!='resolved' or (u.expected_version is not None and u.expected_version!=b.version)):raise ValueError('binding version mismatch')
            validate_value(b.data_type,u.value);seen.add(b.id);checked.append(u)
        evidence={'observation_id':observation_id,'source':'model interpretation'}
        for u in checked:
            if u.operation=='resolve':self.runtime.resolve_binding(frame_id,u.binding_id,u.value,evidence)
            else:self.runtime.update_binding(frame_id,u.binding_id,u.value,evidence,u.expected_version)
        if proposal.relevant_facts:self.runtime._event(frame_id,'unverified_information',{'observation_id':observation_id,'candidates':proposal.relevant_facts})
        return {'updated':[u.binding_id for u in checked],'status':proposal.status,'clarification':proposal.clarification}
    def select_action(self,frame_id,binding_ids=None):
        self._consume();decision=None
        try:
            decision=self.planner.select_action(self.context(frame_id,'action_selection',binding_ids))
            return self.execute_decision(frame_id,decision,charge=False)
        except (KeyError,ValueError,TypeError,PermissionError,RuntimeError) as exc:
            error=f'{type(exc).__name__}: {exc}'
            if decision is None and getattr(self.planner,'traces',None):error=self.planner.traces[-1].get('validation_error',error)
            self.runtime._event(frame_id,'decision_rejected',{'kind':decision.kind if decision else 'invalid_proposal','error':error})
            raise
    def execute_decision(self,frame_id,decision,charge=True):
        if charge:self._consume()
        d=Decision.model_validate(decision) if isinstance(decision,dict) else decision
        if frame_id!=self.root and frame_id not in self.state['task_frames'].values():raise PermissionError('frame not owned by plan')
        rt=self.runtime;kind=d.kind
        if kind=='execute_action':
            if d.name not in self.allowed_actions:raise ValueError('action unavailable')
            action=rt.registry.actions[d.name]
            if action.async_requires_intention and not d.intention_binding:raise ValueError('asynchronous action requires a future information binding')
            if d.output_binding and d.bind_result_as:raise ValueError('choose either an existing output binding or an automatically created result')
            if d.intention_binding:
                b=rt.retrieve_binding(frame_id,d.intention_binding)
                if b.scope!=frame_id or b.resolution!='unresolved' or b.validity!='valid':raise ValueError('future information binding must be unresolved and local')
                from tulga.runtime.unified.events import EVENT_TYPES
                if action.reply_event_type not in EVENT_TYPES:raise ValueError('action does not declare a supported future reply')
                if action.output_type not in ('dict','object','json','any'):raise ValueError('async action must return a correlation-bearing object')
                if d.output_binding==d.intention_binding:raise ValueError('immediate action output must differ from future information')
            rt.check_preconditions(frame_id,d.name,d.arguments)
            bid=d.output_binding
            if d.bind_result_as:
                bid='action_result_'+uuid.uuid4().hex
                rt.create_binding(frame_id,{'id':bid,'name':d.bind_result_as,'data_type':action.shared_value_type or action.output_type})
            elif bid is None and action.kind=='external':
                bid='action_result_'+uuid.uuid4().hex
                rt.create_binding(frame_id,{'id':bid,'name':'Result of '+d.name,'data_type':action.shared_value_type or action.output_type})
            result=rt.execute_action(frame_id,d.name,d.arguments,bid,idempotency_key=f'{self.root}:step:{self.state["steps"]}')
            if d.intention_binding:
                if not isinstance(result,dict) or not isinstance(result.get(action.reply_id_field),str):raise ValueError('async action response lacks correlation id')
                return {'action_result':result,'result_binding':bid,'subscribe':{'event_type':action.reply_event_type,'correlation_id':result[action.reply_id_field],'intention_binding':d.intention_binding}}
            return result
        if kind=='create_subtask':
            if frame_id!=self.root or not self.state['plan']:raise ValueError('subtasks can only extend an installed root plan')
            updated=deepcopy(self.state['plan']);updated['tasks'].append(d.task.model_dump(mode='json'))
            return self.revise_plan(updated)
        if kind=='create_binding':
            if set(d.binding)-{'id','name','data_type','meaning','visibility'}:raise ValueError('invalid binding proposal')
            if d.binding.get('visibility','local') not in ('local','descendants'):raise ValueError('binding visibility not allowed')
            return rt.create_binding(frame_id,d.binding).as_dict()
        if kind=='resolve_binding':
            observation=rt.retrieve_observation(d.observation_id)
            if not self._observation_visible(frame_id,d.observation_id):raise PermissionError('observation not associated with frame')
            # A stored observation is necessary evidence; semantic correctness is not automatically proven.
            return rt.resolve_binding(frame_id,d.binding_id,d.value,{'observation_id':observation['id'],'source':'model proposal'}).as_dict()
        if kind=='suspend_task':
            if self.state.get('require_event_subscription'):
                from tulga.runtime.unified.events import EVENT_TYPES
                condition=d.condition
                if not isinstance(condition,dict) or condition.get('event_type') not in EVENT_TYPES or set(condition)-{'event_type','sender','correlation_id','task_id','source'}:raise ValueError('waiting requires an event_type and supported correlation fields')
                if condition['event_type']=='tool_result':
                    eid=condition.get('correlation_id');pending=rt.agent_state.get('__execution_host__',rt.agent_state.get('__workplace_events__',{})).get('pending',{}).get(eid)
                    if not pending or pending.get('frame')!=frame_id or pending.get('status')!='waiting':raise ValueError('tool-result wait requires a matching pending action in this frame')
            rt.suspend_task(frame_id,d.condition);return {'status':'waiting'}
        if kind=='complete_task':rt.complete_task(frame_id,d.outputs);self.schedule();return {'status':'completed'}
        if kind=='request_context':
            if d.observation_id:
                if not self._observation_visible(frame_id,d.observation_id):raise PermissionError('observation not associated with frame')
                value=rt.retrieve_observation(d.observation_id)
            else:value=rt.retrieve_archived_history(frame_id,d.archive_frame_id) if d.archive_frame_id else rt.retrieve_archived_binding(frame_id,d.archived_binding_id).as_dict()
            self.state['context_results'].append({'request':d.model_dump(exclude_none=True),'value':value});return value
        if kind=='request_clarification':rt._event(frame_id,'clarification_requested',{'question':d.question});return {'clarification':d.question}
        if kind=='fail_task':rt.cancel_task(frame_id,d.reason);self.state['failure']={'frame':frame_id,'reason':d.reason};return {'status':'failed'}
        if kind=='replan':return self.revise_plan(d.plan)
        raise ValueError('unsupported decision')
    def _observation_visible(self,frame_id,observation_id):
        frames=[frame_id]+self.runtime.ancestors(frame_id)
        for fid in frames:
            for event in self.runtime.frames[fid].history:
                if event.get('data',{}).get('observation_id')==observation_id:return True
        return False
    def run_ready(self,max_steps=20):
        out=[]
        for _ in range(max_steps):
            self.schedule();frames=self.state['task_frames'];tasks=(self.state['plan'] or {}).get('tasks',[])
            active=[frames[t['id']] for t in tasks if t['id'] in frames and self.runtime.frames[frames[t['id']]].status=='active']
            if not active:break
            result=self.select_action(active[0]);out.append(result)
            if isinstance(result,dict) and ('clarification' in result or result.get('status')=='failed'):break
        return out
    def complete_root_if_ready(self):
        p=self.state['plan'];frames=self.state['task_frames']
        if not p or not all(t['id'] in frames and self.runtime.frames[frames[t['id']]].status=='completed' for t in p['tasks']):return False
        self.runtime.complete_task(self.root,p['final_outputs']);return True
