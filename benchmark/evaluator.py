def evaluate_selection(expected, selected, stale_ids=()):
    expected, selected, stale_ids = set(expected), set(selected), set(stale_ids)
    tp = len(expected & selected)
    precision = tp / len(selected) if selected else (1.0 if not expected else 0.0)
    recall = tp / len(expected) if expected else 1.0
    return {'exact': float(expected == selected), 'precision': precision, 'recall': recall,
            'f1': 2 * precision * recall / (precision + recall) if precision + recall else 0.0,
            'stale_selected': float(bool(selected & stale_ids))}

def summarize(records):
    metrics = ('exact', 'precision', 'recall', 'f1', 'stale_selected')
    valid = [r for r in records if 'metrics' in r]
    return {'cases': len(records), 'evaluated': len(valid), 'errors': len(records) - len(valid),
            **{key: sum(r['metrics'][key] for r in valid) / len(valid) if valid else None for key in metrics}}
