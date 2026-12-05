"""Condition B adapter: full-history reactive execution with lossless prompt dedup."""
import json
from adapters.tau2.reference_reactive import ReferenceTauAgent
from experiments.lossless_context_dedup import deduplicate, restore_context
from runtime.unified.redaction import redact


class DeduplicatingClient:
    def __init__(self, client):
        self.client = client
        self.agent = None
        self.prompts = []
        self.audits = []

    def complete(self, prompt):
        context = json.loads(prompt)
        controller = self.agent._controller
        frame = controller.active_frame
        lookup = lambda bid: controller.runtime.retrieve_binding(frame, bid)
        projected, audit = deduplicate(context, lookup)
        if audit:
            try:
                restored = restore_context(projected, lookup)
                if json.dumps(restored, ensure_ascii=False, default=str) != json.dumps(context, ensure_ascii=False, default=str):
                    projected, audit = context, []
            except (KeyError, PermissionError, ValueError, TypeError):
                projected, audit = context, []
        self.prompts.append(redact(projected))
        self.audits.append(audit)
        return self.client.complete(json.dumps(projected, ensure_ascii=False, default=str))


class DeduplicatedTauAgent(ReferenceTauAgent):
    def __init__(self, tools, domain_policy, client, budget=30):
        self.view_client = DeduplicatingClient(client)
        self.seen_reference_events = 0
        super().__init__(tools, domain_policy, self.view_client, budget, mode='full_history')

    def get_init_state(self, message_history=None):
        state = super().get_init_state(message_history)
        self.view_client.agent = state.agent
        return state

    def generate_next_message(self, message, state):
        out, state = super().generate_next_message(message, state)
        for trace, actual, audit in zip(self.calls, self.view_client.prompts, self.view_client.audits):
            trace['actual_prompt'] = actual
            trace['deduplication'] = audit
        events = state.backend.delegate.reference_events[self.seen_reference_events:]
        if events and self.calls:
            self.calls[-1].setdefault('delegation_events', []).extend(events)
        self.seen_reference_events += len(events)
        return out, state
