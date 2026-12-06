# Tulga — Architecture and Development Guidelines

**Version:** 0.1 (design baseline)  
**Date:** 2026-12-06  
**Author:** Suihe (design direction; consolidated with AI assistance)  
**Audience:** Project owner, contributors, and Codex

> This document defines the intended architecture, not the architecture currently implemented in the repository. It is a living design guideline. It distinguishes decisions from candidate mechanisms and unresolved questions. Do not interpret every illustrative interface as a requirement to create a new class or module.

## 1. Motivation and scope

Tulga is a general-purpose architecture for intelligent computational systems that integrate neural reasoning, explicit information, deterministic computation, and interaction with the external world.

Intelligence is a component of computation, not a replacement for computation. Tulga should separate what the system knows, what it can do, how information and instructions are exchanged with neural models, how decisions are made, and how operations are executed reliably.

The central technical problem is the **bidirectional interface between neural intelligence and explicit computation**:

1. **Input mapping:** How should information, available computational capabilities, goals, and relevant state be represented as model input?
2. **Output mapping:** How should model output be translated into explicit information, grounded references, executable instructions, and other typed computational results?

A third, related concern is **control**: when and how to invoke neural or deterministic computation, and how to compose them into goal-directed behavior. Reliable computational infrastructure is the foundation for all three.

Tulga is not primarily a workflow engine, a memory product, an LLM wrapper, or a benchmark-specific agent. It may support all of these use cases, but none defines the entire architecture. It should be usable without an LLM, and a neural operation should be usable without an autonomous agent loop.

### 1.1 Development philosophy

The current priorities are:

- **Architecture-driven development:** make the system simple, tidy, robust, understandable, composable, and independent of particular applications.
- **Bottleneck-driven development:** observe concrete limitations, identify their causes, design the simplest effective solution, and verify improvement.
- **Formal research:** preserve evidence throughout development, but defer extensive hypothesis testing, ablations, and publication-oriented experiments until a meaningful result or a specific question justifies them.

Engineering tests and controlled diagnostic comparisons remain necessary. Deferring formal research does not mean deferring validation. Do not assume that a theoretically elegant design improves accuracy, cost, or latency.

### 1.2 Status terminology

| Status | Meaning |
|---|---|
| **DECIDED** | A conceptual responsibility or principle established in the design discussions. Preserve unless evidence motivates an explicit revision. |
| **BASELINE** | Recommended initial implementation; not a permanent architectural restriction. |
| **TODO** | Design remains open. Investigate the stated concerns before introducing mechanisms. |
| **CANDIDATE** | Possible solution, not approved for mandatory implementation. |

## 2. Architecture overview

Tulga has six foundational responsibilities, organized into three architectural areas. These are logical boundaries, not necessarily six classes, services, or packages.

```mermaid
flowchart TD
    App[Application / user / event] --> C[Control]
    C --> E[Execution]
    C --> N[Neural computation interface]
    E --> O[Operations]
    E --> I[Information]
    O --> N
    I --> IM[Input mapping]
    O --> IM
    N --> IM
    IM --> M[Model]
    M --> OM[Output mapping]
    IM -. invocation mapping context .-> OM
    OM --> R[Typed result / proposal / instruction]
    R --> C
    R --> O
    O --> W[Files / APIs / databases / people]
```

The diagram represents runtime interactions, not static import dependencies. A neural operation can invoke the neural interface and return its result to the executor; a controller can invoke the same interface to obtain a decision. Model output does not directly modify the information store or execute external effects.

| Area | Responsibility | Central question |
|---|---|---|
| Computational core | Information | What information exists and how can it be accessed? |
| Computational core | Operations | What can the system do? |
| Computational core | Execution | How can operations be performed reliably? |
| Neural interface | Input mapping | How should computational inputs be presented to a model? |
| Neural interface | Output mapping | How should model outputs be interpreted computationally? |
| Control | Control | What should happen next, and when? |

### 2.1 Dependency principles — DECIDED

- The computational core does not require a particular LLM, model provider, controller, benchmark, or application. It must work with ordinary code alone.
- Neural computation consumes core contracts; core execution invokes registered implementations without needing to understand their neural internals.
- Controllers use the core and neural interfaces. The core must not import application-specific controllers or adapters.
- Application-specific concepts (employees, departments, retail orders, workplace service sessions) belong to applications, registered operations, or adapters.
- Provider-specific message formats, tool-call encodings, and SDK details belong to model adapters, not the information store or executor.
- Use dependency injection or ordinary composition where needed. Do not introduce dependency-injection frameworks merely to enforce these boundaries.

### 2.2 Stable infrastructure versus evolving mechanisms

| Responsibility | Intended stable contract | Evolving implementation |
|---|---|---|
| Information | Object identity, references, types, provenance | Storage backend, views, semantic representation |
| Operations | Input/output contracts, invocation, effects | Capability implementations and descriptions |
| Execution | Validation, lifecycle, results, recovery semantics | Scheduling, persistence backend, event delivery |
| Input mapping | Computational input to model input and mapping context | Selection, ranking, serialization, context policy |
| Output mapping | Model output and mapping context to typed result | Parsing, grounding, normalization, semantic checks |
| Control | Task progression and composition through shared execution | Reactive, planned, procedural and rule-driven strategies |

