"""Execution-centric experimental agent for the pinned τ² text interface."""
import json
import uuid
from dataclasses import dataclass, field
from tau2.agent.base_agent import HalfDuplexAgent
from tau2.agent.llm_agent import AGENT_INSTRUCTION, SYSTEM_PROMPT
from tau2.data_model.message import AssistantMessage, UserMessage, SystemMessage, ToolCall, MultiToolMessage, ToolMessage
from tau2.utils.llm_utils import generate, extract_json_from_llm_response
from runtime.execution_binding.store import ExecutionBindings
from runtime.execution_binding.references import resolve_arguments, ReferenceError
from runtime.execution_binding.tool_results import bind_tool_result
from runtime.execution_binding.operations import derive, OPS

@dataclass
class ExecutionState:
    history: list = field(default_factory=list)
    bindings: ExecutionBindings = field(default_factory=ExecutionBindings)
    pending: dict = field(default_factory=dict)

class ExecutionAgent(HalfDuplexAgent):
    def __init__(self, tools, domain_policy, llm, mode, llm_args=None):
        super().__init__(tools=tools, domain_policy=domain_policy)
        if mode not in {'direct', 'references', 'operations'}:
            raise ValueError('invalid experimental mode')
        self.mode, self.llm, self.llm_args = mode, llm, llm_args or {}
        self.calls, self.action_log, self.internal_log = [], [], []
        self.snapshots, self.errors = [], []
        self.internal_quota = 0
        self.internal_count = 0

    def get_init_state(self, message_history=None):
        return ExecutionState(history=list(message_history or []))

    def _receive(self, message, state):
        messages = message.tool_messages if isinstance(message, MultiToolMessage) else [message]
        for m in messages:
            state.history.append(m)
            if isinstance(m, ToolMessage) and m.id in state.pending:
                pending = state.pending.pop(m.id)
                try:
                    b = bind_tool_result(state.bindings, pending['binding_id'], m, pending['action'])
                    try:
                        observed = json.loads(m.content)
                    except (TypeError, ValueError):
                        observed = m.content
                    self.action_log.append({'event': 'tool_result_bound', 'tool_call_id': m.id, 'binding_id': b.id,
                                            'resolution': b.resolution, 'validity': b.validity, 'error': m.error,
                                            'exact_value_preserved': b.value == observed if b.resolution == 'resolved' else None})
                except (TypeError, ValueError, KeyError) as exc:
                    # Preserve the raw observation and explicitly invalidate unusable bindings.
                    state.bindings.invalidate(pending['binding_id'], f'result validation failed: {exc}',
                                              {'tool_call_id': m.id, 'action': pending['action'], 'raw_observation': m.content})
                    self.errors.append({'kind': 'binding_result_error', 'error': str(exc), 'tool_call_id': m.id})
        self.snapshots.append({'bindings': state.bindings.all(), 'pending': list(state.pending), 'changes': list(state.bindings.changes)})

    def _prompt(self, state):
        schemas = [t.openai_schema for t in self.tools]
        history = [m.model_dump(mode='json', exclude_none=True, exclude={'usage', 'cost', 'raw_data', 'timestamp'}) for m in state.history]
        instruction = ('Choose one next action and return ONLY one JSON object. '
                       'To message the user use {"kind":"respond","text":"..."}. '
                       'To call a native tool use {"kind":"tool","name":"...","arguments":{...}, '
                       '"output_binding":{"id":"unique_id","name":"descriptive name","data_type":"json",'
                       '"meaning":"what the result represents","intention":"why it is needed"}}. '
                       'The output binding is optional; when present the exact tool return is stored by the runtime. '
                       'Choose a new unique id for each tool call. Do not invent user confirmations or observations. '
                       'Follow the policy; do not expose JSON to the user. Use exactly the tool argument schema. ')
        if self.mode in {'references', 'operations'}:
            instruction += ('Tool arguments may use a reference {"$ref":{"binding":"binding_id","path":["field",0]}} '
                            'at any location; the runtime substitutes the exact value. The path is a list of keys and nonnegative array indexes. '
                            'For an argument copied from a binding, use a reference to its exact field instead of retyping its value. '
                            'Use literals when the value does not exist in a binding or is supplied directly by the user. ')
        if self.mode == 'operations':
            instruction += ('You may instead use {"kind":"compute","operation":"filter|select|count|sum|compare|sort|get_field",'
                            '"input":{"binding":"id","path":[...]},"output":{"id":"unique_id","name":"...","data_type":"json"},'
                            '"parameters":{...}}. Each internal operation consumes one execution step. '
                            'filter uses parameters {"path":["field"],"equals":value}; select uses {"path":["field"]}; '
                            'get_field uses {"path":[...]}; count and sum need no parameters; '
                            'compare uses {"operator":"eq|ne|lt|le|gt|ge","value":...}; sort accepts {"path":[],"reverse":false}. '
                            'filter on an object examines its values. Use these operations when a result requires filtering, counting, arithmetic or comparison; '
                            'do not perform those computations by guessing. Derived outputs may be referenced later. ')
        prompt = {'instructions': instruction, 'native_tool_schemas': schemas, 'bindings': state.bindings.all(),
                  'observed_interactions': history, 'internal_operation_results': self.internal_log}
        system = SystemMessage(role='system', content=SYSTEM_PROMPT.format(agent_instruction=AGENT_INSTRUCTION, domain_policy=self.domain_policy))
        return [system, UserMessage(role='user', content=json.dumps(prompt, ensure_ascii=False))]

    def _plan(self, state):
        messages = self._prompt(state)
        reply = generate(model=self.llm, messages=messages, call_name='execution_planning', **self.llm_args)
        self.calls.append({'kind': 'decision', 'usage': reply.usage, 'cost': reply.cost, 'latency': reply.generation_time_seconds,
                           'prompt': [m.model_dump(mode='json', exclude_none=True) for m in messages], 'output': reply.model_dump(mode='json', exclude_none=True)})
        try:
            proposal = json.loads(extract_json_from_llm_response(reply.content or ''))
            if not isinstance(proposal, dict): raise ValueError('decision must be an object')
            return proposal, reply
        except (ValueError, TypeError) as exc:
            self.errors.append({'kind': 'invalid_plan', 'error': str(exc), 'raw': reply.content})
            return None, reply

    def generate_next_message(self, message, state):
        self._receive(message, state)
        while True:
            proposal, reply = self._plan(state)
            if proposal is None:
                out = AssistantMessage.text('I am unable to process the request at this time.', usage=reply.usage, cost=reply.cost)
                break
            kind = proposal.get('kind')
            if kind == 'respond' and isinstance(proposal.get('text'), str) and proposal['text'].strip():
                out = AssistantMessage.text(proposal['text'], usage=reply.usage, cost=reply.cost)
                break
            if kind == 'compute' and self.mode == 'operations':
                if self.internal_quota <= 0:
                    self.errors.append({'kind': 'internal_budget_exhausted'})
                    out = AssistantMessage.text('I am unable to complete the calculation within the available steps.', usage=reply.usage, cost=reply.cost)
                    break
                self.internal_quota -= 1
                self.internal_count += 1
                try:
                    params = proposal.get('parameters', {})
                    if not isinstance(params, dict): raise ValueError('operation parameters must be an object')
                    b = derive(state.bindings, proposal['operation'], proposal['input'], proposal['output'], **params)
                    self.internal_log.append({'proposal': proposal, 'result': b.value, 'binding_id': b.id})
                except (KeyError, ValueError, TypeError, ReferenceError) as exc:
                    self.internal_log.append({'proposal': proposal, 'error': str(exc)})
                    self.errors.append({'kind': 'internal_operation_error', 'error': str(exc)})
                continue
            if kind == 'tool':
                try:
                    names = {t.name: t for t in self.tools}
                    tool = names[proposal['name']]
                    original = proposal.get('arguments', {})
                    if not isinstance(original, dict): raise ValueError('arguments must be an object')
                    if self.mode == 'direct' and '$ref' in json.dumps(original): raise ValueError('references unavailable in direct condition')
                    resolved = resolve_arguments(state.bindings, original) if self.mode != 'direct' else original
                    extra = set(resolved) - set(tool.params.model_fields)
                    if extra: raise ValueError(f'unknown arguments: {sorted(extra)}')
                    validated = tool.params.model_validate(resolved, strict=True).model_dump(exclude_unset=True)
                    output = proposal.get('output_binding')
                    if output is not None:
                        state.bindings.create(output, {'event': 'tool_proposed', 'tool': proposal['name']})
                    tc = ToolCall(id='call_' + uuid.uuid4().hex, name=proposal['name'], arguments=validated, requestor='assistant')
                    action = {'name': proposal['name'], 'original_arguments': original, 'resolved_arguments': validated, 'output_binding': output}
                    if output is not None:
                        state.pending[tc.id] = {'binding_id': output['id'], 'action': action}
                    self.action_log.append({'event': 'tool_proposed', 'tool_call_id': tc.id, **action})
                    out = AssistantMessage.text('', tool_calls=[tc], usage=reply.usage, cost=reply.cost)
                    break
                except (KeyError, ValueError, TypeError, ReferenceError) as exc:
                    category = 'reference_resolution_error' if isinstance(exc, ReferenceError) else 'action_validation_error'
                    self.errors.append({'kind': category, 'error': str(exc), 'proposal': proposal})
                    out = AssistantMessage.text('I am unable to complete that action with the available information.', usage=reply.usage, cost=reply.cost)
                    break
            self.errors.append({'kind': 'invalid_plan', 'proposal': proposal})
            out = AssistantMessage.text('I am unable to process the request at this time.', usage=reply.usage, cost=reply.cost)
            break
        state.history.append(out)
        return out, state
