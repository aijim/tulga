from copy import deepcopy

class ReferenceError(ValueError):
    pass

def resolve_reference(store, ref):
    if not isinstance(ref, dict) or set(ref) != {'binding', 'path'} or not isinstance(ref['binding'], str) or not isinstance(ref['path'], list):
        raise ReferenceError('reference must contain binding and path list')
    try:
        b = store.get(ref['binding'])
    except KeyError as exc:
        raise ReferenceError(f"unknown binding: {ref['binding']}") from exc
    if b.resolution != 'resolved' or b.validity != 'valid':
        raise ReferenceError('binding is unresolved or invalid')
    return project_path(b.value, ref['path'])

def project_path(value, path):
    """Project a value using the same field/index rules as binding references."""
    if not isinstance(path, list):
        raise ReferenceError('path must be a list')
    for part in path:
        if isinstance(value, dict) and isinstance(part, str) and part in value:
            value = value[part]
        elif isinstance(value, list) and type(part) is int and 0 <= part < len(value):
            value = value[part]
        else:
            raise ReferenceError(f'field or index does not exist: {part!r}')
    return deepcopy(value)

def resolve_arguments(store, value):
    if isinstance(value, dict):
        if '$ref' in value:
            if set(value) != {'$ref'}:
                raise ReferenceError('reference cannot have additional keys')
            return resolve_reference(store, value['$ref'])
        return {k: resolve_arguments(store, v) for k, v in value.items()}
    if isinstance(value, list):
        return [resolve_arguments(store, v) for v in value]
    return deepcopy(value)
