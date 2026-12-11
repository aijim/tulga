"""Linux x86-64 computation-only syscall boundary, installed in a fresh worker.

AST restrictions are independent admission policy, not the security boundary.
Unknown syscalls default to EPERM; alternate ABIs default to libseccomp's kill.
"""

import ctypes
import errno
import hashlib
import json
import platform
import os
import resource
import sys

PROFILE = "linux-seccomp-computation-v1"
# No filesystem paths, sockets, processes/threads, exec, signals to other tasks,
# tracing, privilege, namespace, device, shared-file or IPC management calls.
ALLOW = (
    "brk",
    "munmap",
    "mremap",
    "mprotect",
    "rt_sigaction",
    "rt_sigprocmask",
    "rt_sigreturn",
    "sigaltstack",
    "getpid",
    "gettid",
    "clock_gettime",
    "getrusage",
    "futex",
    "getrandom",
    "exit",
    "exit_group",
    "sched_yield",
    "restart_syscall",
)
# Restricted separately: read(0), write(1/2), close/fstat/lseek(0/1/2), and
# mmap with MAP_ANONYMOUS. No file-backed mmap, readv/writev, dup or descriptor
# acquisition is allowed. Descriptor 0 is input-only, even if backed by a file.
RULES = {
    **{
        name: [(0, 4, fd, 0) for fd in fds]
        for name, fds in {
            "read": (0,),
            "write": (1, 2),
            "close": (0, 1, 2),
            "fstat": (0, 1, 2),
            "lseek": (0, 1, 2),
        }.items()
    },
    "mmap": [(3, 7, 0x20, 0x20)],
}
POLICY_SHA256 = hashlib.sha256(
    json.dumps({"allow": ALLOW, "rules": RULES}, sort_keys=True).encode()
).hexdigest()


class Comparison(ctypes.Structure):
    _fields_ = [
        ("arg", ctypes.c_uint),
        ("op", ctypes.c_int),
        ("datum_a", ctypes.c_uint64),
        ("datum_b", ctypes.c_uint64),
    ]


def install():
    """Irreversibly constrain this worker. Never call in the controller process."""
    if (
        sys.platform != "linux"
        or platform.machine() != "x86_64"
        or ctypes.sizeof(ctypes.c_void_p) != 8
    ):
        raise RuntimeError("sandbox supports verified Linux x86_64 hosts only")
    with open("/proc/self/status") as status:
        capabilities = next(
            line.split()[1] for line in status if line.startswith("CapEff:")
        )
    if os.geteuid() == 0 or int(capabilities, 16) != 0:
        raise RuntimeError(
            "sandbox requires an unprivileged worker without effective capabilities"
        )
    # Must complete all dynamic library/policy imports before loading the filter.
    library = ctypes.CDLL("libseccomp.so.2", use_errno=True)
    library.seccomp_init.argtypes = [ctypes.c_uint32]
    library.seccomp_init.restype = ctypes.c_void_p
    library.seccomp_rule_add_array.argtypes = [
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.c_int,
        ctypes.c_uint,
        ctypes.POINTER(Comparison),
    ]
    library.seccomp_syscall_resolve_name.argtypes = [ctypes.c_char_p]
    library.seccomp_syscall_resolve_name.restype = ctypes.c_int
    library.seccomp_load.argtypes = [ctypes.c_void_p]
    library.seccomp_release.argtypes = [ctypes.c_void_p]
    library.seccomp_attr_set.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_uint32]
    context = library.seccomp_init(0x00050000 | errno.EPERM)
    if not context:
        raise RuntimeError("cannot allocate seccomp filter")
    try:
        # SCMP_FLTATR_CTL_NNP=3: require libseccomp to set no_new_privs. Failure
        # to set this or install the filter is fatal before source preparation.
        if library.seccomp_attr_set(context, 3, 1) != 0:
            raise RuntimeError("cannot require no_new_privs")
        for name in (*ALLOW, *RULES):
            syscall = library.seccomp_syscall_resolve_name(name.encode())
            if syscall < 0:
                raise RuntimeError(f"unresolved required syscall: {name}")
            for specification in RULES.get(name, [None]):
                comparison = Comparison(*specification) if specification else None
                if (
                    library.seccomp_rule_add_array(
                        context,
                        0x7FFF0000,
                        syscall,
                        1 if comparison else 0,
                        ctypes.byref(comparison) if comparison else None,
                    )
                    != 0
                ):
                    raise RuntimeError(f"cannot restrict syscall: {name}")
        resource.setrlimit(resource.RLIMIT_NPROC, (0, 0))
        resource.setrlimit(resource.RLIMIT_NOFILE, (3, 3))
        if library.seccomp_load(context) != 0:
            raise RuntimeError("kernel refused seccomp filter")
    finally:
        library.seccomp_release(context)
    return {"profile": PROFILE, "policy_sha256": POLICY_SHA256, "no_new_privs": True}
