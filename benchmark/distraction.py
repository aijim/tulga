from copy import deepcopy

def add_distractors(scenario, count):
    if count < 0:
        raise ValueError('count must be non-negative')
    result = deepcopy(scenario)
    for i in range(count):
        result['candidates'].append({'id': f'distraction_{i}', 'name': f'unrelated_record_{i}', 'data_type': 'list', 'value': [f'other_{i}'], 'meaning': f'Unrelated information {i}', 'semantic_definition': {'referent': f'other_{i}'}, 'intention': 'unrelated task', 'producer': 'unrelated', 'provenance': [], 'validity': 'valid'})
    return result
