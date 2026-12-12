# Understanding Tulga

*A programmer's guide to the architecture and execution model*

[Home](../README.md) · [Architecture reference](architecture.md)

This guide explains the system through execution, rather than describing each module in isolation. Examples are illustrative unless explicitly identified as repository examples. The analogies are mental models, not claims that Tulga implements a general-purpose OS or programming language.

## 1. Execution model

Think of Tulga as a runtime for programs whose execution logic can be partially determined at runtime by a language model.

In ordinary software you write:

```python
expenses = read_expenses()
total = sum_expenses(expenses)
save_report(total)
```

You already know the algorithm. But suppose the user instead asks: “Find my reimbursable expenses, calculate the total and save a report.” The algorithm is not completely specified. Which source should be searched? Which expenses qualify? Is more information required?

Tulga allows an LLM to decide these questions while a managed runtime executes the resulting work. The model does not need to be responsible for storing every record, adding every number or maintaining execution positions.

There are two complementary forms of computation:

- **Semantic decision:** choose what to do using language, context and available capabilities.
- **Deterministic execution:** carry out an admitted operation or script using actual values.

A model can select deterministic work, and deterministic work can request a new semantic decision. Both forms of computation can be composed within a Program.

## 2. The whole system at a glance

```text
 EXTERNAL                 TULGA AGENT                       EXTERNAL
           ┌──────────────────────────────────────────────┐
           │                Controller                    │
 Host ────►│       Scheduler + GoalSolver + events        │
           │          │                     │             │
           │          ▼                     ▼             │
           │  Context Constructor        Executor         │
           │          │                  Call / Plan      │◄─► Tools
           │          └─────────────────────────────────  ┼──► LLM
           │  Response Grounding ◄─────────────────────   ┼───┘
           │          │                     │             │
           │          └──► Controller ◄─────┘             │
           │                     │                        │
           │     Information (Controller-owned)           │
           │   Frames · values · bindings · evidence      │
           └──────────────────────────────────────────────┘
```

The diagram shows logical relationships; GoalSolver actually orchestrates context construction, inference and grounding. The Executor returns transitions to the Controller. Other components receive authorized views or concrete inputs rather than unrestricted access to shared memory.

| Component | Question it answers | Useful analogy |
|---|---|---|
| Controller | Which work advances now, and how does its state change? | Cooperative scheduler and runtime supervisor |
| Context Constructor | What should the model see for this decision? | A bounded view or projection of runtime state |
| Response Grounding | Is the proposal structurally valid and executable with available information? | Parser, name resolver and admission checks |
| Executor | How is admitted work performed? | Interpreter and registered function dispatcher |
| Information | What data and execution evidence exist? | Value store, local environments and execution records |

Information is a foundation, not a fifth active service. The `information_manager/` package implements supporting mechanisms such as DataStore and InformationView. The Controller owns the runtime instances and state changes.

The host application supplies the model, capabilities, execution policies and external events. The model and external applications are outside the agent boundary.

## 3. Program: the description of work

In the implementation, Program is a union of three immutable records:

```python
Program = Call | Goal | Plan
```

### Call — invoke a registered operation

A Call contains an operation name and arguments. It resembles a function invocation:

```python
read_expenses(month="November")
```

Tulga does not execute an arbitrary function name: the operation must be registered by the host. A Call is executed by OperationExecutor, which validates arguments, dispatches the operation and validates the result.

### Plan — execute a bounded script

A Plan resembles a function body or a small interpreted program. It specifies the algorithm instead of asking the model to choose every step.

```python
total = 0
for expense in expenses:
    total = total + expense["amount"]
return total
```

A Plan has a script, explicit inputs, an output contract, an optional objective and recovery bindings. Its output is named `result`; this value may itself be a dictionary or list.

### Goal — solve an objective using model decisions

A Goal contains an instruction, explicit inputs, constraints, output contract and completion contract. It does not contain the full algorithm.

```text
Instruction: Determine which expense records are reimbursable.
Inputs: expense records, reimbursement policy
Expected output: a list of eligible records
```

A Goal is like a function whose body has not been fully specified and whose next step is selected at runtime. Unlike a normal function, its behavior is probabilistic and depends on model capability and presentation.

### Why all three are Programs

