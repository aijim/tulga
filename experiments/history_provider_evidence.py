"""Capture Responses API tier metadata before LiteLLM converts it to chat form.

Experimental, synchronous use only. Raw data and credentials are not copied;
only response identity, usage, endpoint and tier are retained.
"""
from contextlib import contextmanager
from unittest.mock import patch


class EvidenceError(ValueError):
    pass


@contextmanager
def capture_provider_evidence():
    from litellm.llms.openai.responses.transformation import OpenAIResponsesAPIConfig
    from litellm.completion_extras.litellm_responses_transformation.transformation import LiteLLMResponsesTransformationHandler
    original = OpenAIResponsesAPIConfig.transform_response_api_response
    bridge_original = LiteLLMResponsesTransformationHandler.transform_response
    captured = []
    def wrapped(config, model, raw_response, logging_obj):
        result = original(config, model, raw_response, logging_obj)
        try:
            payload = raw_response.json()
            url = raw_response.request.url
            item = {'id': payload.get('id'), 'model': payload.get('model'),
                    'service_tier': payload.get('service_tier'), 'usage': payload.get('usage'),
                    'endpoint_host': url.host, 'endpoint_path': url.path, 'endpoint_scheme': url.scheme,
                    'http_status': raw_response.status_code}
        except Exception as exc:
            raise EvidenceError('provider response metadata unavailable') from exc
        captured.append(item)
        return result
    def bridge(config, *args, **kwargs):
        source = kwargs.get('raw_response', args[1] if len(args)>1 else None)
        result = bridge_original(config, *args, **kwargs)
        if len(captured) != 1 or source is None:
            raise EvidenceError('provider bridge evidence unavailable')
        captured[0]['bridge_source_id'] = getattr(source,'id',None)
        captured[0]['bridge_result_id'] = getattr(result,'id',None)
        return result
    with patch.object(OpenAIResponsesAPIConfig, 'transform_response_api_response', wrapped), \
         patch.object(LiteLLMResponsesTransformationHandler, 'transform_response', bridge):
        yield captured


def verify_provider_evidence(captured, transformed, expected_model='gpt-6.2-sol'):
    if len(captured) != 1 or not isinstance(transformed,dict):
        raise EvidenceError('expected exactly one provider response')
    raw=captured[0]
    if (raw.get('endpoint_host') != 'api.openai.com' or raw.get('endpoint_path') != '/v1/responses'
        or raw.get('endpoint_scheme') != 'https' or raw.get('http_status') != 200):
        raise EvidenceError('unexpected provider endpoint or response status')
    if raw.get('service_tier') != 'default':
        raise EvidenceError('provider did not confirm standard tier')
    from litellm.responses.utils import ResponsesAPIRequestUtils
    bridge_id=raw.get('bridge_source_id')
    decoded=ResponsesAPIRequestUtils._decode_responses_api_response_id(bridge_id).get('response_id') if isinstance(bridge_id,str) else None
    if (not isinstance(raw.get('id'),str) or raw['id'] != decoded or
        not isinstance(raw.get('bridge_result_id'),str) or
        raw['bridge_result_id'] != (transformed.get('raw_data') or {}).get('id')):
        raise EvidenceError('provider response identity mismatch')
    if not isinstance(raw.get('model'),str) or not raw['model'].startswith(expected_model):
        raise EvidenceError('unexpected provider model')
    a=raw.get('usage') or {};b=transformed.get('usage') or {}
    if (type(a.get('input_tokens')) is not int or type(a.get('output_tokens')) is not int or
        a['input_tokens'] != b.get('prompt_tokens', b.get('input_tokens')) or
        a['output_tokens'] != b.get('completion_tokens', b.get('output_tokens'))):
        raise EvidenceError('provider usage mismatch')
    return raw
