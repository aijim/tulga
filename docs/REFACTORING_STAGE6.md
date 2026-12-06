# Stage 6: consolidation and review checkpoint

Stage 6 completes the current structural-refactoring phase for the tested paths. It does not establish production durability, autonomous accuracy, or model-provider-independent installation. The design vision remains [TULGA_ARCHITECTURE.md](TULGA_ARCHITECTURE.md); this document describes the implementation and its exceptions. Stage 5 evidence is preserved at commit `372b660` and in [REFACTORING_STAGE5.md](REFACTORING_STAGE5.md). No paid inference or external service was used.

## Components and dependency direction

```mermaid
flowchart TD
  App[Trusted application] --> API[TulgaAgent]
  App --> Backend[Authorized backend / registered actions]
  API --> Host[ExecutionHost: composition and coordination]
  Workplace[WorkplaceEventAgent] --> Host
  Workplace --> Backend
  Host --> Control[Reactive / skills / event control]
  Host --> Core[TaskRuntime and action registry]
  Control --> Core
  Core --> Info[Information resolver and artifact store]
  Core --> Backend
  Control --> Input[Purpose-specific input mapper]
  Semantic[Standalone semantic operation] --> Input
  Input --> Boundary[invoke_neural / existing guard]
  Boundary --> Transport[Caller-supplied model transport]
  Transport --> Output[Purpose-specific output mapper]
  Output --> Control
  Output --> Semantic
```

This is a logical dependency and runtime composition diagram, not a claim that every low-level module has no transitive dependency on application or package code. Some maintained specialized paths are exceptions below. A host selects the backend and model; it controls authorization and persistence. Registered deterministic actions can execute without an agent or model. The model's output is a proposal: the runtime still validates and authorizes operations and resolves references.

| Responsibility | Actual implementation | Boundaries and debt |
| --- | --- | --- |
| Information | [`information.py`](../runtime/unified/information.py), [`core.py`](../runtime/unified/core.py), [`runtime/artifacts`](../runtime/artifacts) | Shared objects, bindings, provenance, authorized resolution and artifact storage. Legacy binding representations remain in historical paths. The long information lock and legacy reference contracts are unchanged. |
| Operations | `Action` and `ActionRegistry` in [`core.py`](../runtime/unified/core.py); [`backend_actions.py`](../runtime/unified/backend_actions.py); [`runtime/data_processing`](../runtime/data_processing) | Host-provided implementations and validators, with external-service authorization in adapters. Contracts and backend registration are not yet completely uniform. |
| Execution | `TaskRuntime`, [`skills.py`](../runtime/unified/skills.py), [`events.py`](../runtime/unified/events.py), [`execution_host.py`](../runtime/unified/execution_host.py) | Validation, task states, skill execution, receipts, events and snapshots. Host and skill executor still contain dense coordination; they are not transactional execution engines. |
| Input mapping | [`reactive_mapping.py`](../runtime/unified/reactive_mapping.py), [`semantic_extraction.py`](../runtime/unified/semantic_extraction.py), purpose-specific planning prompt constructors and `map_prompt_input` in [`neural_mapping.py`](../runtime/unified/neural_mapping.py) | Reactive and standalone semantic mappings are independently replaceable. Planning retains its existing purpose-specific prompt and uses the shared pass-through mapper. |
| Output mapping | Reactive and semantic output mappers, schema validation in [`planner.py`](../runtime/unified/planner.py) and [`skills.py`](../runtime/unified/skills.py), optional completion validator in [`reactive.py`](../runtime/unified/reactive.py) | Each call preserves its existing output format and validation; mapping is not proof of semantic correctness. |
| Control | [`reactive.py`](../runtime/unified/reactive.py), [`planner.py`](../runtime/unified/planner.py), [`skills.py`](../runtime/unified/skills.py), [`events.py`](../runtime/unified/events.py) | Existing reactive, procedural and event-driven control; no new controller or automatic strategy selection. |

