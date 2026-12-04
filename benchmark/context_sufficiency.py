def evaluate_sufficiency(required_ids, included_ids):
    required, included = set(required_ids), set(included_ids)
    missing = required - included
    return {'sufficient': not missing, 'missing_ids': sorted(missing), 'recall': len(required & included) / len(required) if required else 1.0, 'included_count': len(included)}
