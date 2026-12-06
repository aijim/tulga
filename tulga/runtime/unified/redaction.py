"""Best-effort secret removal for diagnostic records, never for runtime state."""
import json
import os
import re

_MARK = '[REDACTED]'
_SENSITIVE = re.compile(r'(?i)^(?:authorization|proxy-authorization|cookie|set-cookie|x-auth-token|x-api-key|api[_-]?key|access[_-]?token|refresh[_-]?token|password|passwd|secret|headers)$')
_KEY = re.compile(r'\bsk-(?:proj-)?[A-Za-z0-9_-]{20,}\b')
_MASKED_KEY = re.compile(r'\bsk-(?:proj-)?\*{4,}[A-Za-z0-9_-]*')
_BEARER = re.compile(r'(?i)\bBearer\s+[A-Za-z0-9._~+/=-]+')
_ASSIGN = re.compile(r'(?i)(["\']?(?:authorization|x-auth-token|x-api-key|api[_-]?key|access[_-]?token|refresh[_-]?token|password|passwd|secret)["\']?\s*[:=]\s*["\']?)([^\s,;"\'}]+)')

def _text(value, secrets):
    # Replace known values even when repeated in prose or nested serialized JSON.
    for secret in secrets:
        value = value.replace(secret, _MARK)
    value = _MASKED_KEY.sub(_MARK, value)
    value = _KEY.sub(_MARK, value)
    value = _BEARER.sub('Bearer ' + _MARK, value)
    return _ASSIGN.sub(lambda m: m.group(1) + _MARK, value)

def _collect(value, secrets):
    if isinstance(value, dict):
        for key, item in value.items():
            if _SENSITIVE.match(str(key)) and str(key).lower() != 'headers' and isinstance(item, str) and len(item) >= 8 and item != _MARK:
                secrets.add(item)
                if item.lower().startswith('bearer ') and len(item) > 15: secrets.add(item[7:])
            _collect(item, secrets)
    elif isinstance(value, (list, tuple)):
        for item in value: _collect(item, secrets)
    elif isinstance(value, str) and value.lstrip().startswith(('{', '[')):
        try:
            parsed = json.loads(value)
        except (ValueError, TypeError):
            return
        if isinstance(parsed, (dict, list)): _collect(parsed, secrets)

def _clean(value, secrets):
    if isinstance(value, dict):
        return {key: _MARK if _SENSITIVE.match(str(key)) else _clean(item, secrets) for key, item in value.items()}
    if isinstance(value, list): return [_clean(item, secrets) for item in value]
    if isinstance(value, tuple): return tuple(_clean(item, secrets) for item in value)
    if isinstance(value, str):
        return _text(value, secrets)
    return value

def redact(value):
    """Return a sanitized diagnostic copy; raw runtime state remains sensitive.

    This is best-effort redaction, not a comprehensive DLP boundary.
    """
    secrets={secret for key, secret in os.environ.items() if len(secret) >= 12 and re.search(r'(?i)(?:api.?key|access.?token|secret|password)', key)}
    _collect(value, secrets)
    return _clean(value, sorted(secrets, key=len, reverse=True))
