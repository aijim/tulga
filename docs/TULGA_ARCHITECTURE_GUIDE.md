# Tulga — Architecture Guide

**Audience:** Users, developers, and researchers interested in understanding Tulga  
**Date:** December 6, 2026  
**Document revision:** 0.3 (not a software release version)

## 1. What is Tulga?

Tulga is an experimental architecture and runtime for intelligent computational systems. It combines neural reasoning, explicit information, deterministic computation, and interactions with external services. A language model is one computational component, not the entire system.

A conventional reactive agent commonly represents its task, observations, tool results and reasoning in a growing conversation. Tulga separates those concerns: information can exist outside the prompt, registered operations can consume it directly, and control can combine model decisions with ordinary computation. A model need not regenerate a table to pass it to another operation, nor decide every step of a known deterministic procedure.

The central architectural questions are how to represent computation to a neural model (input mapping), how to translate its responses into computational results (output mapping), and how to compose neural and non-neural computation (control).

This guide describes the design and the documented implementation. **Available** denotes a documented capability, **Experimental** denotes a research integration, and **Design direction** denotes an intended property or future mechanism. These distinctions matter: the general architecture is broader than any single currently available interface.

## 2. Architecture at a glance

Tulga has six logical responsibilities grouped into three areas.

```mermaid
flowchart TD
    U[Application / user / event] --> C[Control]
    C --> E[Execution]
    C --> IM[Input mapping]
    I[Information] --> IM
    O[Operations] --> IM
    IM --> M[Neural model]
    M --> OM[Output mapping]
    IM -. Mapping context .-> OM
    OM --> C
    E --> I
    E --> O
    O --> W[External services / files / people]
```

| Area | Responsibility | Purpose |
|---|---|---|
| Computational core | Information | Store and access identifiable information and evidence |
| Computational core | Operations | Define what computations and external actions are available |
| Computational core | Execution | Resolve, validate, invoke and record operations |
| Neural interface | Input mapping | Present relevant information and capabilities to a model |
| Neural interface | Output mapping | Decode model output into typed results or instructions |
| Control | Control | Decide, compose, schedule, wait and complete work |

These are logical boundaries rather than a required package layout. The core is intended to operate without initializing a language model; neural operations and controllers consume its contracts. A neural operation can use the same logical invocation pipeline as a planner or reactive controller. External effects go through execution, not directly from a model response.

### Current implementation and dependency direction

The public [`TulgaAgent`](../tulga/agent.py) uses the generic [`ExecutionHost`](../tulga/runtime/unified/execution_host.py). A workplace application may compose [`WorkplaceEventAgent`](../tulga/adapters/workplace/event_agent.py), which extends that host over the same unified runtime. The host owns credentials, authorization, persistence location, polling and deployment.

| Component | Responsibility | Source |
|---|---|---|
| Public facade | Submit, advance, inspect, save and cancel tasks | [tulga/agent.py](../tulga/agent.py) |
| Execution state | Frames, scoped bindings, actions, receipts and transitions | [runtime/unified/core.py](../tulga/runtime/unified/core.py) |
| Control | Reactive decisions, skills and event coordination | [execution_host.py](../tulga/runtime/unified/execution_host.py), [reactive.py](../tulga/runtime/unified/reactive.py), [skills.py](../tulga/runtime/unified/skills.py), [events.py](../tulga/runtime/unified/events.py) |
| Information | Artifact-backed values, views, requirements and freshness policies | [runtime/artifacts](../tulga/runtime/artifacts), [information.py](../tulga/runtime/unified/information.py) |
| Integration | Host-provided capabilities and workplace adapters | [adapters/workplace](../tulga/adapters/workplace) |

The older [execution binding](../tulga/runtime/execution_binding) and [Python interface](../tulga/runtime/python_interface), other agent variants and benchmark adapters are retained for compatibility and research; they are not all on the public execution path.

The intended dependency direction is from controllers and neural interfaces toward core contracts, with application-specific behavior in adapters. The core should not require a particular model provider, benchmark or application. Provider-specific message and tool-call formats belong in model adapters. These are design principles, not a claim that every existing import already satisfies them. Stable contracts for information, operations and execution should permit mapping policies and control strategies to evolve independently.

