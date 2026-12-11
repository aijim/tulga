"""Internal entrypoint: trusted initialization then a fail-closed syscall filter."""

import runpy
from pathlib import Path

if __name__ == "__main__":
    directory = Path(__file__).resolve().parent
    policy = runpy.run_path(str(directory / "seccomp_policy.py"))
    worker = runpy.run_path(str(directory / "worker.py"))
    worker["main"](lockdown=policy["install"])