Stable does not mean immutable forever. Change a contract if evidence shows a fundamental limitation, but do not redesign unrelated infrastructure when experimenting with a mapper or controller.

## 3. Cross-cutting design principles

1. **Information exists independently of prompts.** Prompts are representations for reasoning, not the authoritative data store or obligatory data transport.
2. **Use the simplest mechanism that performs the task reliably.** Exact code, rules, classifiers, local neural networks, small language models, large language models, and people are all legitimate computational mechanisms.
3. **Boundaries are defined by responsibility, not implementation method.** An input mapper, output mapper, or operation may be deterministic, neural, or hybrid.
4. **Exact when possible.** Do not ask models to reproduce large tables, perform exact arithmetic, or carry out deterministic iteration when ordinary computation suffices. Domain-specific precision and correctness requirements determine the numeric representation.
5. **Separate decisions from execution.** A model can propose what to do; the runtime enforces contracts, permissions, and execution guarantees.
6. **Natural interfaces.** Use familiar tools, meaningful names, typed arguments, clear units, and conventional programming constructs. Hide framework internals unless they are relevant to the decision.
7. **Composable control.** Different control strategies should share infrastructure and may invoke one another through explicit contracts. Do not force every computation into an LLM loop or a dependency graph.
8. **Traceability and epistemic discipline.** Preserve sources, derivations, model involvement, and the distinction between evidence and claims.
9. **Waiting is ordinary.** External operations may suspend for days. Durable execution and recovery must not depend on a continuously running model conversation.
10. **Complexity requires justification.** Prefer a small number of concepts, clear dependency directions, readable code, and one implementation per responsibility where practical. Add mechanisms in response to actual limitations.

## 4. Information

**Status:** DECIDED — responsibility and conceptual separation. BASELINE — typed objects, references, provenance and views. TODO — precise schemas, ownership, lifecycle and semantic state policies.

### 4.1 Responsibility

The information subsystem represents, stores, retrieves, and exposes information independently of any particular model call or controller. It provides access mechanisms; it does not decide what information a model should see for a particular reasoning objective.

Distinguish three concepts:

| Concept | Meaning | Example |
|---|---|---|
| Information object | Identifiable data with type and provenance | Employee table |
| Binding | A contextual association between a name or role and an information reference | `employees -> ref_23` |
| View | A consumer-specific representation of an object | Full table, schema, preview, selected rows |

A reference identifies information; a binding gives it meaning in a task or computational context. Multiple tasks may refer to the same object without duplicating its contents. Do not equate binding scope with physical storage ownership.

### 4.2 Design

Illustrative conceptual representation:

```python
InformationObject:
    id
    type
    data_or_blob_ref
    metadata
    provenance
    epistemic_status  # where meaningful

Binding:
    name
    information_ref
    # scope and version policy: TODO
```

Support familiar types as needed: text, integers, booleans, decimals, dates, records, lists, tables, files, and entity references. Use Decimal for exact financial arithmetic where appropriate; do not prohibit floating point in domains that require it. Avoid a large custom type system before requirements are known.

Prefer immutable or versioned evidence and results. A correction should preserve the prior evidence and make the replacement or supersession explicit. Current task state and beliefs may evolve; immutability of evidence does not mean immutability of the current view of the world.

A pending operation or future-result handle may change lifecycle state and eventually reference an immutable result. Do not conflate a pending handle with the immutable payload itself.

### 4.3 Provenance and epistemic status

These are separate concerns:

- **Provenance:** source, producing invocation or operation, input references, and relevant versions.
- **Epistemic status:** observation, reported claim, model proposal or hypothesis, derived result, etc., as appropriate to the information.
- **Lifecycle:** current, superseded, pending, failed or invalidated, where applicable.

An email is evidence that a message was received, not proof that every claim in the email is true. A model-extracted record must retain its connection to the source and model invocation. A deterministic calculation can be exact while its inputs are inaccurate. Do not promote model-generated assertions to observed facts merely because their schema is valid.

Full belief revision, ontology reasoning, truth maintenance, and persistent world-state management are not required in the initial core. Preserve extension points and provenance sufficient to support them later.

### 4.4 Initial interface — illustrative

```python
store.put(data, *, provenance, metadata=None) -> InformationRef
store.get(ref) -> InformationObject
store.describe(ref) -> InformationDescription
store.inspect(ref, selector) -> InformationView
```

Exact operations should receive the authorized data they require, without asking the LLM to reproduce it. Large values may reside in a blob store; references remain usable without embedding their full contents in prompts. Access controls must apply to reads, views, references, and cross-task sharing.

### 4.5 TODO

- Determine the minimum supported type and reference contracts using real operations.
- Define binding scope, naming, visibility, lifetime, and export rules across tasks and invocations. Do not assume historical frame machinery must be retained or discarded wholesale.
- Decide object immutability/versioning, correction links, stale-reference behavior, and downstream invalidation semantics.
- Define minimal provenance and epistemic metadata without building a belief engine.
- Decide persistence, blob storage, retention, deletion, and access control boundaries.
- Determine which views can be generated exactly and which benefit from neural mechanisms; distinguish stored source objects from generated views and summaries.

