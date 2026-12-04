# TULGA 0.1: installation and operational status

TULGA 0.1 is a prototype hybrid execution framework, not a production-ready service or a claim of benchmark superiority. The supported import is `from tulga import TulgaAgent`; the host supplies a compatible model client and authorized capability backend. The public API is described in [docs/public-api.md](../public-api.md). The namespace paths used by earlier experiments remain available; they may include optional benchmark-specific dependencies.

## Install

From a checkout with Python 3.10 or newer:

```sh
python -m pip install .
python -m pip install '.[workplace]'  # optional browser, table and PDF capabilities
python -m pip install '.[analysis]'   # optional token and plotting analysis
python -m pip install '.[temporal-prototype]' # optional isolated prototype only
```

The base package uses Pydantic, the OpenAI SDK and OpenPyXL. Browser use additionally requires a compatible Playwright browser executable. Workplace Docker operations require a separately provisioned authorized container and relevant service sessions. PDF page rendering requires `pdftoppm`; PDF text inspection may require system PDF tools. Historical tau2 benchmark experiments remain in the repository checkout and require their own separately installed benchmark and compatible Python version; the experimental runner modules are not included in the wheel. No OpenAI Agents SDK, Temporal server or LangGraph is required for the core public path.

The built wheel and import from outside the checkout were verified locally. This repository has not been published to a package index. Existing top-level namespaces such as `agent` and `runtime` remain for compatibility and can conflict with other installed packages; use an isolated environment.

## Execution and capabilities

* `reactive` makes one decision at a time in the root task, without initial decomposition, plan fragments or child frames. Synchronous actions are validated and executed by the existing runtime. Asynchronous results use its event manager and subscriptions. Model decisions and usage, action receipts, bindings and context views persist in its snapshots. It stops on model-call budget exhaustion and prevents blind repetition of an identical failed action. Semantic correctness is not mechanically proven by an answer.
* `autonomous` and configured `execute` use the existing skill executor and task frames, and support independent waiting and event-driven continuation. Completion contracts verify their declared structural conditions, not all original semantic requirements.
* Registered capability descriptions and both planner prompts prefer deterministic processing for exact calculation, grouping, filtering and artifact editing, and neural interpretation for semantic ambiguity. This is a preference, not enforcement or a guarantee of correct model selection.
* Artifact-backed tables support bounded selection, filtering, grouping, sum/count/min/max, sorting and constrained joins; decimal strings or integer minor units avoid binary float arithmetic. Workbook editing and PDF page copying create separate outputs; not every document feature is preserved. Form filling and full-fidelity document editing remain unsupported. See [ENGINEERING_CONSOLIDATION.md](../../research/framework-integration/ENGINEERING_CONSOLIDATION.md).

## Security and deployment

The host must authenticate users and services, authorize capabilities and events, provision storage, poll messaging services, and provide a model client. The in-process runtime is not an OS sandbox, multi-tenant authorization service or security boundary. Do not expose arbitrary objects, tools or untrusted generated code. Operational snapshots, histories and artifacts may contain secrets and personal information; restrict access, handle retention, and encrypt them externally if required. Diagnostic redaction is best effort. Cancellation cannot undo a sent action, and the crash window between an external side effect and durable persistence means exactly-once delivery is not guaranteed. Deadline checks do not guarantee cancellation of an in-flight call. Clients must reconcile uncertain outcomes.

## Focused validation

`tests/test_flat_reactive.py` covers single-frame execution, action authorization, receipts, bounded recovery and restart after a pending reply. The full regression suite and build checks are reported in the final work summary. Two small `gpt-6.2-sol` model-driven table scenarios are recorded under ignored `results/reactive_v01_acceptance`: the general-policy case and an explicit request each selected `process_table`, used one root frame, and returned the expected decimal totals. Each used two model calls. This is a narrow synthetic result, not evidence of general reliability or a controlled benchmark improvement. Frozen earlier results remain unchanged.

The [project-reporting application](../examples/PROJECT_MANAGEMENT_EXAMPLE.md) demonstrates host-operated sessions using the public API. Its separate-process tests exercise restoration, missing and late replies and delivery approval using a simulated backend. Live multi-day service operation is not established.

The voluntary grouped test used 1,791 input and 123 output tokens; the explicitly requested test used 1,801 input and 198 output tokens. Each is one run with a three-row synthetic table, and both had the general deterministic-preference instruction. The model selected a `process_table` action in each; the explicit case additionally requested deterministic processing in the user goal. Those numbers are not a matched general-performance claim.

Release verification details, the skipped paid-model test, compatibility scope and known limitations are recorded in [RELEASE_NOTES_v0.1.0.md](RELEASE_NOTES_v0.1.0.md).