## Consolidation changes

- `SkillPlanner.plan`, `LLMPlanner` task decomposition/action selection/observation interpretation, and the optional reactive semantic completion assessment now use `invoke_neural`. They retain their existing prompt content and schema/output checks. `map_prompt_input` is a small pass-through for already constructed prompts, not a mapper registry or new algorithm. The shared boundary records invocation identity, redacted request/response, usage and failure stage, and uses the existing guard. The LLM planner retains its detailed validation error for corrective feedback. Low-level callers that previously passed an unguarded model client now obtain the default guard, byte limit and private temporary journal; this is an intentional safety change. A facade-provided `GuardedClient` retains its configured limits and journal. These guards do not guarantee a monetary limit, total token limit, provider compliance or durable workflow state.
- Existing host restoration now checks a small set of recorded cross-component relationships and raises `SnapshotConsistencyError`, a `ValueError` carrying a `diagnostics` list, before invoking `backend.restore_state`. It checks each recorded `frame_actions` execution has a pending entry for the same existing frame, each pending entry refers to an existing frame, and each `event_recorded` pending entry refers to an inbox event. The Stage 5 missing-pending reproduction is now rejected. Validation neither reconstitutes state nor infers external effects. Older snapshots without the `frame_actions` field continue to load using the pre-existing compatibility behavior, so this check cannot discover missing entries that leave no recorded relationship. Other waiting states, arbitrary history consistency, artifact integrity and external outcomes are not comprehensively validated. Applications using inconsistent snapshots that previously loaded must fix or replace them explicitly; no automatic migration is provided for corrupt state.
- No new manager, state store, execution controller, planner algorithm, authorization policy or information lock was added. Existing `ExecutionHost` coordination, backend factory hint, workplace public-facade compatibility arguments and historical implementations remain. No package dependencies were removed because package extras, examples and historical code have not been isolated and compatibility-tested as independent distributions. The runtime can avoid importing OpenAI and workplace modules in the tested application; `pyproject.toml` still requires OpenAI SDK and openpyxl at installation.

The Stage 5 report accurately records the old load behavior; its corresponding regression test now asserts explicit rejection. The unsafe external-effect window and unsaved observation window remain unchanged.

## Public construction and execution slices

- Deterministic core: construct `ActionRegistry`, register an `Action`, construct `TaskRuntime`, create a task and execute the action. No model is needed.
- Generic application: `TulgaAgent(model, backend)` defaults to `ExecutionHost`; `submit(..., execution_mode='reactive')`, `advance`, `inspect`, `outputs`, `observe`, `save` and `resume` are the host-facing lifecycle. [`examples/reactive_csv.py`](../examples/reactive_csv.py) exercises a fake-model, non-workplace application and exact calculation. A test runs it in a separate process and checks that workplace modules and the OpenAI client are not imported. Public `execute` installs a configured procedure; `submit(..., execution_mode='autonomous')` uses the existing skill planner.
- Standalone semantic operation: `interpret_information(client, observation, requirement, expected_type, input_mapper=..., output_mapper=...)` invokes the same neural boundary without an agent loop. Its provenance labels are caller-supplied and do not grant access; the caller must authorize the observation. The model result is a proposal.
- Event-driven workplace application: provide the backend/controller composition, submit or execute, advance, explicitly save, restore, observe a correlated reply, save again and advance. The three-process Stage 5 test exercises fake external requests, out-of-order replies, fake semantic outputs, exact computation and a verified report. Explicit controller-factory injection remains available; backend factory hints remain for compatibility. Workplace contact/session options on the facade are compatibility debt, not requirements for generic applications.

## Neural invocation inventory