## 5. Operations

**Status:** DECIDED — common capability interface. BASELINE — typed registered functions. TODO — exact contract schema, effects, composite execution and discovery semantics.

### 5.1 Responsibility

An operation performs a meaningful computational or interactive task. It has explicit inputs, outputs, and a contract. Its implementation may be exact code, a neural model, an external API, a person, or a composition of these.

Examples: `parse_csv`, `calculate_total`, `interpret_reply`, `ground_entity`, `read_file`, `ask_person`, `write_xlsx`.

The operation registry makes capabilities available by identity and contract. The operation implementation is distinct from its model-facing presentation, which the input mapper may adapt to the reasoning objective and model.

### 5.2 Design

```python
OperationContract:
    name
    description
    input_schema
    output_schema
    implementation
    # optional/conditional metadata:
    preconditions
    postconditions
    effects
    execution_policy
```

These are design fields, not a requirement that every operation author manually populate all of them. Prefer language-native signatures, annotations, sensible defaults and lightweight registration.

```python
@operation
def calculate_total(values: list[Decimal]) -> Decimal:
    return sum(values, Decimal(0))

@operation
async def ask_person(person: Contact, question: str) -> Reply:
    ...
```

Implementation kind, determinism, side effects, and completion behavior are independent properties. A Python function may have side effects; an external operation may be deterministic; a neural operation can be immediate or asynchronous. Convenient decorators may exist, but do not encode misleading mutually exclusive categories.

| Property | Examples |
|---|---|
| Implementation | Code, model, service, human, composite |
| Determinism | Deterministic, nondeterministic |
| Effects | Pure, read-only, side-effecting |
| Completion | Immediate, asynchronous, event-dependent |
| Constraints | Types, preconditions, postconditions, permissions |

### 5.3 Operation contract usability

The model is an API consumer. A mechanically valid contract may still be hard for a model to use. Prefer explicit names (`unit_divisor` rather than unexplained `scale`), clear units, stable output schemas, direct typed arguments rather than nested serialized JSON, consistent reference syntax, and actionable validation errors.

Be flexible about harmless representations and strict about meaning. Normalizing a CSV header or accepting an unambiguous alias may be appropriate; guessing which employee or order a model meant is not. Put normalization at the boundary that owns the relevant contract: file-format normalization may belong to the parsing operation, model argument aliasing to the mapper, and universal contract enforcement to the executor.

### 5.4 TODO

- Audit existing operation contracts and decide the smallest registration interface.
- Define how references and literal arguments are represented without ambiguous string conventions.
- Define effect metadata, permissions, idempotency and retry requirements.
- Define pre/postcondition support and when semantic checks are appropriate.
- Decide how composite procedures become callable operations and how nested executions are recorded.
- Determine capability visibility and discovery policy; do not introduce mandatory learned retrieval initially.

## 6. Execution

**Status:** DECIDED — execution independent of decision maker, deterministic enforcement of hard guarantees. BASELINE — shared executor, reuse current durability machinery. TODO — precise lifecycle and persistence contracts.

### 6.1 Responsibility

The executor accepts computational instructions from any authorized caller, resolves references, validates contracts and permissions, invokes registered operations, records outcomes and provenance, and manages suspension and recovery. It does not decide the user's goal or invent a new strategy when an operation fails.

```python
executor.execute(OperationCall(...), execution_context) -> ExecutionResult
```

Conceptual path:

1. Receive instruction and identify operation.
2. Resolve references and verify availability and authorization.
3. Validate arguments, preconditions and execution limits.
4. Invoke implementation or register pending external work.
5. Validate returned result as required and persist outcome, provenance and effects.
6. Expose result, pending state, or structured failure to the caller/controller.

Validation of executable contracts must occur regardless of whether a call originated from a model, Python, a human, or an event. A mapper's checks do not replace executor enforcement.

### 6.2 Durable execution and external effects

Preserve the useful existing Tulga mechanisms for event correlation, timeouts, snapshots/restore, pending external executions, duplicate handling, and execution receipts where compatible with the target architecture.

- External waiting must not require repeated LLM calls or polling by the model.
- Persist sufficient state to resume after interruption; record outcomes durably before dependent work proceeds.
- Correlate replies and events to the correct pending invocation; ambiguous or unmatched events must not be silently assigned.
- Use idempotency keys where supported. Never automatically retry an external effect whose outcome is uncertain; reconcile first. Do not promise exactly-once external effects without service support.
- Preserve completed execution instances. New executions may be necessary after corrected inputs, explicit retries, or changed goals.
- Failures are explicit, inspectable outcomes. Dependent work may handle failure or missing results if its contract permits it.
- Enforce per-task/run budgets for model calls, tokens, cost and relevant elapsed time. Waiting and compute budgets may need separate policies.
- Completion depends on declared success criteria, not merely the absence of pending work. A partial report with explicitly permitted missing replies can be successful.

