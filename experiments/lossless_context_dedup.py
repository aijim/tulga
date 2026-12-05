"""Lossless prompt-only deduplication for the frozen τ² A/B diagnostic.

Only full, authorized, resolved bindings may supply a canonical value. Event
records, metadata, action history and raw runtime state are never merged.
"""
from copy import deepcopy
import json

_MARKER = '$context_payload_ref'


def _json(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(',', ':'))


def _same(a, b):
    try:
        return _json(a) == _json(b)
    except (TypeError, ValueError):
        return False


def _eligible(view, lookup):
    if not isinstance(view, dict) or view.get('view') != 'full' or view.get('complete') is not True or 'value' not in view:
        return None
    bid = view.get('id')
    if not isinstance(bid, str):
        return None
    try:
        binding = lookup(bid)
    except (KeyError, PermissionError, ValueError):
        return None
    if binding.id != bid or binding.resolution != 'resolved' or binding.validity != 'valid':
        return None
    if 'version' in view and view['version'] != binding.version:
        return None
    if not _same(binding.value, view['value']):
        return None
    return binding


def _ref(binding, encoding):
    return {_MARKER: {'binding_id': binding.id, 'version': binding.version, 'encoding': encoding}}


def deduplicate(prompt, lookup):
    """Return a copied context and an audit of only exactly reversible replacements.

    `lookup` must enforce the caller's current scope. Failed, partial, ambiguous,
    unverified, or small non-saving payloads are left unchanged.
    """
    result = deepcopy(prompt)
    def contains_marker(value):
        if isinstance(value, dict):
            return _MARKER in value or any(contains_marker(v) for v in value.values())
        if isinstance(value, list):
            return any(contains_marker(v) for v in value)
        return False
    # Avoid confusing an original user/tool value with our prompt-only marker.
    if contains_marker(result):
        return result, []
    views = result.get('bindings', [])
    if not isinstance(views, list) or not isinstance(result.get('history'), list):
        return result, []
    visible = {}
    by_execution = {}
    for view in views:
        binding = _eligible(view, lookup)
        if binding is None:
            continue
        if binding.id in visible:
            # Ambiguous repeated identity is not a safe canonical representation.
            visible[binding.id] = None
            continue
        visible[binding.id] = (view, binding)
        for source in binding.provenance:
            if isinstance(source, dict) and source.get('source') == 'tau2_tool_result' and isinstance(source.get('execution_id'), str):
                by_execution.setdefault(source['execution_id'], []).append((view, binding))
    audit = []

    def replace(container, key, binding, encoding, path):
        old = container[key]
        new = _ref(binding, encoding)
        if len(_json(new).encode()) >= len(_json(old).encode()):
            return
        container[key] = new
        audit.append({'path': path, 'binding_id': binding.id, 'version': binding.version,
                      'encoding': encoding, 'removed_bytes': len(_json(old).encode()) - len(_json(new).encode())})

    for index, item in enumerate(result['history']):
        if not isinstance(item, dict):
            continue
        view = item.get('result')
        if isinstance(view, dict):
            candidate = visible.get(view.get('id'))
            if candidate and _same(view, candidate[0]):
                value = view.get('value')
                # Keep failures/error details directly visible.
                if isinstance(value, dict) and (value.get('status') == 'failed' or 'error' in value):
                    continue
                replace(view, 'value', candidate[1], 'identity', ['history', index, 'result', 'value'])
        event = item.get('event')
        if not isinstance(event, dict) or event.get('view') != 'full' or event.get('complete') is not True:
            continue
        outer = event.get('value')
        if not isinstance(outer, dict):
            continue
        nested = outer.get('event')
        payload = nested.get('payload') if isinstance(nested, dict) else None
        outcome = payload.get('result') if isinstance(payload, dict) else None
        if not isinstance(outcome, dict) or outcome.get('status') != 'completed' or 'value' not in outcome or 'error' in outcome:
            continue
        execution_id = payload.get('execution_id')
        if not isinstance(execution_id, str) or len(by_execution.get(execution_id, [])) != 1:
            continue
        view, binding = by_execution[execution_id][0]
        if visible.get(binding.id) is None:
            continue
        raw = outcome['value']
        if _same(raw, view['value']):
            encoding = 'identity'
        else:
            # The event carries the original JSON string; preserve exact bytes,
            # not merely parsed equality or a regenerated approximate value.
            try:
                encoded = json.dumps(view['value'], ensure_ascii=False, default=str)
            except (TypeError, ValueError):
                continue
            if not isinstance(raw, str) or raw != encoded:
                continue
            encoding = 'json_text'
        replace(outcome, 'value', binding, encoding, ['history', index, 'event', 'value', 'event', 'payload', 'result', 'value'])
    return result, audit


def restore_context(context, lookup):
    """Restore marked payloads for equivalence testing, enforcing version/scope."""
    def walk(value):
        if isinstance(value, dict) and set(value) == {_MARKER}:
            ref = value[_MARKER]
            if not isinstance(ref, dict) or set(ref) != {'binding_id', 'version', 'encoding'}:
                raise ValueError('invalid context payload reference')
            binding = lookup(ref['binding_id'])
            if binding.version != ref['version'] or binding.resolution != 'resolved' or binding.validity != 'valid':
                raise ValueError('context reference is stale or invalid')
            if ref['encoding'] == 'identity':
                return deepcopy(binding.value)
            if ref['encoding'] == 'json_text':
                return json.dumps(binding.value, ensure_ascii=False, default=str)
            raise ValueError('unsupported context reference encoding')
        if isinstance(value, dict):
            return {k: walk(v) for k, v in value.items()}
        if isinstance(value, list):
            return [walk(v) for v in value]
        return value
    return walk(context)
