"""Apply dependency-based invalidation and report the affected bindings."""
def run(graph, store, changed_id, reason):
    return sorted(graph.invalidate(changed_id, store, reason))