### 6.3 TODO

- Define operation invocation IDs, execution result types, failure categories and lifecycle transitions.
- Define atomic persistence boundaries and crash recovery around external effects.
- Define event subscriptions, deadlines, late corrections, cancellation, duplicate delivery and reconciliation.
- Decide how deterministic procedures suspend/resume: ordinary Python alone does not guarantee durable continuation after restart.
- Define dependency invalidation and recomputation when inputs change.
- Decide where task/run budget enforcement lives and how costs are attributed to nested model calls.
- Audit authorization at operation, reference, adapter and external-effect boundaries.

## 7. Neural computation interface

**Status:** DECIDED — common logical input/model/output pipeline. BASELINE — simple mappings and provider adapters. TODO — exact invocation contracts and mapping context.

This interface groups input and output mapping around a model invocation. It is not a seventh independent foundational responsibility; it composes two of the six responsibilities with a model adapter.

Every high-level neural computation should use this logical pattern, whether the caller is a controller deciding the next action, an extraction operation, a planner, a verifier, or a classifier.

```text
Computational inputs + objective + output contract
    -> Input mapping
    -> Model invocation
    -> Output mapping (using the same mapping context)
    -> Typed computational result
```

This is a conceptual boundary, not a mandate to route every internal tensor operation or embedding lookup through an elaborate LLM orchestration stack. For a local classifier, mapping may be tensor conversion and label decoding. A mapper may itself use specialized neural models without recursively constructing an agent context.

### 7.1 Invocation contract — proposed shape, not finalized

```python
request = NeuralRequest(
    objective=...,
    inputs=...,
    capabilities=...,     # optional; not every model call needs tools
    output_contract=...,
    constraints=...,
)
model_input, mapping_context = input_mapper.map(request)
raw_output = model_adapter.invoke(model_input)
result = output_mapper.map(raw_output, mapping_context)
```

A caller may request an attendance record, an operation call, a plan, a classification, or a textual response. Do not require all of these to use the same prompt format or a universal output union when a narrower contract suffices.

### 7.2 Mapping context — design direction

Input and output mapping must cooperate. If input mapping exposes an object as `T1`, output mapping must resolve `T1` according to the same invocation, not whichever object currently has that name.

The mapping context should record, as applicable:

- Exposed information references, aliases, versions and relevant view metadata.
- Exposed capability identities and contract versions.
- Expected output contract and model/provider representation details needed to decode the response.
- Invocation identity and trace links.

Keep this as a bounded invocation record, not a new global mutable state subsystem. Output mapping must not expand permissions simply because a model names an unexposed or unauthorized operation. Revalidate current permissions and relevant freshness before execution.

### 7.3 Model invocation safeguards

Apply configurable pre-submission context and cost limits, including calls used inside operations and mappers. Reject oversized requests with actionable information, rather than silently dropping required evidence. Record model identity, usage, mapping policy and results sufficiently for debugging and replay, subject to privacy and retention requirements. Offline replay of recorded model outputs tests downstream behavior, not the reproducibility of stochastic inference itself.

## 8. Input mapping

**Status:** DECIDED — responsibility and objective. BASELINE — straightforward scoped presentation with full manageable values. TODO — selection and representation policies.

### 8.1 Responsibility

Map computational information, available capabilities, goal or local reasoning objective, and relevant task/execution state into a representation a model can use.

Conceptually:

`model_input, mapping_context = f_in(information, capabilities, objective, state, output_contract)`

The objective is to provide sufficient information and usable capabilities for the intended computation while minimizing unnecessary processing, interference and cost. Context length is a constraint, not the sole optimization target.

### 8.2 Subproblems

| Subproblem | Initial mechanism | Candidate mechanisms if justified |
|---|---|---|
| Information selection | Scope, explicit inputs, relevant history, simple rules | Learned relevance ranker, semantic retrieval, dependency selection |
| Capability selection | Authorized registry and caller-specified capabilities | Semantic tool retrieval, learned ranking |
| Representation | Native values, serialization, schema, previews, references | Learned compression, summaries, semantic views |
| Composition | Clear templates and model adapter | Learned organization or task-specific representations |
| Budgeting | Deterministic preflight checks | Adaptive allocation subject to hard limits |

Neural mechanisms may be local embedding models, cross-encoders, classifiers, specialized networks or language models. No specific mechanism is mandatory.

### 8.3 Initial policy

- Show full manageable values within the relevant authorized scope. Do not aggressively hide useful information just because references exist.
- Represent large objects with an appropriate schema, preview, reference or relevant passages; provide authorized inspection when needed.
- Include the current objective, applicable constraints, required operation descriptions, and relevant execution progress.
- Retain relevant history when it carries information or reasoning needed for the next step. Avoid unnecessary duplicate copies of a result in both history and bindings.
- A semantic operation receives the inputs declared for its purpose; do not automatically attach the entire agent history.
- Exclude unrelated task data and unauthorized capabilities even if everything would fit.
- Do not silently truncate important evidence or assume that independently interpreting fragments is equivalent to interpreting a complete document.

