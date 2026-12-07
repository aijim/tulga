"""Opt-in AppWorld prompt split for a reusable Responses API prefix."""
import json


def split_catalog_prompt(prompt):
    """Return an explicit cache breakpoint after policy and tool catalog.

    The task goal, constraints, bindings and history remain in the user message.
    Do not cache credentials, tool results, or task-specific mutable state.
    """
    if not isinstance(prompt, str):
        raise ValueError('expected a serialized JSON prompt')
    payload = json.loads(prompt)
    if not isinstance(payload, dict) or not isinstance(payload.get('instruction'), str) or not isinstance(payload.get('available_actions'), list):
        raise ValueError('expected reactive policy and action catalog')
    static = {'instruction': payload['instruction'], 'available_actions': payload['available_actions']}
    dynamic = {k: v for k, v in payload.items() if k not in static}
    return [
        {'role': 'developer', 'content': [{'type': 'input_text',
            'text': json.dumps(static, ensure_ascii=False, separators=(',', ':')),
            'prompt_cache_breakpoint': {'mode': 'explicit'}}]},
        {'role': 'user', 'content': json.dumps(dynamic, ensure_ascii=False, separators=(',', ':'))},
    ]
