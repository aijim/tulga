"""Five-decision retest of three frozen synthetic information-access questions."""
import argparse
import json
import os
from pathlib import Path

from adapters.workplace.browser_backend import CombinedBackend
from adapters.workplace.table_processing import TableProcessingBackend
from agent.inference_safeguards import InferenceLimitError
from agent.model_client import OpenAIResponsesClient
from experiments.demand_driven_access_probe import TASKS, metadata_only
from experiments.live_reference_only_probe import ScopedInspector
from experiments.live_reference_transfer_probe import MODEL, TABLE, EXPECTED, SpreadsheetFixture, SeedThenModel, guarded_module
from tulga import TulgaAgent


class FiveDecisionModel(SeedThenModel):
    def complete_tools(self, prompt, tools):
        if self.seed or self.offline:
            return super().complete_tools(prompt, tools)
        if self.live_calls >= 5:
            raise InferenceLimitError('live model call limit reached')
        request = {'model': MODEL, 'prompt': prompt, 'tools': tools, 'max_output_tokens': 1024, 'reasoning_effort': 'medium'}
        if len(json.dumps(request, ensure_ascii=False).encode()) > 100000:
            raise InferenceLimitError('prompt byte limit exceeded')
        try:
            record, started = self.recorder.start(MODEL, 'reference_decision', request, 1024, 'medium')
        except self.guard.BudgetExceeded as exc:
            raise InferenceLimitError('reservation rejected') from exc
        self.live_calls += 1
        try:
            result = self.client.complete_tools(prompt, tools)
        except Exception as exc:
            try:self.recorder.finish(record, started, error=exc)
            except self.guard.BudgetExceeded:pass
            raise InferenceLimitError('provider request failed; see private inference record') from exc
        try:
            self.recorder.finish(record, started, {'text': result.text, 'tool_calls': result.tool_calls, 'usage': (result.raw or {}).get('usage'), 'provider_response': result.raw})
        except self.guard.BudgetExceeded as exc:
            raise InferenceLimitError('usage missing or exceeded reservation') from exc
        return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--task', choices=('specific', 'total', 'interpret'), required=True)
    parser.add_argument('--output', required=True)
    parser.add_argument('--offline', action='store_true')
    args = parser.parse_args()
    out = Path(args.output)
    if out.exists():
        raise ValueError('refusing to overwrite evidence')
    out.mkdir(parents=True, mode=0o700)
    os.chmod(out, 0o700)
    guard = guarded_module()
    ledger = guard.BudgetLedger(out/'ledger.json', 0.5, 0.5, 'demand-retest-'+args.task)
    recorder = guard.InferenceRecorder(out/'provider_inferences.json', ledger, 'demand-retest-'+args.task, 'native-reactive')
    client = None
    if not args.offline:
        client = OpenAIResponsesClient(os.getenv('OPENAI_BASE_URL', 'https://api.openai.com/v1'), MODEL, os.environ['OPENAI_API_KEY'], reasoning_effort='medium', timeout=120)
        create = client._client.responses.create
        def bounded(**body):
            body['max_output_tokens'] = 1024
            return create(**body)
        client._client.responses.create = bounded
    model = FiveDecisionModel(client, recorder, guard, args.offline)
    agent = TulgaAgent(model, CombinedBackend(TableProcessingBackend(), SpreadsheetFixture(out), ScopedInspector()), artifact_root=out/'objects', artifact_threshold=1, reactive_interface='native', reactive_input_mapper=metadata_only, inference_record_dir=out/'guard_journal')
    record = {'task': args.task, 'goal': TASKS[args.task], 'kind': 'offline-fixture' if args.offline else 'live', 'model': MODEL, 'first_decision': 'scripted table_to_rows', 'max_live_decisions': 5}
    try:
        task = agent.submit(TASKS[args.task], task_id='task', inputs={'table': TABLE}, budget=6)
        agent.advance(max_steps=1, snapshot=out/'runtime.snapshot.json')
        runtime = agent._controller.runtime
        assert runtime.retrieve_binding(task, 'task:action_1').value == EXPECTED
        agent.advance(max_steps=5, snapshot=out/'runtime.snapshot.json')
        state = runtime.agent_state['__flat_reactive__'][task]
        record.update(runtime=agent.inspect(task)['status'], model_calls=model.live_calls,
                      decisions=[{'name': c.get('name'), 'arguments': c.get('arguments')} for t in state['traces'][1:] for c in t.get('tool_calls', [])],
                      errors=[h['error'] for h in state['history'] if 'error' in h])
    except Exception as exc:
        record['error_type'] = type(exc).__name__
    finally:
        guard._atomic_json(out/'result.json', record)
        os.chmod(out/'result.json', 0o600)
    print(json.dumps({k: record.get(k) for k in ('task', 'kind', 'runtime', 'model_calls', 'decisions', 'errors', 'error_type')}))
    return 1 if 'error_type' in record or any('InferenceLimitError' in e for e in record.get('errors', [])) else 0


if __name__ == '__main__':
    raise SystemExit(main())