A Goal can select a Call or Plan; a Plan can invoke a Call, Goal or nested Plan. All use the same execution hierarchy. There is no separate workflow engine and reactive agent engine in the core.

```text
Goal: prepare expense report
 ├─ Call: retrieve reimbursement policy
 └─ Plan: process expenses
      ├─ Call: read expenses
      ├─ Goal: identify eligible expenses
      │    └─ Call: retrieve additional evidence (if needed)
      └─ Call: save report
```

Each node represents a separate WorkFrame at runtime. Deterministic statements within a Plan do not require separate child frames. This is an illustrative execution tree, not a predefined workflow.

### Goal inside a Plan — semantic reasoning as a callable unit

Suppose the overall reimbursement algorithm is known, but the eligibility decision requires interpreting a natural-language policy. A Plan can specify the algorithm and delegate only that decision to a Goal:

```python
expenses = call("read_expenses", month="November")
eligible = goal(
    "Determine which expenses are reimbursable under the supplied policy. Return a list of eligible expense records, preserving their fields.",
    inputs={"expenses": expenses, "policy": policy},
    output_type="list"
)
total = 0
for expense in eligible:
    total = total + expense["amount"]
receipt = call("save_report", total=total)
return {"total": total, "receipt": receipt}
```

This illustrative Plan assumes `policy` is an explicit Plan input and the host has registered the two operations. The computation combines an external read, model-driven reasoning, deterministic arithmetic and an external write. The child Goal may itself select Calls or Plans to obtain information or perform computation, subject to its authorized capabilities and inputs.

When the interpreter reaches `goal(...)`, it does not call the LLM directly. It requests a child Goal through a `Spawn` transition. The Controller creates the child WorkFrame and suspends the parent Plan. The parent retains its local bindings, program counter, control stack and pending assignment (`eligible`). GoalSolver advances the child through model decisions until it completes or fails. On successful completion, the Controller delivers a child completion event; the interpreter resumes the parent, assigns the result to `eligible` and continues.

```text
Plan frame                      Goal frame
    │
    ├─ read expenses
    ├─ goal(...) ── spawn ─────► READY
    │  WAITING                  model decisions
    │                           COMPLETED
    ├─ eligible ◄── result ────┘
    ├─ calculate total
    ├─ save report
    └─ return result
```

This resembles a coroutine awaiting another coroutine, except that the child Goal's execution strategy is selected dynamically by a model. A Goal's list output contract checks the declared output type, not whether the selected records are actually eligible. Where exact record identity matters, a stronger design is to ask the Goal for record IDs and select the corresponding original records deterministically; the simple example above illustrates composition rather than a verified reimbursement policy.

The reverse composition is equally important: a Goal can select a Plan to perform a known algorithm without asking the model to decide each statement. Together, these two directions allow neural decisions and deterministic computation to be nested in one execution hierarchy. See [the interpreter tests](../tests/test_script_interpreter.py) for an offline test of a nested Goal.

## 4. WorkFrame: a running instance of a Program

A Program is not its execution. The distinction is analogous to a function definition versus an activation record, or executable code versus a running process.

```text
Program: sum a list

Frame A: inputs=[12,18], current total=12
Frame B: inputs=[5,7],   current total=5
```

The same description can have independent execution instances. In code, WorkFrame is represented by `Frame`.

A Frame contains:

| Field group | Purpose |
|---|---|
| Identity | Frame ID, parent ID, program ID, scope ID |
| Lifecycle | Ready, running, waiting, completed, failed or cancelled |
| Information | Inputs, outputs, bindings and value references |
| Execution state | Program-specific continuation state |
| Control | Constraints, decision budget, wait condition |
| Evidence | Execution records, errors and partial outputs |

The state depends on the Program type:

- CallState: invocation ID and attempt count.
- GoalState: decision count, last outcome reference and preparation error.
- PlanState: program counter, control stack and pending assignment.

Frames are frozen records replaced as execution progresses. A WorkFrame is more than a conventional stack frame because it can wait for an external event and survive host-level persistence. It is less than a process because it is not an independently scheduled OS execution environment.

## 5. Controller: the execution supervisor

Imagine a cooperative scheduler that advances one ready frame at a time. The Controller selects the first ready frame in insertion order, supplies an authorized view and dispatches the correct mechanism.

