# Architecture

## Purpose and boundary

The project is a prototype hybrid agent runtime. It combines explicit task state and deterministic operations with model-generated plans, action decisions and semantic interpretation. It supports waiting for external events, saving state, and resuming. The runtime coordinates execution; it does not make model outputs semantically correct or turn the benchmark adapters into production services.

The principal implementation is under [`runtime/unified`](../../../runtime/unified). [`WorkplaceEventAgent`](../../../adapters/workplace/event_agent.py) adapts it to a workplace environment. The separately retained [`context`](../../../context), [`runtime/task_frame.py`](../../../runtime/task_frame.py), τ² variants, Python-interface experiments and workflow implementations are useful references or experiments, not necessarily the code used in every current run.

```mermaid
flowchart TD
    Host[Host application] --> API[StatefulAgent or WorkplaceEventAgent]
    API --> Planner[LLM planner / skill interpreter]
    Planner --> Runtime[TaskRuntime and HybridAgent]
    Runtime --> Frames[Task frames and scoped bindings]
    Runtime --> Actions[Action registry and skill executor]
    Runtime --> Events[Event manager and scheduler]
    Frames --> Context[Inference context construction]
    Context --> Planner
    Frames --> Info[Information resolver and artifact store]
    Actions --> Adapters[Workplace or benchmark adapter]
    Adapters --> External[External environment]
    External --> Events
    Events --> Runtime
    Runtime --> Snapshot[JSON snapshot and inspection]
```

## Main responsibilities

| Component | Responsibility | Main implementation |
|---|---|---|
| Task runtime | Frames, scoped bindings, observations, action receipts, state transitions and snapshot | [`core.py`](../../../runtime/unified/core.py) |
| Hybrid planner | Validated task plans, decisions and observation interpretations | [`planner.py`](../../../runtime/unified/planner.py), [`agent.py`](../../../runtime/unified/agent.py) |
| Event manager | Inbox, deterministic subscriptions, timers and runnable-frame loop | [`events.py`](../../../runtime/unified/events.py) |
| Skill execution | Parameterized procedures, interpretation and deterministic operations | [`skills.py`](../../../runtime/unified/skills.py) |
| Shared information | Requirements, data objects, acquisition records and opt-in freshness checks | [`information.py`](../../../runtime/unified/information.py) |
| Artifact storage and views | Content-addressed JSON values and bounded representations | [`runtime/artifacts`](../../../runtime/artifacts) |
| Model client | OpenAI-compatible text and Responses clients | [`agent/model_client.py`](../../../agent/model_client.py) |
| Environment adapter | Converts registered capabilities and external results to runtime operations | [`adapters/workplace`](../../../adapters/workplace), [`adapters/tau2`](../../../adapters/tau2) |

## Execution in brief

1. The host supplies an instruction and registered capabilities. `StatefulAgent.submit_task` asks a planner for a plan; alternatively, a caller can install an explicit plan or skill plan.
2. The runtime creates frames and bindings. The scheduler activates tasks whose dependencies have completed.
3. The planner receives a frame-specific context. A proposed action, binding update or lifecycle decision is validated before execution.
4. An asynchronous action registers a subscription and suspends its frame. An external result or timer is routed to the matching frame; unrelated runnable frames can continue.
5. Completed frames validate and export their outputs, archive local state and history, and allow dependent tasks to run. The runtime can be saved and restored.

See [workflow control](../../../docs/workflow-control.md), [events](../../../docs/events.md) and [actions and skills](../../../docs/actions-and-skills.md) for the exact boundaries.

## Current evidence and limitations

The deterministic suite covers the runtime and adapters. Workplace runs demonstrated concurrent information requests, cross-process restoration and correct reviews under the official evaluator. A later run selected the collection skill and extended a plan with a native action; the host supplied authentication, not the plan or contact list. An additional interviewer task produced a supported output but scored 4/6 because the evaluator required contacting all listed candidates. These small runs do not establish general autonomous reliability. A correct runtime completion does not prove the user's goal was satisfied. Full OCHS belief maintenance, production integrations, distributed scheduling and exactly-once external effects are not implemented. See [integrations and evaluation](../../../docs/integrations-and-evaluation.md).
