"""Evaluate proposed information requirements against an annotated set."""
from benchmark.evaluator import evaluate_selection

def evaluate_requirements(expected_ids, proposed_ids):
    return evaluate_selection(expected_ids, proposed_ids)
