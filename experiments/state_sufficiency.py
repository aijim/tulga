"""Trajectory-derived diagnostic; saved cases use observed prefixes only, never task answers."""
import argparse
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from pydantic import TypeAdapter
from tau2.agent.llm_agent import SYSTEM_PROMPT, AGENT_INSTRUCTION
from tau2.data_model.message import Message, SystemMessage, UserMessage
from tau2.runner import build_environment, get_tasks
from tau2.utils.llm_utils import generate, extract_json_from_llm_response

ROOT = Path('datasets/state_sufficiency')
RESULTS = Path('results/state_sufficiency')
MODES = ('history', 'auto_ordinary', 'auto_semantic', 'corrected_ordinary', 'corrected_semantic')
adapter = TypeAdapter(Message)

def clean_message(m):
    return {k: v for k, v in m.items() if k in {'role', 'content', 'tool_calls', 'id', 'requestor', 'error', 'execution_status'}}

def observed_events(prefix):
    return [clean_message(m) for m in prefix]

def corrected(prefix, semantic):
    """Lossless transcription, automatically checked against source; human review pending."""
    result = []
    for i, event in enumerate(observed_events(prefix)):
        item = {'id': f'event_{i:03d}', 'name': f'observed_{event["role"]}_{i:03d}', 'data_type': 'json', 'value': event, 'resolution': 'resolved'}
        if semantic:
            item.update({'meaning': f'Observed {event["role"]} message at transcript index {i}', 'intention': 'Preserve visible interaction for the current task', 'producer': event['role'], 'provenance': {'message_index': i}, 'scope': 'task', 'validity': 'valid'})
        result.append(item)
    return result

