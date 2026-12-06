from copy import deepcopy
from tulga.runtime.execution_binding.references import resolve_reference

OPS = {'get_field', 'select', 'filter', 'count', 'sum', 'compare', 'sort'}

def _field(value, path):
    for key in path:
        if isinstance(value, dict) and isinstance(key, str) and key in value:
            value = value[key]
        elif isinstance(value, list) and type(key) is int and 0 <= key < len(value):
            value = value[key]
        else:
            raise ValueError('invalid operation field path')
    return value

def _items(value):
    if isinstance(value, dict):
        return list(value.values())
    if isinstance(value, list):
        return value
    raise TypeError('operation needs a list or object')

def derive(store, op, input_ref, output, **params):
    if op not in OPS:
        raise ValueError('unknown deterministic operation')
    value = resolve_reference(store, input_ref)
    path = params.get('path', [])
    if not isinstance(path, list):
        raise ValueError('path must be a list')
    if op == 'get_field':
        result = _field(value, path)
    elif op in {'select', 'filter'}:
        items = _items(value)
        if op == 'select':
            result = [_field(item, path) for item in items]
        else:
            result = [item for item in items if _field(item, path) == params.get('equals') and type(_field(item, path)) is type(params.get('equals'))]
    elif op == 'count':
        result = len(_items(value))
    elif op == 'sum':
        items = _items(value)
        if any(type(x) not in (int, float) for x in items):
            raise TypeError('sum requires numeric elements')
        result = sum(items)
    elif op == 'compare':
        comparator = params.get('operator', 'eq')
        other = params.get('value')
        if comparator not in {'eq', 'ne', 'lt', 'le', 'gt', 'ge'}:
            raise ValueError('invalid comparator')
        import operator
        result = {'eq': operator.eq, 'ne': operator.ne, 'lt': operator.lt, 'le': operator.le, 'gt': operator.gt, 'ge': operator.ge}[comparator](value, other)
    else:
        items = _items(value)
        if type(params.get('reverse', False)) is not bool:
            raise TypeError('reverse must be a boolean')
        result = sorted(items, key=lambda x: _field(x, path), reverse=params.get('reverse', False))
    provenance = {'operation': op, 'input': deepcopy(input_ref), 'parameters': deepcopy(params)}
    # Validate the whole derived result before creating an output binding.
    from tulga.agent.validator import validate_value
    validate_value(output.get('data_type', 'json'), result)
    store.create(output, provenance)
    return store.resolve(output['id'], result, provenance, dependencies=[input_ref['binding']])
