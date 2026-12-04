from dataclasses import dataclass, field, asdict
from typing import Any

@dataclass
class Binding:
    id: str
    name: str
    data_type: str
    value: Any = None
    meaning: str = ''
    intention: str = ''
    semantic_definition: dict = field(default_factory=dict)
    scope: str = 'root'
    visibility: str = 'descendants'
    producer: str = ''
    provenance: list = field(default_factory=list)
    dependencies: list[str] = field(default_factory=list)
    resolution: str = 'unresolved'
    validity: str = 'valid'
    version: int = 0
    update_policy: str = 'refresh_on_correction'
    storage: str | None = None
    artifact_ref: str | None = None
    metadata: dict = field(default_factory=dict)
    requirement_id: str | None = None
    data_ref: str | None = None

    def __post_init__(self):
        if self.storage is None:self.storage='unresolved' if self.resolution=='unresolved' else 'inline'
        if self.storage not in {'unresolved','inline','artifact','shared'}:raise ValueError('invalid binding storage')
        if (self.storage=='unresolved') != (self.resolution=='unresolved'):raise ValueError('storage and resolution mismatch')
        if self.storage=='artifact' and (not self.artifact_ref or self.value is not None):raise ValueError('invalid artifact binding')
        if self.storage!='artifact' and self.artifact_ref is not None:raise ValueError('unexpected artifact reference')
        if self.storage=='shared' and (not self.data_ref or self.value is not None):raise ValueError('invalid shared binding')
        if self.storage!='shared' and self.data_ref is not None:raise ValueError('unexpected data reference')
        if not self.id or not self.name or not self.data_type:
            raise ValueError('id, name and data_type are required')
        if self.resolution not in {'unresolved', 'resolved'} or self.validity not in {'valid', 'stale', 'invalid'}:
            raise ValueError('invalid lifecycle state')
        if self.visibility not in {'local', 'descendants', 'global'}:
            raise ValueError('invalid visibility')

    def as_dict(self):
        return asdict(self)