```text
Call -> OperationExecutor
Goal -> GoalSolver
Plan -> ScriptInterpreter
```

All three mechanisms implement the same conceptual interface:

```python
transition = mechanism.advance(
    frame_view, execution_state, resume_event, information_view
)
```

A mechanism proposes a transition. The Controller applies it, including information updates and lifecycle changes.

| Outcome | Meaning |
|---|---|
| Continue | Make this frame ready for another step. |
| Spawn | Create a child frame and suspend the parent. |
| Wait | Suspend for a correlated external event. |
| Complete | Publish outputs and notify the parent. |
| Fail | Preserve failure evidence and notify the parent. |

```text
READY -> RUNNING -> READY      (Continue)
                 -> WAITING    (Spawn or Wait)
                 -> COMPLETED  (Complete)
                 -> FAILED     (Fail)
WAITING -> READY               (matching event)
```

Cancellation is also supported by the frame lifecycle. Terminal frames cannot simply be returned to READY.

A parent does not recursively call a child interpreter directly. Instead it requests a child frame, waits, and receives the outcome through the Controller. This makes suspension and persistence explicit.

The OS analogy has limits: this is sequential cooperative scheduling, not preemptive multitasking, and an inference or synchronous operation may block the host while it runs.

## 6. Information: values, bindings and references

This is a central distinction from a history-centric agent. In ordinary Python, you have a local environment mapping variable names to objects. Tulga has scoped bindings mapping names to immutable stored values.

```text
DataStore
  V17 = [{"amount":12}, {"amount":18}]
  V18 = 30

Goal frame bindings
  expenses -> V17
  total    -> V18
```

The names and IDs above are illustrative, not actual serialized identifiers.

### Value

A Value has identity, typed payload and associated metadata. The payload is not just text in a conversation. Stored data is immutable; changing a binding creates or selects another value rather than mutating the old one.

### Binding

A binding is a local name associated with a value identity. Different frames may use the same local name for different values.

### Reference

A reference selects a binding or a path in its payload:

```text
$expenses             -> the actual list
$expenses[0]          -> {"amount":12}
$expenses[0].amount   -> 12
```

The reference syntax is not Python and is not a machine memory address. It resembles a symbolic variable lookup plus field access. References are checked against authorized scope. `$$name` represents a literal dollar-prefixed string.

### Passing data between frames

A child does not inherit the parent's whole namespace. Inputs are explicit.

```text
Parent: expenses -> V17
        secret   -> V99

Child inputs: {"items": "$expenses"}
Child: items -> V17
```

A whole-binding transfer can reuse a stored identity. The child cannot access `secret` merely because its parent can. Declared outputs are transferred back through the Controller. Arbitrary child temporaries do not automatically become parent bindings.

Inside a Plan, use the local Python-like name `items`, not `$expenses`. The dollar expression belongs at the reference-transfer boundary.

### Why identity is not Python object identity

In a hybrid Plan:

```python
a = [1]
b = [a]
a.append(3)
return b
```

Ordinary Python returns `[[1, 3]]`; Tulga returns `[[1]]`. The named binding `a` is replaced with a new list. Other bindings retain their previous values. This binding-local copy-on-write behavior avoids dependence on hidden object aliasing. Managed-only Plans can use `a = append(a, 3)`.

### Provenance and coverage

Provenance answers: Where did this data come from, or what did it depend on?

Coverage answers: How complete is it relative to a specified source or query?

Suppose `read_expenses` returns 20 of 100 records. The value can be perfectly well typed and the arithmetic perfectly correct, but a sum over those 20 records is not necessarily the total of all 100. Coverage can express complete, partial, unknown or not-applicable evidence. Metadata may describe paths within compound values. Unsupported derivations conservatively preserve dependency evidence without asserting completeness.

Coverage is not an automatic proof that the agent has searched enough, and provenance does not prove truth. These are evidence, not intelligence.

## 7. Context Constructor: preparing model input

A common agent pattern appends tool results to a conversation, then asks the model to interpret all of that text. Tulga maintains information separately and generates a representation for each model decision.

```text
Persistent runtime information
  objective, frames, values, bindings, history, evidence
                     |
             Context Constructor
                     v
Temporary model input
  relevant structural facts, descriptors, previews, capabilities
```

