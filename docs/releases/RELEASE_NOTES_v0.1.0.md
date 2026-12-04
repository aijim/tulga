# TULGA v0.1.0 — experimental release

TULGA v0.1 is an experimental hybrid agent execution framework. It provides explicit reactive, autonomous and configured modes over task state, registered capabilities, bindings, artifacts and events. This release does not claim general benchmark superiority or production readiness.

## Included

* A public `TulgaAgent` facade for task submission, configured workflows, event delivery, inspection, output and evidence retrieval, snapshots, restoration and cancellation. Reactive execution makes action decisions in a single root frame; autonomous and configured execution use the existing skill runtime.
* The existing OpenAI SDK model client and Pydantic validation; authorized host-provided capability backends; bounded table operations with exact decimal or integer currency representations; and experimental workbook editing and PDF page removal.
* Persistent task state and event-driven waiting using the existing native runtime, plus a host-operated project-reporting example. Simulated separate-process tests cover restoration, a deadline, a late reply and approval-gated report delivery.
* Optional workplace, analysis and Temporal-prototype dependencies. Temporal remains isolated; the OpenAI Agents SDK and LangGraph are not required. Automatic mode selection, full OCHS and procedural learning are not implemented.

## Verification

* Full regression on Python 3.12.3: **260 tests run: 259 passed, one skipped**. The skipped test was `test_live_hybrid.LiveHybridTests.test_natural_meeting_observations`, which requires an explicitly enabled paid-model run. No broad paid benchmark was run for this release.
* Built the 0.1.0 wheel; installed it outside the repository in clean Python 3.12.3 virtual environments, once with only required dependencies and once with all declared optional extras. Both dependency checks passed. Public imports, reactive and configured execution, the project-workflow factory and the README quickstart were exercised without model API calls.
* The verified local wheel is `dist/tulga_agent-0.1.0-py3-none-any.whl` (SHA-256 `d9912b14d7779263692ef276e2e7a9c7248584cbd3d252e07ca7f243084a7c37`). Build artifacts remain Git-ignored; this is not a published package.
* The regression includes eight historical τ² adapter/Python-τ² tests; frozen manifests and existing historical commits were preserved. This is compatibility evidence for the covered interfaces, not a rerun of the historical benchmark evaluations.
* The prior focused model tests selected bounded table aggregation with and without an explicit user instruction to do so, under a general deterministic-preference policy. These two small synthetic runs are documented in [VERSION_0_1.md](VERSION_0_1.md); they do not establish broad reliability or efficiency benefits.
* A bounded credential-pattern scan covered tracked and non-ignored source, local JSON/JSONL/text/log result records, selected test/build logs and wheel entries. It reported no match paths and no skipped files. Pattern scans do not establish absence of all sensitive information; ignored result files and operational snapshots must remain protected.

## Limitations

The host is responsible for authentication, permission enforcement, external event polling, approval, deployment, secure storage and retention. The in-process runtime and document parsers are not a security sandbox. Snapshot contents may contain private data and credentials, and redaction is best effort. External side effects are not guaranteed exactly once; recovery after an uncertain delivery requires reconciliation. A deadline cannot necessarily interrupt an operation already in progress.

Completion of a plan is not proof of semantic goal satisfaction. The project-reporting application has not demonstrated live multi-day reliability. Workbook and PDF modification support only documented subsets of document features; forms, arbitrary full-fidelity PDF editing and formula recalculation are not supported. Version and environment choices beyond the tested Python 3.12.3 setup are not verified in this release. The public API, deployment guidance and integration details are in [docs/public-api.md](../public-api.md), [VERSION_0_1.md](VERSION_0_1.md) and [PROJECT_MANAGEMENT_EXAMPLE.md](../examples/PROJECT_MANAGEMENT_EXAMPLE.md).
