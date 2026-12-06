# Stage 4 dependency inversion: review checkpoint

**Scope:** Separate the public agent's generic execution composition from workplace contact and service behavior. No new scheduler, task runtime, information store, neural mapping algorithm, paid inference or benchmark batch was introduced. The [stage 3 review](REFACTORING_STAGE3.md) remains the record of the shared neural boundary and the long-duration information lock.

## Dependencies before and after

Before, the general facade imported a workplace controller and the skill executor directly imported a meeting-feedback workflow:

```mermaid
flowchart LR
  A[TulgaAgent] --> W[WorkplaceEventAgent]
  W --> R[TaskRuntime / EventManager / SkillExecutor]
  R --> F[Meeting feedback workflow]
  W --> B[Workplace and other backends]
```

After, the facade defaults to the generic host. Workplace adapters select their application composition, which extends the same host and uses the same runtime:

```mermaid
flowchart LR
  A[TulgaAgent] --> H[ExecutionHost]
  H --> R[TaskRuntime / EventManager / SkillExecutor]
  H --> BA[Backend action registration]
  WA[WorkplaceEventAgent] --> H
  WB[Workplace backend] --> WA
  WA --> F[Meeting feedback workflow]
  N[Reactive / semantic requests] --> I[Existing invoke_neural]
```

These arrows show code/composition relationships, not every call at runtime. There remains one `TaskRuntime` and its existing event manager and skill executor per host, rather than an additional state store or scheduler.

## Responsibilities and construction

- [`ExecutionHost`](../runtime/unified/execution_host.py) contains the pre-existing shared lifecycle: task submission, skill and reactive scheduling, backend polling, result routing, snapshots and restoration. [`backend_actions.py`](../runtime/unified/backend_actions.py) contains the moved backend-to-action registration and execution wrapper. These are extractions of existing behavior, not an independent orchestration engine. The host remains a substantial coordination class and is a candidate for further simplification after behavior is better characterized.
- [`WorkplaceEventAgent`](../adapters/workplace/event_agent.py) extends the generic host with contact discovery, session and contact validation, message addressing, workplace-specific ambiguity checks, service-readiness details, feedback artifact creation and workplace-specific failure grouping. It retains the old import and direct constructor for existing workplace code.
- [`TulgaAgent`](../tulga/agent.py) imports no workplace module. It uses `ExecutionHost` unless the trusted host explicitly passes `controller_factory` or the supplied backend exposes `tulga_controller_factory`. Workplace Docker and reply backends provide that hint; `CombinedBackend` forwards one compatible hint and rejects conflicts. A custom workplace backend that previously relied on automatic workplace behavior must either supply the hint or explicitly pass `controller_factory=WorkplaceEventAgent`, including at restoration. These are host-controlled Python objects, not model-provided authorization.
- Existing public `session_headers`, `allowed_people` and `contacts` parameters remain as workplace compatibility options; the generic path does not require or validate a workplace session. Contact workflows require an application controller. Workplace callbacks enforce the existing recipient and session restrictions. The generic skill planner no longer presents the feedback-specific `generate_artifact` skill, though its legacy configured-skill contract remains available when an application supplies the artifact implementation.
- The core skill executor no longer imports `workflows.meeting_feedback`. The actual feedback-report implementation remains in that workflow and is injected by the workplace adapter or the workflow's own registry. A direct custom `SkillExecutor` using the legacy feedback skill without that workflow registry must now supply an `artifact_fn`; this is an intentional compatibility requirement instead of an implicit domain dependency.
- Workplace-specific source grouping for authentication failures moved from the skill executor to the workplace adapter callback. Generic repeated-authorization handling remains in the skill executor. The shared neural invocation, reference/version checks and long-held information lock are unchanged.

The generic host writes new coordination state under `__execution_host__`; the workplace subclass retains `__workplace_events__`. Generic restoration recognizes old workplace-keyed snapshots and preserves their legacy event source. New generic executions use `execution_` IDs and `backend` as the observation/event source; workplace composition keeps the prior `workplace_` IDs and source. Existing callers that inspect private snapshot keys or assume the old IDs/source for a non-workplace backend must adjust. These metadata changes do not change official scoring, reference syntax or authorization checks. Application-specific pending work must be restored with the same application controller/backend composition.

## Validation applications and compatibility

