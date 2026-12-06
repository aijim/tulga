# TULGA architecture audit and incremental refactoring plan

**Status:** Owner review; no production changes in this audit. **Date:** 2026-12-06. The target and its DECIDED, BASELINE, CANDIDATE and TODO distinctions are in [TULGA_ARCHITECTURE.md](TULGA_ARCHITECTURE.md). In particular, its illustrative interfaces and TODOs are not instructions to add classes or mechanisms.

The existing runtime already supplies substantial information, action, event and recovery functionality. The main refactoring is to separate the existing responsibilities and reverse inappropriate dependencies without replacing that working runtime. The common neural interface, separately replaceable mappers and model-independent public composition are not yet present as end-to-end contracts. This plan proposes incremental decisions and tests; it does not establish that those changes improve model accuracy or cost.

## Checkpoint and audit boundary

- The audited tracked source is commit `8983ce8a2b20e06a775804e4a90b6523644d73b8`, preserved by local annotated tag `checkpoint/pre-architecture-audit-20261206`.
- The owner-provided `docs/TULGA_ARCHITECTURE.md` was untracked at audit start. Its exact contents were preserved as Git blob `1a50b4ba1d891a9647fdf111ba01c7eb1fa85a0e`, SHA-256 `06a13e32b9d950c3ffc391fae7b184a4fd966e5a30f7a740f01ce3cd7ea5e606`, and left untouched and unstaged. The tag identifies the commit and records both hashes. Restore a separate copy, if needed, with `git cat-file blob 1a50b4ba1d891a9647fdf111ba01c7eb1fa85a0e > /tmp/tulga-architecture-checkpoint.md`. A tag alone does not include an untracked file; retaining the referenced Git blob and/or a separate backup is necessary, especially when transferring or garbage-collecting the repository.
- The inspection covers the public facade, unified runtime, model clients, workplace and benchmark boundaries, representative tests, existing docs and frozen research manifests. Historical modules are catalogued below, not assumed safe to delete. Raw benchmark records, private journals and snapshots remain outside commits.

## 1. Current architecture and dependencies

This diagram depicts **static imports or ownership of constructed components**, not every runtime call:

```mermaid
flowchart TD
  Host[Host application] --> Public[tulga.agent.TulgaAgent]
  Public --> Guard[agent.inference_safeguards.GuardedClient]
  Public --> Workplace[adapters.workplace.event_agent.WorkplaceEventAgent]
  Workplace --> Runtime[runtime.unified.core.TaskRuntime / ActionRegistry]
  Workplace --> Reactive[runtime.unified.reactive]
  Workplace --> Skills[runtime.unified.skills.SkillExecutor / SkillPlanner]
  Workplace --> Stateful[StatefulAgent / EventManager / HybridAgent]
  Runtime --> Bindings[runtime.binding_store / references]
  Runtime <--> Resolver[runtime.unified.information.InformationResolver]
  Resolver --> Artifacts[FileArtifactStore]
  Skills --> Workflow[workflows.meeting_feedback.report]
  Workplace --> Backend[host-supplied backend / workplace capabilities]
  Guard --> Client[host-supplied model client]
  Client --> SDK[OpenAI SDK where selected]
  Reactive --> Client
  Skills --> Client
  Stateful --> Client
  Visual[workplace visual document backend] --> Client2[separately supplied vision client]
```

The diagram's runtime–resolver cycle is a **deferred import/call dependency**, not proof of a currently failing import: core calls the resolver for shared information, while resolver serialization imports core helpers. `runtime.unified.__init__` also eagerly re-exports runtime, planner and application modules; a caller can use `TaskRuntime` without initializing an LLM or adapter, but this does not yet prove a minimal provider- and application-independent *package installation*. `TulgaAgent` directly imports the workplace controller; its configuration and controller state expose workplace sessions and contacts. The public example uses a model stub; configured execution does not call it, but the facade still constructs workplace infrastructure.

### Maintained entry points and data paths

