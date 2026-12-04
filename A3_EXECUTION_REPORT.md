# A3 hierarchical execution: development regression

A3 is implemented separately in `adapters/tau2/hierarchical_agent.py`. It uses a task-level model call to select the next subtask and input binding IDs, then separate action-level calls within the active task frame. A native tool call is delegated through the existing `SkillExecutor`; successful results are captured directly in local bindings. When the model proposes completion, the runtime validates and exports resolved local bindings, archives the local tool-call/result history, and removes that local history from the next default action context. The new frame receives only its selected parent inputs and its local bindings; the task planner can see exported root bindings. User and user-facing assistant messages are retained separately to preserve instructions and confirmations. The policy remains available in both planning stages. The action planner can explicitly retrieve a named archived frame, with a 20,000-character cap.

The executor includes the existing generic `retrieve_and_count` composite continuation; it can delegate a native action and export a deterministic count. It is not a retail-specific workflow. A scripted test verifies invocation, result, local archive and export. Another scripted test retrieves an archived tool message, and a snapshot test restores a pending frame. These tests do not establish autonomous model adoption.

## Scoped Sol run

Five existing development tasks were run with GPT-6.2 Sol medium, the pinned τ² evaluator, GPT-4.1-mini user simulator, seed 42 and the same 30 external step limit. These are not held-out tasks and the new task-planning calls are not charged individually against that external limit. The source hashes used by these runs are in `results/a3_scoped/implementation.sha256`; prompts, model responses, official results, runtime snapshots and lifecycle logs are in each `results/a3_scoped/{0,1,2,3,4}.json`. A previous revision that exposed all parent bindings is retained separately in `results/a3_regression/`; the initial smoke is `results/a3_smoke_initial.json`.

| Metric | Scoped A3 | A1.1 development regression |
| --- | ---: | ---: |
| Official reward | 4/5 | 5/5 |
| Mean agent input tokens/task | 207,712 | 95,062 |
| Mean model calls/task | 35.2 | 11.6 |
| Task-planning / action-planning calls, total | 59 / 117 | not applicable |
| Frames created / completed | 59 / 54 | no comparable subtask mechanism |
| Local result bindings exported | 41 | not applicable |
| Live archive retrievals | 0 | unavailable |
| Live composite starts | 0 | not applicable |

The five runs archived an estimated 23,272 `o200k_base` tokens of serialized local messages across completed frames. This describes archived material, **not net prompt savings**: exported result values remain visible as bindings, user-facing history remains, and task planning adds context and calls. Component estimates are not provider-billed counts. On task 4 the simulation reached its external step limit and returned reward 0; its last assistant message reported completed modifications, but no evaluator breakdown was returned. Context misses, semantic completeness of outputs and correctness beyond the official evaluator have not been independently reviewed.

The runtime currently exports **all** resolved valid local bindings rather than a model-specified minimal output set. The model supplies expected output descriptions and completion conditions, but those natural-language descriptions are not deterministically checked; the runtime validates binding lifecycle and types only. Dependencies are represented by a sequence of incremental subtasks rather than an explicit revisable dependency graph. An active subtask cannot yet be revised in place. The task planner can see all exported root bindings, and all user-facing messages remain in the conversation; A3 does not guarantee an optimal working set. Live archive retrieval and composite skill use were not observed in this sample. The A3 acceptance criteria for reliable completion validation, active composite use and demonstrated context efficiency are therefore **not all met**.

## TheAgentCompany

`THEAGENTCOMPANY_PLAN.md` identifies four existing workplace tasks and the official service, initialization and evaluator requirements. No official workplace evaluation was run. The local Docker daemon is available, but the benchmark services are not running and A3 lacks a browser/workplace action broker and official benchmark adapter. Passing retail and scripted lifecycle tests does not validate those missing integrations.
