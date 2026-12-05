import json
from experiments.native_fixed_context_comparison import CONDITIONS, load_cases, request_for
from runtime.unified.reactive import POLICY, NATIVE_POLICY


def test_conditions_preserve_context_and_capabilities():
    for context in load_cases().values():
        rendered = {name: request_for(context, name) for name in CONDITIONS}
        prompts = {name: json.loads(pair[0]) for name, pair in rendered.items()}
        for name in CONDITIONS:
            for key in ('goal', 'constraints', 'bindings', 'history'):
                assert prompts[name][key] == context[key]
        assert prompts['reactive_json']['instruction'] == POLICY
        assert prompts['reactive_native']['instruction'] == NATIVE_POLICY
        names = [a['name'] for a in context['available_actions']]
        for condition in ('history_proxy', 'reactive_native'):
            assert prompts[condition]['available_actions'] == names
            assert [t['name'] for t in rendered[condition][1]] == names
        assert rendered['reactive_json'][1] is None
