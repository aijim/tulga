"""Serialized CPython transports: trusted-only or a filtered Linux worker."""

import json
import os
import platform
from pathlib import Path
import selectors
import signal
import subprocess
import sys
import tempfile
import time


class TrustedPythonProcess:
    """Offline trusted programs only; resource limits are not a sandbox."""

    _worker_filename = "worker.py"

    def __init__(
        self,
        *,
        timeout=2.0,
        memory_bytes=256 * 1024 * 1024,
        max_output_bytes=1024 * 1024,
        max_input_bytes=1024 * 1024,
    ):
        if timeout <= 0 or any(
            type(x) is not int or x < 1
            for x in (memory_bytes, max_output_bytes, max_input_bytes)
        ):
            raise ValueError("native resource limits must be positive")
        self.timeout, self.memory_bytes = timeout, memory_bytes
        self.max_output_bytes, self.max_input_bytes = max_output_bytes, max_input_bytes

    def __call__(self, source, inputs, outputs):
        payload = json.dumps(
            {
                "source": source,
                "inputs": inputs,
                "outputs": outputs,
                "memory_bytes": self.memory_bytes,
                "cpu_seconds": max(1, int(self.timeout) + 1),
                "max_output_bytes": self.max_output_bytes,
            },
            allow_nan=False,
        ).encode()
        if len(payload) > self.max_input_bytes:
            return {
                "code": "native_input_limit",
                "error": "native input transfer exceeds byte limit",
            }
        started = time.monotonic()
        with tempfile.TemporaryDirectory(prefix="tulga-computation-") as cwd:
            # Input is a private temporary file: writing a large pipe before
            # starting the timeout/read loop could otherwise block indefinitely.
            with tempfile.TemporaryFile() as incoming:
                incoming.write(payload)
                incoming.seek(0)
                process = subprocess.Popen(
                    [
                        sys.executable,
                        "-I",
                        "-S",
                        str(Path(__file__).with_name(self._worker_filename)),
                    ],
                    stdin=incoming,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    cwd=cwd,
                    env={},
                    start_new_session=True,
                    close_fds=True,
                )
                data = bytearray()
                failure = None
                try:
                    with selectors.DefaultSelector() as selector:
                        selector.register(process.stdout, selectors.EVENT_READ)
                        while True:
                            remaining = self.timeout - (time.monotonic() - started)
                            if remaining <= 0:
                                failure = {
                                    "code": "native_timeout",
                                    "error": "native wall-clock limit exceeded",
                                }
                                break
                            if not selector.select(min(remaining, 0.05)):
                                continue
                            chunk = os.read(process.stdout.fileno(), 65536)
                            if not chunk:
                                break
                            data.extend(chunk)
                            if len(data) > self.max_output_bytes:
                                failure = {
                                    "code": "native_output_limit",
                                    "error": "native output transfer exceeds byte limit",
                                }
                                break
                    if failure:
                        return failure
                    remaining = max(0.001, self.timeout - (time.monotonic() - started))
                    process.wait(timeout=remaining)
                    if process.returncode:
                        return {
                            "code": "native_worker_limit",
                            "error": f"native worker terminated ({process.returncode})",
                        }
                    response = json.loads(data)
                    if not isinstance(response, dict) or not isinstance(
                        response.get("usage", {}), dict
                    ):
                        raise ValueError("malformed computation response envelope")
                    if "error" in response:
                        if not isinstance(response["error"], str) or not isinstance(
                            response.get("code", ""), str
                        ):
                            raise ValueError("malformed computation failure")
                    elif not isinstance(response.get("outputs"), dict):
                        raise ValueError("computation outputs must be an object")
                    # Reject nonfinite numeric metadata as well as payloads.
                    json.dumps(response, allow_nan=False)
                    response.setdefault("usage", {})["wall_seconds"] = (
                        time.monotonic() - started
                    )
                    return response
                except (
                    ValueError,
                    TypeError,
                    RecursionError,
                    subprocess.TimeoutExpired,
                ) as exc:
                    return {"code": "native_worker_error", "error": str(exc)}
                finally:
                    if process.poll() is None:
                        os.killpg(process.pid, signal.SIGKILL)
                    process.wait()
                    process.stdout.close()


class SandboxedPythonProcess(TrustedPythonProcess):
    """A fresh process constrained by an enforced computation-only syscall filter.

    No fallback to TrustedPythonProcess occurs if the worker cannot install it.
    Host interpreter, adapter files and kernel are part of the trusted base.
    """

    _worker_filename = "sandbox_worker.py"
    isolation_profile = "linux-seccomp-computation-v1"

    def __call__(self, source, inputs, outputs):
        if sys.platform != "linux" or platform.machine() != "x86_64":
            return {
                "code": "native_isolation_unavailable",
                "error": "sandbox supports verified Linux x86_64 hosts only",
            }
        response = super().__call__(source, inputs, outputs)
        if response.get("error"):
            return (
                response  # Failure cannot publish outputs; retain resource diagnostics.
            )
        from .seccomp_policy import POLICY_SHA256

        isolation = response.get("isolation", {})
        if (
            not isinstance(isolation, dict)
            or isolation.get("profile") != self.isolation_profile
            or isolation.get("policy_sha256") != POLICY_SHA256
            or isolation.get("no_new_privs") is not True
        ):
            return {
                "code": "native_isolation_unavailable",
                "error": "worker did not confirm the required computation-only isolation profile",
            }
        return response
