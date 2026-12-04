# Workplace capability and authentication audit

The frozen autonomous and recovery baselines remain at commits `03da562` and `d3cb4f8`. The official budget task image was initialized separately for this audit. Its earlier application instructions documented credentials for both RocketChat and ownCloud; the autonomous runner supplied a RocketChat session only. Saved failed requests had empty ownCloud headers. The history baseline did not successfully download the files, so it does not supply a successful comparison of file authentication. RocketChat tokens are not used for ownCloud.

`DockerWorkspaceBackend` now exposes `list_documents`, `download_document`, and `upload_document`. They use the host-provided `TULGA_OWNCLOUD_USERNAME` and `TULGA_OWNCLOUD_PASSWORD` on each ownCloud request, using HTTP Basic authentication against the fixed benchmark service endpoint. Credentials do not appear in action arguments, model prompts or backend snapshots. The environment or credential provider must supply them again after process restart; this is not a general credential vault. The benchmark uses an isolated HTTP environment, not production transport security. The process environment is not encrypted and should be protected. Authorization errors are normalized, and the planner sees configured versus missing-authorization status; `configured` alone does not prove that a server accepts the credentials.

The official task image used here lacked `openpyxl`. Spreadsheet inspection and creation now use the installed host library, with bounded workspace-only byte transfer through the existing Docker boundary. PDF text extraction and page rendering remain separate from visual interpretation. Uploaded content can have external side effects; interrupted writes are not exactly-once, and reconciliation remains necessary. This adapter is not a security sandbox.

## Deterministic readiness

The no-model readiness script used a disposable official budget task container and its authorized benchmark account. Results under ignored `results/workplace_capability_readiness_v1/` preserve the initial failures and successful reruns. The last complete service run passed:

| Capability | Evidence |
|---|---|
| Authentication and contact discovery | RocketChat login and unique authenticated-account lookup |
| Message delivery and correlation | Controlled self-message and subsequent correlated self-reply; not a coworker simulator response |
| File discovery and download | OwnCloud directory listing and catalog PDF download |
| PDF inspection | Text extraction; page rendering separately checked in an isolated container |
| Workbook creation and inspection | Generated workbook and exact expected cell values |
| File upload | Unique test workbook uploaded, then removed |
| Restoration | New process, host-reprovided credentials, workbook re-download and exact cells; independently checked round-trip bytes |

The initial readiness run failed because the image lacked `openpyxl`; dependent upload and restoration checks could not execute. Later checks passed after moving workbook processing to the host. A controlled self-reply checks real message transport and matching but does not demonstrate a real coworker reply or cross-process message-scheduler restoration. No vision-model call or handwritten interpretation was performed. The test messages remain in the disposable task environment. Live workspace and artifact files may contain sensitive data; snapshots are access-restricted but unencrypted.

A configured, model-free skill plan listed the authorized catalog directory, downloaded its PDF, and extracted 1,866 characters; the runtime completed all three steps with zero model calls. This is a file-capability workflow, not a complete configured employee-budget, interviewer or attendance solution and not evidence of autonomous planning. Full configured-task validation remains open.

## MCP compatibility

MCP can expose tool schemas and invocation results as an optional interface over these existing actions. Its [tool specification](https://github.com/modelcontextprotocol/modelcontextprotocol/blob/main/docs/specification/2026-07-28/server/tools.mdx) supports discovery and typed tool inputs; its [authorization specification](https://github.com/modelcontextprotocol/modelcontextprotocol/blob/main/docs/specification/2026-07-28/basic/authorization/index.mdx) concerns access to an MCP server. Neither automatically supplies ownCloud credentials, verifies task permissions, or replaces TULGA's binding, scheduling and side-effect semantics. A future adapter would need explicit per-service authorization, schema validation, failure mapping, provenance and bounded result handling. No MCP dependency or server has been added in this stage.

## Remaining limitations

Capability readiness is specific to this initialized task image, account, source file and time. The benchmark credentials should not be assumed to work in another environment. The agent has not demonstrated full task completion merely because the catalog is readable. Missing permissions, expired credentials, server changes, repeated model plans and ambiguous human replies remain possible. The runtime limits identical failed action retries and blocks after repeated matching authentication failures, but does not infer that every alternative is exhausted. The existing session and action logs require access control and cannot guarantee exactly-once mutations. The subsequent matched budget comparison is in [WORKPLACE_CAPABILITY_COMPARISON.md](WORKPLACE_CAPABILITY_COMPARISON.md).
