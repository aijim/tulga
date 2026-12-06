"""Pre-submission byte limits and durable, redacted inference records."""
import json
import os
from pathlib import Path
import tempfile
import time
import uuid

from tulga.runtime.unified.redaction import redact


class InferenceLimitError(ValueError):
    """A request was rejected before it reached the provider."""


class GuardedClient:
    """Wrap a model client without changing the data sent to it.

    Byte counts are exact for the serialized input, not provider token counts.
    Records are sensitive even after best-effort redaction; protect their directory.
    """
    DEFAULT_LIMITS = {'reactive': 1_000_000, 'planning': 1_000_000,
                      'semantic': 1_000_000, 'other': 1_000_000}

    def __init__(self, client, *, limits=None, record_dir=None):
        self.client = client
        self.limits = dict(self.DEFAULT_LIMITS)
        if limits:
            if set(limits) - set(self.limits):
                raise ValueError('unknown inference limit purpose')
            self.limits.update(limits)
        if any(type(n) is not int or n < 1 for n in self.limits.values()):
            raise ValueError('inference limits must be positive byte counts')
        self.record_dir = Path(record_dir or tempfile.mkdtemp(prefix='tulga-inference-'))
        self.record_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.path = self.record_dir / 'inferences.jsonl'

    @staticmethod
    def _purpose(prompt):
        try:
            value = json.loads(prompt)
        except (ValueError, TypeError):
            return 'other'
        if not isinstance(value, dict):
            return 'other'
        if 'available_actions' in value:
            return 'reactive'
        if 'skills' in value or value.get('purpose') in ('task_decomposition', 'action_selection'):
            return 'planning'
        if 'observation' in value or 'proposed_response' in value:
            return 'semantic'
        return 'other'

    def _write(self, record):
        line = json.dumps(redact(record), ensure_ascii=False, default=str) + '\n'
        fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        try:
            with os.fdopen(fd, 'a', encoding='utf-8') as stream:
                stream.write(line)
                stream.flush()
                os.fsync(stream.fileno())
        except BaseException:
            raise

    @staticmethod
    def _structured(value):
        if isinstance(value, str):
            try:
                return json.loads(value)
            except ValueError:
                pass
        return value

    def _call(self, method, prompt, tools=None, *, invocation_id=None, purpose=None):
        purpose = purpose or self._purpose(prompt)
        if purpose not in self.limits:
            raise ValueError('unknown inference limit purpose')
        serialized = json.dumps({'prompt': prompt, 'tools': tools}, ensure_ascii=False, default=str)
        size = len(serialized.encode('utf-8'))
        call_id = invocation_id or uuid.uuid4().hex
        record = {'id': call_id, 'purpose': purpose, 'bytes': size, 'limit_bytes': self.limits[purpose], 'time': time.time()}
        if size > self.limits[purpose]:
            self._write({**record, 'status': 'rejected_before_submission'})
            raise InferenceLimitError(f'{purpose} request is {size} bytes; limit is {self.limits[purpose]} bytes; reduce or decompose explicit inputs without losing required evidence')
        self._write({**record, 'status': 'submitted', 'request': {'prompt': self._structured(prompt), 'tools': tools}})
        try:
            response = method(prompt) if tools is None else method(prompt, tools)
        except Exception as exc:
            raw = getattr(exc, 'raw', None)
            self._write({**record, 'status': 'failed', 'error': f'{type(exc).__name__}: {exc}',
                         'provider_response': raw, 'usage': raw.get('usage') if isinstance(raw, dict) else None})
            raise
        calls = getattr(response, 'tool_calls', None)
        if calls is not None:
            calls = [{**call, 'arguments': self._structured(call.get('arguments'))} for call in calls]
        self._write({**record, 'status': 'completed', 'response': self._structured(response.text),
                     'tool_calls': calls,
                     'usage': (response.raw or {}).get('usage'),
                     'input_tokens': response.input_tokens, 'output_tokens': response.output_tokens,
                     'latency_seconds': response.latency_seconds})
        return response

    def complete(self, prompt, *, invocation_id=None, purpose=None):
        return self._call(self.client.complete, prompt, invocation_id=invocation_id, purpose=purpose)

    def complete_tools(self, prompt, tools, *, invocation_id=None, purpose=None):
        method = getattr(self.client, 'complete_tools', None)
        if not callable(method):
            raise ValueError('model client does not support native tool calling')
        return self._call(method, prompt, tools, invocation_id=invocation_id, purpose=purpose)
