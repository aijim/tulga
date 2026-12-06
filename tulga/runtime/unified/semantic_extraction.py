"""Standalone interpretation of explicitly supplied source information."""
import json
import re
from copy import deepcopy

from tulga.agent.validator import validate_value
from tulga.runtime.unified.neural_mapping import MappingContext, NeuralRequest, invoke_neural
from tulga.runtime.unified.redaction import redact


INSTRUCTION = ('Extract only supported information from this reply. Return JSON '
               '{"status":"resolved|clarify","value":...,"question":...}. Never guess.')


def map_input(request, invocation_id):
    """Preserve the established interpretation prompt without task history."""
    prompt = {'instruction': INSTRUCTION, 'requirement': request.objective,
              'expected_type': request.inputs['expected_type'],
              'observation': deepcopy(request.inputs['observation'])}
    return prompt, None, MappingContext(invocation_id, (), (), request.output_contract)


def map_output(response, context):
    if context.output_contract != 'semantic-interpretation':
        raise ValueError('unsupported semantic output contract')
    text = response.text.strip()
    match = re.fullmatch(r'```(?:json)?\s*([\s\S]*?)\s*```', text)
    result = json.loads(match.group(1) if match else text)
    if not isinstance(result, dict) or result.get('status') not in ('resolved', 'clarify'):
        raise ValueError('invalid interpretation')
    return result


def interpret_information(client, observation, requirement, expected_type, *, source_references=(),
                          input_mapper=map_input, output_mapper=map_output, trace=None, _validate_result=True):
    """Interpret declared inputs and return a proposal with invocation provenance.

    Source references are trusted caller-provided provenance, not credentials or
    authorization. The caller is responsible for acquiring authorized source data.
    """
    if not isinstance(source_references, (list, tuple)) or any(not isinstance(ref, str) or not ref for ref in source_references):
        raise ValueError('source references must be non-empty strings')
    record = trace if trace is not None else {}
    request = NeuralRequest(requirement, {'observation': observation, 'expected_type': expected_type},
                            (), 'semantic-interpretation')
    result, context = invoke_neural(client, request, input_mapper, output_mapper, trace=record, purpose='semantic')
    if not isinstance(result, dict) or result.get('status') not in ('resolved', 'clarify'):
        record['failure'] = {'stage': 'semantic_validation', 'type': 'ValueError', 'message': 'invalid interpretation'}
        raise ValueError('invalid interpretation')
    if result['status'] == 'resolved' and _validate_result:
        try:
            validate_value(expected_type, result.get('value'))
        except (TypeError, ValueError) as exc:
            record['failure'] = {'stage': 'semantic_validation', 'type': type(exc).__name__, 'message': redact(str(exc))}
            raise
    provenance = {'source_references': list(source_references),
                  'invocation_id': context.invocation_id, 'source': 'model interpretation'}
    if record.get('model_id'):
        provenance['model_id'] = record['model_id']
    return {'result': result, 'provenance': provenance}
