"""Measure whether a projected context includes the required binding IDs."""
from benchmark.context_sufficiency import evaluate_sufficiency

def evaluate_projection(required_ids, projected_bindings):
    return evaluate_sufficiency(required_ids, [b['id'] for b in projected_bindings])