The default constructor uses deterministic assembly, lifecycle-aware compression and bounds, not a trained relevance model. It presents the Goal, constraints, explicit inputs, local information, ancestor progress, execution evidence, contracts, available operations and decision allowance. Rendering and schema helpers prepare the actual request.

An illustrative presentation:

```json
{
  "goal": "Calculate the total",
  "information": {
    "expenses": {"type": "list", "preview": [{"amount": 12}]}
  }
}
```

The complete list can remain in the store even if the prompt shows only one entry. An authorized reference can pass the actual list to a function without requiring the model to read every element.

The best analogy is a database view or a debugger's watch window. Neither is the underlying data itself. Context construction additionally selects what the model needs to decide, so the analogy is not exact.

Important distinction: a historical trace pointer is not automatically an executable reference. An omitted binding's payload and a host-only trace pointer have different access semantics. If mandatory content cannot fit, the request can fail with `context_limit_exceeded` rather than silently losing required facts.

Context construction is replaceable without replacing the execution state model. A future learned selector is an architectural possibility, not a feature of the default constructor.

## 8. Response Grounding: from model proposal to executable work

The model might return:

```json
{"kind":"tool","name":"sum_expenses","arguments":{"amounts":"$expenses"}}
```

Assume `sum_expenses` is registered and `expenses` is an authorized binding containing `[12,18]`.

The grounding path:

1. Parse and normalize the model response.
2. Convert it to a typed decision (`ExecuteProgram` or `FinishGoal`).
3. Check decision structure, operation membership and applicable contracts.
4. Resolve references and prepare concrete arguments and transfer metadata.
5. Validate admitted work, including Plan syntax where applicable.
6. Return the prepared decision to the Controller through GoalSolver.

The resulting Call receives the actual list, not the characters `$expenses`. The Executor performs concrete validation and dispatch. Grounding does not call the external tool itself.

This resembles a compiler front end: parsing, name resolution and some type checking happen before execution. Unlike a normal compiler it operates on a model's proposed next step and live information, rather than a complete static source program.

If the model proposes `$unknown_name`, there is a preparation rejection, no child frame is created and no tool executes. The Goal consumes a decision and can try again with diagnostic feedback. JSON mode requires an explicit tool or respond object; native mode admits one function call or final text, not a batch of parallel calls. Unexpected provider or implementation failures surface to the host rather than being treated as malformed model proposals.

A valid proposal can still be semantically wrong. For example, a well-typed call may send the report to the wrong recipient. Grounding is structural authorization and preparation, not a truth checker.

## 9. Executor: deterministic work

### Operations and capability contracts

A capability describes what is available. A registered Operation connects that description to an implementation and can declare named input types, an output type, asynchronous behavior, effect and verification hooks. Think of a function signature plus a behavioral contract and dispatch implementation.

The host supplies authorized operations through a registry or backend. Core need not know the implementation of an expense service, spreadsheet system or robot interface.

### Managed Plans

The ScriptInterpreter evaluates an admitted Python-like subset: assignments, arithmetic, conditionals, bounded `for` loops and return. Its managed primitives include `call`, `goal` and `plan`.

```python
expenses = call("read_expenses", month="November")
total = 0
for item in expenses:
    total = total + item["amount"]
receipt = call("save_report", total=total)
return receipt
```

This is illustrative script syntax with hypothetical registered operations. On encountering a Call, the interpreter requests a child frame and suspends. When the result arrives, the pending assignment receives the result and execution continues from its stored state.

This is similar to an interpreter with explicit continuation state. It is not unrestricted Python: imports, while, break, continue and user-defined functions are unsupported in managed Plans.

### Hybrid execution

Optional hybrid execution partitions admitted pure computational regions and delegates them to a Python worker. Managed child dispatch and control boundaries remain in the existing Plan runtime.

```text
Plan
  managed call -> read records
  native region -> supported pure computations
  managed call -> save result
```

The worker receives authorized inputs and returns validated outputs. Successful region publication is atomic at the region boundary. A failed region publishes none of its outputs; earlier regions and external effects remain intact.