- [TulgaAgent](../tulga/agent.py) is the host facade: `submit`, `continue_task`, `execute`, `advance`, observations, inspection, outputs, artifacts, evidence, cancellation, save and resume. Explicit reactive, autonomous and configured modes remain supported.
- [TaskRuntime and ActionRegistry](../runtime/unified/core.py) maintain frames, binding resolution, action validation, receipts, observations and snapshots. `execute_action` validates inputs before invocation and result types afterward. The host and backend remain responsible for authentication and capability-specific authorization; a registry name or a content hash alone is not authority.
- [WorkplaceEventAgent](../adapters/workplace/event_agent.py) registers backend actions and drives reactive, skill and event paths. It combines generic scheduling with workplace contact resolution, sessions, service-specific capability registration, polling and publication. Its `_register` currently converts backend input declarations to `str`, which restricts genuinely typed native contracts.
- [InformationResolver](../runtime/unified/information.py), [BindingStore](../runtime/binding_store.py), [Binding](../runtime/binding.py) and [FileArtifactStore](../runtime/artifacts/store.py) provide shared immutable-object identities, local names, versioned rebinding, authorized reads, content checks and artifact storage. `Binding` still supports several storage forms and carries meaning, provenance, scope and lifecycle fields alongside shared objects; these are compatibility facts to audit, not evidence that each field can be removed.
- [EventManager](../runtime/unified/events.py) provides inbox, correlation, subscriptions, timers and a hybrid scheduler. Its state, the workplace pending state and skill/reactive state are persisted within the same `TaskRuntime` snapshot, but responsibilities are distributed.
- [Reactive control](../runtime/unified/reactive.py), [skill execution](../runtime/unified/skills.py) and [HybridAgent](../runtime/unified/agent.py) are distinct execution/control paths over the shared runtime. Configured procedures are possible without model calls; procedural planning and interpretation currently use `SkillPlanner`.
- [Model clients](../agent/model_client.py) provide `complete`, Responses-native `complete_tools`, and Responses image input. [GuardedClient](../agent/inference_safeguards.py) wraps calls made through `TulgaAgent`; it provides byte limits and a best-effort-redacted, fsynced local journal, not token or spend enforcement. Independently supplied visual clients and direct lower-level controller calls can bypass that wrapper. Raw/private records and snapshots still require protected storage.
- The older [CompositeExecution](../runtime/unified/composite.py), `runtime/python_interface`, and historical controllers/adapters support research and some benchmark integrations. They are not all on the `TulgaAgent` default path; imports and manifests must be checked per consumer before moving or removing anything. Existing [architecture documentation](architecture.md), [public API](public-api.md), [shared-information migration](shared-information-migration.md) and [research summary](../research/RESEARCH_SUMMARY.md) describe the current implementation, not the target.

## 2. Responsibility map and conformance

| Target responsibility | Existing implementation and actual role | Status and boundary problem |
|---|---|---|
| Information | `DataObject`, `InformationResolver`, `BindingStore`, scoped binding/reference resolution, artifact store and views | **Partial.** Objects and provenance exist separately from prompts; storage, task scopes, bindings and authorization are still tightly coupled to runtime state. Epistemic status and correction/version contracts are not a uniform public contract. |
| Operations | `Action`, `ActionRegistry`, backend `list_capabilities`/`validate`/`execute`, `SKILLS`, data-processing and artifact operations | **Partial.** Registered contracts exist, but there are two differently shaped capability descriptions and workplace registration makes inputs strings. Several useful operations expose JSON strings. Skills have hard-coded dispatch rather than all being registered actions. |
| Execution | `TaskRuntime.execute_action`, `SkillExecutor`, workplace action wrapper, `EventManager`, snapshots and receipts | **Partial.** Shared hard checks and durable primitives exist; validation, pending work, recovery, leases and orchestration are spread across the runtime, skills and adapter. Receipts are generally recorded *after* the operation, and snapshots are host-driven; no exactly-once or atomic external-effect guarantee follows. |
| Input mapping | `reactive.run` binding views and prompt, `TaskRuntime.build_context`, `WorkplaceEventAgent._skill_planning_context`, `LLMPlanner` and `SkillPlanner` prompt constructors, visual document prompt | **Partial and duplicated.** These are purpose-specific presentations, not independently replaceable mapper contracts; provider function schemas are constructed inside reactive control. Existing large-object projections and authorized inspection must be preserved. |
| Output mapping | JSON decoding in `reactive`, Pydantic parsing in `LLMPlanner`/`SkillPlanner`, native tool-call decoding in `reactive`, validators and adapter normalization | **Partial and mixed.** Some structure is validated, but no common invocation-scoped mapping context binds exposed aliases, reference versions and capabilities to one response. Exact reference hydration is not semantic grounding. |
| Control | `reactive.run`, `HybridAgent`, `SkillExecutor` plan progression and replanning, `EventManager`, workplace orchestration | **Partial.** Multiple strategies exist, and configured workflows work; control, effect handling, domain-specific logic and scheduling are intertwined. EventManager also makes model decisions, rather than only routing events. |

