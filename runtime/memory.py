from copy import deepcopy
from datetime import datetime, timezone

class Memory:
    def __init__(self):
        self._records = []

    def record(self, kind, data):
        self._records.append({'kind': kind, 'data': deepcopy(data), 'timestamp': datetime.now(timezone.utc).isoformat()})

    def retrieve(self, kind=None):
        return deepcopy([r for r in self._records if kind is None or r['kind'] == kind])
