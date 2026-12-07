"""Synchronous, structured control over registered actions and scoped tasks.

The goal runner is trusted host code. It receives a frame, a goal and explicit
inputs, and must return the declared output mapping synchronously.
"""
from copy import deepcopy
import uuid
from runtime.execution_binding.references import project_path, resolve_reference
from runtime.unified.core import ScopedStore


class ControlExecutor:
    def __init__(self, runtime, goal_runner=None, *, allowed_actions=None, before_action=None,
                 max_actions=None, max_iterations=None, max_depth=None):
        self.runtime = runtime
        self.goal_runner = goal_runner
        self.allowed_actions = None if allowed_actions is None else set(allowed_actions)
        self.before_action = before_action
        self.max_actions, self.max_iterations, self.max_depth = max_actions, max_iterations, max_depth
        self.action_count = 0;self.frame_count = 0

    def execute(self, parent, capability, inputs=None):
        """Execute a capability in a child frame; return its exported binding ID.

        References are {"$input": name} or {"$step": id}. They address only
        explicit inputs and earlier sequence results, not arbitrary Python.
        """
        if (not isinstance(inputs, dict) and inputs is not None) or (inputs is not None and any(not isinstance(k, str) or not k for k in inputs)):
            raise ValueError('inputs must be a mapping')
        self.action_count = 0;self.frame_count = 0
        self._validate(capability)
        self._check_reserved(capability, inputs or {})
        if self.runtime.frames[parent].status != 'active':
            raise ValueError('active parent required')
        return self._run(parent, capability, deepcopy(inputs or {}), self._has_carry(capability))

    def _has_carry(self, spec):
        if spec['control'] == 'foreach':
            return 'carry' in spec or self._has_carry(spec['body'])
        if spec['control'] == 'sequence':
            return any(self._has_carry(s['capability']) for s in spec['steps'] if 'capability' in s)
        return False

    def _validate(self, spec, depth=0):
        if self.max_depth is not None and depth>self.max_depth:raise ValueError('control nesting limit exceeded')
        if not isinstance(spec, dict):
            raise ValueError('control specification must be an object')
        kind = spec.get('control')
        if kind == 'sequence':
            if set(spec) != {'control', 'steps', 'outputs'} or not isinstance(spec['steps'], list) or not isinstance(spec['outputs'], dict):
                raise ValueError('invalid sequence')
            if self.max_actions is not None and (len(spec['steps'])>self.max_actions or len(spec['outputs'])>self.max_actions):raise ValueError('control specification limit exceeded')
            ids = set()
            for step in spec['steps']:
                if not isinstance(step, dict) or not isinstance(step.get('id'), str) or not step['id'] or step['id'] in ids:
                    raise ValueError('unique nonempty step ID required')
                if 'action' in step:
                    if set(step) != {'id', 'action', 'arguments'} or not isinstance(step['arguments'], dict):
                        raise ValueError('invalid action step')
                    action = self.runtime.registry.actions.get(step['action'])
                    if action is None or action.reply_event_type or set(step['arguments']) != set(action.inputs) or (self.allowed_actions is not None and step['action'] not in self.allowed_actions):
                        raise ValueError('registered synchronous action with matching arguments required')
                    self._validate_references(step['arguments'], ids)
                elif 'capability' in step:
                    if set(step) != {'id', 'capability', 'inputs'} or not isinstance(step['inputs'], dict):
                        raise ValueError('invalid capability step')
                    self._validate(step['capability'],depth+1)
                    self._check_reserved(step['capability'], step['inputs'])
                    self._validate_references(step['inputs'], ids)
                else:
                    raise ValueError('unknown sequence step')
                ids.add(step['id'])
            self._validate_references(spec['outputs'], ids)
        elif kind == 'foreach':
            if set(spec) - {'control', 'collection', 'body', 'on_failure', 'concurrency', 'carry'} or not {'collection', 'body'} <= set(spec):
                raise ValueError('invalid foreach')
            if spec.get('concurrency', 1) != 1 or type(spec.get('concurrency', 1)) is not int:
                raise ValueError('only sequential foreach is supported')
            if spec.get('on_failure', 'fail_fast') not in ('fail_fast', 'collect'):
                raise ValueError('invalid failure policy')
            self._validate(spec['body'],depth+1)
            self._validate_references(spec['collection'], set())
            if 'carry' in spec:
                carry = spec['carry']
                if not isinstance(carry, dict) or set(carry) != {'initial', 'from_output'} or not isinstance(carry['from_output'], str) or not carry['from_output']:
                    raise ValueError('carry requires initial and from_output')
                self._validate_references(carry['initial'], set())
                body = spec['body']
                names = body['outputs'] if body['control'] in ('sequence', 'subtask') else (['results', 'carry'] if 'carry' in body else [])
                if carry['from_output'] not in names:
                    raise ValueError('carry output must be declared by the body')
        elif kind == 'subtask':
            if set(spec) != {'control', 'goal', 'outputs'} or not isinstance(spec['goal'], str) or not spec['goal'].strip() or not isinstance(spec['outputs'], list) or any(not isinstance(x, str) or not x for x in spec['outputs']) or len(set(spec['outputs'])) != len(spec['outputs']):
                raise ValueError('invalid subtask')
            if self.goal_runner is None:
                raise ValueError('subtask requires a goal runner')
        else:
            raise ValueError('unknown control capability')

    def _validate_references(self, value, steps):
        if isinstance(value, dict):
            if '$step' in value:
                if set(value) not in ({'$step'}, {'$step', 'path'}):
                    raise ValueError('invalid step reference')
                if not isinstance(value['$step'], str) or value['$step'] not in steps:
                    raise ValueError('step reference must name an earlier step')
                self._validate_path(value.get('path', []))
            elif '$input' in value:
                if set(value) not in ({'$input'}, {'$input', 'path'}):
                    raise ValueError('invalid input reference')
                if not isinstance(value['$input'], str) or not value['$input']:
                    raise ValueError('invalid input reference')
                self._validate_path(value.get('path', []))
            else:
                for child in value.values():
                    self._validate_references(child, steps)
        elif isinstance(value, list):
            for child in value:
                self._validate_references(child, steps)

    @staticmethod
    def _validate_path(path):
        if not isinstance(path, list) or any(not isinstance(p, str) and (type(p) is not int or p < 0) for p in path):
            raise ValueError('path must contain field names or nonnegative indices')

    @staticmethod
    def _check_reserved(spec, inputs):
        if spec.get('control') == 'foreach':
            reserved = {'item', 'index'} | ({'carry'} if 'carry' in spec else set())
            if reserved & set(inputs):
                raise ValueError('foreach inputs contain reserved names')

    def _resolve(self, value, inputs, steps):
        if isinstance(value, dict):
            if '$input' in value:
                return project_path(inputs[value['$input']], value.get('path', []))
            if '$step' in value:
                return project_path(steps[value['$step']], value.get('path', []))
            return {k: self._resolve(v, inputs, steps) for k, v in value.items()}
        if isinstance(value, list):
            return [self._resolve(v, inputs, steps) for v in value]
        return deepcopy(value)

    def _preserve_refs(self, frame, value):
        """Promote returned local binding references with the value that owns them."""
        r = self.runtime
        if isinstance(value, dict):
            if set(value) == {'$ref'}:
                ref = value['$ref']
                resolve_reference(ScopedStore(r, frame), ref)
                binding = r.retrieve_binding(frame, ref['binding'])
                if binding.scope == frame:
                    # The exported binding is explicitly referenced by the output.
                    # Descendants of the receiving scope need to resolve it later.
                    r.export_binding(frame, binding.id, r.frames[frame].parent, visibility='descendants')
            else:
                for child in value.values(): self._preserve_refs(frame, child)
        elif isinstance(value, list):
            for child in value: self._preserve_refs(frame, child)

    def _run(self, parent, spec, inputs, preserve_refs=False):
        r = self.runtime
        self._check_reserved(spec, inputs)
        self.frame_count+=1
        if self.max_actions is not None and self.frame_count>self.max_actions*2+1:raise ValueError('control frame limit exceeded')
        fid = 'control_' + uuid.uuid4().hex
        output = fid + ':result'
        r.create_subtask(parent, spec.get('goal', spec['control']), outputs=[output], task_id=fid)
        try:
            for name, value in inputs.items():
                bid = fid + ':input:' + name
                r.create_binding(fid, {'id': bid, 'name': name, 'data_type': 'json'})
                r.resolve_binding(fid, bid, value, {'source': 'control input'})
            if spec['control'] == 'sequence':
                results = {}
                for step in spec['steps']:
                    if 'action' in step:
                        if self.max_actions is not None and self.action_count>=self.max_actions:raise ValueError('control action limit exceeded')
                        self.action_count+=1
                        args = self._resolve(step['arguments'], inputs, results)
                        bid = fid + ':step:' + step['id']
                        r.create_binding(fid, {'id': bid, 'name': step['id'], 'data_type': 'json'})
                        if self.before_action is not None:self.before_action(fid)
                        results[step['id']] = r.execute_action(fid, step['action'], args, output_binding=bid, idempotency_key=bid)
                    else:
                        child_inputs = self._resolve(step['inputs'], inputs, results)
                        bid = self._run(fid, step['capability'], child_inputs, preserve_refs)
                        results[step['id']] = r.retrieve_binding(fid, bid).value
                value = self._resolve(spec['outputs'], inputs, results)
            elif spec['control'] == 'foreach':
                collection = self._resolve(spec['collection'], inputs, {})
                if not isinstance(collection, list):
                    raise ValueError('foreach collection must be a list')
                if self.max_iterations is not None and len(collection)>self.max_iterations:raise ValueError('foreach iteration limit exceeded')
                value = []
                carry_spec = spec.get('carry')
                if carry_spec is not None:
                    carry = self._resolve(carry_spec['initial'], inputs, {})
                    carry_bid = fid + ':carry'
                    r.create_binding(fid, {'id': carry_bid, 'name': 'committed carry', 'data_type': 'json'})
                    r.resolve_binding(fid, carry_bid, carry, {'source': 'initial carry'})
                    self._preserve_refs(fid, carry)
                for index, item in enumerate(collection):
                    try:
                        child_inputs = {**inputs, 'item': item, 'index': index}
                        if carry_spec is not None: child_inputs['carry'] = deepcopy(carry)
                        bid = self._run(fid, spec['body'], child_inputs, preserve_refs)
                        result = r.retrieve_binding(fid, bid).value
                        if carry_spec is not None:
                            next_carry = deepcopy(result[carry_spec['from_output']])
                            r.update_binding(fid, carry_bid, next_carry, {'source': 'iteration', 'index': index, 'result_binding': bid})
                            carry = next_carry
                        value.append({'status': 'completed', 'value': result} if spec.get('on_failure', 'fail_fast') == 'collect' else result)
                    except Exception as exc:
                        if spec.get('on_failure', 'fail_fast') != 'collect':
                            raise
                        value.append({'status': 'failed', 'error': str(exc)})
                if carry_spec is not None: value = {'results': value, 'carry': carry}
            else:
                value = self.goal_runner(fid, spec['goal'], deepcopy(inputs))
                if not isinstance(value, dict) or set(value) != set(spec['outputs']):
                    raise ValueError('subtask output contract mismatch')
            r.create_binding(fid, {'id': output, 'name': 'control result', 'data_type': 'json'})
            r.resolve_binding(fid, output, value, {'source': 'control', 'frame': fid})
            if preserve_refs: self._preserve_refs(fid, value)
            r.complete_task(fid)
            return output
        except Exception:
            if r.frames[fid].status not in ('completed', 'cancelled', 'blocked'):
                try:
                    if spec['control'] == 'foreach' and 'carry' in spec and 'carry' in locals():
                        self._preserve_refs(fid, carry)
                finally:
                    r.cancel_task(fid, 'control execution failed')
            raise
