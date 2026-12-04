# System documentation

These guides describe the implementation in this repository, with the unified runtime as the main path. The older research prototypes and benchmark variants are retained but do not all use the same execution loop. For historical experiments and detailed results, follow the linked reports; [SYSTEM_DESIGN.md](../SYSTEM_DESIGN.md) is the earlier, chronological design record.

| Guide | What it covers |
|---|---|
| [Architecture](architecture.md) | Components, data flow, entry points and maturity |
| [Workflow control](workflow-control.md) | Task plans, frames, scheduling, completion and repair |
| [State management](state-management.md) | Bindings, visibility, provenance and state transitions |
| [Context management](context-management.md) | Inference contexts, projection, artifacts and retrieval |
| [Planning and models](planning-and-models.md) | Model interfaces, decision validation and inference budgets |
| [Events and asynchronous execution](events.md) | Inbox, subscriptions, waiting, correlation and timers |
| [Actions and skills](actions-and-skills.md) | Action contracts, execution, reusable skills and calculation |
| [Shared information](shared-information.md) | Requirements, data objects, freshness and authorized reuse |
| [Persistence and operations](persistence-and-operations.md) | Snapshots, restoration, inspection, security and setup |
| [Inspection and tracing](inspection-and-tracing.md) | Runtime evidence, provenance and how to read recorded usage |
| [Integrations and evaluation](integrations-and-evaluation.md) | Workplace and τ² adapters, workflows, tests and evidence |

Start with [architecture](architecture.md), then follow a component link. An executable, model-free example is `python -m workflows.demo_feedback`; see [persistence and operations](persistence-and-operations.md) for setup and commands.
