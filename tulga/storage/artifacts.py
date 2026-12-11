"""Immutable JSON artifacts with content verification and stable references."""

import hashlib, json, os, tempfile
from pathlib import Path


class FileArtifactStore:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def put(self, value):
        raw = json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
        # Only externalize if JSON can reconstruct the exact Python data value.
        if json.loads(raw) != value:
            raise ValueError("value is not losslessly JSON serializable")
        digest = hashlib.sha256(raw).hexdigest()
        path = self.root / (digest + ".json")
        if path.exists():
            if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
                raise ValueError("artifact integrity failure")
        else:
            fd, tmp = tempfile.mkstemp(prefix=".artifact-", dir=self.root)
            try:
                with os.fdopen(fd, "wb") as f:
                    f.write(raw)
                    f.flush()
                    os.fsync(f.fileno())
                os.replace(tmp, path)
            finally:
                if os.path.exists(tmp):
                    os.unlink(tmp)
        return "sha256:" + digest, len(raw)

    def get(self, ref):
        if (
            not isinstance(ref, str)
            or not ref.startswith("sha256:")
            or len(ref) != 71
            or any(c not in "0123456789abcdef" for c in ref[7:])
        ):
            raise ValueError("invalid artifact reference")
        raw = (self.root / (ref[7:] + ".json")).read_bytes()
        if hashlib.sha256(raw).hexdigest() != ref[7:]:
            raise ValueError("artifact integrity failure")
        return json.loads(raw)
