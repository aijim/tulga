import json

CONDITIONS = ('id_value', 'name', 'description', 'definition', 'intention', 'provenance', 'natural_language')

def render_scenario(scenario, condition):
    if condition not in CONDITIONS:
        raise ValueError(f'unknown condition: {condition}')
    common = ['id', 'data_type', 'value', 'validity']
    level = {'id_value': 0, 'name': 1, 'description': 2, 'definition': 3, 'intention': 4, 'provenance': 5, 'natural_language': 5}[condition]
    fields = common + (['name'] if level >= 1 else []) + (['meaning'] if level >= 2 else []) + (['semantic_definition'] if level >= 3 else []) + (['intention'] if level >= 4 else []) + (['producer', 'provenance'] if level >= 5 else [])
    candidates = [{k: b[k] for k in fields} for b in scenario['candidates']]
    if condition == 'natural_language':
        candidates = ['; '.join(f'{k}: {json.dumps(v, ensure_ascii=False, sort_keys=True)}' for k, v in candidate.items()) for candidate in candidates]
    data = {'goal': scenario['goal'], 'constraints': scenario['constraints'], 'candidates': candidates}
    return ('Select every binding required to achieve the goal. Return only a JSON object '
            'with a selected_binding_ids array. Do not select stale or invalid information.\n\n' + json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2))
