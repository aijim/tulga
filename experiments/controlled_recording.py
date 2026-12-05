"""Private inference recording and conservative budget guard for offline/paid studies."""
import hashlib
import json
import os
import time
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from runtime.unified.redaction import redact


class BudgetExceeded(RuntimeError):
    pass


class BudgetLedger:
    """Reserve worst-case cost before a call; reservations are not refunded.

    Estimates assume UTF-8 bytes plus message overhead upper-bound input tokens,
    the configured output cap is honored, and the stated standard rates apply.
    The guard is not an account-wide hard limit or a billing invoice.
    """
    def __init__(self, path, batch_usd, run_usd, run_id):
        self.path = Path(path)
        self.batch = Decimal(str(batch_usd))
        self.limit = Decimal(str(run_usd))
        self.run_id = run_id
        if self.path.exists():
            self.entries = json.loads(self.path.read_text())
        else:
            self.entries = []

    def reserve(self, model, request_bytes, output_cap):
        if request_bytes < 0 or output_cap <= 0:
            raise ValueError('positive bounded request required')
        # Covers long-context Sol pricing; cached tokens are charged at full rate.
        rates = {'gpt-6.2-sol': (Decimal('4'), Decimal('15')),
                 'gpt-4.1-mini': (Decimal('0.4'), Decimal('1.6'))}
        if model not in rates:
            raise ValueError('unapproved model')
        inp, out = rates[model]
        cost = ((Decimal(request_bytes + 10000) * inp) + Decimal(output_cap) * out) / Decimal(1000000)
        batch = sum(Decimal(x['reserved_usd']) for x in self.entries)
        run = sum(Decimal(x['reserved_usd']) for x in self.entries if x['run_id'] == self.run_id)
        if batch + cost > self.batch or run + cost > self.limit:
            raise BudgetExceeded('conservative reservation would exceed budget')
        self.entries.append({'run_id': self.run_id, 'model': model, 'reserved_usd': str(cost)})
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, 'w') as f:
            json.dump(self.entries, f)
        return cost


class InferenceRecorder:
    def __init__(self, path, ledger, task_id, condition):
        self.path, self.ledger = Path(path), ledger
        self.task_id, self.condition = task_id, condition
        self.records = []

    def start(self, model, purpose, request, output_cap, effort=None):
        encoded = json.dumps(request, ensure_ascii=False, default=str)
        self.ledger.reserve(model, len(encoded.encode('utf-8')), output_cap)
        safe = redact(json.loads(encoded))
        canonical = json.dumps(safe, sort_keys=True, ensure_ascii=False, separators=(',', ':'))
        payload = safe.get('prompt', {}) if isinstance(safe, dict) else {}
        if isinstance(payload, str):
            try: payload = json.loads(payload)
            except ValueError: payload = {}
        record = {'id': len(self.records), 'timestamp': datetime.now(timezone.utc).isoformat(),
                  'task_id': self.task_id, 'condition': self.condition, 'purpose': purpose,
                  'model': model, 'reasoning_effort': effort, 'request_snapshot': safe,
                  'context_hash_sha256_redacted': hashlib.sha256(canonical.encode()).hexdigest(),
                  'visible_bindings': [b.get('id') for b in payload.get('bindings', []) if isinstance(b, dict)] if isinstance(payload, dict) else [],
                  'visible_capabilities': [a.get('name') for a in payload.get('available_actions', []) if isinstance(a, dict)] if isinstance(payload, dict) else [],
                  'retrieval': 'see selected action and execution trace', 'output_cap': output_cap,
                  'status': 'started'}
        self.records.append(record)
        self.flush()
        return record, time.monotonic()

    def finish(self, record, started, response=None, error=None):
        record['latency_seconds'] = time.monotonic() - started
        if error is not None:
            record.update(status='error', error_type=type(error).__name__)
        else:
            record.update(status='completed', response_snapshot=redact(response))
        self.flush()

    def flush(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, 'w') as f:
            json.dump(self.records, f, ensure_ascii=False, indent=2, default=str)
