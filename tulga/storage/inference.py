from tulga.contracts.validation import InferenceLimitError

"""Pre-submission byte limits and durable, redacted inference records."""

import json
import os
from pathlib import Path
import tempfile
import time
import uuid

from tulga.storage.redaction import diagnostic_record


class GuardedClient:
    """Wrap a model client without changing the data sent to it.

    Byte counts are exact for the serialized input, not provider token counts.
    Records are sensitive even after best-effort redaction; protect their directory.
    """

    DEFAULT_LIMITS = {
        "reactive": 1_000_000,
        "planning": 1_000_000,
        "semantic": 1_000_000,
        "other": 1_000_000,
    }

    def __init__(self, client, *, limits=None, record_dir=None, replay_record_dir=None):
        if replay_record_dir is not None and os.name != "posix":
            raise ValueError(
                "exact replay requires POSIX ownership and permission enforcement"
            )
        self.client = client
        self.limits = dict(self.DEFAULT_LIMITS)
        if limits:
            if set(limits) - set(self.limits):
                raise ValueError("unknown inference limit purpose")
            self.limits.update(limits)
        if any(type(n) is not int or n < 1 for n in self.limits.values()):
            raise ValueError("inference limits must be positive byte counts")
        self.record_dir = Path(
            record_dir or tempfile.mkdtemp(prefix="tulga-inference-")
        )
        self.record_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.path = self.record_dir / "inferences.jsonl"
        self.replay_path = None
        if replay_record_dir is not None:
            private = Path(replay_record_dir)
            private.mkdir(mode=0o700, parents=True, exist_ok=True)
            if (
                private.is_symlink()
                or private.stat().st_uid != os.geteuid()
                or private.stat().st_mode & 0o077
            ):
                raise ValueError(
                    "exact replay requires an owned private 0700 directory"
                )
            if private.resolve() == self.record_dir.resolve():
                raise ValueError(
                    "exact replay must be separate from diagnostic records"
                )
            self.replay_path = private / "replay.jsonl"

    @staticmethod
    def _purpose(prompt):
        try:
            value = json.loads(prompt)
        except (ValueError, TypeError):
            return "other"
        if not isinstance(value, dict):
            return "other"
        protocol = value.get("decision_protocol")
        if isinstance(protocol, dict) and protocol.get("format") in {
            "native_tool_call_or_final_text",
            "json_object_only",
        }:
            return "reactive"
        if "available_actions" in value or "operations" in value:
            return "reactive"
        if "skills" in value or value.get("purpose") in (
            "task_decomposition",
            "action_selection",
        ):
            return "planning"
        if "observation" in value or "proposed_response" in value:
            return "semantic"
        return "other"

    @staticmethod
    def _append(path, record):
        line = json.dumps(record, ensure_ascii=False, default=str) + "\n"
        fd = os.open(
            path,
            os.O_WRONLY | os.O_CREAT | os.O_APPEND | getattr(os, "O_NOFOLLOW", 0),
            0o600,
        )
        try:
            info = os.fstat(fd)
            if os.name == "posix" and (
                info.st_uid != os.geteuid() or info.st_mode & 0o077
            ):
                raise ValueError(
                    "inference evidence files must be owned and private (0600)"
                )
            with os.fdopen(fd, "a", encoding="utf-8") as stream:
                fd = None
                stream.write(line)
                stream.flush()
                os.fsync(stream.fileno())
        finally:
            if fd is not None:
                os.close(fd)

    def _write(self, record, *, replay=None):
        if self.replay_path is not None:
            self._append(
                self.replay_path,
                {
                    **(record if replay is None else replay),
                    "_record_evidence": {
                        "representation": "private_replay",
                        "exact_copy": True,
                        "scope": "original request/response fields; not a whole task checkpoint",
                    },
                },
            )
        try:
            diagnostic = diagnostic_record(
                record, private_replay_available=self.replay_path is not None
            )
        except RecursionError:
            # Diagnostic projection must not prevent grounding from rejecting
            # deeply nested model data. Omit the body rather than expose an
            # unredacted fallback or claim exact replay of this diagnostic.
            diagnostic = {
                "id": record["id"],
                "purpose": record["purpose"],
                "status": record["status"],
                "diagnostic_omitted": "record nesting exceeds diagnostic representation limits",
                "_record_evidence": {
                    "representation": "redacted_diagnostic",
                    "exact_copy": False,
                    "exact_replay": False,
                    "private_replay_available": self.replay_path is not None,
                    "limitations": [
                        "diagnostic body omitted; inspect decision rejection evidence"
                    ],
                },
            }
        self._append(self.path, diagnostic)

    def request_fits(self, prompt, tools=None):
        """Expose exact declared request bounds to the context constructor."""
        size = len(
            json.dumps(
                {"prompt": prompt, "tools": tools}, ensure_ascii=False, default=str
            ).encode()
        )
        if size > self.limits[self._purpose(prompt)]:
            return False
        check = getattr(self.client, "request_fits", None)
        return check(prompt, tools) if callable(check) else True

    @staticmethod
    def _structured(value):
        if isinstance(value, str):
            try:
                return json.loads(value)
            except (ValueError, RecursionError):
                pass
        return value

    def _call(self, method, prompt, tools=None, *, invocation_id=None, purpose=None):
        purpose = purpose or self._purpose(prompt)
        if purpose not in self.limits:
            raise ValueError("unknown inference limit purpose")
        serialized = json.dumps(
            {"prompt": prompt, "tools": tools}, ensure_ascii=False, default=str
        )
        size = len(serialized.encode("utf-8"))
        call_id = invocation_id or uuid.uuid4().hex
        record = {
            "id": call_id,
            "purpose": purpose,
            "bytes": size,
            "limit_bytes": self.limits[purpose],
            "time": time.time(),
        }
        if size > self.limits[purpose]:
            self._write({**record, "status": "rejected_before_submission"})
            raise InferenceLimitError(
                f"{purpose} request is {size} bytes; limit is {self.limits[purpose]} bytes; reduce or decompose explicit inputs without losing required evidence"
            )
        self._write(
            {
                **record,
                "status": "submitted",
                "request": {"prompt": self._structured(prompt), "tools": tools},
            },
            replay={
                **record,
                "status": "submitted",
                "request": {"prompt": prompt, "tools": tools},
            },
        )
        try:
            response = method(prompt) if tools is None else method(prompt, tools)
        except Exception as exc:
            raw = getattr(exc, "raw", None)
            self._write(
                {
                    **record,
                    "status": "failed",
                    "error": f"{type(exc).__name__}: {exc}",
                    "provider_response": raw,
                    "usage": raw.get("usage") if isinstance(raw, dict) else None,
                }
            )
            raise
        calls = getattr(response, "tool_calls", None)
        if isinstance(calls, list):
            calls = [
                (
                    {**call, "arguments": self._structured(call.get("arguments"))}
                    if isinstance(call, dict)
                    else call
                )
                for call in calls
            ]
        self._write(
            {
                **record,
                "status": "completed",
                "response": self._structured(response.text),
                "tool_calls": calls,
                "usage": (response.raw or {}).get("usage"),
                "input_tokens": response.input_tokens,
                "output_tokens": response.output_tokens,
                "latency_seconds": response.latency_seconds,
            },
            replay={
                **record,
                "status": "completed",
                "response": response.text,
                "tool_calls": getattr(response, "tool_calls", None),
                "provider_response": response.raw,
                "input_tokens": response.input_tokens,
                "output_tokens": response.output_tokens,
            },
        )
        return response

    def complete(self, prompt, *, invocation_id=None, purpose=None):
        return self._call(
            self.client.complete, prompt, invocation_id=invocation_id, purpose=purpose
        )

    def complete_tools(self, prompt, tools, *, invocation_id=None, purpose=None):
        method = getattr(self.client, "complete_tools", None)
        if not callable(method):
            raise ValueError("model client does not support native tool calling")
        return self._call(
            method, prompt, tools, invocation_id=invocation_id, purpose=purpose
        )
