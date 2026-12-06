import json
from tulga.agent.validator import validate_selection

class Planner:
    def __init__(self, model):
        self.model = model

    def select_bindings(self, prompt, candidate_ids):
        response = self.model.complete(prompt)
        try:
            parsed = json.loads(response.text)
            selected = validate_selection(parsed['selected_binding_ids'], candidate_ids)
        except (json.JSONDecodeError, KeyError, TypeError) as exc:
            raise ValueError('model did not return a valid selection object') from exc
        return selected, response

def unresolved_requirements(bindings):
    return [b.id for b in bindings if b.resolution != 'resolved' or b.validity != 'valid']
