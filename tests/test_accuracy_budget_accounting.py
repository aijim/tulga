import unittest
from decimal import Decimal
from experiments.accuracy_budget_accounting import reservation, settlement


class AccuracyBudgetAccountingTests(unittest.TestCase):
    def test_short_request_and_usage(self):
        self.assertEqual(reservation('gpt-6.2-sol', 61995, 2048), Decimal('0.380455'))
        self.assertEqual(settlement('gpt-6.2-sol', 61995, 2048, {'usage': {'input_tokens': 15000, 'output_tokens': 100}}), Decimal('0.076'))

    def test_long_context_and_threshold(self):
        self.assertEqual(settlement('gpt-6.2-sol', 300000, 2048, {'usage': {'input_tokens': 272001, 'output_tokens': 100}}), Decimal('2.72151'))
        self.assertEqual(settlement('gpt-6.2-sol', 300000, 2048, {'usage': {'input_tokens': 272000, 'output_tokens': 100}}), Decimal('1.361'))

    def test_missing_or_excess_usage_remains_unsettled(self):
        for data in ({}, {'usage': {}}, {'usage': {'input_tokens': True, 'output_tokens': 0}}, {'usage': {'input_tokens': 15001, 'output_tokens': 1}}, {'usage': {'input_tokens': 1, 'output_tokens': 101}}):
            with self.assertRaises(ValueError):
                settlement('gpt-6.2-sol', 5000, 100, data)

    def test_provider_chat_usage_and_unknown_model(self):
        self.assertEqual(settlement('gpt-4.1-mini', 1000, 100, {'usage': {'prompt_tokens': 100, 'completion_tokens': 10}}), Decimal('0.000112'))
        with self.assertRaises(ValueError):reservation('unknown', 100, 100)
