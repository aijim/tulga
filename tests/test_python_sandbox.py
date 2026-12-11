"""Offline Linux syscall-boundary probes; raw probes deliberately bypass AST policy."""

import ctypes
import errno
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
from dataclasses import replace

import pytest

from tulga.adapters.python import SandboxedPythonProcess, TrustedPythonProcess
from tulga.adapters.python.seccomp_policy import PROFILE, POLICY_SHA256
from tulga.core import (
    Call,
    Controller,
    Goal,
    Operation,
    OperationExecutor,
    OperationRegistry,
    Plan,
    ScriptInterpreter,
)
from tulga.core.executor.native_python import NativePythonExecutor
from tulga.contracts.frames import FrameStatus
from tulga.contracts.transitions import Complete, Fail
from tulga.contracts.values import thaw

SUPPORTED = sys.platform == "linux" and platform.machine() == "x86_64"
ROOT = Path(__file__).resolve().parents[1]
POLICY = ROOT / "tulga/adapters/python/seccomp_policy.py"


def require_filter():
    if not SUPPORTED:
        pytest.skip("real isolation probes require Linux x86_64")
    result = SandboxedPythonProcess()("value = 1", {}, ("value",))
    if result.get("code") == "native_isolation_unavailable":
        pytest.skip(
            "libseccomp/kernel filter not available; fail-closed tests still run"
        )
    assert result.get("outputs") == {"value": 1}, result


def raw_probe(program, *, timeout=3, env=None):
    # All probe source is vetted test code. Even full Python/ctypes can perform
    # only allowed syscalls once install() returns; AST admission is bypassed.
    require_filter()
    prelude = f"import runpy, json, os, sys, socket, ctypes, errno, mmap, resource\npolicy=runpy.run_path({str(POLICY)!r})\n"
    with subprocess.Popen(
        [sys.executable, "-I", "-S", "-c", prelude + program],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=env or {},
        close_fds=True,
        cwd="/tmp",
    ) as process:
        stdout, stderr = process.communicate(timeout=timeout)
        assert process.returncode == 0, stderr.decode(errors="replace")
        return json.loads(stdout)


def isolated_backend(**limits):
    return NativePythonExecutor(SandboxedPythonProcess(**limits))


def test_real_filter_blocks_files_network_processes_and_execution():
    result = raw_probe("""
libc = ctypes.CDLL(None, use_errno=True)
policy['install']()
results = {}
for name, action in {
    'host_file': lambda: open('/etc/passwd'),
    'write_file': lambda: open('/tmp/tulga-sandbox-forbidden', 'w'),
    'list_directory': lambda: os.listdir('/home'),
    'network_socket': lambda: socket.socket(socket.AF_INET, socket.SOCK_STREAM),
    'unix_socket': lambda: socket.socket(socket.AF_UNIX, socket.SOCK_STREAM),
    'fork': os.fork,
    'exec': lambda: os.execve('/bin/false', ['/bin/false'], {}),
    'kill_parent_probe_only': lambda: os.kill(os.getppid(), 0),
    'write_input_fd': lambda: os.write(0, b'no'),
    'read_output_fd': lambda: os.read(1, 1),
    'duplicate_fd': lambda: os.dup(0),
}.items():
    try:
        action()
        results[name] = 'UNEXPECTED_ALLOWED'
    except OSError as exc:
        results[name] = exc.errno
print(json.dumps(results))
""")
    assert result
    assert set(result.values()) == {errno.EPERM}, result


def test_filter_rejects_file_backed_mmap_and_accepts_anonymous_memory():
    result = raw_probe("""
libc = ctypes.CDLL(None, use_errno=True)
libc.mmap.restype = ctypes.c_void_p
policy['install']()
anonymous = mmap.mmap(-1, 4096)
anonymous[0] = 7
ctypes.set_errno(0)
value = libc.mmap(None, 4096, 1, 2, 0, 0)
print(json.dumps({'anonymous': anonymous[0], 'file_errno': ctypes.get_errno(),
                  'file_failed': value == ctypes.c_void_p(-1).value}))
""")
    assert result == {"anonymous": 7, "file_errno": errno.EPERM, "file_failed": True}