Status applies to the target contract, not a claim that a component is broken. Neither a new memory hierarchy nor an automatic strategy selector is required by the target.

## 3. Three traces through current code

### A. Reactive action and response

1. `TulgaAgent.submit(..., execution_mode='reactive')` calls `reactive.submit`, which creates a root, task-local input bindings and flat reactive state. `advance` calls workplace `run_until_idle`, which eventually calls `reactive.run`.
2. `reactive.run` builds goal, constraints, registry descriptions, history and binding views. It chooses the JSON or native rendering based on stored task state and calls the wrapped client. The same function decodes a response into a decision; it accepts at most one native tool call.
3. The controller checks the registered action, blocks repeated failed decisions, activates the backend frame and calls `TaskRuntime.execute_action`. Runtime resolves `$ref`/`$expr`, checks inputs and preconditions, invokes the registered wrapper, validates the result and creates a binding/receipt. The backend still performs its own authorization. A normal model response either waits for another user turn or becomes a task output.
4. Redacted model traces are kept in runtime state; the facade's client journal records before/after provider calls. Snapshotting is optional and host-directed. This is not an invocation-scoped, independently swappable mapper boundary.

### B. Semantic operation inside a configured procedure

1. `TulgaAgent.execute` validates and installs a `SkillPlan`; `$output` inputs are resolved by `SkillExecutor._resolve_inputs`. The table actions have a special case that preserves binding IDs instead of materializing values.
2. For `interpret_information`, the executor charges the skill call budget and calls `SkillPlanner.interpret` with the resolved declared observations, requirement and expected type. That method itself constructs the prompt, invokes `client.complete`, decodes JSON and checks the status.
3. The executor validates the interpreted value and resolves the output binding with a skill/source-binding provenance record. It does **not** create a complete generic model-invocation/source provenance contract or a separate epistemic status; current trace records should not be treated as proof of source claims.
4. Separately, [VisualDocumentBackend](../adapters/workplace/visual_documents.py) calls `complete_with_images` on its own client and records its own traces. This illustrates why a public-facade wrapper alone is not a universal model safeguard. There is currently no standalone neural operation sharing an explicit invocation/mapping interface with reactive control.

### C. Event-driven information request and restoration

1. A configured collection skill calls the workplace controller's `_skill_send`, which checks host-configured contacts and delegates `request_reply`. The adapter records a pending execution and returns its correlation ID; `EventManager.subscribe` suspends the task. Waiting does not require an LLM call.
2. The host calls `observe`/`observe_event`, or the backend is polled during `advance`. `receive_result` records an event; `EventManager` matches subscriptions and resumes the correct frame. Duplicate and conflicting results, timeouts and late events have explicit handling.
3. A resumed collection invokes the existing semantic interpretation path, stores supported results and can continue aggregation/reporting. `save` writes a version-1 snapshot via temporary file and replacement; `resume` reconstructs the controller, backend registry and persisted state. This is evidence of restoration in tested fixtures, not a guarantee of atomic external delivery or independently durable model operation state.

See [test_flat_reactive.py](../tests/test_flat_reactive.py), [test_workplace_event_agent.py](../tests/test_workplace_event_agent.py), [test_workplace_skill_collection.py](../tests/test_workplace_skill_collection.py) and [test_native_reactive_and_safeguards.py](../tests/test_native_reactive_and_safeguards.py) for representative current contracts.

## 4. Gaps, duplications and reasons to change

