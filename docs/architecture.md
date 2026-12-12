# Architecture

[Home](../README.md)

Tulga is an experimental agent runtime that combines model-driven decisions with deterministic execution. Its central idea is to separate the information an agent maintains from the context presented to a language model, and to separate model decisions from the execution of those decisions.

## 1. System boundary

![Tulga system boundary and components](assets/architecture-detail.svg)

The host application submits objectives, supplies authorized capabilities and a model client, drives execution, delivers external events and chooses persistence locations. The LLM and external applications are outside the agent. Provider and application adapters connect these systems to Tulga's internal contracts; they are not additional reasoning engines.

Inside Tulga, four functional components operate on a structured information foundation:

| Component | Responsibility |
| --- | --- |
| [Controller](controller.md) | Owns execution state, schedules work, coordinates model decisions and applies transitions. |
| [Context Constructor](context_constructor.md) | Builds a bounded, model-facing representation of authorized information and available capabilities. |
| [Response Grounding](response_grounding.md) | Converts model output into validated decisions and prepares executable work. |
| [Executor](executor.md) | Executes registered operations and interprets bounded scripts. |

**Information** is the shared architectural foundation, not a fifth active component. It comprises WorkFrames, stored values, local bindings and execution evidence, including provenance and optional coverage. The Controller owns these runtime instances and applies updates. Other components receive authorized views or resolved inputs and propose results or updates through the Controller. [Information management](information_management.md) is implemented by `DataStore`, `InformationView` and related utilities in `information_manager/`; there is no independent manager service. The diagram separates information access from control and does not imply unrestricted shared memory.

## 2. Core terminology

| Term | Meaning |
| --- | --- |
| Program | An immutable description of work: a Call, Goal or Plan. |
| Call | A request to execute a registered operation with arguments. |
| Goal | An objective whose next step is selected by a model. |
| Plan | A bounded script describing computation and composition of work. |
| WorkFrame | The runtime instance of a Program, represented by a `Frame`, with its own lifecycle, state and local bindings. |
| Value | Stored, immutable typed data, with identity and associated metadata. |
| Binding | A local name associated with a stored value identity. |
| Reference | An expression selecting a local binding or a path within its value. |
| Capability | An available operation described by a contract, including input/output types and optional effect-related hooks. |
| Transition | A mechanism's proposed next state, outcome and optional information updates. |
| Event | A correlated notification that delivers a child or external outcome to waiting work. |
| Provenance | Evidence describing where a value came from or what it depends on. |
| Coverage | Optional metadata describing completeness relative to a specified source or query scope. |

A Program describes **what to do**; a WorkFrame records **what is happening**. The same Program can be instantiated as different frames with independent inputs and execution state.

## 3. One execution model

Tulga does not have separate reactive, workflow and skill engines. Call, Goal and Plan are three Program types managed by the same Controller hierarchy.

| Program | Mechanism | How it progresses |
| --- | --- | --- |
| Call | `OperationExecutor` | Validates and invokes a registered operation; completes, fails or waits for an external result. |
| Goal | `GoalSolver` | Constructs context, obtains a model decision, grounds it and selects child work or completion. |
| Plan | `ScriptInterpreter` | Evaluates admitted script instructions, performs computation and spawns child Programs when needed. |

A Goal may select a Call or a Plan. A Plan may invoke Calls, Goals or other Plans. The parent does not execute the child mechanism directly: it asks the Controller to spawn a child frame and waits for its outcome.

```text
Goal: prepare an expense total
├── Call: retrieve expense records
└── Plan: calculate and format total
    └── Call: save report
```

This is an illustrative hierarchy, not a literal API payload. Operation names depend on the host's registered capabilities.

All mechanisms follow the same conceptual interface (the argument names reflect the implementation):

```python
transition = mechanism.advance(
    frame_view, execution_state, resume_event, information_view
)
```

The Controller validates and applies the returned transition. Mechanisms do not directly mutate their parent frames.

| Outcome | Meaning |
| --- | --- |
| Continue | The frame is ready for another advance. |
| Spawn | Create a child frame and wait for its result. |
| Wait | Suspend until a correlated external event arrives. |
| Complete | Publish successful outputs and notify the parent, if any. |
| Fail | Preserve failure evidence and notify the parent, if any. |

The Controller schedules ready frames sequentially. A waiting frame is not repeatedly sent to the model simply because its result is unavailable.

## 4. Information is not context

Consider a Call that retrieves two expense records. The runtime can store the result once under an identity and bind a local name to it:

```text
DataStore
  value:17 = [{amount: 12}, {amount: 18}]

Goal frame bindings
  expenses → value:17
```

The example is conceptual; actual stored records also carry type and provenance information and may carry coverage annotations.

A context may display the records, a preview or a compact description, depending on the constructor and request bounds. Omitting data from the prompt does not delete it from the store. Conversely, displaying a historical result does not automatically grant an executable binding to it.

References such as `$expenses[0].amount` select the typed value `12` without requiring the model to reproduce the underlying record. A reference is resolved against the authorized local namespace; it is not arbitrary Python evaluation or string interpolation.

A child receives explicit inputs. Whole-binding transfers can reuse stored identity. The child does not inherit the entire parent namespace. Outputs are published back into the parent's scope through Controller-managed transfers. Rebinding a name does not mutate the old stored value.

Coverage distinguishes complete, partial, unknown and not-applicable information relative to a scope. For example, the sum of a retrieved page is not necessarily the sum of every expense in the source. Coverage metadata helps preserve that distinction; it does not independently prove task correctness.