def test_indirect_kernel_interfaces_are_default_denied():
    result = raw_probe("""
libc = ctypes.CDLL(None, use_errno=True)
resolve = ctypes.CDLL('libseccomp.so.2').seccomp_syscall_resolve_name
resolve.argtypes = [ctypes.c_char_p]
numbers = {name: resolve(name.encode()) for name in ('openat', 'socket', 'clone', 'clone3', 'execveat', 'ptrace', 'process_vm_readv', 'io_uring_setup', 'bpf', 'mount', 'unshare', 'prctl', 'seccomp', 'sendfile', 'prlimit64', 'setrlimit')}
policy['install']()
result = {}
for name, number in numbers.items():
    ctypes.set_errno(0)
    libc.syscall(number, 0, 0, 0, 0, 0, 0)
    result[name] = ctypes.get_errno()
print(json.dumps(result))
""")
    assert set(result.values()) == {errno.EPERM}


def test_kernel_reports_filter_and_no_new_privileges():
    require_filter()
    code = f"""import runpy, sys
policy=runpy.run_path({str(POLICY)!r})
policy['install']()
print('ready', flush=True)
sys.stdin.readline()
"""
    with subprocess.Popen(
        [sys.executable, "-I", "-S", "-c", code],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        env={},
        close_fds=True,
        text=True,
    ) as process:
        assert process.stdout.readline() == "ready\n"
        status = Path(f"/proc/{process.pid}/status").read_text()
        assert "NoNewPrivs:\t1" in status
        assert "Seccomp:\t2" in status
        assert "CapEff:\t0000000000000000" in status
        assert sorted(p.name for p in Path(f"/proc/{process.pid}/fd").iterdir()) == [
            "0",
            "1",
            "2",
        ]
        process.communicate("done\n", timeout=2)
        assert process.returncode == 0


def test_host_credentials_are_not_inherited(monkeypatch):
    require_filter()
    secret = "only-a-generated-test-sentinel-not-a-real-credential"
    monkeypatch.setenv("TULGA_SANDBOX_TEST_SECRET", secret)
    # Vetted worker probe observes its own environment. Production transport
    # uses env={} and close_fds=True in the same spawning code.
    result = raw_probe("policy['install']()\nprint(json.dumps(dict(os.environ)))")
    assert secret not in json.dumps(result)
    assert "TULGA_SANDBOX_TEST_SECRET" not in result


@pytest.mark.parametrize(
    ("source", "inputs", "expected"),
    [
        ("x = sorted([n*n for n in items if n > 1])", {"items": [3, 1, 2]}, [4, 9]),
        ("x = {s: len(s) for s in items}", {"items": ["ab", "c"]}, {"ab": 2, "c": 1}),
        ('x = f"{name.strip().upper()}:{len(name)}"', {"name": " a "}, "A:3"),
        (
            'items.sort(key=lambda n: n["name"])\nx = items',
            {"items": [{"name": "b"}, {"name": "a"}]},
            [{"name": "a"}, {"name": "b"}],
        ),
        ("x = 0\nfor n in range(5):\n    x += n", {}, 10),
    ],
)
def test_isolated_computation(source, inputs, expected):
    require_filter()
    result = isolated_backend().execute(source, inputs, {"x": "json"})
    assert isinstance(result, Complete), result
    assert thaw(result.outputs["x"]) == expected
    assert (
        result.output_metadata["x"]["provenance"]["computation"]["backend"] == PROFILE
    )


def test_filtered_limits_preserve_failure_categories():
    require_filter()
    tests = [
        ({"timeout": 0.08}, "x = sum(range(1000000000))", "native_timeout"),
        (
            {"memory_bytes": 64 * 1024 * 1024},
            "x = [0]*100000000",
            "native_memory_limit",
        ),
        ({"max_output_bytes": 512}, 'x = "a"*10000', "native_output_limit"),
        (
            {"max_input_bytes": 512},
            'x = len("' + "a" * 1000 + '")',
            "native_input_limit",
        ),
    ]
    for limits, source, code in tests:
        result = isolated_backend(**limits).execute(source, {}, {"x": "json"})
        assert isinstance(result, Fail), result
        assert result.error.code == code, result


