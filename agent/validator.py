import re

def validate_value(data_type, value):
    types = {'str': str, 'string': str, 'int': int, 'integer': int, 'float': (int, float), 'number': (int, float), 'bool': bool, 'boolean': bool, 'dict': dict, 'object': dict, 'list': list, 'entityref': str}
    key = data_type.strip().lower()
    match = re.fullmatch(r'list\[(.+)\]', key)
    if match:
        if not isinstance(value, list):
            raise TypeError(f'expected {data_type}')
        for item in value:
            validate_value(match.group(1), item)
    elif key.startswith('entityref['):
        if not isinstance(value, str):
            raise TypeError(f'expected {data_type}')
    elif key in types and (not isinstance(value, types[key]) or (key in {'int', 'integer', 'float', 'number'} and isinstance(value, bool))):
        raise TypeError(f'expected {data_type}')
    elif key not in types and key not in {'any', 'json'}:
        raise ValueError(f'unsupported data type: {data_type}')
    return True

def validate_selection(selection, candidate_ids):
    if not isinstance(selection, list) or any(not isinstance(x, str) for x in selection):
        raise ValueError('selected_binding_ids must be a list of strings')
    if len(selection) != len(set(selection)) or not set(selection) <= set(candidate_ids):
        raise ValueError('selection contains duplicate or unknown IDs')
    return selection
