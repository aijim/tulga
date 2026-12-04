from copy import deepcopy
from dataclasses import asdict, dataclass, field
from typing import Any
from agent.validator import validate_value

@dataclass
class ExecutionBinding:
    id: str
    name: str
    data_type: str = 'json'
    meaning: str = ''
    intention: str = ''
    value: Any = None
    resolution: str = 'unresolved'
    validity: str = 'valid'
    version: int = 0
    provenance: list = field(default_factory=list)
    dependencies: list[str] = field(default_factory=list)

class ExecutionBindings:
    def __init__(self):
        self._items = {}
        self.changes = []

    def get(self, binding_id):
        return deepcopy(self._items[binding_id])

    def all(self):
        return [asdict(b) for b in self._items.values()]

    def create(self, spec, provenance=None):
        allowed = {'id', 'name', 'data_type', 'meaning', 'intention'}
        if not isinstance(spec, dict) or set(spec) - allowed:
            raise ValueError('invalid binding specification')
        b = ExecutionBinding(**spec)
        if not isinstance(b.id, str) or not b.id or not isinstance(b.name, str) or not b.name:
            raise ValueError('binding id and name are required')
        if b.id in self._items:
            raise ValueError(f'binding already exists: {b.id}')
        allowed_types = {'json', 'any', 'str', 'string', 'int', 'integer', 'float', 'number', 'bool', 'boolean', 'dict', 'object', 'list'}
        if not isinstance(b.data_type, str) or b.data_type.lower() not in allowed_types:
            raise ValueError('unsupported binding data type')
        if provenance is not None:
            b.provenance.append(deepcopy(provenance))
        self._items[b.id] = b
        self.changes.append({'operation': 'create', 'id': b.id, 'provenance': deepcopy(provenance)})
        return self.get(b.id)

    def resolve(self, binding_id, value, provenance, dependencies=()):
        b = self._items[binding_id]
        if b.resolution != 'unresolved' or b.validity != 'valid':
            raise ValueError('binding must be unresolved and valid')
        validate_value(b.data_type, value)
        b.value = deepcopy(value)
        b.resolution = 'resolved'
        b.version += 1
        b.provenance.append(deepcopy(provenance))
        b.dependencies = list(dict.fromkeys(dependencies))
        self.changes.append({'operation': 'resolve', 'id': b.id, 'version': b.version, 'provenance': deepcopy(provenance)})
        return self.get(binding_id)

    def update(self, binding_id, value, provenance, expected_version):
        b = self._items[binding_id]
        if type(expected_version) is not int or b.version != expected_version or b.resolution != 'resolved' or b.validity != 'valid':
            raise ValueError('binding update version or lifecycle mismatch')
        validate_value(b.data_type, value)
        b.value = deepcopy(value)
        b.version += 1
        b.provenance.append(deepcopy(provenance))
        self.changes.append({'operation': 'update', 'id': b.id, 'version': b.version, 'provenance': deepcopy(provenance)})
        return self.get(binding_id)

    def invalidate(self, binding_id, reason, provenance=None):
        b = self._items[binding_id]
        if not isinstance(reason, str) or not reason:
            raise ValueError('reason is required')
        b.validity = 'invalid'
        b.provenance.append({'invalidation_reason': reason})
        if provenance is not None:
            b.provenance.append(deepcopy(provenance))
        self.changes.append({'operation': 'invalidate', 'id': b.id, 'reason': reason})
        return self.get(binding_id)
