import json
import unittest
from pathlib import Path
try:
    from tau2.data_model.message import AssistantMessage
    from experiments.state_sufficiency import corrected, observed_events, transition, decision_messages
    AVAILABLE = True
except ImportError:
    AVAILABLE = False

@unittest.skipUnless(AVAILABLE, 'install pinned tau2')
class DiagnosticTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = [json.loads(line) for line in Path('datasets/state_sufficiency/cases.jsonl').read_text().splitlines()]

    def test_cases_are_prefixes_and_corrections_are_lossless(self):
        self.assertEqual(len(self.cases), 20)
        for case in self.cases:
            raw = json.loads(Path(case['source']).read_text())['simulation']['messages']
            self.assertEqual(case['history'], observed_events(raw[:case['decision_message_index']]))
            self.assertEqual(case['history'], case['old_history'] + case['recent_history'])
            for semantic, name in ((False, 'corrected_ordinary'), (True, 'corrected_semantic')):
                self.assertEqual(case[name], corrected(case['old_history'], semantic))
                self.assertEqual([b['value'] for b in case[name]], case['old_history'])
            self.assertEqual(case['review_status'], 'pending_independent_human_review')

    def test_local_replay_accepts_observed_prefix(self):
        self.assertEqual(transition(self.cases[0], AssistantMessage.text('Can you confirm?')), [])

    def test_decision_prompt_excludes_record_metadata(self):
        case = dict(self.cases[0], source_reward='HIDDEN_REWARD_SENTINEL')
        for mode in ('history', 'corrected_ordinary', 'corrected_semantic'):
            state = None if mode == 'history' else case[mode]
            prompt = decision_messages(case, mode, state)
            self.assertNotIn('HIDDEN_REWARD_SENTINEL', json.dumps([m.model_dump(mode='json') for m in prompt]))

if __name__ == '__main__':
    unittest.main()
