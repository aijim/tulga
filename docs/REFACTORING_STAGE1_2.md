# Stage 1–2 review checkpoint

**Scope:** Core-contract characterization and the smallest reactive input/output mapping extraction. The owner-approved [architecture guideline](TULGA_ARCHITECTURE.md) and [refactoring plan](REFACTORING_PLAN.md) were preserved first in commit `775236a`; [the boundary design](NEURAL_BOUNDARY_DESIGN.md) was committed separately. No paid inference or external service calls were made. This report intentionally stops before standalone semantic migration, workplace dependency inversion and further consolidation.

## Before and after

Before, `reactive.run` both built the prompt and native schemas, invoked the model, parsed JSON or native tool calls, and executed the decision:

```mermaid
flowchart LR
  R[Reactive loop] --> Render[Inline prompt and schema construction]
  Render --> M[Existing model client]
  M --> Decode[Inline JSON or tool-call decoding]
  Decode --> E[TaskRuntime action execution]
```

After, the same controller invokes separate replaceable functions and retains the same model client, executor and state:

```mermaid
flowchart LR
  R[Reactive loop] --> Q[NeuralRequest]
  Q --> I[Input mapper]
  I --> M[Existing guarded model client]
  I --> C[Invocation mapping context]
  M --> O[Output mapper]
  C --> O
  O --> V[Reference-version check]
  V --> E[Existing TaskRuntime and backend]
```

This is a first logical boundary, not a fully unified neural invocation service. The public `TulgaAgent` still depends on `WorkplaceEventAgent`; the computational core already permits a directly registered deterministic action without initializing a model or workplace adapter. That core-only runtime smoke does not demonstrate a core-only installation: the package still includes provider/application dependencies.

## Changes and interfaces

- [neural_mapping.py](../runtime/unified/neural_mapping.py) defines small `NeuralRequest`, `ExposedReference` and immutable `MappingContext` values. The request carries objective, inputs, capability descriptions and an output-contract identifier. The context captures invocation ID, exposed binding IDs and versions, object/artifact references, immutable serialized capability descriptions and the output-contract identifier. It is not a second information store or authorization authority.
- [reactive_mapping.py](../runtime/unified/reactive_mapping.py) contains the extracted existing JSON/native prompt policies, tool schema renderer and output decoding, plus the reference-version check. Established imports from `runtime.unified.reactive` are re-exported. The default prompt and tool shapes remain the same in deterministic checks.
- [TulgaAgent](../tulga/agent.py) accepts independent, optional `reactive_input_mapper` and `reactive_output_mapper` trusted-host callables in construction and restoration. A mapper's contract is documented in [public-api.md](public-api.md). Host-supplied mapper functions are not included in snapshots; they must be supplied again on restore. Existing callers and JSON defaults remain supported.
- The existing guarded client's optional invocation ID links a reactive mapping context, redacted inference journal record, trace and final model-response information provenance. Legacy direct controllers using plain `complete(prompt)` clients still work. A pending response restored from an older snapshot may have no earlier invocation ID.
- Mapping logic previously inline in `reactive.run` was moved rather than duplicated. No operation contract, action registry, information store, controller, snapshot format or skill implementation was replaced. The change adds small mapping modules and tests, so the repository has more lines even though that decision logic no longer lives in the loop.

## Intentional behavioral changes and execution trace

A reactive action using `$ref`, a reference inside `$expr`, or an adapter's `arguments_json` reference is rejected before execution if the binding was not exposed for this invocation or its binding version, object identity or artifact identity changed. The check and existing action execution run under the information lock to prevent a normal concurrent rebind between checking and resolving. This may increase lock contention or hold the lock during an external backend call; it is a deliberate correctness tradeoff to review. Opaque strings other than the established `arguments_json` field are not parsed for references. `arguments_json` is treated as reference-bearing when it contains the `$ref` syntax, so an application that intended that exact syntax as literal data may be rejected; this boundary needs further contract review. Mapping context does not authenticate callers, replace runtime scope checks or prove correct semantic grounding.

A representative JSON or native reactive call now follows: (1) the root's visible binding views and identity/version snapshots form a `NeuralRequest`; (2) input mapping produces the unchanged provider-facing prompt and a context; (3) the existing guard records and invokes the client; (4) output mapping produces the existing decision shape; (5) the controller checks the invocation's exposed action and reference identities, then `TaskRuntime.execute_action` and the backend perform their existing validation and authorized operation; (6) the runtime retains its action receipt and result provenance. A normal final response is stored with the mapping invocation ID. A fake-client regression verifies that rebinding between steps 2 and 5 produces no backend call or receipt.

The check does not add exactly-once delivery, an atomic external-effect receipt or crash-safe recovery between an external side effect and snapshot. Rejected decisions consume no external effect but can create an unresolved action-result binding under the current loop. A previously allowed reference to an unexposed or rebound binding can now fail; this is the requested security/integrity change, not a claim of equivalent model behavior.

## Remaining limitations and decisions

- Standalone neural extraction, skill planning/interpretation, visual requests and optional semantic completion assessment are not routed through this first reactive mapping boundary. They retain their existing recording and safeguard coverage. Stage 3 must bring a reactive decision and a standalone neural operation through one common invocation boundary before that target can be claimed complete.
- Mapping identity uses existing binding IDs as aliases. General alias syntax, output schemas beyond the current identifiers, multimodal representation and nested budget accounting remain open. The immutable context records metadata; it does not establish truth, provide a world model or replace execution-time authorization.
- Tool contracts remain unchanged, including workplace input coercion to strings and nested JSON fields. The workplace controller, domain-specific skill dispatch and overlapping context builders remain. There is no claim that the dependency inversion or duplication audit is complete.
- Model-result provenance is added to reactive final answers; other neural-derived information paths require the stage-3 provenance audit. Journals are best-effort redacted and can contain private operational data. Default journals are in private temporary directories unless the host configures durable storage.
- New mappers are trusted host code and must accurately report exposed references and contracts. Replacing a mapper can change model behavior even if available information is structurally equivalent. Saved mapper callables are not serialized; applications must restore them explicitly.

## Verification and next step

The maintained offline suite, excluding the optional Temporal prototype and blocking Python IPv4/IPv6 socket connections, passed 378 tests and 19 subtests, with one opt-in paid-model test skipped and one warning. The socket block is not an OS-level restriction on subprocesses. The suite uses existing private local benchmark fixtures for some tests, which may be absent in a clean checkout. No live model, simulator or paid benchmark was launched.

The next proposed implementation is **stage 3**: migrate one standalone semantic extraction and reactive decisions through a common, small invocation boundary, with declared inputs, output contract, guard/journal, source/model provenance and fake-client tests. Before doing so, review the lock duration, mapper callable contracts, arbitrary alias representation, image handling and the information trust boundary. Dependency inversion, operation-contract redesign and historical cleanup remain later, separately reviewable stages.