1. **Core-to-application dependency.** `tulga/agent.py` imports the workplace controller; `runtime/unified/skills.py` imports `workflows.meeting_feedback.report`, and hard-codes workplace-oriented messaging/report skills. Extracting generic coordination from these files is justified; moving a file or adding a facade while leaving the dependency in place would not solve it.
2. **No shared neural computation boundary.** Reactive control, task planner, skill planner/interpretation, optional verifier and visual operation each build or parse their own inputs/results. Both OpenAI SDK wrappers expose provider-shaped results. `GuardedClient` infers purpose from prompt keys; independently wired callers and images are outside it. Consolidate the actual invocation boundary, while keeping policies and output contracts purpose-specific.
3. **Mapping and execution are mixed.** Reactive renders schemas, parses output, enforces control and invokes operations in one loop. `TaskRuntime.build_context` also constructs a model-facing representation, and the skill/controller builders overlap. A bounded mapping context tied to an invocation is missing; using a textual alias must not grant access or follow a later rebinding silently.
4. **Split lifecycle and recovery.** `TaskRuntime`, `SkillExecutor`, `EventManager` and workplace pending queues each manage part of execution. The skill engine can replan and apply recovery policy, while the target executor should report outcomes and let a controller decide. Existing known pre-effect/uncertain-effect protections, correlation and restoration need behavior tests before relocating any responsibility.
5. **Information compatibility machinery.** Shared `DataObject` values and task-local bindings coexist with inline/artifact binding forms and legacy metadata. Information authorization uses a host-supplied exact authorization boundary and integrity checks; it is not a general identity system. Task-level names, object access, context visibility and event/observation identity must remain distinct. Do not drop existing fields or ancestry rules until their active consumers, snapshots and security behavior are accounted for.
6. **Unclear operation contracts.** The [action-contract review](../research/benchmarks/ACTION_CONTRACT_REVIEW_20261205.md) identifies nested JSON arguments, incorrect forcing of strings, uneven output schemas and effect descriptions. It is not evidence that all such interfaces should be changed in one release. Normalize only unambiguous representations and retain strict meaning, permission and side-effect validation.
7. **Packaging and historical compatibility.** `pyproject.toml` currently includes `runtime*`, `agent*`, `adapters*`, `workflows*`, `actions*`, `context*` and `examples*`; OpenAI SDK and openpyxl are mandatory dependencies. Review package boundaries after import dependencies are removed, rather than dropping packages that tests, snapshots or benchmark scripts still import. A model-free core and a model-free *installation* are different acceptance checks. The fixed-context comparison test reads ignored local research fixtures, so a clean checkout may not reproduce that test without separately supplied private records.

## 5. Proposed incremental sequence

Each stage is separately reviewable, preserves old evidence and has a deterministic gate. An illustrative name below is not a requirement to introduce a new class or package. No stage authorizes paid inference automatically.

