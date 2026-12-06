"""Experiment-only process-safe reservations and usage settlement.

All callers must route through this ledger and enforce direct standard-tier
text-only requests. This is not a provider-account billing limit.
"""
import fcntl
import json
import os
import tempfile
import uuid
from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path

from experiments.accuracy_budget_accounting import reservation, settlement

def _atomic_json(path, value):
    fd, temporary = tempfile.mkstemp(prefix='.'+path.name+'.', dir=path.parent)
    try:
        with os.fdopen(fd, 'w') as stream:
            json.dump(value, stream, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):os.unlink(temporary)


class BudgetExceeded(BaseException):
    pass


class BudgetLedger:
    def __init__(self, path, batch_usd, run_usd, run_id):
        self.path = Path(path)
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.lock_path = self.path.with_suffix(self.path.suffix+'.lock')
        self.batch = Decimal(str(batch_usd))
        self.limit = Decimal(str(run_usd))
        self.run_id = run_id
        self.pending_id = None
        if not 0 < self.limit <= self.batch:
            raise ValueError('invalid budget')

    @contextmanager
    def _locked(self):
        with self.lock_path.open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(lock, fcntl.LOCK_UN)

    def _read(self):
        return json.loads(self.path.read_text()) if self.path.exists() else []

    def seed(self, carried, unknown):
        with self._locked():
            if self.path.exists():
                raise ValueError('ledger already exists')
            entries = []
            for kind, amount in (('carried', carried), ('unknown_allowance', unknown)):
                value = Decimal(str(amount))
                if value < 0:raise ValueError('negative allowance')
                entries.append({'run_id': '__prior__', 'status': kind, 'reserved_usd': str(value)})
            if sum(Decimal(x['reserved_usd']) for x in entries) > self.batch:
                raise BudgetExceeded('prior allowance exceeds batch')
            _atomic_json(self.path, entries)

    def reserve(self, model, request_bytes, output_cap):
        if self.pending_id is not None:
            raise BudgetExceeded('previous request has not settled')
        amount = reservation(model, request_bytes, output_cap)
        with self._locked():
            entries = self._read()
            batch = sum(Decimal(e['reserved_usd']) for e in entries)
            run = sum(Decimal(e['reserved_usd']) for e in entries if e['run_id'] == self.run_id)
            if batch + amount > self.batch or run + amount > self.limit:
                raise BudgetExceeded('reservation limit')
            identity = uuid.uuid4().hex
            entries.append({'id': identity, 'run_id': self.run_id, 'model': model, 'status': 'outstanding', 'reserved_usd': str(amount), 'request_bytes': request_bytes, 'output_cap': output_cap})
            _atomic_json(self.path, entries)
            self.pending_id = identity
        return amount

    def settle(self, response):
        with self._locked():
            entries = self._read()
            entry = next((x for x in entries if x.get('id') == self.pending_id), None)
            if not entry or entry['status'] != 'outstanding':
                raise BudgetExceeded('outstanding reservation not found')
            raw = response.get('provider_response') or response.get('raw_data') or response if isinstance(response,dict) else {}
            if not isinstance(raw,dict) or raw.get('service_tier') != 'default':
                raise BudgetExceeded('unverified service tier; reservation retained')
            try:
                amount = settlement(entry['model'], entry['request_bytes'], entry['output_cap'], response)
            except ValueError as exc:
                raise BudgetExceeded('invalid usage; reservation retained') from exc
            entry['original_reservation_usd'] = entry['reserved_usd']
            entry['reserved_usd'] = str(amount)
            entry['status'] = 'settled'
            entry['settled_from_provider_usage'] = True
            _atomic_json(self.path, entries)
            self.pending_id = None