Prior Tulga experiments showed that compact views and references can increase inspection calls and total token cost. That evidence argues for a simple, information-sufficient baseline, not a universal rule that all history should always be shown. Relevance, contradiction, repeated processing, and cost can matter even below the context limit.

### 8.4 Demand-driven representations — CANDIDATE

Information can be stored once while presented differently for different computational purposes: a reference for exact transfer, schema or preview for structural decisions, a bounded subset or deterministic aggregate for a focused question, and complete values when they are needed. A semantic summary or retrieval of relevant passages may be useful, but must be labeled as derived and is not an independently verified fact. These are possible views of existing information, not a requirement to store every view or a new intention graph.

A reasoning model may request an authorized view through an existing registered inspection or query operation when its initial context is insufficient. A separate preliminary model call to request information is another possible approach for particularly large tasks, not a mandatory phase. Either approach must preserve scope, authorization, provenance, immutable version identity and access to complete evidence, and must not silently substitute stale data for a fresh acquisition. Availability does not require automatic inclusion in every prompt.

Choose an initial presentation conservatively: small and manageable relevant values may be shown in full; bounded presentation must retain an actionable way to obtain the needed information. Reducing model calls is not an objective by itself: an additional focused call may lower total tokens or improve correctness, but retrieval, repeated calls, latency, cache billing and lost or duplicated context can make it worse. Evaluate correctness, information sufficiency, total inference cost and latency together. Prior compact-view trials and the [attendance information-use analysis](../research/ATTENDANCE_INFORMATION_PRESENTATION_ANALYSIS.md) are observations, not evidence that this candidate improves performance. No additional mapping algorithm, controller, mandatory inspection loop or learned relevance predictor is approved by this candidate.

### 8.5 TODO

- Define the minimum `NeuralRequest` and mapper output contracts.
- Establish baseline policies for reactive decisions, planning, and semantic operations separately while sharing infrastructure.
- Decide when full values, schema/preview, references, slices, summaries and history are appropriate.
- Design inspection and retrieval interfaces that models can use without excessive calls.
- Investigate why models fail to choose stored references or available operations; distinguish missing evidence, confusing descriptions and intrinsic model errors.
- Measure context quality, end-to-end cost, latency, inspection overhead, and task correctness before adding learned selection.
- Decide capability discovery and context policy under very large registries or information stores.

## 9. Output mapping

**Status:** DECIDED — responsibility, separation from execution and extraction. BASELINE — deterministic decoding of native tool calls and structured outputs. TODO — grounding, repair and semantic validation policies.

### 9.1 Responsibility

Translate the model's response into the computational representation required by its caller, using the invocation mapping context.

`typed_result = f_out(raw_model_output, mapping_context)`

Possible results include typed information proposals, operation calls, program proposals, responses, classifications and control decisions. The result may also be a structured mapping failure or a request for clarification.

The mapper does not execute side-effecting instructions or unconditionally commit model-generated claims to authoritative state.

### 9.2 Mapping versus semantic operations

Mapping translates between representations. An operation performs the requested computational task.

Example: `interpret_reply(reply) -> AttendanceRecord` is a semantic operation that extracts meaning from a reply. Its output mapper decodes the model's answer into an attendance record and may ground an employee reference. Entity grounding can also be exposed independently as an operation. Share the underlying mechanism where appropriate rather than duplicating it. The distinction is the purpose of the computation, not the algorithm used.

### 9.3 Candidate mapping paths

| Path | Use |
|---|---|
| Native tool call / structured output -> deterministic decoding | Default for explicitly typed model output |
| Structured output -> semantic grounding -> typed result | When references or arguments require genuine semantic disambiguation |
| Natural language -> semantic parser -> typed instruction | Candidate when expressing intent naturally may be preferable to generating complex structures |
| Generated code/program -> parsing, validation, restricted execution | Candidate for composition when simpler operation calls are insufficient |

Do not insert an additional neural interpreter after every model call. Neural grounding is permitted when it solves a demonstrated problem; it should not silently invent missing intent. If ambiguity remains consequential, return a clarification or failure rather than guess.

### 9.4 Correctness layers

| Layer | Concern | Typical owner |
|---|---|---|
| Syntax | Can output be decoded? | Output mapper / provider adapter |
| Structure | Does it fit the requested shape? | Output mapper; executor rechecks executable contracts |
| Reference grounding | Which object or capability does it refer to? | Output mapper; executor resolves/checks authorization |
| Semantics | Does it represent intended meaning? | Mapper, optional verifier, caller or clarification |
| Operational validity | Can it execute under current contracts and permissions? | Executor |
| Goal alignment | Does it advance the task? | Controller / task-specific verification |

Structural validity is not semantic correctness. `divide(12, 120)` may be valid but wrong for the intended calculation `120 / 12`. Do not claim that a schema or an NLI score guarantees correctness.

### 9.5 TODO

