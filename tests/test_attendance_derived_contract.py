"""Regression for the recorded derived-rule contract and error feedback."""
from copy import deepcopy

import pytest

from tulga.adapters.workplace.table_processing import TableProcessingBackend
from tulga.runtime.data_processing.table import transform


TABLE = {'schema': {'Clock-in': 'string', 'Clock-out': 'string'}, 'rows': [
    {'Clock-in': '09:00', 'Clock-out': '17:30'},
    {'Clock-in': '09:01', 'Clock-out': '18:00'},
]}
RULES = [
    {'function': 'time_difference', 'start': 'Clock-in', 'end': 'Clock-out', 'as': 'minutes'},
    {'function': 'time_between', 'column': 'Clock-out', 'lower': '17:30', 'upper': '18:00', 'inclusive': True, 'as': 'on_time'},
    {'function': 'time_after', 'column': 'Clock-in', 'threshold': '09:00', 'as': 'late'},
]


def derive(rules):
    return {'operation': 'derive', 'missing': 'reject', 'derived': rules}


def test_derived_rule_contract_and_recorded_invalid_variants():
    description = next(x['description'] for x in TableProcessingBackend().list_capabilities() if x['name'] == 'process_table')
    assert 'every rule must include a function field' in description
    assert 'time_difference {function,start,end,as}' in description
    for alias in ('rule', 'op'):
        rule = deepcopy(RULES[0]); rule[alias] = rule.pop('function')
        with pytest.raises(ValueError, match='each derived rule requires function'):
            transform(TABLE, derive([rule]))
    rule = deepcopy(RULES[0]); rule.update(operation='time_difference', op='time_difference', kind='time_difference', type='time_difference')
    with pytest.raises(ValueError) as error:
        transform(TABLE, derive([rule]))
    assert 'required fields' in str(error.value) and 'unexpected' in str(error.value)
    assert all(name in str(error.value) for name in ('operation', 'op', 'kind', 'type'))
    output, _ = transform(TABLE, derive(RULES))
    assert [(r['minutes'], r['on_time'], r['late']) for r in output['rows']] == [(510, 1, 0), (539, 1, 1)]