### A running example

Consider a request to collect attendance replies and produce a spreadsheet. Operations request information, the execution layer records pending work, and event-driven control waits for replies. A neural operation can interpret free-text replies into typed records. Deterministic operations aggregate the records and write a workbook. The information store connects each result to the original reply and the producing operation. This illustrates the architecture, not a guarantee that every autonomous attendance task succeeds.

## 3. Information: what the system knows and can use

Information is independent of its presentation in a prompt. Three concepts are central:

| Concept | Meaning | Example |
|---|---|---|
| Information object | Identifiable data with type and provenance | A table of employee replies |
| Binding | Association between a contextual name or role and information | `employees` referring to a table |
| View | Representation selected for a consumer | Table schema, preview, rows or full value |

A binding may refer to a shared object rather than copying the entire value. Logical type and physical storage are separate: a table may be artifact-backed, yet still be available to authorized operations. The model can see a reference while an exact operation receives the actual data.

```mermaid
flowchart LR
    A[Read operation] --> D[Information object]
    D --> B[Task binding]
    B --> V[Model-facing view]
    B --> E[Exact operation]
    E --> R[New result object]
```

### 3.1 References, scope and lifetime

References identify existing information. Bindings associate information with a task or computational context. A local scope can have temporary bindings and export selected results to its parent. Closing a scope archives non-exported bindings and history rather than deleting the evidence.

The documented control interface supports input and step references with optional paths, and existing runtime binding references of the form `{'$ref': {'binding': ..., 'path': [...]}}`. When a control specification includes carry, a returned reference to a resolved local binding can be promoted through control scopes, changing its visibility so the receiver and its descendants can resolve it. Invalid, inaccessible or already archived references are rejected. Export is an explicit sharing operation, not a general grant of access.

### 3.2 Provenance and state

Provenance describes where information came from, which operation produced it, and which input references were involved. It differs from epistemic status (observation, reported claim, model proposal or derived result) and lifecycle (current, pending, superseded or invalidated).

An email proves that a message was received, not that every statement in it is true. A model-extracted record can be useful without being an independently verified fact. A mathematically exact calculation can still use incorrect inputs.

Tulga distinguishes task progress and bindings, invocation/event state, external world state, and beliefs about that world. Full ontology reasoning and persistent belief maintenance are design directions, not requirements of the current core.

### 3.3 Information inspection

The workplace adapter provides `inspect_binding`, an authorized inspection operation with bounded responses. It supports description, schema, preview, full value, field selection, rows, exact filtering, numeric aggregation and search. The current result limit is 16,000 serialized JSON bytes. Large objects may require narrower views.

Paths are arrays of keys and list indices. For rows, filter and aggregate, an omitted path selects the rows automatically for the recognized schema/rows table shape; an explicit empty path selects the root. Numeric aggregation currently supports JSON numbers, not decimal strings. Inspection does not grant access or establish freshness.

See [inspection-and-tracing.md](inspection-and-tracing.md) for the exact workplace inspection contract.

## 4. Operations: what the system can do

An operation is a registered computational capability with a meaningful input/output contract. Its implementation may be code, a neural model, a service or an external participant. Implementation kind, effects, determinism and completion behavior are distinct properties.

| Property | Examples |
|---|---|
| Implementation | Python function, model, service, composite |
| Effects | Pure calculation, read-only query, external mutation |
| Completion | Immediate, pending, event-dependent |
| Contract | Types, units, preconditions, permissions, result shape |

The host registers capabilities through a backend supplied to `TulgaAgent`. The backend owns its validation, authorization and execution responsibilities; the runtime records results and coordinates waiting. The model-facing description is distinct from the actual implementation.

### Available operations

The workplace adapter includes browser, file, messaging, document, spreadsheet and service operations. Table operations cover bounded selection, filtering, sorting, grouping, aggregation and constrained joins; CSV parsing and derived time columns are also documented. `calculate_exact` supports bounded decimal arithmetic (sum, division, mean, percentage and rounding), returning a dictionary whose `value` is a decimal string. It is available to reactive and procedural execution.

