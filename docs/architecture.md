# Architecture

TULGA is an experimental in-process framework. The host owns model credentials, capability authorization, persistence location, polling and deployment. The public [`TulgaAgent`](../tulga/agent.py) uses the generic [`ExecutionHost`](../runtime/unified/execution_host.py) by default. A workplace backend may compose [`WorkplaceEventAgent`](../adapters/workplace/event_agent.py), which extends the same host over the same unified runtime; neither path creates a second authoritative task store.

```mermaid
flowchart TD
    Host[Host application] --> API[TulgaAgent]
    API --> Controller[Generic execution host]
    Workplace[Workplace application adapter] --> Controller
    Controller --> Reactive[Reactive decision loop]
    Controller --> Skills[Autonomous or configured skill execution]
    Reactive --> Runtime[TaskRuntime]
    Skills --> Runtime
    Runtime --> State[Frames, bindings and receipts]
    Runtime --> Events[Events, subscriptions and timers]
    State --> Context[Selected context views]
    State --> Artifacts[Artifact and shared information stores]
    Runtime --> Adapters[Authorized capability adapters]
    Adapters --> External[Services and files]
    External --> Events
    Runtime --> Snapshot[Snapshot and evidence]
```

| Component | Responsibility | Implementation |
|---|---|---|
| Public facade | Submit, advance, observe, inspect, save and cancel | [tulga/agent.py](../tulga/agent.py) |
| Execution state | Frames, actions, scoped bindings, receipts and transitions | [runtime/unified/core.py](../runtime/unified/core.py) |
| Control | Reactive decisions, skills and event coordination | [execution_host.py](../runtime/unified/execution_host.py), [reactive.py](../runtime/unified/reactive.py), [skills.py](../runtime/unified/skills.py), [events.py](../runtime/unified/events.py) |
| Information | Artifact-backed values, views, requirements and opt-in freshness policies | [runtime/artifacts](../runtime/artifacts), [information.py](../runtime/unified/information.py) |
| Integration | Host-provided action backends and workplace adapters | [adapters/workplace](../adapters/workplace) |

The older [`runtime/execution_binding`](../runtime/execution_binding), [`runtime/python_interface`](../runtime/python_interface), other agent variants and benchmark adapters are retained for research and compatibility; not all are on the public execution path. See [execution](execution.md), [information management](information-management.md), and the [research summary](../research/RESEARCH_SUMMARY.md).

## Execution and correctness boundaries

Grounding identifies the entity the user means; a binding then associates the selected entity with a task, and reference resolution supplies its exact stored value to an action. Exact reference resolution cannot establish that the original grounding was correct.

Use deterministic capabilities for exact arithmetic and structured transformations when they apply. Neural interpretation remains useful for ambiguous language and qualitative meaning; a successful intermediate calculation does not ensure that a later neural step uses it correctly.

A runtime's terminal state, satisfaction of the user's goal, and an external benchmark's completion signal are distinct. Check execution receipts, output evidence and external submission independently where applicable. See the [focused forensic analysis](../research/FOCUSED_FAILURE_ANALYSIS.md) for observed examples and limitations.

## Refactoring implementation and reliability

The six intended responsibilities and their current source mappings, public construction patterns, maintained model paths and exceptions are described in the [Stage 6 consolidation review](REFACTORING_STAGE6.md). The original [architecture guideline](TULGA_ARCHITECTURE.md) remains the design vision, not a claim that all candidate mechanisms have been implemented.

Restoration validates a small set of host-recorded frame, pending-execution and event relationships. It does not establish that an external action was or was not performed after the last snapshot. Accepted observations are not durable until saved. See [Stage 5](REFACTORING_STAGE5.md) for the crash-window evidence and Stage 6 for the current checks and remaining limitations.
