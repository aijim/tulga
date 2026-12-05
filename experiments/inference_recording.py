"""Immutable, redacted diagnostic snapshots for history-baseline experiments."""
import json

from runtime.unified.redaction import redact


def snapshot_request(prompt, *, default=str):
    """Serialize once for inference and retain an independent sanitized copy.

    The returned request is unredacted so that diagnostic redaction cannot change
    the agent's inputs. The stored snapshot is best-effort redacted and must
    still be treated as sensitive operational data.
    """
    request = json.dumps(prompt, ensure_ascii=False, default=default)
    return request, redact(json.loads(request))
