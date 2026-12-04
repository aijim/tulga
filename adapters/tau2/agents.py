"""τ² text agents. The benchmark supplies policy, tools and visible messages only."""
import json
from dataclasses import dataclass, field
from tau2.agent.base_agent import HalfDuplexAgent
from tau2.agent.llm_agent import AGENT_INSTRUCTION, SYSTEM_PROMPT
from tau2.data_model.message import SystemMessage, UserMessage, MultiToolMessage
from tau2.utils.llm_utils import generate, extract_json_from_llm_response
from runtime.binding import Binding
from runtime.binding_store import BindingStore

@dataclass
class AgentState:
    messages: list = field(default_factory=list)
    store: BindingStore = field(default_factory=BindingStore)
    processed: int = 0
    summary: str = ''

class ResearchAgent(HalfDuplexAgent):
    def __init__(self, tools, domain_policy, llm, mode='history', llm_args=None):
        super().__init__(tools=tools, domain_policy=domain_policy)
        if mode not in {'history', 'summary', 'ordinary', 'semantic'}:
            raise ValueError('unknown architecture')
        self.llm, self.mode, self.llm_args = llm, mode, llm_args or {}
        self.calls = []
        self.state_snapshots = []
        self.archive = []

    def get_init_state(self, message_history=None):
        return AgentState(messages=list(message_history or []))

    def _call(self, messages, tools=None, kind='decision'):
        result = generate(model=self.llm, messages=messages, tools=tools, call_name=kind, **self.llm_args)
        self.calls.append({'kind': kind, 'usage': result.usage, 'cost': result.cost, 'latency': result.generation_time_seconds, 'prompt': [m.model_dump(mode='json', exclude_none=True) for m in messages], 'output': result.model_dump(mode='json', exclude_none=True)})
        return result

    @staticmethod
    def _cut(messages):
        # Retain the latest user turn and all subsequent tool calls/results together.
        indexes = [i for i, m in enumerate(messages) if isinstance(m, UserMessage)]
        return indexes[-1] if indexes else 0

    def _compress(self, state, cut):
        if cut <= state.processed:
            return
        chunk = [m.model_dump(mode='json', exclude_none=True) for m in state.messages[state.processed:cut]]
        if self.mode == 'summary':
            instruction = ('Update the concise factual execution summary using the new visible interaction. Preserve user requests, '
                           'tool results, constraints, decisions and unresolved questions. Return plain text.\n' +
                           json.dumps({'previous_summary': state.summary, 'new_messages': chunk}, ensure_ascii=False))
            state.summary = self._call([UserMessage(role='user', content=instruction)], kind='summary').content or ''
        else:
            existing = [b.as_dict() for b in state.store.find_bindings()]
            fields = 'id, name, data_type, value, resolution' + (', meaning, semantic_definition, intention, producer, provenance, scope, validity' if self.mode == 'semantic' else '')
            instruction = (f'Update the persistent task information using only these visible messages. Return a JSON object with a bindings array. '
                           f'Each binding must have {fields}. Use data_type json, stable unique ids, resolution resolved or unresolved; '
                           'keep useful existing bindings; validity must be exactly valid, stale, or invalid. Never invent facts. '
                           'Represent unmet information needs as unresolved. JSON values must be valid.\n' +
                           json.dumps({'existing_bindings': existing, 'new_messages': chunk}, ensure_ascii=False))
            response = self._call([UserMessage(role='user', content=instruction)], kind='state_update')
            try:
                values = json.loads(extract_json_from_llm_response(response.content or ''))['bindings']
                if not isinstance(values, list):
                    raise ValueError('bindings must be a list')
                new_store = BindingStore()
                for item in values:
                    if not isinstance(item, dict):
                        raise ValueError('binding must be an object')
                    b = Binding(id=str(item['id']), name=str(item['name']), data_type='json', value=item.get('value'),
                                resolution=item.get('resolution', 'resolved'), meaning=str(item.get('meaning', '')) if self.mode == 'semantic' else '',
                                semantic_definition=item.get('semantic_definition', {}) if self.mode == 'semantic' and isinstance(item.get('semantic_definition', {}), dict) else {},
                                intention=str(item.get('intention', '')) if self.mode == 'semantic' else '',
                                producer=str(item.get('producer', '')) if self.mode == 'semantic' else '',
                                provenance=item.get('provenance', []) if self.mode == 'semantic' and isinstance(item.get('provenance', []), list) else [],
                                scope=str(item.get('scope', 'root')) if self.mode == 'semantic' else 'root',
                                validity=item.get('validity', 'valid') if self.mode == 'semantic' else 'valid')
                    new_store.create_binding(b)
                state.store = new_store
            except (ValueError, TypeError, KeyError) as exc:
                # Do not discard source messages on malformed updates.
                self.state_snapshots.append({'error': str(exc), 'output': response.content, 'processed': state.processed})
                return
            self.state_snapshots.append({'processed': cut, 'bindings': [b.as_dict() for b in state.store.find_bindings()]})
        state.processed = cut

    def generate_next_message(self, message, state):
        if isinstance(message, MultiToolMessage):
            state.messages.extend(message.tool_messages)
        else:
            state.messages.append(message)
        self.archive = state.messages[:]
        system = SystemMessage(role='system', content=SYSTEM_PROMPT.format(agent_instruction=AGENT_INSTRUCTION, domain_policy=self.domain_policy))
        if self.mode == 'history':
            prompt = [system] + state.messages
        else:
            cut = self._cut(state.messages)
            self._compress(state, cut)
            # If an update fails, retain unprocessed messages in the prompt.
            cut = min(cut, state.processed)
            if self.mode == 'summary':
                context = state.summary
            else:
                fields = ('id', 'name', 'data_type', 'value', 'resolution')
                if self.mode == 'semantic':
                    fields += ('meaning', 'semantic_definition', 'intention', 'producer', 'provenance', 'scope', 'validity')
                context = json.dumps([{k: b.as_dict()[k] for k in fields} for b in state.store.find_bindings() if b.validity == 'valid'], ensure_ascii=False)
            prompt = [system, SystemMessage(role='system', content='Prior execution state (may be incomplete):\n' + context)] + state.messages[cut:]
        response = self._call(prompt, tools=self.tools)
        state.messages.append(response)
        self.archive = state.messages[:]
        return response, state
