"""Offline, non-workplace reactive example using a supplied local CSV file.

The canned model decisions demonstrate execution and exact reference transfer;
no model service is contacted and no autonomous accuracy is claimed.
"""
import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from tulga import TulgaAgent


class CSVBackend:
    def __init__(self, source):
        self.source = Path(source).resolve()

    def list_capabilities(self):
        return [{'name': 'read_csv', 'description': 'Read authorized amount values from the configured CSV.',
                 'inputs': {'path': 'str'}, 'execution_type': 'immutable_read'}]

    def validate(self, name, args):
        if name != 'read_csv' or set(args) != {'path'} or Path(args['path']).resolve() != self.source:
            raise PermissionError('only the configured CSV can be read')
        return dict(args)

    def execute(self, name, args, execution_id):
        self.validate(name, args)
        with self.source.open(newline='', encoding='utf-8') as stream:
            values = [row['amount'] for row in csv.DictReader(stream)]
        spec = json.dumps({'operation': 'sum', 'values': values, 'places': 2, 'rounding': 'half_even'})
        return {'status': 'completed', 'value': {'spec_json': spec}}


class RecordedModel:
    def __init__(self, source):
        reference = {'$ref': {'binding': 'example:action_1', 'path': ['value', 'spec_json']}}
        self.decisions = iter([
            {'kind': 'tool', 'name': 'read_csv', 'arguments': {'path': str(source)}},
            {'kind': 'tool', 'name': 'calculate_exact', 'arguments': {'spec_json': reference}},
            {'kind': 'respond', 'text': 'Total: 3.30'},
        ])

    def complete(self, prompt):
        return SimpleNamespace(text=json.dumps(next(self.decisions)), input_tokens=None,
                               output_tokens=None, latency_seconds=0.0, raw=None)


def main():
    with TemporaryDirectory() as directory:
        source = Path(directory) / 'amounts.csv'
        source.write_text('amount\n1.10\n2.20\n', encoding='utf-8')
        agent = TulgaAgent(RecordedModel(source), CSVBackend(source))
        task = agent.submit('Read the CSV and calculate the total.', task_id='example')
        agent.advance()
        calculation = next(item for item in agent.outputs(task, include_intermediate=True)
                           if item['id'] == 'example:action_2')
        assert calculation['value']['value'] == '3.30'
        print(agent.outputs(task)[0]['value'])


if __name__ == '__main__':
    main()
