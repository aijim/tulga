# Stage 3 review checkpoint

Stage 3 connects reactive decisions and one standalone semantic interpretation to the same neural invocation function. No new controller, execution state, information store, model router, mapper registry or paid benchmark was added. The previous stage and its scope are recorded in [REFACTORING_STAGE1_2.md](REFACTORING_STAGE1_2.md).

## Architecture and dependency changes

Before, reactive control called the model directly after its own input mapper; `SkillPlanner.interpret` separately constructed a semantic prompt, called the model and parsed the result. After:

```mermaid
flowchart LR
  R[Reactive controller] --> Q1[Reactive request and mappers]
  S[Standalone interpretation or skill] --> Q2[Semantic request and mappers]
  Q1 --> N[invoke_neural]
  Q2 --> N
  N --> G[Existing GuardedClient]
  G --> M[Explicit model client]
  N --> O[Mapped result and invocation context]
  O --> R
  O --> S
  R --> E[Existing TaskRuntime and backend]
```

[`invoke_neural`](../runtime/unified/neural_mapping.py) performs one input mapping, guarded model call and output mapping. It assigns one invocation ID, records model usage and redacted trace data, and records the failure stage and exception type while re-raising the original exception. It does not schedule work, execute operations, authorize access or select models. The existing `NeuralRequest` and `MappingContext` are reused. Callers choose their own input and output functions; no mapper registry was added. Purpose is explicitly passed to the guard so a custom prompt shape cannot bypass the relevant byte limit.

[`interpret_information`](../runtime/unified/semantic_extraction.py) is a standalone function using that boundary, without an agent loop. It sends the declared observation, requirement and expected type using the existing skill-interpretation prompt, validates resolved standalone results, and returns the result and source/invocation provenance. Caller-supplied source-reference strings are provenance labels: the caller must obtain and authorize source data. When the model reports an identifier, it is included in the standalone provenance. The function can take independent custom mappers or a configured guarded client. A bare client is wrapped with existing default safeguards and a private temporary journal; a trace records its location.

`SkillPlanner.interpret` delegates to the same standalone implementation but preserves its prior dictionary result and leaves the declared-type check to the existing skill executor. Semantic output stored by the executor now records the source binding or observation and the model invocation ID, with `source='model interpretation'`; it is not an independently verified fact. This is a provenance addition, not a new epistemic-state system. `SkillPlanner.plan` is unchanged.

## Representative flows

**Reactive:** the existing controller constructs a `NeuralRequest` from visible task data; the reactive input mapper renders the existing JSON or native prompt and captures binding identities and versions. `invoke_neural` journals and calls the model, then the reactive output mapper decodes one decision. The controller verifies exposed references and capabilities; the existing runtime and backend validate, authorize and execute the operation and record its result. Reactive final model responses retain the invocation ID.

**Standalone extraction:** a caller supplies an authorized observation, a requirement, expected type and optional source reference labels. The semantic input mapper sends only those declared values, with no reactive history or action catalog. The same `invoke_neural` function journals the model call; the semantic output mapper decodes `resolved` or `clarify`. The standalone function validates resolved values and returns a model-interpretation proposal with source references and invocation ID. Invalid model outputs are rejected and carry an input-mapping, model-invocation, output-mapping or semantic-validation failure stage in the supplied trace.

## Information lock investigation

The stage-2 reactive path still holds the existing information `RLock` from reference-version verification through `TaskRuntime.execute_action`, including the backend call. A deterministic two-thread test confirms that a concurrent rebinding waits while a deliberately slow backend runs, and that the backend receives the version that was visible during inference. This establishes consistency for that tested path but also confirms the contention concern. The new neural invocation and standalone semantic path do not acquire this lock.

Short-duration capture is feasible for ordinary direct `$ref` values in principle: resolve and copy authorized values while locked, then execute against those values. It is **not yet a safe uniform replacement** under current contracts:

- `TaskRuntime.execute_action` resolves arguments as part of its own validation, so passing already materialized values back through it can reinterpret literal dictionaries containing reference-shaped data. A trusted prepared-input execution contract would need to preserve validation, receipt signatures, preconditions and authorization.
- Legacy τ² references can be encoded in `arguments_json` and are hydrated later by `ReferenceTauBackend`; table capabilities can accept a binding ID string and dereference it inside the backend. Releasing the lock before those paths finish would allow a later rebind to change their input. Blindly decoding arbitrary strings would confuse literal data with references and alter compatibility.
- Capturing immutable information does not freeze the external world, extend permissions or establish freshness. Execution-time authorization and operation-specific preconditions remain necessary.

Accordingly, this stage retains the existing lock for the reactive action path and does not spread it to other paths. A follow-up should define a small authorized prepared-input contract and explicit typed-reference compatibility boundary, test direct, expression, table and nested-adapter calls, and only then release the lock before external effects. It must not add a transaction manager or weaken external authorization. Until then, concurrent information updates may wait on slow actions. The existing receipt/snapshot boundary still does not provide exactly-once delivery or eliminate the crash window after an external effect.

## Remaining invocation paths and decisions

`SkillPlanner.plan`, `LLMPlanner`, optional semantic completion assessment and the workplace visual backend do not yet use `invoke_neural`. Their current behavior and safeguards remain as before. The visual backend's image-capable client and direct lower-level model calls can bypass the public agent's guard. No universal multimodal format, automatic model fallback, nested budget system or new reference syntax was introduced. Semantic source labels are not an authorization mechanism, and typed outputs do not establish semantic correctness.

The public facade still constructs `WorkplaceEventAgent`; the target dependency inversion is stage 4 and has not been implemented. Open decisions include a minimal prepared-input/authorization contract, mapper context for non-binding aliases, model/provider-neutral output schemas, image-input safeguards, invocation budgets across nested calls, and how all migrated paths retain durable provenance. Keep current snapshot and benchmark interfaces until separately validated.

## Verification and review

Focused deterministic tests cover both users of `invoke_neural`, standalone mapper replacement, declared input isolation, invalid results, source and invocation provenance, pre-submission byte rejection even with a custom prompt, and concurrent rebinding. Existing reactive, skill, event, authorization and recovery tests continue to apply. The full offline regression suite passed **388 tests and 19 subtests**, with one opt-in live-model test skipped and one warning. The optional Temporal prototype test module was excluded; Python IPv4/IPv6 socket connections were blocked, which does not impose an OS-level network restriction on subprocesses. No live model, simulator or paid evaluation was launched. Proceed to stage 4 only after owner review of this checkpoint and the unresolved lock boundary.