A workbook can be generated from a table through `table_to_rows` and a spreadsheet-writing operation using a reference. Supported transformations are deterministic, but model selection and parameterization are not guaranteed. Workbook edits and PDF page removal create separate outputs, and full fidelity of every document feature is not guaranteed.

### Contract usability

An operation that works for a programmer may be difficult for a model to invoke. Explicit argument names, typed structures, stable outputs and meaningful errors matter. Some current adapter interfaces transport structured values inside JSON strings. This is a limitation for generic structured composition because a controller needs to express dependencies between nested arguments without reconstructing data through the model.

Direct structured argument composition is a design direction, not a claim that every adapter already supports it. See [capabilities.md](capabilities.md) for current integrations and dependencies.

## 5. Execution: from instruction to recorded outcome

The execution layer connects instructions to actual computation. Its logical path is:

```mermaid
flowchart TD
    A[Instruction from authorized caller] --> B[Resolve references and capability]
    B --> C[Validate arguments and permissions]
    C --> D[Invoke registered implementation]
    D --> E{Outcome}
    E -->|Immediate| F[Record result or failure]
    E -->|Pending| G[Record pending external work]
    G --> H[Correlated event / reply / timeout]
    H --> F
    F --> I[Return outcome to control]
```

The same validation principles apply regardless of whether a model, a human or a deterministic controller supplied the instruction. Output mapping alone does not authorize an operation.

### 5.1 Waiting and persistence

Tulga has documented event-related mechanisms for pending actions, subscriptions, timers, blocked frames, duplicate handling and snapshots. Event-driven control can wait for external work without repeatedly querying a model. Inspection exposes the recorded task and execution state.

Durability has important limits. A saved snapshot is not proof of exactly-once external effects. A crash between an external action and its durable receipt can leave its outcome uncertain; reconciliation may be required before retry. Structured synchronous control currently does not provide durable continuation within an invocation. These are distinct from the event-driven waiting mechanisms.

### 5.2 Success and completion

An operation receipt proves a recorded outcome, not achievement of the user's goal. A valid Boolean `False` result is not an execution failure. A verification operation can explicitly raise on failure, or a subsequent registered operation can require `True` as a precondition.

Local completion returns a subtask result. Global completion submits or finishes the parent task. The AppWorld experimental bridge in the experiment repository excludes root-only completion from child scopes. General scope-level authorization remains the host's responsibility.

## 6. Neural computation interface

Neural invocation joins the input mapper, model adapter and output mapper. Its purpose is broader than deciding an agent's next tool call: it can also extract information, classify, plan or verify.

```text
Objective + computational inputs + expected output contract
    -> Input mapping
    -> Model invocation
    -> Output mapping
    -> Typed result or proposal
```

An invocation mapping context associates model-visible aliases, information references and capability identities with the particular invocation. Its intended role is to let the output mapper interpret a reference against the same input representation rather than an unrelated current object. It is not a new authoritative information store.

### 6.1 Input mapping

The input mapper answers: what does this model need to know to perform this computation? It selects and presents goals, constraints, relevant information, capabilities and history. A model may see a full manageable value, a reference, a schema, a preview or a relevant subset. The representation should fit the reasoning objective rather than simply minimize tokens.

In a local iteration, the parent owns scheduling. The corrected AppWorld experimental mapper in the experiment repository presents the current item, explicit inputs and prior experience instead of implicitly supplying the complete collection or scheduler index. That reduces irrelevant context; it does not prevent a model from attempting another otherwise authorized operation.

Demand-driven views and cache-aware context construction are design directions. Compact representations can increase inspection calls, and stable prompt prefixes may improve caching without reducing prompt length. Neither is automatically cheaper or more accurate.

### 6.2 Output mapping

The output mapper translates a response into the representation expected by the caller: a typed record, operation call, grounded reference, control specification, classification or textual response. Deterministic decoding of structured outputs is the baseline; semantic grounding may be useful where real ambiguity exists.

Mapping and semantic computation differ by purpose. Interpreting an employee's free-text reply is a semantic operation; decoding the result into an attendance record is mapping. Both can share neural infrastructure. Syntax, structural validity, reference grounding, operational validity and goal satisfaction are different correctness questions. A well-formed instruction may still be semantically wrong.

## 7. Control: how computation is composed

