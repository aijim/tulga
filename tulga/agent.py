"""Host-facing API; all authoritative state remains in the existing runtime."""
from copy import deepcopy
import json
from pathlib import Path
from runtime.unified.execution_host import ExecutionHost
from runtime.unified.redaction import redact


class TulgaAgent:
    """Explicit reactive, autonomous and configured execution over one controller.

    The backend owns capability-specific authorization; callers must isolate access
    to this object and its snapshots. No additional scheduler or state is created.
    """
    def __init__(self, model, tools, *, artifact_root=None, artifact_threshold=4096, session_headers=None,
                 allowed_people=None, timeout_seconds=120, information_authorization=None,
                 inference_limits=None, inference_record_dir=None, reactive_interface="json",
                 reactive_input_mapper=None, reactive_output_mapper=None, controller_factory=None, enable_collection_primitives=False, control_goal_runner=None):
        from agent.inference_safeguards import GuardedClient
        if reactive_interface not in ("json", "native"):raise ValueError("reactive_interface must be json or native")
        self._reactive_interface = reactive_interface
        model = GuardedClient(model, limits=inference_limits, record_dir=inference_record_dir)
        self._model, self._tools = model, tools
        self._session_headers = json.dumps(session_headers or {}) if isinstance(session_headers,dict) or session_headers is None else session_headers
        self._allowed_people = deepcopy(allowed_people)
        factory=controller_factory or getattr(tools,'tulga_controller_factory',None) or ExecutionHost
        self._controller = factory(model, tools, timeout_seconds=timeout_seconds)
        if type(enable_collection_primitives) is not bool:raise ValueError('enable_collection_primitives must be boolean')
        if enable_collection_primitives:
            from runtime.unified.primitives import install_collection_primitives
            install_collection_primitives(self._controller,goal_runner=control_goal_runner)
        self._controller.reactive_input_mapper = reactive_input_mapper
        self._controller.reactive_output_mapper = reactive_output_mapper
        if information_authorization is not None:
            from runtime.unified.information import InformationResolver
            InformationResolver(self._controller.runtime).workspace_authorization(information_authorization)
        if artifact_root is not None:
            self._controller.runtime.enable_artifacts(artifact_root,threshold=artifact_threshold)

    @classmethod
    def resume(cls, snapshot, model, tools, *, session_headers=None, allowed_people=None, information_authorization=None, inference_limits=None, inference_record_dir=None, reactive_interface="json", reactive_input_mapper=None, reactive_output_mapper=None, controller_factory=None, control_goal_runner=None):
        instance=cls.__new__(cls)
        from agent.inference_safeguards import GuardedClient
        if reactive_interface not in ("json", "native"):raise ValueError("reactive_interface must be json or native")
        instance._reactive_interface=reactive_interface
        model=GuardedClient(model, limits=inference_limits, record_dir=inference_record_dir)
        instance._model,instance._tools=model,tools
        instance._session_headers=json.dumps(session_headers or {}) if isinstance(session_headers,dict) or session_headers is None else session_headers
        instance._allowed_people=deepcopy(allowed_people)
        factory=controller_factory or getattr(tools,'tulga_controller_factory',None) or ExecutionHost
        instance._controller=factory.restore(snapshot,model,tools)
        if instance._controller.runtime.agent_state.get('__collection_primitives_enabled__'):
            from runtime.unified.primitives import install_collection_primitives
            install_collection_primitives(instance._controller,goal_runner=control_goal_runner)
        instance._controller.reactive_input_mapper=reactive_input_mapper
        instance._controller.reactive_output_mapper=reactive_output_mapper
        if information_authorization is not None:
            from runtime.unified.information import InformationResolver
            InformationResolver(instance._controller.runtime).workspace_authorization(information_authorization)
        return instance

    def bind_information(self, task_id, name, data_ref, *, authorization=None):
        """Bind an existing authorized object into an active root task (trusted host)."""
        import re
        if not isinstance(name,str) or not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]{0,63}',name):raise ValueError('invalid local binding name')
        with self._controller._mutex:
            from runtime.unified.information import InformationResolver
            r=self._controller.runtime
            if task_id not in r.frames or r.frames[task_id].parent is not None or r.frames[task_id].status!='active':raise ValueError('active root task required')
            resolver=InformationResolver(r);auth=resolver.workspace_authorization() if authorization is None else authorization;resolver.get_data(data_ref,auth)
            obj=resolver.state['objects'][data_ref];bid=task_id+':'+name
            r.create_binding(task_id,{'id':bid,'name':name,'data_type':obj['data_type'],'visibility':'descendants'})
            resolver.bind_object(task_id,data_ref,bid,auth)
            return bid

    def submit(self, goal, *, execution_mode='reactive', constraints=None, task_id=None, budget=30, completion_contract=None, inputs=None, conversational=False, semantic_verification=False, compact_references=False):
        if not isinstance(goal,str) or not goal.strip():raise ValueError('nonempty goal required')
        if execution_mode=='reactive':
            from runtime.unified.reactive import submit
            with self._controller._mutex:
                return submit(self._controller,goal,task_id=task_id,budget=budget,constraints=constraints,inputs=inputs,application_context={'session_headers':self._session_headers,'allowed_people':self._allowed_people},completion_contract=completion_contract,conversational=conversational,semantic_verification=semantic_verification, interface=self._reactive_interface,compact_references=compact_references)
        if execution_mode=='autonomous':
            if compact_references:raise ValueError('compact references currently require reactive execution')
            if conversational or semantic_verification:raise ValueError('conversational and semantic verification options require reactive execution')
            return self._controller.submit_autonomous_task(goal,task_id=task_id,budget=budget,constraints=constraints,completion_contract=completion_contract,initial_bindings=inputs,application_context={'session_headers':self._session_headers,'allowed_people':self._allowed_people})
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
            if not hasattr(c,'submit_skill_plan'):raise ValueError('contact workflows require an application controller')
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
        """Read an authorized table object referenced by this task's bindings."""
        with self._controller._mutex:
            runtime=self._controller.runtime
            from runtime.unified.information import InformationResolver
            resolver=InformationResolver(runtime)
            for binding in self.outputs(task_id,include_intermediate=True):
                data_ref=binding.get('data_ref');obj=resolver.state['objects'].get(data_ref)
                if obj and reference in (data_ref,obj.get('artifact_ref')):
                    return resolver.get_data(data_ref,runtime.agent_state['__information_workspace_auth__'])
            raise PermissionError('object is not referenced by a task output')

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