def build_cases():
    ROOT.mkdir(parents=True, exist_ok=True)
    cases = []
    for task in range(5):
        for mode in ('history', 'summary', 'ordinary', 'semantic'):
            path = Path(f'results/tau2_comparison/{mode}_{task}.json')
            record = json.loads(path.read_text())
            messages = record['simulation']['messages']
            eligible = []
            for i, m in enumerate(messages):
                if i == 0 or m['role'] != 'assistant':
                    continue
                before = messages[:i]
                user_positions = [n for n, x in enumerate(before) if x['role'] == 'user']
                if len(user_positions) >= 2 and sum(x['role'] == 'tool' for x in before) >= 2:
                    eligible.append((i, user_positions[-1]))
            if not eligible:
                raise ValueError(f'no eligible decision in {path}')
            # Mid-trajectory point: avoid cherry-picking based on the answer or reward.
            index, cut = eligible[len(eligible) // 2]
            prefix = observed_events(messages[:index])
            old, recent = prefix[:cut], prefix[cut:]
            for semantic in (False, True):
                assert [b['value'] for b in corrected(old, semantic)] == old
            case = {'case_id': f't{task}_{mode}_m{index}', 'task_id': str(task), 'source': str(path), 'source_mode': mode,
                    'source_reward': record['metrics']['official_reward'], 'decision_message_index': index,
                    'history': prefix, 'old_history': old, 'recent_history': recent,
                    'corrected_ordinary': corrected(old, False), 'corrected_semantic': corrected(old, True),
                    'correction_method': 'Lossless source-event transcription; no future messages or hidden state used.',
                    'review_status': 'pending_independent_human_review'}
            # No reference answer or reward information is supplied to models.
            cases.append(case)
    path = ROOT / 'cases.jsonl'
    with path.open('w', encoding='utf-8') as out:
        for case in cases:
            out.write(json.dumps(case, ensure_ascii=False) + '\n')
    return cases

def call(model, messages, tools=None, name='diagnostic'):
    reply = generate(model=model, messages=messages, tools=tools, call_name=name, temperature=0, num_retries=2)
    return reply

def usage(reply):
    return {'usage': reply.usage, 'cost': reply.cost, 'latency': reply.generation_time_seconds}

def extract_state(model, case, semantic):
    fields = 'id, name, data_type, value, resolution' + (', meaning, semantic_definition, intention, producer, provenance, scope, validity' if semantic else '')
    prompt = (f'Update persistent task information using only the visible messages. Return a JSON object with a bindings array. Each binding must have {fields}. '
              'Use data_type json, stable unique ids, resolution resolved or unresolved; keep useful information; validity must be exactly valid, stale, or invalid. '
              'Never invent facts. Represent unmet information needs as unresolved.\n' + json.dumps({'existing_bindings': [], 'new_messages': case['old_history']}, ensure_ascii=False))
    reply = call(model, [UserMessage(role='user', content=prompt)], name='diagnostic_state_update')
    raw = reply.content or ''
    try:
        value = json.loads(extract_json_from_llm_response(raw))['bindings']
        if not isinstance(value, list):
            raise ValueError('bindings is not a list')
        error = None
    except (KeyError, ValueError, TypeError) as exc:
        value, error = None, str(exc)
    return {'bindings': value, 'output': raw, 'error': error, 'prompt': prompt, **usage(reply)}

def decision_messages(case, representation, state):
    policy = build_environment('retail').get_policy()
    system = SystemMessage(role='system', content=SYSTEM_PROMPT.format(agent_instruction=AGENT_INSTRUCTION, domain_policy=policy))
    if representation == 'history':
        msgs = case['history']
        return [system] + [adapter.validate_python(m) for m in msgs]
    context = json.dumps(state, ensure_ascii=False)
    return [system, SystemMessage(role='system', content='Prior execution state (may be incomplete):\n' + context)] + [adapter.validate_python(m) for m in case['recent_history']]

def transition(case, reply):
    # Restore the official local environment from only the already-observed action prefix.
    env = build_environment('retail')
    task = get_tasks('retail', task_ids=[case['task_id']])[0]
    init = task.initial_state
    env.set_state(init.initialization_data if init else None, init.initialization_actions if init else None,
                  [adapter.validate_python(m) for m in case['history']], strict=True)
    outputs = []
    for tc in reply.tool_calls or []:
        result = env.get_response(tc)
        outputs.append(result.model_dump(mode='json', exclude_none=True))
    return outputs

def judge(model, case, representation, state, reply, outcomes):
    # No recorded future action, expected answer, hidden task, or architecture label is provided.
    policy = build_environment('retail').get_policy()
    prompt = ('Independently assess this next decision using only the domain policy and observed interaction. '
              'Multiple next actions can be reasonable; do not assume one reference action. '
              'The tool results only show whether a call executed, not whether policy was followed. '
              'Return JSON with action_correctness, argument_correctness, information_sufficiency: '
              'each must be correct, incorrect, or uncertain; plus short evidence. '
              'Judge whether decision_context retains the observed information needed for a valid next action, comparing with observed_history. '
              'For action and arguments, reasonable alternatives can be valid. '
              'If a criterion cannot be judged from evidence, use uncertain.\n' +
              json.dumps({'policy': policy, 'observed_history': case['history'],
                          'decision_context': {'history': case['history']} if representation == 'history' else {'state': state, 'recent_history': case['recent_history']},
                          'proposed_decision': reply.model_dump(mode='json', exclude_none=True),
                          'local_tool_results': outcomes}, ensure_ascii=False))
    response = call(model, [UserMessage(role='user', content=prompt)], name='diagnostic_judge')
    try:
        obj = json.loads(extract_json_from_llm_response(response.content or ''))
        for k in ('action_correctness', 'argument_correctness', 'information_sufficiency'):
            if obj.get(k) not in {'correct', 'incorrect', 'uncertain'}:
                raise ValueError('invalid judgement')
        error = None
    except (ValueError, TypeError) as exc:
        obj, error = None, str(exc)
    return {'assessment': obj, 'output': response.content, 'error': error, 'prompt': prompt, **usage(response)}

def run_case(case, model):
    path = RESULTS / (case['case_id'] + '.json')
    result = {'case_id': case['case_id'], 'source': case['source'], 'model': model, 'automatic_states': {}, 'decisions': {}}
    for semantic, key in ((False, 'auto_ordinary'), (True, 'auto_semantic')):
        try:
            result['automatic_states'][key] = extract_state(model, case, semantic)
        except Exception as exc:
            result['automatic_states'][key] = {'error': f'{type(exc).__name__}: {exc}'}
    for mode in MODES:
        state = None if mode == 'history' else (case[mode] if mode.startswith('corrected_') else result['automatic_states'][mode].get('bindings'))
        if mode.startswith('auto_') and state is None:
            result['decisions'][mode] = {'error': 'state construction failed'}
            continue
        try:
            prompt = decision_messages(case, mode, state)
            env = build_environment('retail')
            reply = call(model, prompt, tools=env.get_tools(), name='diagnostic_decision')
            outcomes = transition(case, reply)
            assessment = judge(model, case, mode, state, reply, outcomes)
            result['decisions'][mode] = {'prompt': [m.model_dump(mode='json', exclude_none=True) for m in prompt],
                                         'output': reply.model_dump(mode='json', exclude_none=True), 'transition': outcomes,
                                         'judge': assessment, **usage(reply)}
        except Exception as exc:
            result['decisions'][mode] = {'error': f'{type(exc).__name__}: {exc}'}
        path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    return case['case_id']

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--generate', action='store_true')
    p.add_argument('--run', action='store_true')
    p.add_argument('--model', default='openai/gpt-4.1-mini')
    p.add_argument('--workers', type=int, default=3)
    p.add_argument('--limit', type=int, default=None)
    args = p.parse_args()
    if args.generate:
        cases = build_cases()
        print(f'Wrote {len(cases)} cases to {ROOT / "cases.jsonl"}', flush=True)
    else:
        cases = [json.loads(s) for s in (ROOT / 'cases.jsonl').read_text().splitlines() if s]
    if args.run:
        RESULTS.mkdir(parents=True, exist_ok=True)
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            futures = [pool.submit(run_case, case, args.model) for case in cases[:args.limit]]
            for future in as_completed(futures):
                print('Completed', future.result(), flush=True)
if __name__ == '__main__':
    main()