Control determines what happens next. A strategy defines who or what makes decisions; a capability provides a structured way to compose computations; a scope defines their local context and lifetime.

| Strategy | Decision source |
|---|---|
| Reactive | Model chooses the next action |
| Planned | Planner proposes a composition before execution |
| Procedural | Explicit deterministic composition |
| Rule/event-driven | Conditions and incoming events |
| Hybrid | A combination of the above |

A deterministic procedure may call a neural operation; a reactive controller may invoke a procedure. Not every task requires a plan or a hierarchy.

### 7.1 Available structured control

`runtime.unified.ControlExecutor` is a synchronous host-facing interface. It accepts an active parent frame and exports its result as a binding ID. It supports:

| Capability | Behavior |
|---|---|
| `sequence` | Execute registered synchronous actions or nested capabilities in order |
| `foreach` | Execute a body for each item, collecting ordered results |
| `subtask` | Invoke a host-provided goal runner with a local objective and declared outputs |

The following documented example assumes that `runtime`, an active `parent` frame and the registered `double` operation have already been created.

```python
from tulga.runtime.unified import ControlExecutor

control = ControlExecutor(runtime)
body = {
    'control': 'sequence',
    'steps': [
        {'id': 'doubled', 'action': 'double',
         'arguments': {'x': {'$input': 'item'}}},
    ],
    'outputs': {'value': {'$step': 'doubled'}},
}
binding = control.execute('parent', {
    'control': 'foreach',
    'collection': {'$input': 'items'},
    'body': body,
}, {'items': [1, 2, 3]})
results = runtime.retrieve_binding('parent', binding).value
# [{'value': 2}, {'value': 4}, {'value': 6}]
```

No model invocation is needed between these deterministic steps. A nested capability is specified using `capability` and `inputs`; its step result is the entire exported value. `path` selects a field or list element from an input or step result.

For goal-driven work, `ControlExecutor(runtime, goal_runner=runner)` accepts a synchronous host runner with signature `runner(frame_id, goal, inputs)`. The runner returns a mapping with exactly the names declared by the subtask. It is responsible for its reasoning and budget. This does not automatically connect the flat reactive controller.

### 7.2 Local task scopes

Each capability invocation creates a child frame. Explicit inputs become local bindings, the result is exported, and other bindings and active history are archived. Action receipts and provenance remain available. Descendant/global visibility and inherited constraints still apply; a frame is not a security sandbox.

The `foreach` controller supplies the current `item` and `index` and owns progression. An application may explicitly pass additional shared inputs. The model does not necessarily need to see every scheduler input.

### 7.3 Stateful iteration

Optional carry passes a declared output from one successful body execution to the next. It can contain a running total, an ordinary record, a reference to previous work or execution advice. The executor does not interpret its meaning.

```mermaid
flowchart TD
    A[Initial carry] --> B[Body for item i]
    X[Current item] --> B
    B --> C{Body completed?}
    C -->|Yes| D[Export result and commit carry]
    C -->|No, collect| F[Record failure; retain carry]
    D --> G[Next item]
    F --> G
    G --> B
```

The documented nested example:

```python
body = {
    'control': 'sequence',
    'steps': [{
        'id': 'work',
        'capability': {'control': 'subtask', 'goal': 'Process the current item',
                       'outputs': ['answer', 'advice']},
        'inputs': {'item': {'$input': 'item'}, 'carry': {'$input': 'carry'}},
    }],
    'outputs': {
        'answer': {'$step': 'work', 'path': ['answer']},
        'next': {'$step': 'work', 'path': ['advice']},
    },
}
spec = {'control': 'foreach', 'collection': {'$input': 'items'},
        'body': body, 'on_failure': 'collect',
        'carry': {'initial': None, 'from_output': 'next'}}
```

Without carry the result is a list; with carry it is `{'results': [...], 'carry': final_value}`. Empty collections preserve the initial value. The default `fail_fast` policy propagates failure and archives the last committed carry; `collect` returns ordered completed/failed records and continues using the previous committed carry. A failed verification only gates carry if it makes the body fail. This does not roll back external effects.

Currently only sequential execution (`concurrency: 1`) is supported. The synchronous interface has no automatic retry, neural fallback, procedure acquisition or durable mid-invocation continuation. See [control-capabilities.md](control-capabilities.md) for the complete contract.

