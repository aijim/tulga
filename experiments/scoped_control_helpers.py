"""Small, model-independent validation helpers for the experimental bridge."""
from copy import deepcopy
from runtime.execution_binding.references import project_path, resolve_reference
from runtime.unified.core import ScopedStore
from runtime.unified.redaction import redact

ROOT_ONLY_ACTIONS = frozenset({'supervisor__complete_task'})


def authorize_action(runtime, frame, name):
    if name in ROOT_ONLY_ACTIONS and runtime.frames[frame].parent is not None:
        raise PermissionError('task completion is available only in the root scope')


def visible_capabilities(runtime, frame, capabilities):
    return [item for item in capabilities
            if runtime.frames[frame].parent is None or item['name'] not in ROOT_ONLY_ACTIONS]


def local_finish(decision):
    if 'result' not in decision:
        raise ValueError('local finish requires an explicit result')
    return {'result': decision['result']}


def local_inputs(runtime, frame, inputs):
    """Render explicit inputs and previous experience, not scheduling state."""
    mapped = {k: deepcopy(v) for k, v in inputs.items() if k not in ('index', 'carry')}
    previous = inputs.get('carry')
    if isinstance(previous, dict) and set(previous) == {'$ref'}:
        previous = resolve_reference(ScopedStore(runtime, frame), previous['$ref'])
    mapped['experience'] = deepcopy(previous)
    return mapped


def capture_scope_trace(runtime, frame, history):
    """Capture this scope's decisions and observations, excluding its prompt inputs."""
    bid = frame + ':execution_trace'
    runtime.create_binding(frame, {'id': bid, 'name': 'local execution trace', 'data_type': 'json'})
    trace = redact({'frame': frame, 'events': deepcopy(history)})
    runtime.resolve_binding(frame, bid, trace, {'source': 'goal runner execution trace'})
    return {'$ref': {'binding': bid, 'path': []}}


def hydrate(value, values):
    if isinstance(value, dict):
        if '$binding' in value:
            if set(value) - {'$binding', 'path'}:
                raise ValueError('invalid binding reference')
            return project_path(values[value['$binding']], value.get('path', []))
        if '$concat' in value:
            if set(value) != {'$concat'} or not isinstance(value['$concat'], list) or not value['$concat']:
                raise ValueError('concat requires a nonempty list of collections')
            result = []
            for part in value['$concat']:
                collection = hydrate(part, values)
                if not isinstance(collection, list):
                    raise TypeError('concat operands must be lists')
                result.extend(collection)
            return result
        return {k: hydrate(v, values) for k, v in value.items()}
    if isinstance(value, list):
        return [hydrate(v, values) for v in value]
    return value
