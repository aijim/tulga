from collections import defaultdict, deque

class DependencyGraph:
    def __init__(self):
        self._edges = defaultdict(set)

    def add(self, source, dependent):
        if source == dependent or source in self.descendants(dependent):
            raise ValueError('dependency cycle')
        self._edges[source].add(dependent)

    def descendants(self, source):
        seen, queue = set(), deque(self._edges[source])
        while queue:
            item = queue.popleft()
            if item not in seen:
                seen.add(item)
                queue.extend(self._edges[item])
        return seen

    def invalidate(self, source, store, reason):
        affected = self.descendants(source)
        for binding_id in sorted(affected):
            store.invalidate_binding(binding_id, reason)
        return affected