| Stage | Smallest change and rationale | Gate before continuing |
|---|---|---|
| 0. Freeze and characterize | This audit and checkpoint. Capture representative action calls, output types, snapshot version 1, event lifecycle, errors and model-call traces as compatibility fixtures. Record existing known limitations rather than silently altering them. | Owner reviews P0 decisions below; offline baseline passes and benchmark source/manifests remain available. |
| 1. Stabilize existing core contracts | Identify the minimum host-callable `Action`/registry, `TaskRuntime.execute_action`, data reference and result behavior using current implementations. Exercise deterministic code without a provider or workplace backend. Avoid a second store or executor; retain existing snapshot encodings. | Model-free deterministic registered operation, reference hydration, denied access, provenance and snapshot round-trip; supported entry points and dependencies documented. |
| 2. First thin slice: input/output mapping at reactive boundary | Extract the *existing* construction and decoding from `reactive.run` behind small injectable callables or protocols, with a per-invocation mapping record of visible references/capabilities and versions. Keep JSON and native behaviors, registered tool contracts, guard and current defaults unchanged initially. Adapt through the current client rather than adding a parallel controller. | Recorded-response replay and actual public reactive path: same exposed evidence/actions, mapped decisions, authorization, response/clarification behavior, failures and receipts. Alias rebinding, inaccessible reference and unknown tool fail safely. Compare structural equivalence, not assumed identical model behavior. |
| 3. Shared neural invocation and standalone extraction | Route one `SkillPlanner.interpret`-equivalent standalone extraction and the reactive decision through the **same logical** invocation path, with separately replaceable input and output mappings and narrow output contracts. Carry source object and invocation provenance; keep model output a proposal until validated. Reuse the guard and journal; decide how image operations join without silently changing their input. | Local fake/recorded client: no agent loop for extraction, same invocation boundary as reactive, input isolation, typed output rejection, model/source provenance and privacy; guard applies before every migrated provider call. Existing standalone and public skill behavior remain compatible. |
| 4. Invert workplace dependency incrementally | Separate the generic parts of `WorkplaceEventAgent` (backend registration, coordination and lifecycle) from contact/session/service logic; move or inject the latter through the existing workplace adapter. Remove `skills.py`'s direct `meeting_feedback.report` dependency by registering/injecting the existing operation if the required behavior can be preserved. Do not create a second scheduler or state authority. Preserve compatibility entry points while consumers migrate. | A non-workplace application and a deterministic core caller run without initializing workplace infrastructure; existing workplace configured/reactive behavior, backend auth, events, output artifacts and benchmark adapters pass unchanged. |
| 5. Durable event-driven thin slice | Use the shared execution path for a small configured collection: request, correlate out-of-order replies, wait, restore, handle duplicate/late events and deadline, interpret supplied reply fixture, compute exactly, write a report. Preserve allowed partial completion and original provenance. | Two-session restoration and interruption tests; no duplicate external send, no retry of uncertain effect, no unauthorized access, exact report and independent artifact verification. Simulated evidence is labelled simulated. |
| 6. Consolidate after evidence | Audit remaining parallel context builders, binding fields and active historical imports. Simplify only when their replacement has passed replay and compatibility gates; document snapshot migration/retention before removal. Adjust packaging, formatting and docs in separate reviewable changes. | Full deterministic suite; clean-install/import checks; saved snapshots and pinned benchmark reproduction paths still work or have an explicitly approved migration. No historical reports or frozen results deleted. |

The immediate implementation proposal after review is **stage 1 plus the smallest stage-2 reactive mapping extraction**, not a wholesale move to the target directory tree. Stage 3 is required to demonstrate the shared neural interface; calling the reactive wrapper a unified interface before standalone extraction uses it would overstate progress.

## 6. Preserved behavior and compatibility risks

| Preserve / risk | Validation or mitigation |
|---|---|
| Public API, explicit mode selection, JSON default and opt-in native calls | Existing public/reactive tests and fake-client native/JSON transcript replay; intentional changes require a separate owner-reviewed note. |
| Custom clients and host capability backends | `complete(prompt)` clients and `complete_tools` where supported; preserve backend invocation and service permissions. Test typed backend declarations separately before changing string contracts. |
| Information identity, exact hydration and task-local names | Same authorized object and version resolved after rebinding, cross-task access under trusted workspace, guessed IDs and cross-workspace/principal denial. A mapping record captures exposed versions; execution rechecks current permissions and freshness. |
| Source, derived-value and observation provenance | Retain distinct observation identities for identical content and model invocation links; proposed model interpretations are not independent observations. Verify artifact hashes and missing/corrupted files. |
| Pending actions, event correlation and recovery | Preserve idempotency signatures, pre-effect versus uncertain outcomes, subscriptions, late/duplicate handling, timers, cancellation, partial results and bounded recovery. Do not infer external success from a receipt or promise exactly-once delivery. |
| Snapshot and restoration compatibility | Version-1 fixtures must restore bindings, information objects, agent state, pending operations and backend state. If a schema change is unavoidable, define and test an explicit migration and rollback before changing it. |
| Context fidelity | Preserve user messages, constraints, relevant histories and manageable values; retain authorized inspection and existing large-document planning projections. No silent truncation; structural coverage does not prove semantic sufficiency. |
| Model limits, record privacy and cost | Preserve pre-submission byte guard and fsynced journal for migrated paths; add equivalent safeguards to newly unified calls without exposing credentials or private observations. Byte size is not a provider token limit or budget, and unknown external charges must remain explicit. |
| Skills and benchmark integrations | Preserve configured `$output` dependency semantics and table-specific binding handling until replaced by an equivalent authorized path. Verify historical adapter imports, tool schemas, task manifests and unchanged evaluator behavior offline. |
| Installation and application isolation | Test a clean environment outside the repo, both current public package and a proposed core-only dependency boundary; retain optional dependencies and historical reproduction instructions until proven safe. |

