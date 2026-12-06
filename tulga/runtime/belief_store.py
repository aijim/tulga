from copy import deepcopy

class BeliefStore:
    def __init__(self):
        self._entities = {}
        self._versions = {}

    def observe(self, entity_id, facts, evidence=None):
        if not isinstance(facts, dict):
            raise TypeError('facts must be a dictionary')
        self._entities.setdefault(entity_id, {}).update(deepcopy(facts))
        self._versions[entity_id] = self._versions.get(entity_id, 0) + 1
        return {'entity_id': entity_id, 'version': self._versions[entity_id], 'evidence': evidence}

    def get(self, entity_id, fields=None):
        entity = self._entities[entity_id]
        return deepcopy(entity if fields is None else {k: entity[k] for k in fields if k in entity})
