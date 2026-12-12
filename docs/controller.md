# Controller

The Controller manages the execution lifecycle of a Tulga agent. It decides which WorkFrame to advance, coordinates model decisions, applies transitions and delivers outcomes. It owns runtime state; it does not implement external operations or Python computation itself.

## Responsibilities and boundaries

| Component | Relationship |
|---|---|
| Information (owned foundation) | Controller owns the DataStore, frame bindings and trace; uses information-management mechanisms and applies updates. |
| Context Constructor | Supplies frame and authorized information for a model decision. |
| Response Grounding | Receives prepared decisions through GoalSolver. |
| Executor | Delegates Calls and Plans and applies returned transitions. |
| Host | Receives tasks and correlated events; exposes advancement and inspection. |

## Programs and WorkFrames

A **Program** describes work. A **WorkFrame** is a particular execution of a Program, with identity, parent, bindings, status and execution state. Programs are immutable descriptions; frames are frozen records replaced as execution progresses.

- **Goal:** an objective requiring model-driven decisions.
- **Call:** invocation of a registered operation.
- **Plan:** bounded deterministic composition, potentially spawning Calls, Goals or Plans.

For example, a Goal to calculate expenses can spawn a Plan that reads transactions and computes a total. The Plan may spawn a Call to retrieve transactions. Each child has its own frame and explicitly supplied inputs.

## Scheduling and transitions

The Controller selects the first ready frame in insertion order, constructs its frame and information views, consumes any pending resume event and advances its registered mechanism once. The mechanism returns a transition rather than directly modifying other frames.

Conceptually:

```python
transition = mechanism.advance(frame_view, execution_state,
                               resume_event, information_view)
```

| Outcome | Controller action |
|---|---|
| Continue | Make the frame ready again. |
| Spawn | Create a child and suspend the parent. |
| Wait | Record an external wait condition. |
| Complete | Publish outputs and deliver completion to the parent. |
| Fail | Retain failure evidence and deliver failure to the parent. |

A matching child or external event makes waiting work eligible to resume. The Controller applies information updates, validates lifecycle changes and records execution evidence.

## Goal solving

GoalSolver belongs to the Controller component. It publishes available child outputs, constructs context, coordinates inference, validates and prepares the resulting decision, and returns a transition. A model may propose another Program or finish the Goal. Completion contracts can require successful registered operations in the Goal subtree; this does not establish semantic correctness.

An invalid model proposal returns a rejection and leaves the Goal ready for another
decision. It consumes one decision allowance and creates no child frame. The
existing trace and preparation-feedback projection carry its diagnostic forward.
Only budget exhaustion or another applicable terminal condition fails the Goal;
failure to generate a valid decision does not itself mean the objective failed.
Unexpected runtime and provider exceptions surface to the host instead of entering
the rejection loop. Accepted child execution failures keep their existing lifecycle.

## Waiting and recovery

An asynchronous Call can suspend without keeping a model conversation active. The host delivers a correlated observation. Failed frames remain terminal; successful prefix effects and declared recovery outputs can inform fresh work selected by the parent. Recovery is not automatic replay. Uncertain mutations require verification where the capability declares the corresponding contract.

For a Plan, declare `recovery_bindings` when the parent should be able to execute
fresh work using selected committed locals. Other successful intermediate results
remain inspectable evidence, not automatically accessible parent variables.
Remaining-work descriptions explain where the failed attempt stopped; they are not
instructions to restart it automatically.

Ordinary managed assignments retain their last successful value if a later
assignment fails. A native region commits as a unit: a failed region contributes
no partial binding updates, while earlier committed regions and external effects
remain intact. See [Executor failure semantics](executor.md#effects-and-failures).

For mutation retry safety, a capability can declare an identity derived from
resolved arguments and target scope, plus verification rules. Evidence is retained
across frames. A confirmed existing effect is not repeated; verified safe retries
can proceed; unresolved outcomes are reported to the parent. A new frame ID does
not make an uncertain mutation safe to retry.

### Completion and resource ownership

The supported Goal completion requirement is `required_operations`: named Calls
must have completed successfully somewhere in that Goal's subtree. A successful
Call in a failed Plan's prefix still counts. The requirement establishes execution,
not whether the operation used the right data. Finishing with text does not invoke
an application's submission API.

The Controller enforces Goal decision allowances, including applicable ancestor
allowances. Application invocation limits and submission reservations belong to
the adapter. A host chooses total advance and deadline policies separately from
the per-call `advance(max_steps=...)` bound. In the separate research repository,
the AppWorld runner supports an explicit positive host-advance limit or explicit
`unlimited` mode; neither setting removes the interpreter, sandbox or application
limits. Benchmark runners are not included in this release repository.

## Public interface

```python
# agent is a configured TulgaAgent
task = agent.submit("Calculate expenses", budget=10)
agent.advance(max_steps=50)
print(agent.inspect(task))
```

The host may need further advances or external events. The advance limit bounds one host call, not total model decisions or application interactions. Save/resume preserves controller state and event inbox; host components must be reinjected.

Use `submit()` for a model-driven Goal. Its supported execution mode is `reactive`
(also the default); historical `autonomous` and `configured` modes are not current
options. Use `execute()` when the host already has a Plan or script to run. For
example, with a configured agent:

```python
task = agent.execute("Add amounts", "return 12 + 8")
agent.advance()
assert agent.outputs(task)["result"] == 20
```

On resume, supply the model, authorized operations and any optional hybrid Plan
executor again. Snapshots preserve values, bindings, metadata, execution positions
and event state, not live provider clients or suspended CPython frames. Supply host
credentials through the integration again. Stored values can themselves contain
sensitive application data, so snapshots are private execution records.

## Implementation map

- `tulga/core/controller/controller.py`: hierarchy, scheduling, transitions, restoration.
- `tulga/core/controller/goal_solver.py`: model decisions and output publication.
- `tulga/core/controller/event_manager.py`: event correlation and deduplication.
- `tulga/contracts/frames.py`, `transitions.py`: shared records.

See [Architecture](architecture.md), [Information Management](information_management.md) and [Executor](executor.md).
