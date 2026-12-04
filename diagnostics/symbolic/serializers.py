"""Serialize bindings without copying raw observations into prompt metadata."""
from copy import deepcopy

def provenance_references(value):
    if isinstance(value, dict):
        return {k: provenance_references(v) for k, v in value.items() if k != 'raw_observation'}
    if isinstance(value, list):
        return [provenance_references(v) for v in value]
    return deepcopy(value)

def fields(value, prefix=()):
    if isinstance(value, dict):
        for key, child in value.items():
            yield from fields(child, prefix + (key,))
    elif isinstance(value, list):
        for i, child in enumerate(value):
            yield from fields(child, prefix + (i,))
    else:
        yield list(prefix), value

def value_type(value):
    return 'null' if value is None else type(value).__name__

def serialize_binding(binding, variant='complete', metadata_level='S1', selected_paths=None):
    if variant not in {'complete', 'directory', 'projection', 'provenance'}:
        raise ValueError('unknown serialization')
    if metadata_level not in {'S1', 'S2', 'S3', 'S4'}:
        raise ValueError('unknown metadata level')
    result = {'id': binding['id'], 'name': binding['name'], 'data_type': binding['data_type']}
    if metadata_level in {'S2','S3','S4'}: result['meaning'] = binding.get('meaning', '')
    if metadata_level in {'S3','S4'}: result['intention'] = binding.get('intention', '')
    if metadata_level == 'S4': result['producer'] = binding.get('producer', ''); result['provenance'] = provenance_references(binding.get('provenance', {}))
    if variant in {'complete', 'provenance'}:
        result['value'] = deepcopy(binding['value'])
    else:
        directory = [{'path': path, 'type': value_type(v)} for path,v in fields(binding['value'])]
        result['field_paths'] = directory
        if variant == 'projection':
            explicit = set(tuple(p) for p in (selected_paths or []))
            result['selected_values'] = [{'path': path, 'value': deepcopy(value)} for path,value in fields(binding['value']) if tuple(path) in explicit]
    if variant == 'provenance':
        result['source_reference'] = provenance_references(binding.get('provenance', {}))
    return result

def structural_paths(binding):
    """Expose human-readable labels and attributes, not opaque identifiers."""
    allowed = {'name','type','status','available','options','color','size','style','material','price','switch type','backlight','compatibility'}
    return [path for path,v in fields(binding['value']) if path and isinstance(path[-1], str) and path[-1].lower() in allowed and isinstance(v,(str,bool,int,float))]

def retrieve_observation(case, binding_id):
    """Explicit read of the original observed tool message; never included automatically."""
    binding = next((b for b in case['bindings'] if b['id'] == binding_id), None)
    if binding is None:
        raise KeyError(binding_id)
    index = binding['provenance']['message_index']
    message = case['observed_prefix'][index]
    if message.get('role') != 'tool' or message.get('id') != binding['provenance']['tool_call_id']:
        raise ValueError('archived observation provenance mismatch')
    return deepcopy(message)