### 7.4 Three iteration patterns

| Pattern | Body | Purpose |
|---|---|---|
| Goal-driven | Local goal runner | Independent reasoning and judgment per item |
| Experience-guided | Goal runner with prior trace/advice | Potentially avoid repeated procedural discovery |
| Procedure-driven | Structured sequence | Execute known computations without repeated model decisions |

For exporting notes, a known procedure might read a note, transform its title and write its unchanged content. A goal-driven runner instead chooses each operation. The procedure-driven form requires the appropriate registered operations and argument composition; this example is conceptual, not a claim of a general model-selectable AppWorld sequence interface.

### 7.5 Experience-guided iteration (experimental)

In the corrected AppWorld research bridge (kept in the experiment repository), a completed goal runner captures its local decision/observation trace and result, stores a trace binding, and returns a reference as experience. Carry commits the reference. The next mapper presents that prior trace to the model as advice. Failed traces are retained but do not replace the last successful carry.

```mermaid
flowchart LR
    A[Item 1: explore and execute] --> T[Trace 1]
    T --> B[Item 2 + prior experience]
    B --> U[Trace 2]
    U --> C[Item 3 + prior experience]
```

The trace is not a learned executable procedure. Earlier traces are not automatically embedded recursively; the current policy presents the immediately preceding completed trace. An older exception lesson may therefore remain archived but absent from the next prompt. Automatic retrieval or cumulative advice is a possible future direction, not an implemented general memory subsystem.

Carry is optional in the core. The AppWorld model-selected `foreach` bridge in the experiment repository always enables trace carry; the paired diagnostic uses its own optional experience policy. Structured controls are not generally advertised as model-selectable tools in the standard reactive interface.

## 8. Observability and interpretation

`StatefulAgent.inspect()` exposes frame summaries, active and archived bindings, inbox/subscriptions, timers, blocked frames, decisions, failures, transitions and recorded usage. `WorkplaceEventAgent.inspect()` adds workplace execution state. `SnapshotViews` provides logical state/history views derived from a single snapshot. `python -m runtime.unified.inspect SNAPSHOT` prints a JSON summary.

Frame, binding, event and execution identities allow readers to connect decisions and effects. A useful investigation follows the current result to its producing operation and original evidence, then compares the actual effect against the user's goal. Inspect archived histories as well as active context.

Usage records may be incomplete; missing usage does not imply zero cost. Receipts and successful validation do not prove semantic correctness. Raw snapshots and artifacts are sensitive and unencrypted; diagnostic redaction is best effort. A trace is not a complete or safe-to-publish model invocation transcript.

## 9. What has been demonstrated?

The following historical observations come from the separate experiment repository, whose scripts and evidence are not included here. They are limited to the reported configurations and selected tasks, not general performance claims.

| Evaluation | Observation | Interpretation |
|---|---|---|
| τ²-bench retail | 16/20 selected tasks passed | Feasibility of reactive business workflows; not a matched superiority result |
| AppWorld | Targeted retests passed ranking, music and family-message tasks | Some multi-application tasks work; completion interface mattered |
| AppWorld note export | Full runs failed; partial files could be correct | Resource limits, collection completeness, scope drift and provider/bridge interruptions were observed |
| Attendance workbook | 18/18 independently checked metrics matched, official score 1/4 | Exact artifact computation demonstrated; evaluator discrepancy unresolved |
| Five-note paired diagnostic | 5/5 correct in each condition, 16 calls each | Trace transfer and local execution demonstrated; no observed accuracy or decision benefit |
| TheAgentCompany | Earlier setup blocked | No established success rate |

### Five-note experience diagnostic

| Metric | Without experience | Previous trace |
|---|---:|---:|
| Correct outputs | 5/5 | 5/5 |
| Model calls | 16 | 16 |
| Input tokens | 18,863 | 24,310 |
| Output tokens | 3,282 | 2,712 |

Both conditions recovered from one injected pre-effect failure. The trace arm used 28.9% more input tokens. The host selected the notes, restricted capabilities and supplied precise local instructions; this single unrandomized pair is not an official AppWorld evaluation and does not establish whether the model actually relied on the trace or whether experience helps in harder situations.