def test_no_outputs_if_transport_does_not_prove_isolation():
    class MissingProof:
        isolation_profile = PROFILE

        def __call__(self, source, inputs, outputs):
            return {"outputs": {"x": 5}}

    result = NativePythonExecutor(MissingProof()).execute("x = 5", {}, {"x": "int"})
    assert isinstance(result, Fail)
    assert result.error.code == "native_isolation_unavailable"


def test_transport_rejects_wrong_filter_fingerprint(monkeypatch):
    monkeypatch.setattr(
        TrustedPythonProcess,
        "__call__",
        lambda *args: {
            "outputs": {"x": 1},
            "isolation": {
                "profile": PROFILE,
                "no_new_privs": True,
                "policy_sha256": "wrong",
            },
        },
    )
    result = SandboxedPythonProcess()("x = 1", {}, ("x",))
    assert result["code"] == "native_isolation_unavailable"
    assert "outputs" not in result


def test_missing_filter_is_fail_closed_without_local_fallback(monkeypatch):
    # Execute the ordinary trusted worker under a sandbox-required transport.
    # Its success must be discarded, never accepted as isolated computation.
    monkeypatch.setattr(SandboxedPythonProcess, "_worker_filename", "worker.py")
    result = isolated_backend().execute("x = 1", {}, {"x": "int"})
    assert isinstance(result, Fail)
    assert result.error.code == "native_isolation_unavailable"


def test_filter_installation_failure_prevents_source_execution():
    code = f"""import runpy
worker=runpy.run_path({str(ROOT / 'tulga/adapters/python/worker.py')!r})
def refuse():
    raise RuntimeError('test unavailable filter')
worker['main'](lockdown=refuse)
"""
    payload = json.dumps(
        {
            "source": "value = 1/0",
            "inputs": {},
            "outputs": ["value"],
            "memory_bytes": 128 * 1024 * 1024,
            "cpu_seconds": 2,
            "max_output_bytes": 1024,
        }
    )
    result = subprocess.run(
        [sys.executable, "-I", "-S", "-c", code],
        input=payload,
        capture_output=True,
        text=True,
        timeout=3,
        env={},
    )
    assert json.loads(result.stdout)["code"] == "native_isolation_unavailable"
    assert "ZeroDivisionError" not in result.stdout


def test_hostile_syntax_is_still_rejected_without_executing_operations():
    for source in [
        'x = open("/etc/passwd")',
        "import socket\nx = 1",
        'x = call("external")',
        'x = __import__("os").system("true")',
    ]:
        result = isolated_backend().execute(source, {}, {"x": "json"})
        assert isinstance(result, Fail)
        assert result.error.code == "native_validation_error"


@pytest.mark.parametrize(
    "payload",
    [
        "[]",
        '{"usage":0,"outputs":{}}',
        '{"outputs":[]}',
        '{"error":0}',
        '{"outputs":{"x":1},"usage":{"cpu_seconds":NaN}}',
    ],
)
def test_malformed_worker_responses_are_rejected(monkeypatch, payload):
    import tulga.adapters.python.process as module

    popen = subprocess.Popen

    def corrupt_worker(argv, **kwargs):
        return popen(
            [sys.executable, "-I", "-S", "-c", "print(" + repr(payload) + ")"], **kwargs
        )

    monkeypatch.setattr(module.subprocess, "Popen", corrupt_worker)
    response = SandboxedPythonProcess()("x = 1", {}, ("x",))
    assert response["code"] == "native_worker_error"
    assert "outputs" not in response


def test_failed_filter_does_not_publish_any_binding(monkeypatch):
    require_filter()
    monkeypatch.setattr(SandboxedPythonProcess, "_worker_filename", "worker.py")
    c = Controller({Plan: ScriptInterpreter(native_python=isolated_backend())})
    c.submit(
        Plan("items.append(9)\ncount = len(items)\nreturn count", {"items": [1]}),
        frame_id="root",
    )
    original = c.frames["root"].bindings
    c.run(10)
    assert c.frames["root"].status == FrameStatus.FAILED
    assert c.frames["root"].bindings == original
    assert c.frames["root"].error.code == "native_isolation_unavailable"