- Define provider-neutral operation call and typed-result representations; migrate native tool calling without changing core execution semantics.
- Determine literal/reference encoding, aliases, contract versioning and ambiguity handling.
- Define deterministic normalization and structured error reporting; replay historical failed arguments offline.
- Decide when to reject, clarify, repair deterministically, or invoke a neural grounder.
- Establish semantic verification only for demonstrated needs; keep it optional rather than a mandatory subsystem.
- Define generated-code/program validation and sandboxing before enabling arbitrary model-generated procedures.
- Ensure proposals retain model provenance and epistemic status when accepted into the information store.

## 10. Control

**Status:** DECIDED — control is separate from execution and compositional. BASELINE — simple reactive control and developer-defined procedures on shared execution. TODO — exact task/controller contracts and durable procedural composition.

### 10.1 Responsibility

Control determines what happens next and when: choose operations, invoke neural reasoning, follow a procedure, schedule dependencies, wait for evidence, repair a failed part, or finish a task. Control consumes execution results; it does not implement reference resolution, persistence, authorization, or effect reconciliation itself.

Supported conceptual patterns:

| Pattern | Source of decisions |
|---|---|
| Deterministic procedure | Developer-written code, conditions, loops |
| Rule/event-driven | Explicit conditions and events |
| Reactive | Model selects the next action from available context |
| Planned | A planner creates a program before execution |
| Hybrid | Deterministic computation inside neural control, or neural decisions inside deterministic control |

One execution runtime does not imply one control representation. A reactive action need not be represented as a new one-step program. A deterministic loop should not require LLM replanning. A dependency graph may be useful for planned parallel work without becoming the mandatory representation of all behavior.

### 10.2 Composition

```python
# Illustrative only; durable suspension is an execution design question.
async def attendance_report(managers):
    replies = await collect_manager_replies(managers)
    records = await interpret_replies(replies)  # neural operation(s)
    totals = calculate_statistics(records)     # exact computation
    return write_report(totals)
```

A reactive controller can call this procedure as an operation; a procedure can invoke neural computations; a plan can include a reactive subtask. Initially support only combinations needed by concrete use cases. Avoid automatic strategy selection or mandatory hierarchical execution.

### 10.3 Task, state and execution

A goal specifies what should be achieved. A task is a unit of goal-directed work. A program is one possible strategy for accomplishing it. An execution/run records what happens. A task may have no initial plan or may change plans.

Illustrative task context:

```python
TaskContext:
    id
    goal
    constraints
    bindings
    status
    controller_state
    execution_refs
```

Distinguish task state (progress and relevant bindings), execution state (invocations and pending events), world state, and knowledge/beliefs about the world. The prompt is constructed from these; it is not the authoritative state. The core need not implement a full world model. Avoid copying all subsystem state into one large mutable task object.

### 10.4 TODO

- Define task/run identity, lifecycle, success criteria, partial completion and cancellation.
- Define the smallest shared controller/executor protocol; avoid maintaining duplicate engines.
- Decide how procedural, planned and event-driven control use the same invocation and recovery contracts.
- Define plan representation only when needed; consider ordinary code versus dependency graphs, loops, conditions, and bounded iteration.
- Define repair, replanning, downstream invalidation, and resource limits.
- Determine how to support local subtask context and nesting without forcing unnecessary decomposition.
- Investigate when planning or decomposition improves execution rather than increasing overhead.

## 11. Logical source organization

**Status:** BASELINE — logical organization; physical layout to be determined after repository audit.

```text
tulga/
    information/       # objects, references, bindings, store, views
    operations/        # contracts, registration
    execution/         # executor, results, lifecycle, events, persistence
    neural/            # invocation, input/output mapping, model adapters
    control/           # task context, reactive/procedural/planned control
    runtime.py         # public composition/entry point, if useful

operation_library/     # reusable domain-independent capabilities
applications/          # application-specific composition and adapters
benchmarks/            # benchmark adapters, evaluation harnesses
examples/
tests/
docs/
research/              # experiment records, manifests, negative results
```

Do not create modules simply to match this tree. Prefer moving existing code, reducing dependencies, and consolidating duplicate responsibilities. The public API should be small and understandable; the core should have no dependency on workplace or benchmark infrastructure. Keep historical research reproducible without making experimental variants active production paths.

## 12. Validation through thin end-to-end slices

The architecture should be validated by running code through the proposed boundaries, not by writing increasingly elaborate design documents. Reuse the current Tulga implementation where possible. Do not start a wholesale rewrite without a demonstrated reason.

| Slice | Flow | Required validation |
|---|---|---|
| A. Reactive data task | User goal -> model decision -> read CSV -> model decision -> exact calculation -> response | Native tool calls, reference-based data transfer, exact computation, usable tool descriptions, traceability |
| B. Standalone neural operation | Document/reply -> input mapping -> model -> output mapping -> typed record | Same neural invocation interface as controller; declared inputs; output validation; model/source provenance; no dependence on an agent loop |
| C. Event-driven attendance task | Procedure -> request manager replies -> suspend -> interpret replies -> aggregate -> write report | Shared executor, event correlation, restart and recovery, permitted missing replies at deadline, exact calculation, report provenance |

