"""Run with: python -m examples.hybrid_execution.trusted_mixed

Trusted offline source only. This transport is not an untrusted-code sandbox.
The example creates the ordinary Controller and registers its usual mechanisms.
"""

from tulga.adapters.python import TrustedPythonProcess
from tulga.core import (
    Call,
    Controller,
    Operation,
    OperationExecutor,
    OperationRegistry,
    Plan,
    ScriptInterpreter,
)
from tulga.core.executor.native_python import NativePythonExecutor
from tulga.contracts.values import thaw

SOURCE = """
songs = call("songs")
selected = [song for song in songs if song["year"] == 2020]
selected.sort(key=lambda song: song["name"])
for song in selected:
    if len(song["name"]) > 0:
        return call("inspect", song=song)
return None
"""


def main(native=None):
    operations = OperationRegistry()
    operations.register(
        Operation(
            "songs",
            lambda args, ident: [
                {"name": "B", "year": 2020},
                {"name": "A", "year": 2020},
                {"name": "C", "year": 2019},
            ],
            {},
            "list",
        )
    )
    operations.register(
        Operation("inspect", lambda args, ident: args["song"], {"song": "dict"}, "dict")
    )
    native = native or NativePythonExecutor(
        TrustedPythonProcess(), trusted_offline=True
    )
    controller = Controller(
        {
            Plan: ScriptInterpreter(native_python=native),
            Call: OperationExecutor(operations),
        }
    )
    root = controller.submit(Plan(SOURCE))
    controller.run(100)
    frame = controller.frames[root]
    assert frame.error is None, frame.error
    print(thaw(frame.outputs))


if __name__ == "__main__":
    main()
