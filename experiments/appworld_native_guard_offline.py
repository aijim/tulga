"""Offline check that native AppWorld actions are recorded and budgeted."""
import json
import os
import sys
import tempfile
from unittest.mock import patch

from agent.model_client import ModelResponse, OpenAIResponsesClient
from experiments.performance_appworld_runner import main


def main_check():
    os.environ['OPENAI_API_KEY'] = 'offline-fixture'
    counts = []

    def complete_tools(client, prompt, tools):
        counts.append(len(tools))
        return ModelResponse('', 10, 5, 0.1,
            {'service_tier': 'default', 'usage': {'input_tokens': 10, 'output_tokens': 5}},
            [{'id': 'fixture', 'name': 'supervisor__complete_task',
              'arguments': '{"arguments_json":"{}"}'}])

    with tempfile.TemporaryDirectory() as directory, \
         patch.object(OpenAIResponsesClient, 'complete_tools', complete_tools), \
         patch.object(sys, 'argv', ['runner', '--task', '50e1ac9_1', '--condition', 'R',
             '--output-dir', directory, '--ledger', directory + '/ledger', '--model', 'gpt-5.6-luna',
             '--decision-budget', '1', '--interface', 'native',
             '--experiment-prefix', 'offline-native-guard']):
        main()
        with open(directory + '/50e1ac9_1_R.json') as stream:
            result = json.load(stream)
        with open(directory + '/50e1ac9_1_R_inferences.json') as stream:
            calls = json.load(stream)
        with open(directory + '/ledger') as stream:
            ledger = json.load(stream)
        assert result['world_completed'] and result['status'] == 'completed' and len(calls) == len(ledger) == 1
        assert result['termination_reason'] == 'appworld_submission'
        assert len(calls[0]['request_snapshot']['tools']) == counts[0]
        assert calls[0]['response_snapshot']['usage']['input_tokens'] == 10
        print('native action, official evaluation path and inference accounting passed')


if __name__ == '__main__':
    main_check()