## 7. Decisions for owner review

These are unresolved design choices; they are not permission to implement an entire new system.

1. **Minimal invocation contract:** Which objective, inputs, output contract, provider settings, usage, privacy and invocation identifiers must always be carried? Should mappers be ordinary injected functions or small protocols? Should text, native tools and image inputs share a representation or only a common invocation lifecycle?
2. **Mapping context:** Which exposed object identities, binding versions, aliases, contract versions and authorized capabilities are captured per invocation? How are stale, unexposed or changed references reported, and when is fresh authorization rechecked?
3. **Operation contracts:** What is the smallest schema supporting ordinary Python signatures, typed nested values, literal/reference arguments, output types and effects without breaking existing JSON-string adapters? Where should an alias or format normalization live?
4. **Execution and recovery:** Which states and failure/effect outcomes are stable public contracts? How do host-driven snapshot boundaries handle a crash between a side effect and its receipt, and when does the controller—not the executor—choose a retry or replan?
5. **Information lifecycle and epistemics:** Which `Binding` fields and storage variants are still needed for active snapshots and adapters? What minimal distinction between observation, report, model proposal and derived result is practical without implementing a belief system? How should supersession and stale references work?
6. **Public composition and dependencies:** How should a caller construct model-free core execution and opt into a model, while retaining `TulgaAgent` and workplace compatibility? Which host authentication and service-specific concerns stay strictly outside the core?
7. **Durable neural calls and records:** What storage/retention should be required for incomplete, in-flight, visual and failed provider responses? Who owns token/cost budgets across nested operations and provider/simulator calls? The current byte limit is not a monetary cap.
8. **Compatibility and cleanup threshold:** Which historical modules, experiment imports and snapshot versions remain supported? When may a compatibility shim be removed, and what reproducible archive is sufficient? Avoid removing code solely for line count.

## 8. Validation plan and current baseline

**Audit run:** 367 passed, one paid-model test skipped, one warning, and 19 subtests passed. Command used the existing `.venv` plus the locally installed pytest, ran `tests` excluding `tests/test_temporal_prototype.py`, and blocked Python IPv4/IPv6 `socket.connect`; no paid-model or benchmark evaluation was launched. The excluded Temporal prototype is optional; the skipped `tests/test_live_hybrid.py` requires explicit live-model configuration. A separate direct `TaskRuntime` smoke registered and executed an integer operation without constructing a model or application adapter; it does not establish a core-only install. This socket restriction is not an OS-level network namespace and does not by itself constrain arbitrary subprocesses; the audit did not invoke external services. A first system-Python attempt was not made for this audit; dependencies came from the existing project environment.

For every implementation stage:

1. Run focused deterministic tests for changed contracts, plus existing information, reactive, skill, event, recovery and artifact suites; run the full maintained offline suite after integration. Report skips, optional dependencies and failures.
2. Execute the guideline's three thin slices: reactive CSV/exact calculation with fake model decisions, standalone extraction with a recorded response, and durable event-driven collection/report across separate sessions. Distinguish configured execution, replay, simulation and live autonomy.
3. Replay malformed decisions, stale/unauthorized references, pre-effect and uncertain-effect failures, missing or corrupt artifacts, duplicate/late events, interrupted execution and snapshot restoration. Check that no invalid or unauthorized instruction reaches a side effect.
4. Verify input/output mapper replacement independently, immutable invocation mapping context, full manageable evidence and authorized inspection; do not claim equivalent LLM understanding from equality of serialized information. Verify provenance, exact computation and artifact contents independently.
5. Build/install the package in a clean environment, check public and core-only imports, examples and optional dependencies. Audit pinned benchmark scripts, manifests, result paths and evaluator compatibility without rerunning paid tasks.
6. Record affected files, implementation decisions, before/after behavior, any approved migration, test results and limitations. Keep code formatting separate from behavioral changes where practical. Keep benchmarks, negative results and historical manifests; do not commit private traces, credentials or operational snapshots.

Only after deterministic gates pass should a separately frozen, budgeted model-driven diagnostic be considered. A small smoke or thin slice is not evidence of general benchmark superiority. Large paid batches require the owner's explicit approval under the guideline.
