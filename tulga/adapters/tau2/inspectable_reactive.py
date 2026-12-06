"""τ² bridge with scoped inspection of complete tool-result bindings."""
import json
from types import SimpleNamespace
from tulga.adapters.tau2.v01_reactive import DelegatedTauBackend, TulgaReactiveTauAgent, State
from tulga.adapters.workplace.browser_backend import CombinedBackend
from tulga.adapters.workplace.inspection import BindingInspectionBackend
from tau2.data_model.message import MultiToolMessage, ToolMessage
from tulga import TulgaAgent

class ScopedInspector(BindingInspectionBackend):
    def attach_runtime(self, runtime):
        self.agent = SimpleNamespace(state=SimpleNamespace(runtime=runtime, active_frame=None))
    def activate_frame(self, frame):
        self.agent.state.active_frame = frame

class InspectableTauAgent(TulgaReactiveTauAgent):
    def get_init_state(self, message_history=None):
        delegate = DelegatedTauBackend(self.tools)
        backend = CombinedBackend(delegate, ScopedInspector())
        # The parent requires access to the delegated queue.
        backend.queue = delegate.queue
        backend.tools = delegate.tools
        agent = TulgaAgent(self.client, backend, timeout_seconds=None)
        for name in delegate.tools:
            action = agent._controller.runtime.registry.actions[name]
            action.description = action.description.split(' This action waits for a future reply:')[0]
        history = [m.model_dump(mode='json', exclude_none=True, exclude={'usage','cost','timestamp','raw_data'}) for m in (message_history or [])]
        return State(agent, backend, history)

    def generate_next_message(self, message, state):
        for item in message.tool_messages if isinstance(message, MultiToolMessage) else [message]:
            if isinstance(item, ToolMessage) and not item.error:
                r = state.agent._controller.runtime
                # ToolMessage contains the exact result; parse valid JSON without
                # changing the original event or relying on model inference.
                try: value = json.loads(item.content)
                except (ValueError, TypeError): value = item.content
                bid = state.active_task + ':tool_result_' + item.id
                r.create_binding(state.active_task, {'id':bid, 'name':'Complete tool result; inspect when view is partial', 'data_type':'json'})
                r.resolve_binding(state.active_task, bid, value, {'source':'tau2_tool_result', 'execution_id':item.id})
        return super().generate_next_message(message, state)
