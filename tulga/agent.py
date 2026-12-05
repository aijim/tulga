"""Host-facing API; all authoritative state remains in the existing runtime."""
from copy import deepcopy
import json
from pathlib import Path
from adapters.workplace.event_agent import WorkplaceEventAgent
from runtime.unified.redaction import redact


class TulgaAgent:
    """Explicit reactive, autonomous and configured execution over one controller.

    The backend owns capability-specific authorization; callers must isolate access
    to this object and its snapshots. No additional scheduler or state is created.
    """
    def __init__(self, model, tools, *, artifact_root=None, artifact_threshold=4096, session_headers=None,
                 allowed_people=None, timeout_seconds=120):
        self._model, self._tools = model, tools
        self._session_headers = json.dumps(session_headers or {}) if isinstance(session_headers,dict) or session_headers is None else session_headers
        self._allowed_people = deepcopy(allowed_people)
        self._controller = WorkplaceEventAgent(model, tools, timeout_seconds=timeout_seconds)
        if artifact_root is not None:
            self._controller.runtime.enable_artifacts(artifact_root,threshold=artifact_threshold)

    @classmethod
    def resume(cls, snapshot, model, tools, *, session_headers=None, allowed_people=None):
        instance=cls.__new__(cls)
        instance._model,instance._tools=model,tools
        instance._session_headers=json.dumps(session_headers or {}) if isinstance(session_headers,dict) or session_headers is None else session_headers
        instance._allowed_people=deepcopy(allowed_people)
        instance._controller=WorkplaceEventAgent.restore(snapshot,model,tools)
        return instance

    def submit(self, goal, *, execution_mode='reactive', constraints=None, task_id=None, budget=30, completion_contract=None, inputs=None, conversational=False, semantic_verification=False):
        if not isinstance(goal,str) or not goal.strip():raise ValueError('nonempty goal required')
        if execution_mode=='reactive':
            from runtime.unified.reactive import submit
            with self._controller._mutex:
                return submit(self._controller,goal,task_id=task_id,budget=budget,constraints=constraints,inputs=inputs,session_headers=self._session_headers,allowed_people=self._allowed_people,completion_contract=completion_contract,conversational=conversational,semantic_verification=semantic_verification)
        if execution_mode=='autonomous':
            if conversational or semantic_verification:raise ValueError('conversational and semantic verification options require reactive execution')
            return self._controller.submit_autonomous_task(goal,self._session_headers,task_id=task_id,budget=budget,constraints=constraints,allowed_people=self._allowed_people,completion_contract=completion_contract,initial_bindings=inputs)
        raise ValueError('execution_mode must be reactive or autonomous; use execute for configured procedures')

    def continue_task(self, task_id, message):
        """Add a user observation to an explicitly continuing reactive task."""
        if not isinstance(message,str) or not message.strip():raise ValueError('nonempty message required')
        with self._controller._mutex:
            r=self._controller.runtime;state=r.agent_state.get('__flat_reactive__',{}).get(task_id)
            if not state or not state.get('conversational') or not state.get('awaiting_user') or r.frames[task_id].status!='active':raise ValueError('task is not awaiting a user turn')
            state['history'].append({'user_message':message});state['awaiting_user']=False
            r._event(task_id,'user_observation',{'message':message})

    def execute(self, goal, workflow, *, inputs=None, contacts=None, constraints=None, task_id=None, budget=30, completion_contract=None):
        """Install a validated existing skill plan, or call a host workflow factory.

        A workflow factory takes an inputs mapping and returns a SkillPlan-compatible
        dict. It is trusted host code, not model-generated code.
        """
        if not isinstance(goal,str) or not goal.strip():raise ValueError('nonempty goal required')
        if inputs is not None and not isinstance(inputs,dict):raise ValueError('inputs must be a mapping')
        if callable(workflow):plan=workflow(deepcopy(inputs or {}))
        elif inputs:raise ValueError('inputs require a workflow factory')
        else:plan=deepcopy(workflow)
        c=self._controller
        if contacts:
            return c.submit_skill_plan(goal,plan,contacts,task_id=task_id,budget=budget,constraints=constraints,completion_contract=completion_contract)
        if type(budget) is not int or budget<0:raise ValueError('invalid inference budget')
        with c._mutex:
            checked=c.skill_runner.validate_plan(plan)
            if any(step.skill in ('request_information','collect_information','notify') for step in checked.steps):
                raise ValueError('communication procedures require authorized contacts')
            root=c.skill_runner.install(goal,checked,task_id,constraints=constraints,completion_contract=completion_contract)
            c.skill_runner.state.setdefault('budgets',{})[root]={'remaining':budget,'calls':0}
            return root

    def advance(self, *, max_steps=50, deadline_at=None, snapshot=None):
        return self._controller.run_until_idle(max_steps=max_steps, deadline_at=deadline_at, snapshot_path=snapshot)

    def observe(self, execution_id, result):
        return self._controller.receive_result(execution_id,result)

    def observe_event(self,event):
        """Deliver an existing runtime Event or its validated dictionary form."""
        return self._controller.receive_event(event)

    def inspect(self, task_id):
        r=self._controller.runtime
        with self._controller._mutex:
            root=r.frames[task_id]
            if root.parent is not None:raise ValueError('root task required')
            ids={fid for fid in r.frames if fid==task_id or task_id in r.ancestors(fid)}
            pending=[{'id':p['id'],'frame':p['frame'],'action':p['action'],'status':p['status'],'deadline':p.get('deadline')} for p in self._controller._state()['pending'].values() if p['frame'] in ids]
            flat=r.agent_state.get('__flat_reactive__',{}).get(task_id)
            usage={k:sum((t.get('usage') or {}).get(k) or 0 for t in flat['traces']) for k in ('input_tokens','output_tokens','reasoning_tokens')} if flat else None
            return redact({'id':task_id,'goal':root.goal,'constraints':root.constraints,'status':root.status,'wait':root.wait,'outputs':list(root.outputs),'frames':{fid:r.frames[fid].status for fid in ids},'pending':pending,**({'model_calls':flat['calls'],'remaining_calls':flat['remaining'],'token_usage':usage} if flat else {})})

    def outputs(self,task_id,*,include_intermediate=False):
        r=self._controller.runtime
        with self._controller._mutex:
            frame=r.frames[task_id]
            if frame.parent is not None:raise ValueError('root task required')
            result=[deepcopy(r.retrieve_binding(task_id,bid).as_dict()) for bid in frame.outputs]
            if include_intermediate:
                flat=r.agent_state.get('__flat_reactive__',{}).get(task_id,{})
                for bid in flat.get('outputs',[]):
                    if bid in {b['id'] for b in result}:continue
                    physical=r.store._bindings.get(bid) or r.store._archived.get(bid)
                    if physical is None or physical.scope!=task_id or physical.resolution!='resolved' or physical.validity!='valid':continue
                    b=r.store.get_binding(bid) if bid in r.store._bindings else r.store.archived(bid)
                    result.append(deepcopy(b.as_dict()))
                state=self._controller.skill_runner.state
                steps=state.get('archived_steps',{}).get(task_id,[])+state.get('plans',{}).get(task_id,{}).get('steps',[])
                known={b['id'] for b in result}
                for step in steps:
                    bid=task_id+':'+step['output']
                    if bid in known:continue
                    physical=r.store._bindings.get(bid) or r.store._archived.get(bid)
                    if physical is None or physical.scope!=task_id or physical.resolution!='resolved' or physical.validity!='valid':continue
                    b=r.store.get_binding(bid) if bid in r.store._bindings else r.store.archived(bid)
                    result.append(deepcopy(b.as_dict()));known.add(bid)
            return result

    def artifact(self,task_id,reference):
        """Read a table artifact produced by this task and referenced by its output."""
        def contains(value):
            if isinstance(value,dict):return value.get('artifact_ref')==reference or any(contains(v) for v in value.values())
            if isinstance(value,list):return any(contains(v) for v in value)
            return False
        with self._controller._mutex:
            if not any(contains(b.get('value')) for b in self.outputs(task_id,include_intermediate=True)):
                raise PermissionError('artifact is not referenced by a task output')
            runtime=self._controller.runtime
            if not any(x.get('output_ref')==reference and (x.get('frame')==task_id or task_id in runtime.ancestors(x.get('frame'))) for x in runtime.agent_state.get('__table_processing__',[])):
                raise PermissionError('table artifact was not produced by this task')
            store=runtime.store.artifact_store
            if store is None:raise ValueError('artifact store unavailable')
            return store.get(reference)

    def evidence(self,task_id):
        r=self._controller.runtime
        with self._controller._mutex:
            if r.frames[task_id].parent is not None:raise ValueError('root task required')
            ids={fid for fid in r.frames if fid==task_id or task_id in r.ancestors(fid)}
            return redact({'events':[deepcopy(event) for event in r.events if event.get('frame') in ids],
                           'receipts':[deepcopy(rec) for rec in r.receipts.values() if rec.get('signature',{}).get('frame') in ids],
                           'model_traces':deepcopy(r.agent_state.get('__flat_reactive__',{}).get(task_id,{}).get('traces',[])),
                           'outputs':[{'id':b['id'],'provenance':b.get('provenance',[])} for b in self.outputs(task_id)]})

    def cancel(self,task_id,reason='Cancelled by caller'):
        c=self._controller;r=c.runtime
        with c._mutex:
            if r.frames[task_id].parent is not None:raise ValueError('root task required')
            ids={fid for fid in r.frames if fid==task_id or task_id in r.ancestors(fid)}
            r.cancel_task(task_id,reason)
            for pending in c._state()['pending'].values():
                if pending['frame'] in ids and pending['status'] in ('waiting','event_recorded'):pending['status']='cancelled'
            for sub in c.app.manager.state['subscriptions'].values():
                if sub['frame_id'] in ids and sub['status']=='waiting':sub['status']='cancelled'
            for timer in c.app.manager.state['timers'].values():
                if timer.get('frame_id') in ids and not timer.get('fired'):timer['cancelled']=True

    def save(self,path):
        self._controller.save(Path(path))
