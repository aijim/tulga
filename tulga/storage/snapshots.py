"""Private physical snapshot JSON I/O; lifecycle validation stays with Controller."""

import json
import os
import tempfile
from pathlib import Path


def write_snapshot(path, value):
    path = Path(path)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix="." + path.name + ".", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(value, stream, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)  # mkstemp guarantees a private 0600 file.
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def read_snapshot(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))
