"""Small frozen decision-only comparison; no external actions or simulators."""
import argparse
import hashlib
import json
import os
from pathlib import Path

from agent.inference_safeguards import GuardedClient
from agent.model_client import OpenAIResponsesClient
from experiments.controlled_recording import BudgetLedger, InferenceRecorder
from runtime.unified.reactive import NATIVE_POLICY, POLICY, native_tools

MODEL = 'gpt-6.2-sol'
EFFORT = 'medium'
OUTPUT_CAP = 1024
LIMIT = 100_000
CASES = {'retail27_clarification': ('results/accuracy_first_tau2_20261205/27_T1_inferences.json', 7),
         'retail5_confirmation': ('results/accuracy_first_tau2_20261205/5_T1_inferences.json', 14)}
CONDITIONS = ('history_proxy', 'reactive_json', 'reactive_native')


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()


def load_cases():
    cases = {}
    for name, (path, index) in CASES.items():
        records = json.loads(Path(path).read_text())
        value = json.loads(next(item for item in records if item['id'] == index)['request_snapshot']['prompt'])
        if not {'instruction', 'goal', 'constraints', 'history', 'bindings', 'available_actions'} <= value.keys():
            raise ValueError('historical context is missing required fields')
        cases[name] = value
    return cases


def request_for(context, condition):
    # All three cases receive the same values and registered contracts. H is a
    # diagnostic proxy, not the actual historical baseline's message sequence.
    prompt = dict(context)
    tools = native_tools(context['available_actions'])
    if condition == 'reactive_json':
        prompt['instruction'] = POLICY
        return json.dumps(prompt, ensure_ascii=False, default=str), None
    prompt['available_actions'] = [a['name'] for a in context['available_actions']]
    prompt['instruction'] = (NATIVE_POLICY if condition == 'reactive_native' else
        'Use the supplied user request, policy, conversation history and available tools. '
        'Use the supplied bindings as evidence when relevant. Choose a tool or respond; do not invent facts.')
    return json.dumps(prompt, ensure_ascii=False, default=str), tools


def prepare(root):
    cases = load_cases()
    requests = {}
    for name, value in cases.items():
        for condition in CONDITIONS:
            prompt, tools = request_for(value, condition)
            request = {'model': MODEL, 'input': prompt, 'tools': tools,
                       'reasoning': {'effort': EFFORT}, 'max_output_tokens': OUTPUT_CAP,
                       'parallel_tool_calls': False if tools else None}
            size = len(canonical(request))
            if size > LIMIT:
                raise ValueError('request exceeds experimental limit')
            requests[name + ':' + condition] = {'request_sha256': hashlib.sha256(canonical(request)).hexdigest(),
                                                'local_bytes': size}
    manifest = {'status': 'frozen_before_inference', 'runtime_commit': '2ad5f11',
                'runner_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                'model': MODEL, 'reasoning_effort': EFFORT, 'max_output_tokens': OUTPUT_CAP,
                'cases': {name: {'source': CASES[name][0], 'record_id': CASES[name][1],
                                  'context_sha256': hashlib.sha256(canonical(value)).hexdigest()}
                          for name, value in cases.items()},
                'conditions': CONDITIONS, 'requests': requests, 'request_limit_bytes': LIMIT,
                'budget': 'Existing $11 shared agent/retail ledger within overall $12 allocation; no separate new budget',
                'notes': 'Decision-only development cases; no actions or simulator. H is a history-style proxy with TULGA bindings; not the actual baseline. Contracts retain arguments_json. Responses may be ambiguous or invalid.'}
    root.mkdir(parents=True, exist_ok=False)
    os.chmod(root, 0o700)
    path = root / 'manifest.json'
    path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False))
    os.chmod(path, 0o600)
    print('prepared', len(cases), 'cases and', len(requests), 'requests; request bytes', min(x['local_bytes'] for x in requests.values()), 'to', max(x['local_bytes'] for x in requests.values()))


def run(root):
    manifest = json.loads((root / 'manifest.json').read_text())
    if manifest['runner_sha256'] != hashlib.sha256(Path(__file__).read_bytes()).hexdigest():
        raise ValueError('runner changed since freeze')
    if (root / 'inferences.json').exists():
        raise ValueError('refuse overwrite or resume without review')
    cases = load_cases()
    for name, value in cases.items():
        if hashlib.sha256(canonical(value)).hexdigest() != manifest['cases'][name]['context_sha256']:
            raise ValueError('context changed since freeze')
    ledger = BudgetLedger('results/post_refactoring_phase1_continuation_20261205/budget_ledger.json', 11, 1, 'native_fixed_context_20261205')
    recorder = InferenceRecorder(root / 'inferences.json', ledger, 'fixed', 'fixed')
    client = OpenAIResponsesClient(os.getenv('OPENAI_BASE_URL', 'https://api.openai.com/v1'), MODEL, os.environ['OPENAI_API_KEY'], reasoning_effort=EFFORT, timeout=90)
    original = client._client.responses.create
    client._client.responses.create = lambda **body: original(**{**body, 'max_output_tokens': OUTPUT_CAP})
    guarded = GuardedClient(client, limits={'reactive': LIMIT}, record_dir=root / 'journal')
    for name, value in cases.items():
        for condition in CONDITIONS:
            prompt, tools = request_for(value, condition)
            request = {'model': MODEL, 'input': prompt, 'tools': tools,
                       'reasoning': {'effort': EFFORT}, 'max_output_tokens': OUTPUT_CAP,
                       'parallel_tool_calls': False if tools else None}
            if hashlib.sha256(canonical(request)).hexdigest() != manifest['requests'][name + ':' + condition]['request_sha256']:
                raise ValueError('request changed since freeze')
            recorder.task_id, recorder.condition = name, condition
            row, start = recorder.start(MODEL, 'fixed_context_decision', request, OUTPUT_CAP, EFFORT)
            try:
                response = guarded.complete(prompt) if tools is None else guarded.complete_tools(prompt, tools)
                recorder.finish(row, start, response.raw)
            except Exception as exc:
                recorder.finish(row, start, error=exc)
                print(name, condition, 'failed:', type(exc).__name__, flush=True)
                raise
            print(name, condition, 'completed', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=('prepare', 'run'))
    parser.add_argument('--output-dir', required=True)
    args = parser.parse_args()
    if args.mode == 'prepare': prepare(Path(args.output_dir))
    else: run(Path(args.output_dir))
