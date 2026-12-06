from copy import deepcopy
from tulga.runtime.binding import Binding

class BindingStore:
    def __init__(self, artifact_store=None, artifact_threshold=4096):
        self.artifact_store=artifact_store
        self.artifact_threshold=artifact_threshold
        self._bindings = {}
        self._archived = {}
        self.data_loader = None
        self.data_provenance_loader = None

    def create_binding(self, binding):
        if isinstance(binding, dict):
            binding = Binding(**binding)
        if binding.id in self._bindings or binding.id in self._archived:
            raise ValueError(f'duplicate binding: {binding.id}')
        self._bindings[binding.id] = deepcopy(binding)
        return self.get_binding(binding.id)

    def contains(self,binding_id):
        return binding_id in self._bindings or binding_id in self._archived

    def get_binding(self, binding_id):
        binding=deepcopy(self._bindings[binding_id])
        if binding.storage=='artifact':
            if self.artifact_store is None:raise ValueError('artifact store unavailable')
            binding.value=self.artifact_store.get(binding.artifact_ref)
        elif binding.storage=='shared':
            if self.data_loader is None:raise ValueError('shared data store unavailable')
            binding.value=self.data_loader(binding.data_ref)
            if self.data_provenance_loader is not None:binding.provenance=self.data_provenance_loader(binding.data_ref)
        return binding

    def resolve_binding(self, binding_id, value, evidence=None):
        binding = self._bindings[binding_id]
        from tulga.agent.validator import validate_value
        validate_value(binding.data_type, value)
        stored_value=deepcopy(value);storage='inline';ref=None;metadata={}
        if self.artifact_store is not None:
            import json
            try:
                encoded=json.dumps(value,ensure_ascii=False,allow_nan=False)
                size=len(encoded.encode('utf-8')) if json.loads(encoded)==value else 0
            except (TypeError,ValueError,OverflowError):size=0
            if size>self.artifact_threshold:
                from tulga.runtime.artifacts.views import schema
                ref,size=self.artifact_store.put(value);stored_value=None;storage='artifact';metadata={'size_bytes':size,'schema':schema(value)}
        binding.value=stored_value;binding.storage=storage;binding.artifact_ref=ref;binding.data_ref=None;binding.metadata=metadata
        binding.resolution, binding.validity = 'resolved', 'valid'
        binding.version += 1
        if evidence is not None:
            binding.provenance.append(deepcopy(evidence))
        return self.get_binding(binding_id)

    update_binding = resolve_binding

    def bind_shared(self,binding_id,data_ref,value,requirement_id,evidence=None):
        from tulga.agent.validator import validate_value
        binding=self._bindings[binding_id];validate_value(binding.data_type,value)
        binding.value=None;binding.storage='shared';binding.artifact_ref=None;binding.data_ref=data_ref;binding.requirement_id=requirement_id
        binding.resolution='resolved';binding.validity='valid';binding.version+=1
        if evidence is not None:binding.provenance.append(deepcopy(evidence))
        return self.get_binding(binding_id)

    def invalidate_binding(self, binding_id, reason, status='stale'):
        if status not in {'stale', 'invalid'}:
            raise ValueError('status must be stale or invalid')
        binding = self._bindings[binding_id]
        binding.validity = status
        binding.provenance.append({'invalidation_reason': reason})
        return self.get_binding(binding_id)

    def export_binding(self, binding_id, target_scope, visibility=None):
        if visibility is not None and visibility not in ('local', 'descendants', 'global'):
            raise ValueError('invalid visibility')
        self._bindings[binding_id].scope = target_scope
        if visibility is not None:self._bindings[binding_id].visibility = visibility
        return self.get_binding(binding_id)

    def find_bindings(self, requirement='', scope=None):
        term = requirement.casefold()
        return [self.get_binding(b.id) for b in self._bindings.values()
                if (scope is None or b.scope == scope) and term in ' '.join((b.id, b.name, b.meaning)).casefold()]

    def archive_binding(self, binding_id):
        self._archived[binding_id] = self._bindings.pop(binding_id)

    def archived(self, binding_id):
        b=deepcopy(self._archived[binding_id])
        if b.storage=='artifact':
            if self.artifact_store is None:raise ValueError('artifact store unavailable')
            b.value=self.artifact_store.get(b.artifact_ref)
        elif b.storage=='shared':
            if self.data_loader is None:raise ValueError('shared data store unavailable')
            b.value=self.data_loader(b.data_ref)
            if self.data_provenance_loader is not None:b.provenance=self.data_provenance_loader(b.data_ref)
        return b
