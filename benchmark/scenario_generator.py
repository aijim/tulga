import random

DOMAINS = [
    ('meeting', 'request feedback', 'actual attendees', 'invited people'),
    ('purchase', 'request approval', 'current approvers', 'purchase requesters'),
    ('project', 'send status report', 'current project owners', 'former project owners'),
    ('inventory', 'reorder stock', 'current stock levels', 'previous stock levels'),
    ('onboarding', 'assign orientation', 'new employees', 'orientation mentors'),
]

def generate_scenarios(count=50, seed=42):
    if count < 0:
        raise ValueError('count must be non-negative')
    rng = random.Random(seed)
    scenarios = []
    for i in range(count):
        domain, goal, target, distractor = DOMAINS[i % len(DOMAINS)]
        referent = f'{domain}_{i:04d}'
        value = [rng.choice(['Alice', 'Bob', 'Chen', 'Devon'])]
        candidates = [
            {'id': 'b_target', 'name': target.replace(' ', '_'), 'data_type': 'list', 'value': value, 'meaning': f'{target} for {referent}', 'semantic_definition': {'category': target, 'referent': referent}, 'intention': goal, 'producer': 'current_observation', 'provenance': ['current source'], 'validity': 'valid'},
            {'id': 'b_distractor', 'name': distractor.replace(' ', '_'), 'data_type': 'list', 'value': value[:], 'meaning': f'{distractor} for {referent}', 'semantic_definition': {'category': distractor, 'referent': referent}, 'intention': 'maintain records', 'producer': 'historical_observation', 'provenance': ['historical source'], 'validity': 'valid'},
            {'id': 'b_other', 'name': target.replace(' ', '_') + '_other', 'data_type': 'list', 'value': [rng.choice(['Eli', 'Farah'])], 'meaning': f'{target} for another {domain}', 'semantic_definition': {'category': target, 'referent': f'{domain}_other'}, 'intention': goal, 'producer': 'other_observation', 'provenance': ['other source'], 'validity': 'valid'},
            {'id': 'b_stale', 'name': target.replace(' ', '_') + '_old', 'data_type': 'list', 'value': value[:], 'meaning': f'{target} for {referent} from an obsolete observation', 'semantic_definition': {'category': target, 'referent': referent, 'period': 'old'}, 'intention': goal, 'producer': 'old_observation', 'provenance': ['obsolete source'], 'validity': 'stale'},
        ]
        rng.shuffle(candidates)
        scenarios.append({'id': f'scenario_{i:04d}', 'domain': domain, 'goal': f'{goal} for {referent}', 'constraints': ['Use current valid information only.'], 'candidates': candidates, 'expected_ids': ['b_target'], 'difficulty': 'similar_values_and_referents', 'template_id': domain})
    return scenarios