Native execution supports additional admitted Python expressions such as comprehensions and sorting, not arbitrary Python or direct external calls. The supplied isolated worker requires Linux x86_64 and the relevant syscall filter. The sandbox has not been independently audited; production security guarantees have not been established.

The analogy is interpreter delegation to a computational backend, not a JIT compiler in the conventional sense: Tulga is not claiming to compile hot paths into machine code.

## 10. Follow a complete execution

User objective: “Read November expenses, compute their sum and save the report.” Assume the host registers `read_expenses` and `save_report`.

### Step 1 — Create the root Goal

```text
G1: Goal, READY
  instruction = user objective
  bindings = {}
  decision_count = 0
```

### Step 2 — Model selects a retrieval Call

Controller advances G1. GoalSolver builds context, invokes the model, grounds the response and returns Spawn. Controller creates C1 and suspends G1.

```text
G1: WAITING
 └─ C1: Call read_expenses, READY
```

### Step 3 — Retrieval executes and publishes data

OperationExecutor executes C1, returning two records of 12 and 18. Controller stores the value and sends a child completion event. On G1's next advance, GoalSolver publishes the child output into its authorized information. Actual child-output binding names are generated by the runtime.

```text
G1: READY, expenses -> V17 (illustrative alias)
 └─ C1: COMPLETED, result -> V17
```

### Step 4 — Model selects a Plan

A model decision (or adapter-specific lowering) produces a Plan with `expenses` explicitly transferred as an input. Its script computes the total and saves it:

```python
total = 0
for expense in expenses:
    total = total + expense["amount"]
receipt = call("save_report", total=total)
return {"total": total, "receipt": receipt}
```

The Controller creates P1. The interpreter computes 30 using the stored data. The model does not have to add the amounts itself.

### Step 5 — Plan invokes a Call

```text
G1: WAITING
 ├─ C1: COMPLETED
 └─ P1: WAITING, total -> V18, pending assignment = receipt
      └─ C2: Call save_report(total=30), READY
```

OperationExecutor invokes the external service. Controller records the result and wakes P1. The interpreter assigns `receipt`, returns its object and completes P1. G1 becomes ready again.

### Step 6 — Model completes the Goal

GoalSolver constructs another context with the new information and successful operation evidence. The model proposes completion. The Controller accepts it if the output and applicable completion contracts are satisfied.

A Goal may require `save_report` to have completed successfully in its subtree. This checks actual execution rather than trusting a statement such as “I saved it.” It does not prove that the report is semantically correct.

The example is one possible successful trajectory, not a recorded live run. The model may choose other steps, fail to ground a proposal or exhaust a budget.

## 11. Waiting, failures and persistence

### Waiting is a normal state

Suppose an operation sends a request for expense approval. It returns a waiting receipt rather than a final answer. The Controller records a correlated wait condition. Both the Call and its waiting ancestors can remain suspended while other ready work advances.

Later the host delivers a matching event. The Controller resumes the existing Call without repeating the original request. This resembles asynchronous I/O or a coroutine awaiting a future, with explicit persistent state and event correlation.

### Three different failure classes

| Failure | What it means | Runtime behavior |
|---|---|---|
| Preparation rejection | Proposal not admitted | No proposed child runs; Goal may try again. |
| Execution failure | Admitted work fails | Frame becomes terminal; evidence is retained. |
| Unknown mutation outcome | External dispatch may have changed the world | Verification is required before retry where supported by the capability contract. |

Unexpected implementation or provider exceptions are another class and can surface directly to the host.

Consider a Plan that saves three reports. The first two succeed, the third times out. Tulga cannot assume that the third report was not saved. It retains evidence; it does not automatically restart the failed Plan or roll back the first two reports. Declared `recovery_bindings` can publish selected committed locals to the parent. A parent can choose new work based on the evidence. A remaining-work description is not an executable continuation.

### Persistence

The host can save and restore runtime snapshots with Programs, Frames, stored data, trace and pending event information. On restoration, the model client, backend and optional executor are supplied again. This resembles checkpointing explicit application state, not checkpointing a live CPython process. It does not by itself guarantee exactly-once external side effects, especially across a crash at the external dispatch boundary.

## 12. Resource limits are separate

A single number called “steps” would obscure several different resources:

| Resource | What is bounded |
|---|---|
| Goal decision budget | Model-driven decisions, including rejected proposals; ancestor allowances can apply. |
| Host advance bound | Scheduler advances in one `advance(max_steps=...)` call. |
| Managed execution limits | Interpreter steps, loops and AST admission. |
| Native worker limits | Wall time, memory, AST and serialized transfer sizes. |
| Published value limits | Persistent collection sizes, recursively. |
| Model request bounds | Size of model-facing input. |
| Application limits | External interactions, set by adapters or host policy. |

For example, the documented defaults include 100 iterations per managed loop, 1,000 managed steps and 1,000 entries per published collection. Native computation has separate limits. These can explain why a Plan fails despite remaining Goal decisions. Raising a decision budget does not raise all other limits.

## 13. Read the real implementation in this order

A useful reading order is to start with the small contracts and trace one example before reading the entire Controller or ScriptInterpreter.

| Order | File | What to look for |
|---|---|---|
| 1 | `examples/reactive_csv.py` | Complete offline example: read CSV, transfer a reference, compute exact decimal sum, finish. |
| 2 | `tulga/contracts/programs.py` | Call, Goal, Plan, output and completion contracts. |
| 3 | `tulga/contracts/frames.py` | Frame fields, execution states, legal lifecycle transitions. |
| 4 | `tulga/contracts/transitions.py` | The common mechanism outcomes. |
| 5 | `tulga/agent.py` | Public facade and dependency wiring. |
| 6 | `tulga/core/controller/goal_solver.py` | The model decision loop and publication of child results. |
| 7 | `tulga/core/information_manager/store.py`, `view.py`, `references.py` | Value identity, scoped access and resolution. |
| 8 | `tulga/core/context_constructor/constructor.py` | What information enters a model decision. |
| 9 | `tulga/core/response_grounding/` | Parsing, validation and preparation. |
| 10 | `tulga/core/controller/controller.py` | Scheduling, transitions, child and external events. |
| 11 | `tulga/core/executor/operation_executor.py` | Operation dispatch and effects. |
| 12 | `tulga/core/executor/script_interpreter.py` | Control stack, program counter and child suspension. |
| 13 | `tulga/core/executor/execution_partition.py`, `native_python.py` | Optional native-region admission and delegation. |

The repository's `examples/reactive_csv.py` uses a canned model with three replies. It reads two decimal strings, `1.10` and `2.20`, passes the stored result by reference to `sum_amounts`, then responds `Total: 3.30`. It demonstrates runtime mechanics, not autonomous model accuracy.

With the project installed, run the example from the repository root:

```bash
python -m examples.reactive_csv
```

To observe it, place breakpoints in `GoalSolver.advance`, `ModelDecisions.decide`, and `OperationExecutor.advance`. Inspect the frame, the information view, the returned transition and the concrete arguments. Compare the first and second model contexts. Then try the public deterministic execution example (with a configured agent):

```python
task = agent.execute("Add amounts", "return 12 + 8")
agent.advance()
assert agent.outputs(task)["result"] == 20
```

## 14. The mental model to retain

Tulga is not an OS, a compiler, a database or a language model. It borrows useful mechanisms from runtime systems to make an agent's decisions and execution explicit.

```text
Program describes work.
WorkFrame represents a running instance.
Information records values, bindings and evidence.
Controller advances frames and applies transitions.
Context Constructor presents selected information to the model.
Response Grounding prepares admissible work from a model proposal.
Executor performs registered calls and scripts.
Events connect suspended work to outcomes.
```

The architecture distinguishes stored information, model input, model proposals and executed operations. These are four distinct things. Correct execution of a proposed operation does not guarantee a correct goal-solving strategy.

### Further reading

This guide explains the execution model through simplified examples. The expense examples are illustrative, not recorded live runs. For implementation details and current restrictions, consult the component references:

- [Architecture](architecture.md)
- [Controller](controller.md)
- [Information Management](information_management.md)
- [Context Constructor](context_constructor.md)
- [Response Grounding](response_grounding.md)
- [Executor](executor.md)
- [Program contracts](../tulga/contracts/programs.py)
- [Frame contracts](../tulga/contracts/frames.py)
- [GoalSolver](../tulga/core/controller/goal_solver.py)
- [Offline CSV example](../examples/reactive_csv.py)
