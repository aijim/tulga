"""Predeclared two-policy τ² smoke; private traces and conservative reservations."""
import argparse
import json
import os
import sys
from pathlib import Path

from agent.model_client import OpenAIResponsesClient
from experiments.controlled_recording import BudgetExceeded, BudgetLedger, InferenceRecorder
from runtime.unified.redaction import redact


def run():
    p = argparse.ArgumentParser()
    # Task existence and evaluator compatibility are checked against the pinned
    # benchmark below; do not hard-code the earlier development task IDs.
    p.add_argument('--task', required=True)
    p.add_argument('--condition', choices=('history', 'full_history', 'native_history', 'compact_optional', 'deduplicated'), required=True)
    p.add_argument('--output-dir', required=True)
    p.add_argument('--batch-budget', type=float, default=10.0)
    p.add_argument('--run-budget', type=float, default=2.0)
    args = p.parse_args()
    root = Path(args.output_dir)
    name = args.task + '_' + args.condition
    result = root / (name + '.json')
    if result.exists() or (root / (name + '_inferences.json')).exists():
        raise ValueError('refusing to overwrite run')
    if not 0 < args.run_budget <= args.batch_budget <= 30:
        raise ValueError('invalid budget')
    ledger = BudgetLedger(Path(os.getenv('TULGA_EXPERIMENT_LEDGER', str(root/'budget_ledger.json'))), args.batch_budget, args.run_budget, name)
    recorder = InferenceRecorder(root/(name+'_inferences.json'), ledger, args.task, args.condition)
    os.environ['TULGA_REFERENCE_CONDITION'] = 'full_history' if args.condition in ('deduplicated', 'history', 'native_history') else args.condition
    import experiments.cross_tau2_binding_selection as selection
    import experiments.cross_tau2_pilot as pilot
    if args.condition == 'deduplicated':
        from experiments.tau2_lossless_ab import DeduplicatedTauAgent
        pilot.TulgaReactiveTauAgent = DeduplicatedTauAgent
    else:
        pilot.TulgaReactiveTauAgent = selection.ExperimentAgent
    import tau2.user.user_simulator as user_module

    class BudgetStop(BaseException):
        """Exit the experimental runner without letting the runtime retry."""

    captured = {}
    base_agent = pilot.ResearchAgent if args.condition == 'history' else pilot.TulgaReactiveTauAgent

    class TrackedAgent(base_agent):
        def __init__(self, *a, **kw):
            super().__init__(*a, **kw)
            captured['agent'] = self

        def get_init_state(self, *a, **kw):
            state = super().get_init_state(*a, **kw)
            captured['state'] = state
            if args.condition == 'native_history':
                state.agent._reactive_interface = 'native'
            return state

        def generate_next_message(self, message, state):
            captured['state'] = state
            return super().generate_next_message(message, state)

    def guarded_start(*a, **kw):
        limit = int(os.getenv('TULGA_MAX_PROMPT_BYTES', '1000000'))
        if len(json.dumps(a[2], ensure_ascii=False, default=str).encode('utf-8')) > limit:
            raise BudgetStop() from None
        try:
            return recorder.start(*a, **kw)
        except BudgetExceeded:
            raise BudgetStop() from None

    class TrackedClient(OpenAIResponsesClient):
        def __init__(self, *a, **kw):
            super().__init__(*a, **kw)
            original = self._client.responses.create
            def bounded_create(**body):
                body['max_output_tokens'] = 2048
                return original(**body)
            self._client.responses.create = bounded_create

        def complete(self, prompt):
            request = {'model': self.model, 'reasoning_effort': self.reasoning_effort,
                       'prompt': prompt, 'max_output_tokens': 2048}
            record, started = guarded_start(self.model, 'agent_decision', request, 2048, self.reasoning_effort)
            try:
                response = super().complete(prompt)
            except Exception as exc:
                recorder.finish(record, started, error=exc)
                raise
            recorder.finish(record, started, {'text': response.text, 'usage': (response.raw or {}).get('usage'),
                                                'provider_response': response.raw})
            return response

        def complete_tools(self, prompt, tools):
            request = {'model': self.model, 'reasoning_effort': self.reasoning_effort,
                       'prompt': prompt, 'tools': tools, 'max_output_tokens': 2048}
            record, started = guarded_start(self.model, 'agent_decision', request, 2048, self.reasoning_effort)
            try:
                response = super().complete_tools(prompt, tools)
            except Exception as exc:
                recorder.finish(record, started, error=exc)
                raise
            recorder.finish(record, started, {'text': response.text, 'tool_calls': response.tool_calls,
                                                'usage': (response.raw or {}).get('usage'), 'provider_response': response.raw})
            return response

    original_user = user_module.generate
    def tracked_user(*a, **kw):
        if kw.get('model') != 'openai/gpt-4.1-mini':
            raise ValueError('unexpected simulator model')
        kw['max_tokens'], kw['num_retries'] = 1024, 0
        messages = [m.model_dump(mode='json', exclude_none=True) for m in kw.get('messages', [])]
        tools = [t.openai_schema for t in (kw.get('tools') or [])]
        request = {'model': kw['model'], 'messages': messages, 'tools': tools,
                   'max_tokens': 1024, 'temperature': kw.get('temperature')}
        record, started = guarded_start('gpt-4.1-mini', 'user_simulator', request, 1024)
        try:
            response = original_user(*a, **kw)
        except Exception as exc:
            recorder.finish(record, started, error=exc)
            raise
        recorder.finish(record, started, response.model_dump(mode='json', exclude_none=True))
        return response

    import adapters.tau2.agents as history_module
    original_history = history_module.generate
    def tracked_history(*a, **kw):
        kw['max_tokens'], kw['num_retries'] = 2048, 0
        request = {'model': kw['model'], 'messages': [m.model_dump(mode='json', exclude_none=True) for m in kw.get('messages', [])],
                   'tools': [t.openai_schema for t in (kw.get('tools') or [])], 'max_tokens': 2048,
                   'model_arguments': {k:v for k,v in kw.items() if k not in ('messages','tools','model')}}
        record, started = guarded_start('gpt-6.2-sol', 'agent_decision', request, 2048, 'medium')
        try: response = original_history(*a, **kw)
        except Exception as exc:
            recorder.finish(record, started, error=exc)
            raise
        recorder.finish(record, started, response.model_dump(mode='json', exclude_none=True))
        return response

    # These task variants have no NL assertions or communication checks; fail
    # closed if future benchmark data would require unmetered evaluator inference.
    from tau2.runner import get_tasks
    task = get_tasks('retail', task_ids=[args.task])[0]
    criteria = task.evaluation_criteria
    if criteria.nl_assertions or criteria.communicate_info:
        raise ValueError('task requires an unmetered evaluator model')
    pilot.OpenAIResponsesClient = TrackedClient
    if args.condition == 'history':
        history_module.generate = tracked_history
        pilot.ResearchAgent = TrackedAgent
    else:
        pilot.TulgaReactiveTauAgent = TrackedAgent
    user_module.generate = tracked_user
    sys.argv = ['controlled_tau2_smoke', '--domain', 'retail', '--task', args.task,
                '--condition', 'B1' if args.condition == 'history' else 'T1', '--output', str(result)]
    try:
        pilot.main()
    except BudgetStop:
        # The runner's ordinary exception handler cannot observe this sentinel:
        # retain the current task state rather than retrying rejected decisions.
        state = captured.get('state')
        agent = captured.get('agent')
        partial = {'benchmark': 'tau2', 'task': args.task, 'condition': args.condition,
                   'status': 'budget_stopped', 'official_reward': None,
                   'reason': 'reservation rejected before inference',
                   'calls': getattr(agent, 'calls', []),
                   'partial_history': getattr(state, 'history', []),
                   'runtime_snapshot': state.agent._controller.runtime.snapshot() if state and hasattr(state, 'agent') else None,
                   'official_evaluator_run': False}
        fd = os.open(result, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'w') as f:
            json.dump(redact(partial), f, ensure_ascii=False, indent=2, default=str)
        print('retail', args.condition, 'budget_stopped; partial evidence saved', flush=True)
        return False
    return True


if __name__ == '__main__':
    if run() is False:
        raise SystemExit(2)
