import json
import unittest
from pathlib import Path
from types import SimpleNamespace
from runtime.execution_binding.store import ExecutionBindings
from runtime.execution_binding.references import resolve_reference, resolve_arguments, ReferenceError
from runtime.execution_binding.tool_results import bind_tool_result
from runtime.execution_binding.operations import derive

class ExecutionBindingTests(unittest.TestCase):
    def setUp(self):
        self.store = ExecutionBindings()

    def test_real_order_result_exact_and_reference(self):
        data = json.loads(Path('results/tau2_comparison/history_0.json').read_text())
        raw = data['simulation']['messages'][9]['content']
        self.store.create({'id': 'order', 'name': 'order details', 'data_type': 'object'})
        msg = SimpleNamespace(id='c1', content=raw, error=False, execution_status='executed')
        bind_tool_result(self.store, 'order', msg, {'name': 'get_order_details', 'arguments': {'order_id': '#W2378156'}})
        b = self.store.get('order')
        self.assertEqual(b.value, json.loads(raw))
        self.assertEqual(resolve_reference(self.store, {'binding': 'order', 'path': ['items', 0, 'item_id']}), json.loads(raw)['items'][0]['item_id'])
        self.assertEqual(b.provenance[-1]['raw_observation'], raw)
        self.assertEqual(resolve_arguments(self.store, {'order': {'$ref': {'binding': 'order', 'path': ['order_id']}}, 'ids': ['literal']}), {'order': '#W2378156', 'ids': ['literal']})
        with self.assertRaises(ValueError):
            self.store.create({'id': 'order', 'name': 'other'})

    def test_failure_does_not_resolve(self):
        self.store.create({'id': 'failed', 'name': 'result'})
        msg = SimpleNamespace(id='c2', content='Error: missing', error=True, execution_status='executed')
        bind_tool_result(self.store, 'failed', msg, {'name': 'query'})
        self.assertEqual(self.store.get('failed').resolution, 'unresolved')
        self.assertEqual(self.store.get('failed').validity, 'invalid')
        self.assertEqual(self.store.get('failed').provenance[-1]['raw_observation'], 'Error: missing')
        with self.assertRaises(ReferenceError):
            resolve_reference(self.store, {'binding': 'failed', 'path': []})

    def test_incremental_and_reference_errors(self):
        self.store.create({'id': 'a', 'name': 'a', 'data_type': 'list'})
        self.store.create({'id': 'b', 'name': 'b'})
        self.store.resolve('a', [1, 2], {'source': 'obs'})
        self.store.resolve('b', 'unchanged', {'source': 'obs'})
        self.store.update('a', [3], {'source': 'next'}, expected_version=1)
        self.assertEqual(self.store.get('b').value, 'unchanged')
        with self.assertRaises(ValueError): self.store.update('a', [], {}, expected_version=1)
        with self.assertRaises(ValueError): self.store.update('a', [], {}, expected_version=True)
        for ref in ({'binding': 'missing', 'path': []}, {'binding': 'a', 'path': [3]}, {'binding': 'a', 'path': [-1]}, {'binding': 'a', 'path': ['x']}):
            with self.assertRaises(ReferenceError): resolve_reference(self.store, ref)
        with self.assertRaises(TypeError): self.store.update('a', 'bad', {}, expected_version=2)

    def test_generic_operations_with_real_product(self):
        data = json.loads(Path('results/tau2_comparison/history_3.json').read_text())
        raw = data['simulation']['messages'][9]['content']
        self.store.create({'id': 'product', 'name': 'product'})
        bind_tool_result(self.store, 'product', SimpleNamespace(id='c3', content=raw, error=False, execution_status='executed'), {'name': 'get_product_details'})
        variants = {'binding': 'product', 'path': ['variants']}
        derive(self.store, 'filter', variants, {'id': 'available', 'name': 'available variants'}, path=['available'], equals=True)
        n = derive(self.store, 'count', {'binding': 'available', 'path': []}, {'id': 'count', 'name': 'number available', 'data_type': 'int'})
        self.assertEqual(n.value, 10)
        self.assertEqual(n.dependencies, ['available'])
        derive(self.store, 'get_field', {'binding': 'product', 'path': []}, {'id': 'name', 'name': 'name'}, path=['name'])
        self.assertEqual(self.store.get('name').value, 'T-Shirt')
        derive(self.store, 'select', {'binding': 'available', 'path': []}, {'id': 'prices', 'name': 'prices'}, path=['price'])
        derive(self.store, 'sum', {'binding': 'prices', 'path': []}, {'id': 'total', 'name': 'total'})
        derive(self.store, 'sort', {'binding': 'prices', 'path': []}, {'id': 'sorted', 'name': 'sorted'})
        derive(self.store, 'compare', {'binding': 'count', 'path': []}, {'id': 'comparison', 'name': 'comparison'}, operator='eq', value=10)
        self.assertTrue(self.store.get('comparison').value)
        with self.assertRaises(ValueError): derive(self.store, 'filter', variants, {'id': 'bad', 'name': 'bad'}, path=['missing'], equals=True)
        with self.assertRaises(KeyError): self.store.get('bad')

    def test_probe_cases_use_saved_observations(self):
        from experiments.reference_selection_probe import cases as reference_cases
        from experiments.operation_selection_probe import cases as operation_cases
        self.assertEqual(len(reference_cases()), 15)
        self.assertEqual(len(operation_cases()), 5)

if __name__ == '__main__': unittest.main()