Start with the smallest runnable versions. A dictionary store, registered functions and synchronous execution can validate the immediate paths; reuse and test durable execution for the waiting path rather than pretending synchronous execution supports restart. A simulated external service is acceptable for deterministic tests; distinguish simulated from live validation.

Additional application validation should include document question answering and messy data processing, so attendance-specific requirements do not become accidental core abstractions. Use existing public benchmarks for broader performance evaluation; the thin slices are integration tests, not evidence of benchmark superiority.

### 12.1 Acceptance criteria

- A deterministic caller can use the core without initializing a model or application adapter.
- Reactive decisions and standalone neural operations share the same logical neural invocation interface.
- A model can use a stored result through a reference without regenerating the source data.
- A changed model adapter or mapping policy does not require changes to the store or executor contracts for equivalent operations.
- A malformed or unauthorized instruction cannot produce an external effect.
- A typed but semantically wrong instruction is not presented as guaranteed correct.
- Model-derived records preserve provenance and do not masquerade as independently observed facts.
- External waiting can survive restart in the durable slice; duplicates and uncertain effects are handled explicitly.
- Each slice is short enough to understand and trace from entry point to result.

## 13. Bottleneck investigation and evaluation

### 13.1 Diagnostic framework

Classify failures by the boundary at which they arise, without assuming that every failure belongs to a mapper.

| Failure category | Diagnostic questions |
|---|---|
| Information availability | Was the necessary information present, current enough, and accessible? |
| Input mapping | Was relevant evidence exposed? Was the representation clear? Were required capabilities discoverable and understandable? |
| Neural computation | Given sufficient and unambiguous input, did the model make the wrong decision or inference? |
| Output mapping | Was the intended output decoded and grounded correctly? Were ambiguity and errors handled safely? |
| Operation contract/implementation | Were units, semantics, names, parsing, output types and underlying implementation correct? |
| Execution | Were references, permissions, effects, events, persistence and recovery handled correctly? |
| Control | Was the invocation necessary? Did decomposition, stopping, waiting or planning create avoidable work? |
| Evaluation | Does the evaluator actually measure the intended outcome? Is the apparent failure independently verifiable? |

Examples from earlier Tulga development:

- Compact views and explicit references sometimes increased inspection calls and token costs. Investigate information sufficiency and representation usability before making compact context mandatory.
- Failure to select `calculate_exact` or a stored reference can involve operation descriptions, context representation, model judgment, and output grounding. Do not assume a single cause.
- `scale` versus `unit_divisor`, nested JSON actions, and unclear argument semantics suggest interface usability issues. CSV header normalization may instead belong to the parser contract; investigate the actual failing boundary.
- Hierarchical execution and generated Python have introduced overhead or failed in prior tested configurations. Treat these as evidence against making them mandatory, not proof that the mechanisms are intrinsically ineffective.
- Oversized model requests require hard safeguards and a legitimate alternative processing strategy. A token cap alone does not solve the semantic task.

### 13.2 Development loop

```text
Use the system -> observe limitation -> inspect trace -> identify cause
    -> design minimal solution -> implement -> test/replay -> evaluate improvement
```

Preserve diagnostic traces with relevant inputs, exposed views/capabilities, raw model output, mapped result, execution outcome, and resource usage, within privacy and retention constraints. Identify the first consequential failure rather than only the final task failure. Prefer deterministic replay for debugging parsers, contracts and execution whenever the recorded evidence suffices.

### 13.3 Evaluation discipline

Maintain a reproducible conventional native-tool/history baseline where appropriate. Freeze configurations, code revisions, model identifiers, task manifests, and resource limits. Separate development cases, fixed regression cases, and untouched held-out cases. Record negative results rather than hiding them. Compare changes under reasonably matched conditions; do not infer general superiority from one task or one stochastic run.

Evaluate correctness, inference cost, token usage, model/inspection calls, latency, recovery behavior, developer usability, and architectural complexity. An improvement in one metric may trade off another. Independently verify exact artifacts and document evaluator inconsistencies. Run deterministic tests before paid inference; estimate batch costs and obtain owner approval before large paid runs.

Formal ablations and publication-oriented studies become appropriate when meaningful improvements or unresolved causal questions justify them. Do not prioritize extensive ablation matrices over fixing concrete limitations.

## 14. Implementation guidance for Codex

Treat this document as the target design and decision register, not an instruction to implement all listed TODOs immediately.

### 14.1 First work package: architecture audit

1. Inspect the current repository and identify maintained entry points and actual dependencies.
2. Map each existing component to the six responsibilities. Identify responsibilities currently mixed together, duplicated implementations, and application-specific dependencies in the core.
3. Trace one reactive task, one semantic operation, and one event-driven task through the actual code.
4. Identify existing contracts that can be retained, missing interfaces, and behavior that must be preserved.
5. Propose the smallest changes needed for the first thin slice. Report file paths, current behavior, proposed changes, and unresolved decisions before broad restructuring.

The project owner should be able to understand each trace. Keep design explanations tied to real files and actual execution, not merely generated architecture diagrams.

### 14.2 Incremental implementation sequence