def test_actual_transport_clears_credentials_and_closes_inheritable_fds(
    monkeypatch, tmp_path
):
    require_filter()
    import tulga.adapters.python.process as module

    secret = "test-only-random-environment-sentinel"
    monkeypatch.setenv("TULGA_SANDBOX_TEST_SECRET", secret)
    with (tmp_path / "test-sentinel").open("w+") as inherited:
        os.set_inheritable(inherited.fileno(), True)
        code = f"""import os, runpy, json
try:
    os.fstat({inherited.fileno()})
    inherited = True
except OSError:
    inherited = False
credential = 'TULGA_SANDBOX_TEST_SECRET' in os.environ
policy=runpy.run_path({str(POLICY)!r})
isolation=policy['install']()
print(json.dumps({{'outputs': {{'credential': credential, 'inherited': inherited}}, 'isolation': isolation}}))
"""
        popen = subprocess.Popen

        def probe(argv, **kwargs):
            # Keep the production transport's environment, fd, cwd and process
            # supervision settings; replace only the vetted worker probe code.
            return popen([sys.executable, "-I", "-S", "-c", code], **kwargs)

        monkeypatch.setattr(module.subprocess, "Popen", probe)
        response = SandboxedPythonProcess()(
            "unused = 1", {}, ("credential", "inherited")
        )
    assert response.get("outputs") == {
        "credential": False,
        "inherited": False,
    }, response


def test_unsupported_platform_is_rejected_without_starting_worker(monkeypatch):
    import tulga.adapters.python.process as module

    monkeypatch.setattr(module.platform, "machine", lambda: "unsupported")

    def must_not_launch(*args, **kwargs):
        raise AssertionError("unsupported host launched a worker")

    monkeypatch.setattr(module.subprocess, "Popen", must_not_launch)
    result = SandboxedPythonProcess()("x = 1", {}, ("x",))
    assert result["code"] == "native_isolation_unavailable"


def test_computation_provenance_retains_filter_fingerprint():
    require_filter()
    result = isolated_backend().execute("x = 1", {}, {"x": "int"})
    assert isinstance(result, Complete)
    evidence = result.output_metadata["x"]["provenance"]["computation"]["isolation"]
    assert evidence == {
        "profile": PROFILE,
        "policy_sha256": POLICY_SHA256,
        "no_new_privs": True,
    }


def test_unrestricted_output_flood_is_bounded_and_worker_reaped(monkeypatch):
    require_filter()
    import tulga.adapters.python.process as module

    popen = subprocess.Popen
    children = []
    code = f"""import runpy, os
policy=runpy.run_path({str(POLICY)!r})
policy['install']()
while True:
    os.write(1, b'x'*4096)
"""

    def flood(argv, **kwargs):
        process = popen([sys.executable, "-I", "-S", "-c", code], **kwargs)
        children.append(process)
        return process

    monkeypatch.setattr(module.subprocess, "Popen", flood)
    result = SandboxedPythonProcess(max_output_bytes=512)("unused = 1", {}, ("unused",))
    assert result["code"] == "native_output_limit"
    assert len(children) == 1
    assert children[0].poll() is not None


def test_unrestricted_spin_is_timed_out_and_worker_reaped(monkeypatch):
    require_filter()
    import tulga.adapters.python.process as module

    popen = subprocess.Popen
    children = []
    code = f"""import runpy
policy=runpy.run_path({str(POLICY)!r})
policy['install']()
while True:
    pass
"""

    def spin(argv, **kwargs):
        process = popen([sys.executable, "-I", "-S", "-c", code], **kwargs)
        children.append(process)
        return process

    monkeypatch.setattr(module.subprocess, "Popen", spin)
    result = SandboxedPythonProcess(timeout=0.2)("unused = 1", {}, ("unused",))
    assert result["code"] == "native_timeout"
    assert len(children) == 1
    assert children[0].poll() is not None