A full 28-note export using individual reads/writes, the seven observed setup calls and final submission would require 64 world interactions (63 without separate directory creation), exceeding the earlier 60 limit along that path. Three decisions per item would imply 84 local model requests alone, exceeding the earlier 30 limit. These estimates are specific to that strategy, not universal lower bounds.

## 10. Using Tulga and understanding its boundaries

The public facade is `TulgaAgent`; the host supplies a backend and appropriate application credentials. Structured control is separately accessible through `ControlExecutor`. Base dependencies are Pydantic, OpenAI SDK and OpenPyXL; optional extras include workplace, analysis and temporal-prototype. Workplace/browser integrations may require additional system setup, and benchmark adapters use separate environments. See the [README](../README.md) and [public API](public-api.md) for construction examples.

| Area | Documented status |
|---|---|
| Registered computation and explicit information | Available |
| Reactive execution and shared neural invocation | Available, with evolving contracts |
| Synchronous sequence/foreach/subtask and carry | Available through host-facing control API |
| Model-selected scoped iteration and automatic trace capture | Experimental AppWorld bridge |
| Event-driven waiting and snapshot inspection | Available in documented runtime/workplace paths; durability is bounded |
| General model-selected structured procedures | Not generally exposed |
| Parallel foreach | Not supported |
| Automatic procedure learning | Not provided |
| Full OCHS belief/ontology integration | Design direction |

### Component documentation

- [Public API](public-api.md), [execution](execution.md), [actions and skills](actions-and-skills.md), and [events](events.md)
- [Information management](information-management.md), [state](state-management.md), [context](context-management.md), and [shared information](shared-information.md)
- [Control capabilities](control-capabilities.md), [workflow control](workflow-control.md), and [planning and models](planning-and-models.md)
- [Capabilities and integrations](capabilities.md), [native tool calling](native-tool-calling.md), [inspection and tracing](inspection-and-tracing.md), and [persistence and operations](persistence-and-operations.md)
- [Limitations](limitations.md) and [security remediation](operations/SECURITY_REMEDIATION.md)

## 11. Current direction

The next stage is broader capability exploration rather than optimization of a single task. TheAgentCompany is relevant for multi-source information retrieval, workplace coordination and artifacts; additional benchmark candidates may cover spreadsheets, monitoring and asynchronous work. Integration feasibility remains to be established. The earlier workplace benchmark needs an isolated environment and reliable metering before resumption.

The main architectural questions are structured operation arguments, usable model-facing composition, information sufficiency and context cost, scope-level authorization, and reliable interruption recovery. Experience selection, parallel control and durable procedural continuation remain open areas. See [roadmap.md](roadmap.md) for the maintained roadmap.

### Design and validation priorities

Keep model proposals separate from authorized execution, preserve provenance and the difference between observations and claims, and use deterministic operations when exact computation is required. Grounding an entity and resolving its reference are separate correctness steps: exact resolution does not prove the original selection was correct. Similarly, a terminal task, a satisfied user goal and an external evaluation result are distinct outcomes.

Validate changes through small end-to-end slices: a reactive data task, a standalone typed neural operation, and an event-driven task that waits and resumes. Check that references avoid regenerating stored data, malformed or unauthorized instructions cannot cause effects, and model-derived records retain their provenance. Test recovery and uncertain external effects explicitly; a snapshot alone cannot prove whether an external action happened. Treat these as validation objectives, not claims that every target has already been achieved.

Open decisions include information and operation contracts, mapping and reference grounding, structured argument composition, scope authorization, durable continuation and recovery, and policies for selecting context. More elaborate memory, automatic strategy selection and procedure learning remain candidates to evaluate against concrete needs rather than required components.

Tulga is an experimental developer-oriented runtime, not a production reliability guarantee or a claim of benchmark superiority. Its purpose is to make neural reasoning and explicit computation composable while keeping information, effects and control understandable.

---

**Basis:** Consolidated from the architecture guideline, component documentation, implementation and reported December 6 experiments in the separate experiment repository. This is a reader-facing architecture guide rather than a development specification. Examples marked conceptual are not runnable API contracts.