| Step | Deliverable |
|---|---|
| 1 | Reproducible checkpoint and architecture audit; preserve regression evidence. |
| 2 | Minimal shared information, operation and execution contracts, reusing existing implementations. |
| 3 | Unified neural invocation boundary with simple input/output mappers and invocation mapping context. |
| 4 | Reactive thin slice using native tool calls and exact operations. |
| 5 | Standalone extraction slice through the same neural interface. |
| 6 | Durable attendance slice using shared execution and existing event machinery. |
| 7 | Incremental cleanup, dependency inversion, and regression validation. |
| 8 | Bottleneck-driven improvements to mapping and control, only as justified. |

Sequence is a recommendation, not a frozen migration plan. If the audit identifies safety-critical defects (e.g. missing pre-submission inference limits or unsafe external retries), address those first in a bounded change.

### 14.3 Coding rules

- Keep implementations readable, with explicit types at boundaries, clear names, focused functions, and minimal public APIs.
- Prefer ordinary Python constructs to framework-specific DSLs unless a requirement such as durable execution justifies one.
- Do not create a parallel permanent runtime or controller to support a new interface.
- Keep model-specific SDK objects out of stable core contracts.
- Preserve execution validation, authorization, provenance and recovery when changing mapper implementations.
- Do not weaken semantic constraints to increase apparent task completion.
- Keep credentials, private data, and sensitive raw traces out of public history.
- Separate formatting-only changes from behavioral changes when practical; maintain tests and concise documentation.
- Do not implement optional research mechanisms merely because they appear in this document.

### 14.4 Required report for each meaningful change

Provide: motivating limitation; affected responsibility; design choice and alternatives; files changed; compatibility or migration impact; deterministic tests and results; any paid evaluation and its cost; unresolved issues; and whether the architecture guideline needs updating. Clearly distinguish observed evidence from hypotheses. Avoid reporting unrun tests or unsupported performance claims.

## 15. Deferred scope and explicit non-goals

The following are not required for the initial architecture. They may be revisited when a real application or bottleneck justifies them:

- Persistent world-model or full OCHS belief maintenance, ontology reasoning and truth maintenance.
- Mandatory knowledge graphs, learned memory architectures or hierarchical information scopes.
- Mandatory semantic tool retrieval, neural grounding, neural verification, or automatic strategy selection.
- Arbitrary model-generated code execution without a defined sandbox and execution contract.
- Multiple independent agent execution engines, mandatory multi-agent orchestration, or a custom operating system.
- A universal workflow representation or restrictions such as requiring every reactive step to be a program and every loop to be replanning.
- Large formal research campaigns before meaningful results justify their cost.

KORA and OCHS mechanisms remain candidates for solving specific information, grounding, mapping, and reasoning problems. Integration is not a goal by itself.

## 16. Open design register

This table summarizes major remaining decisions. Detailed concerns appear in the corresponding sections. Priority here means suggested design order, not a commitment to implement immediately.

| Priority | Open decision | Responsibility |
|---|---|---|
| P0 | Minimum information/reference/binding contracts; scope and version semantics | Information |
| P0 | Minimal operation signature, effect metadata, and reference arguments | Operations |
| P0 | Invocation/result/lifecycle contracts and hard validation boundary | Execution |
| P0 | Shared neural request/result interface and invocation mapping context | Input/output mapping |
| P0 | Minimal reactive controller and task context using existing executor | Control |
| P1 | Context presentation and inspection policy across reasoning objectives | Input mapping |
| P1 | Native tool decoding, reference grounding and error/clarification contract | Output mapping |
| P1 | Durable suspension, restart, deadlines and uncertain-effect recovery | Execution/control |
| P1 | Provenance and epistemic metadata, corrections and invalidation | Information/execution |
| P2 | Planned/procedural composition, nesting and repair representation | Control |
| P2 | Learned selection, neural grounding, semantic verification | Mappers/operations |
| P2 | Cross-run knowledge, belief updates and ontology integration | Information/optional capabilities |

Resolve P0 interfaces through the thin slices; avoid prematurely deciding P2 mechanisms. Record decisions in this document or linked short design notes, including why a decision was made and what evidence would justify revisiting it.

## 17. Design summary

Tulga's computational core provides explicit information, registered operations, and reliable execution. Its neural interface handles the bidirectional mapping between computation and neural intelligence. Its control layer composes these mechanisms to achieve goals.

The architecture is defined by responsibilities, not by whether a component uses code or a neural network. Keep core contracts small and stable while allowing mapping and control mechanisms to evolve in response to demonstrated bottlenecks.

The design is successful when a developer can understand the system, a model can use its capabilities naturally, information moves without needless regeneration, execution remains trustworthy, and improvements can be measured without rebuilding unrelated infrastructure.

---

**Basis and limitations:** Consolidated from the Tulga Core draft dated December 5, 2026, the preceding production-simplification review, and subsequent architecture discussions through December 6, 2026. This document does not claim repository conformance or independently verify previous benchmark observations. Illustrative APIs, module names, implementation sequence and priority labels are proposed defaults; unresolved contracts remain TODOs. The project owner should review these before treating them as finalized implementation requirements.