| Path | Status |
| --- | --- |
| Public reactive JSON/native decisions, optional reactive completion assessment | Shared boundary, purpose-specific mappers, facade guard. |
| Standalone and skill semantic interpretation | Shared boundary, separate semantic input/output mappers. |
| Maintained `SkillPlanner.plan`, `LLMPlanner` decomposition, decisions and interpretation | Shared boundary with existing planning/output schemas. |
| `VisualDocumentBackend.complete_with_images` | **Maintained application-specific exception.** The text/tool boundary lacks an image-input contract. This separately supplied client has page bounds and an optional budget hook, but does not inherit the public guard or its journal. A safe multimodal contract and safeguards require separate design; do not silently flatten image data into text. |
| `adapters.workplace.verification.LLMSemanticVerifier` and `adapters.workplace.decision_client.DecisionClient` | **Legacy application-specific exceptions.** The former supports the older workplace agent; the latter is a supplied-client normalization wrapper. Their safeguards depend on composition, and they are not the current public facade's semantic assessment. Preserve compatibility and audit before migration or retirement. |
| Older `agent.planner`, historical τ² variants and benchmark simulators/evaluators | Historical/benchmark-specific calls, outside the maintained facade boundary. Reproduce from frozen sources; no universal safeguards asserted. |
| `agent.model_client` | Low-level provider transports, not high-level neural computations; direct use bypasses the shared invocation guard. |

## Reliability and debt

The Stage 5 externally visible-effect/receipt crash window, host-driven snapshot durability and in-memory event acknowledgement remain unresolved. Saved state can restore the tested waits, but an external effect may occur before any durable record; the old snapshot may permit a duplicate send. Do not blindly retry an uncertain operation. There is no exactly-once guarantee. Snapshot files can contain sensitive data and require host-controlled permissions and retention.

A separate design should evaluate durable intent and stable execution IDs, service-supported idempotency, explicit uncertainty and external reconciliation; durable ingress and acknowledgment/redelivery coordination; and the actual commit and crash boundaries. These are candidates, not implemented mechanisms. A second design should distinguish literal data from references, atomically capture authorized stable inputs, preserve nested JSON and binding-ID consumers, recheck execution-time authorization and freshness, and only then shorten the existing long information lock. No transaction manager or new reference system is introduced here.

Further debt: the host and skill executor remain substantial (approximately 261 and 461 source lines respectively); callbacks, scheduling and persistence coordination overlap conceptually but do not have a proven safe small extraction. Event managers in host and skills operate on shared runtime state and must not become independent stores. Backend-selected controller hints and workplace facade arguments should move toward explicit application composition when compatibility is reviewed. Package optionality, legacy skill descriptors, context builders, historical execution paths, operation contracts and image safeguards need targeted follow-up. Do not remove historical reproducibility or change reference behavior solely to reduce lines.

## Validation and recommended next work

Focused tests cover the changed snapshot checks and preserved saved-state behavior, neural journaling, existing planner prompts and schemas, planning preflight rejection, optional assessment, generic reactive execution, standalone interpretation, and process-separated event execution. The maintained offline suite exercises existing authorization, version checks, recovery, reference resolution and adapters. The results are deterministic fixture results, not a live model or external integration test.

After owner review, pursue narrow bottleneck-driven work rather than another structural phase: (1) design the durability and prepared-input boundaries separately; (2) audit image and legacy workplace invocation safeguards; (3) measure actual mapping and operation-contract bottlenecks using explicitly authorized experiments; (4) review package extras and interface compatibility when an isolated installation can be tested. Do not treat remaining design debt as evidence of performance or production readiness.

Final verification: the maintained offline suite passed **409 tests and 19 subtests**, with **1 skipped opt-in paid-model test and 1 warning**; the optional Temporal prototype was excluded. The focused Stage 5/6, hybrid and reactive selection passed **38 tests**. The same socket-blocked command and its limitations are documented in [Stage 5](REFACTORING_STAGE5.md); the subprocess fixture also blocks Python IPv4/IPv6 socket connections. This is not an OS-level network sandbox. No live provider, simulator or paid benchmark was called.
