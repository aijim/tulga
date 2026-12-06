# Credentials and diagnostic handling

The host is responsible for protecting credentials, task data, snapshots, artifacts and diagnostic records. Use a secret manager or protected environment, restrict access to stored data, and rotate a credential if it is exposed. Snapshots and artifacts are not encrypted by the runtime; keep their paths and any existing inference-journal directory access-controlled.

[`runtime.unified.redaction`](../../tulga/runtime/unified/redaction.py) provides best-effort redaction for diagnostic records. It is not a complete data-loss-prevention boundary, and raw operational snapshots and artifact values may contain service authentication or private observations. Review material separately before sharing it.

A historical credential exposure and a bounded remediation audit occurred in the separate experiment workspace. That audit does not establish that this repository, other workspaces, external stores or backups contain no secrets. Treat each release and deployment as a separate review.