1. **Model-free:** an isolated subprocess registers and executes a deterministic `TaskRuntime` operation without constructing a model or workplace adapter.
2. **Non-workplace reactive:** [`examples/reactive_csv.py`](../examples/reactive_csv.py) reads an authorized temporary CSV, transfers the generated exact-calculation specification using a binding reference, runs the existing `calculate_exact` operation and returns `3.30` through `TulgaAgent`. Its decisions are recorded fixtures, not autonomous inference. A fresh subprocess confirms that no `adapters.workplace` module, meeting workflow or OpenAI model client is imported.
3. **Workplace:** focused existing tests exercise configured and reactive action execution, contact scope, message waiting, event correlation, out-of-order responses, interpretation, late replies, restoration and report generation. The test backend explicitly advertises the application controller, just as the real workplace adapter does. A separate test restores a legacy workplace-format snapshot with a pending result into the generic host for a generic asynchronous backend; actual workplace sessions and contact workflows still require their workplace composition.

The test additions also cover generic asynchronous waiting and duplicate-result handling across a snapshot, cross-turn continuity, authorization and mapper behavior through the existing regression tests. The maintained offline regression suite passed **394 tests and 19 subtests**, with one opt-in paid-model test skipped, one warning and the optional Temporal prototype excluded. Python IPv4/IPv6 socket connections were blocked; that is not an OS-level block on subprocesses. Historical frozen evaluation results and manifests were not rewritten. Current benchmark adapters using the public facade remain covered by the deterministic adapter suite; this is not a new benchmark result. Existing snapshot support is tested for representative version-1 cases, not every historical snapshot.

## Model invocation paths outside `invoke_neural`

| Path | Status and existing guard limitation |
|---|---|
| `SkillPlanner.plan` | Maintained procedural planning. Through `TulgaAgent` it receives the guarded client, but it does not use the common invocation function; direct low-level callers can supply an unguarded client. |
| `LLMPlanner` task decomposition, action selection and observation interpretation | Maintained hybrid/event path. Facade-supplied client is guarded; direct construction is not automatically guarded. |
| Reactive optional semantic completion assessment | Maintained opt-in path using the controller client directly; guarded through the facade, not the shared invocation mapping. |
| `VisualDocumentBackend.complete_with_images` | Workplace-specific visual operation with a separately supplied client; the facade's text/tool guard does not automatically cover it. Image-size and optional budget checks are not universal token/cost safeguards. |
| `adapters.workplace.verification` and `decision_client` | Application/experimental wrappers using supplied clients; protection depends on their composition. |
| `agent.planner`, older τ² hybrid, hierarchical, skill and Python adapters | Historical or benchmark-specific model paths. Preserve for reproduction; not all are on the maintained public-agent path and not all are guarded. |
| τ² history agent, user simulators and evaluators | External benchmark model calls, outside the public-agent guard. Existing experiment harnesses provide separate limits and recording where configured. |
| `agent.model_client` SDK transports | Provider adapters used by guarded or direct callers; use alone does not impose the public-agent journal or limits. |

No claim of universal inference protection is made. Byte preflight limits do not establish a token limit, monetary ceiling or live-provider correctness. The package's mandatory dependencies still include the OpenAI SDK and openpyxl, so the demonstrated runtime import/construction independence is **not** a core-only package installation or dependency-minimization claim.

## Lock and reference follow-up

The long-duration information lock remains unchanged. A future, separately reviewed design must distinguish literal data from explicit references; atomically capture stable authorized operation inputs; define a prepared-input execution contract; preserve legacy nested JSON, `$expr` and binding-ID consumers; recheck execution-time authorization and operation-specific freshness; and then shorten the lock. No transaction manager, new information store or weakening of reference consistency is introduced here. See [stage 3](REFACTORING_STAGE3.md) for the demonstrated contention and crash-window limitations.

## Remaining debt and review

The extracted host and skill executor still contain dense coordination logic. Compatibility state-key migration, application session parameters on the facade, the legacy feedback-skill descriptor, string-only backend action registration, older context builders and multiple historical execution paths remain. `SkillPlanner` still contains a generic instruction about discovery before messaging. Do not remove these simply to reduce line count; assess them as separate contract and control changes. Old snapshots that contain workplace communication state require the workplace adapter on restore; an unknown custom backend cannot be automatically identified as workplace. Explicit factory injection is the supported compatibility route.

The next stage is owner review followed by durable event-driven validation, including interruptions around real external effects where an authorized test environment exists. Current tests use fixtures and do not establish exactly-once delivery, atomic effect/receipt persistence, production readiness or long-running live reliability.
