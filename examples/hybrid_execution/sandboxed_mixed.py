"""Offline mixed Plan with a required kernel-filtered computation transport.

Run: python -m examples.hybrid_execution.sandboxed_mixed
No model or external API is called. Missing isolation is a terminal failure.
"""

from tulga.adapters.python import SandboxedPythonProcess
from tulga.core.executor.native_python import NativePythonExecutor
from .trusted_mixed import main

if __name__ == "__main__":
    main(NativePythonExecutor(SandboxedPythonProcess()))
