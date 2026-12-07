"""Private inference recording and conservative budget guard for offline/paid studies."""
import hashlib
import json
import os
import time
import tempfile
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from runtime.unified.redaction import redact


def _atomic_json(path, value):
    """Keep the last complete private snapshot if writing is interrupted."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix='.' + path.name + '.', dir=path.parent)
    try:
        with os.fdopen(fd, 'w') as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2, default=str)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


class BudgetExceeded(RuntimeError):
    pass


class BudgetLedger:
    """Reserve worst-case cost before a call.

    Estimates assume UTF-8 bytes plus message overhead upper-bound input tokens,
    the configured output cap is honored, and the stated standard rates apply.
    The guard is not an account-wide hard limit or a billing invoice.
    """
    def __init__(self, path, batch_usd, run_usd, run_id):
        self.path = Path(path)
        self.batch = None if batch_usd is None else Decimal(str(batch_usd))
        self.limit = None if run_usd is None else Decimal(str(run_usd))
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
                 'gpt-4.1-mini': (Decimal('0.4'), Decimal('1.6')),
                 # Above standard long-context and 12-hour cache-write rates.
                 'gpt-5.6-luna': (Decimal('1'), Decimal('3')),
                 'gemini-3.5-flash-lite': (Decimal('0.3'), Decimal('2.5'))}
        if model not in rates:
            raise ValueError('unapproved model')
        inp, out = rates[model]
        if os.getenv('TULGA_SETTLE_RESERVATIONS') == '1' and model == 'gpt-6.2-sol':
            inp = Decimal('5')  # Includes the previous experiment's long-context cache-write rate.
        cost = ((Decimal(request_bytes + 10000) * inp) + Decimal(output_cap) * out) / Decimal(1000000)
        batch = sum(Decimal(x['reserved_usd']) for x in self.entries)
        run = sum(Decimal(x['reserved_usd']) for x in self.entries if x['run_id'] == self.run_id)
        if (self.batch is not None and batch + cost > self.batch) or (self.limit is not None and run + cost > self.limit):
            raise BudgetExceeded('conservative reservation would exceed budget')
        self.entries.append({'run_id': self.run_id, 'model': model, 'reserved_usd': str(cost), 'output_cap': output_cap})
        _atomic_json(self.path, self.entries)
        return cost

    def settle(self, response):
        """Release unused reservation only after durable recording and valid usage.

        Failed or unaccounted calls retain their full reservation. The upper-bound
        prices remain assumptions, not an account-wide billing guarantee.
        """
        if os.getenv('TULGA_SETTLE_RESERVATIONS') != '1' or not isinstance(response, dict): return
        usage = response.get('usage') or {}
        inp = usage.get('input_tokens', usage.get('prompt_tokens'))
        out = usage.get('output_tokens', usage.get('completion_tokens'))
        if type(inp) is not int or type(out) is not int or min(inp, out) < 0: return
        entry = self.entries[-1]
        if entry['run_id'] != self.run_id or out > entry['output_cap']: return
        rates = {'gpt-6.2-sol': (Decimal('5'), Decimal('15')),
                 'gpt-4.1-mini': (Decimal('0.4'), Decimal('1.6')),
                 'gpt-5.6-luna': (Decimal('1'), Decimal('3')),
                 'gemini-3.5-flash-lite': (Decimal('0.3'), Decimal('2.5'))}
        input_rate, output_rate = rates[entry['model']]
        if entry['model'] == 'gpt-5.6-luna':
            # Bound all input as 12-hour cache writes, including the long-context
            # multiplier; bound all output at the long-context rate.
            input_rate = Decimal('1') if inp > 272000 else Decimal('0.5')
            output_rate = Decimal('1.8')
        estimated = (Decimal(inp) * input_rate + Decimal(out) * output_rate) / Decimal(1000000)
        if estimated > Decimal(entry['reserved_usd']): return
        entry['original_reservation_usd'] = entry['reserved_usd']
        entry['reserved_usd'] = str(estimated)
        entry['settled_from_provider_usage'] = True
        _atomic_json(self.path, self.entries)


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
        if error is None and hasattr(self.ledger, 'settle'):
            self.ledger.settle(response)

    def flush(self):
        _atomic_json(self.path, self.records)
