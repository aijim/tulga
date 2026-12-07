import json
import unittest

from experiments.appworld_catalog_cache import split_catalog_prompt


class AppworldCatalogCacheTests(unittest.TestCase):
    def test_catalog_stays_stable_and_dynamic_data_is_separate(self):
        first = {'instruction': 'policy', 'available_actions': [{'name': 'read'}],
                 'goal': 'task', 'constraints': ['safe'], 'bindings': [], 'history': []}
        second = {**first, 'bindings': [{'id': 'x'}], 'history': [{'result': 'new'}]}
        one = split_catalog_prompt(json.dumps(first))
        two = split_catalog_prompt(json.dumps(second))
        self.assertEqual(one[0], two[0])
        self.assertEqual(one[0]['content'][0]['prompt_cache_breakpoint'], {'mode': 'explicit'})
        self.assertNotEqual(one[1], two[1])
        for original, messages in ((first, one), (second, two)):
            reconstructed = json.loads(messages[0]['content'][0]['text']) | json.loads(messages[1]['content'])
            self.assertEqual(reconstructed, original)

    def test_invalid_prompt_is_rejected(self):
        with self.assertRaises(ValueError):
            split_catalog_prompt('{}')
