"""Minimal, invocation-scoped mapping values shared by neural callers.

These values do not store information or grant access. Reactive decisions and
one semantic interpretation use the shared invocation function below.
"""
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class NeuralRequest:
    objective: str
    inputs: dict[str, Any]
    capabilities: tuple[dict[str, Any], ...]
    output_contract: str


@dataclass(frozen=True)
class ExposedReference:
    binding_id: str
    version: int
    data_ref: str | None
    artifact_ref: str | None


@dataclass(frozen=True)
class MappingContext:
    invocation_id: str
    references: tuple[ExposedReference, ...]
    capabilities: tuple[str, ...]
    output_contract: str


def map_prompt_input(request, invocation_id):
    """Pass an already constructed purpose-specific prompt through unchanged."""
    from copy import deepcopy
    return deepcopy(request.inputs['prompt']), None, MappingContext(invocation_id, (), (), request.output_contract)


def invoke_neural(client, request, input_mapper, output_mapper, *, trace=None, purpose=None):
    """Map one request, invoke one guarded model, and map its response.

    The returned context describes this invocation; it is not an authorization
    decision. Failures retain their original exception type and add a stage to
    the caller-provided trace, so existing recovery behavior remains intact.
    """
    import json
    import uuid
    from tulga.agent.inference_safeguards import GuardedClient
    from tulga.runtime.unified.redaction import redact

    record = trace if trace is not None else {}
    invocation_id = 'inference_' + uuid.uuid4().hex
    record['invocation_id'] = invocation_id
    stage = 'input_mapping'
    try:
        prompt, tools, context = input_mapper(request, invocation_id)
        if context.invocation_id != invocation_id:
            raise ValueError('mapping context invocation mismatch')
        record['prompt'] = redact(prompt)
        record['mapping_references'] = redact([
            {'binding': ref.binding_id, 'version': ref.version,
             'data_ref': ref.data_ref, 'artifact_ref': ref.artifact_ref}
            for ref in context.references
        ])
        if tools is not None:
            record['tools'] = redact(tools)
        guarded = client if isinstance(client, GuardedClient) else GuardedClient(client)
        record['journal_path'] = str(guarded.path)
        stage = 'model_invocation'
        text = json.dumps(prompt, ensure_ascii=False, default=str)
        if tools is None:
            response = guarded.complete(text, invocation_id=invocation_id, purpose=purpose)
        else:
            response = guarded.complete_tools(text, tools, invocation_id=invocation_id, purpose=purpose)
        usage = (response.raw or {}).get('usage') or {}
        record.update(output=redact(response.text),
                      usage={'input_tokens': response.input_tokens,
                             'output_tokens': response.output_tokens,
                             'reasoning_tokens': (usage.get('output_tokens_details') or {}).get('reasoning_tokens')},
                      latency_seconds=response.latency_seconds,
                      model_id=(response.raw or {}).get('model'))
        if tools is not None:
            record['tool_calls'] = redact([{'id': c.get('id'), 'name': c.get('name')}
                                           for c in (getattr(response, 'tool_calls', None) or [])])
        stage = 'output_mapping'
        result = output_mapper(response, context)
        if tools is not None and record['tool_calls'] and isinstance(result, dict) and result.get('kind') == 'tool':
            record['tool_calls'][0]['arguments'] = redact(result.get('arguments'))
        return result, context
    except Exception as exc:
        record['failure'] = {'stage': stage, 'type': type(exc).__name__, 'message': redact(str(exc))}
        raise