## 5. The neural boundary

For each model-driven Goal decision, the GoalSolver coordinates three steps:

1. **Context construction:** assemble the objective, constraints, local information, execution evidence, available operations and remaining decision budget into model input.
2. **Inference:** invoke the injected model client. The model is external to the core runtime.
3. **Response grounding:** normalize the reply, check its structure and operation membership, resolve authorized references and prepare the next Program or completion.

For example, a JSON reactive response may look like this (assuming a registered `save_report` operation and an authorized `report` binding):

```json
{"kind":"tool","name":"save_report","arguments":{"content":"$report"}}
```

Grounding prepares a Call using the actual referenced value. The Controller schedules the Call; the Executor validates concrete arguments and invokes the registered operation. Grounding itself does not dispatch tools.

The default context constructor uses deterministic assembly, lifecycle-aware compression and request bounding. It is not a learned retrieval model. Context construction and response grounding have replaceable interfaces, allowing alternative implementations without replacing the execution hierarchy.

Structural validity is not semantic correctness: a valid Call can still select the wrong recipient or compute the wrong quantity.

Malformed or invalid proposals are rejected before child execution, with feedback
for another budgeted decision. Execution failures and uncertain effects retain
their separate recovery semantics; unexpected implementation or provider errors
surface to the host. Application adapters own external serialization and error
formats. Application and evaluation configuration own task-solving instructions
and submission requirements; the generic runtime does not infer them from API or
argument names.

## 6. Deterministic and hybrid execution

A Plan can express arithmetic, selection, bounded control flow and composition without asking the LLM to perform every intermediate step. For example, given the two expense records above, the computation can be expressed as:

```python
total = 0
for expense in expenses:
    total = total + expense["amount"]
```

This illustrates computation inside a Plan, not a complete submitted script. The managed interpreter is the default. The optional hybrid executor partitions admitted pure Python computational regions and delegates them to a configured worker. The existing Plan frame retains control, bindings and managed child dispatch. Successful native regions publish outputs atomically at region boundaries.

Native execution is not unrestricted Python, arbitrary external tool access or a second agent runtime. The filtered worker is intended to fail closed when isolation is unavailable; its security and portability are not universally established.

The value model remains the same across execution paths: supported list mutations
replace only the named binding, leaving other bindings unchanged. Successful
logical outputs must not depend on region partitioning. Failure recovery uses the
last committed state, so different region boundaries can produce different recovery
states. Logical publication limits and computational resource limits have separate
scopes. The [Executor guide](executor.md) explains these rules and their defaults.

## 7. A complete execution example

Suppose a host registers operations for retrieving expenses and saving a report. The user requests: “Calculate the total of these expenses and save a report.”

| Step | Component | Result |
| --- | --- | --- |
| 1 | Controller | Creates a root Goal frame. |
| 2 | Context Constructor / LLM / Grounding | Prepares a Call to retrieve expenses. |
| 3 | Executor / Controller | Runs the Call and publishes its result to the Goal. |
| 4 | Context Constructor / LLM / Grounding | Prepares a Plan with explicit expense input. |
| 5 | Executor | Computes 30 and spawns a Call to save the report. |
| 6 | Controller | Delivers the Call outcome to the Plan, then the Plan outcome to the Goal. |
| 7 | GoalSolver / Controller | Grounds the completion decision, checks applicable contracts and completes the Goal. |

This is an illustrative successful trajectory, not a guaranteed model behavior or benchmark trace. A Goal can declare required successful operations; the Controller derives these facts from execution evidence. A final text response alone does not perform an external submission.

## 8. Waiting, failure and persistence

An asynchronous Call can return a waiting receipt. The host later delivers a correlated observation; the Controller resumes the appropriate frame without redispatching the original Call.

Failed frames remain terminal. Successful prefix outputs, effect evidence and failure details are retained. Declared recovery outputs may become parent bindings, and a parent may select fresh work. Descriptive remaining-work evidence is not an automatically executable continuation. Unknown mutation outcomes require verification before retry where the capability contract supports that enforcement.

The host can save and restore runtime snapshots, including Programs, frames, stored data, trace and pending events. Model clients, backends and optional execution components are supplied again on restoration. Persistence does not guarantee exactly-once external effects or undo completed operations.

## 9. Implementation map

```text
tulga/
├── agent.py                    Public facade: TulgaAgent
├── contracts/                  Shared records and interfaces
├── core/
│   ├── controller/
│   ├── information_manager/
│   ├── context_constructor/
│   ├── response_grounding/
│   └── executor/
├── adapters/                   Model, application and worker integrations
├── capabilities/               Concrete operations
└── storage/                    Serialization and persistence helpers
```

Core does not depend on concrete adapters, capability implementations, benchmarks or workflows. The host injects those dependencies. Contracts do not import core. The public facade wires the components together.

## 10. Further reading

- [Controller](controller.md): scheduling, frame hierarchy, transitions and events.
- [Information Management](information_management.md): values, bindings, references and coverage.
- [Context Constructor](context_constructor.md): model input construction and bounds.
- [Response Grounding](response_grounding.md): decisions, validation and reference preparation.
- [Executor](executor.md): operation contracts, managed scripts and hybrid computation.

Tulga is a research prototype. Its architecture makes execution and information boundaries explicit; it does not guarantee semantic accuracy, production security, exactly-once delivery or superior benchmark performance.
