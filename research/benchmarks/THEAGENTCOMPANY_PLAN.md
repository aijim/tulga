# TheAgentCompany task and adapter plan

Inspection used the official repository at commit `98b68ef82a47690c316f42fddb05baafaab56851`. The benchmark's [workspace documentation](https://github.com/TheAgentCompany/TheAgentCompany/blob/main/workspaces/README.md) lists 175 task images and identifies per-task `task.md`, dependencies and evaluation files. Its [evaluation instructions](https://github.com/TheAgentCompany/TheAgentCompany/blob/main/docs/EVALUATION.md) require a complete trajectory when supplied and prohibit exposing evaluator code or rubrics to the examinee. The [project setup](https://github.com/TheAgentCompany/TheAgentCompany) calls for Docker/Compose and more than 30 GB of disk; `/utils/init.sh` initializes a task, `/instruction/task.md` supplies its instruction, and `/utils/eval.py` runs the official evaluator. The baseline [evaluation runner](https://github.com/TheAgentCompany/TheAgentCompany/blob/main/evaluation/README.md) can skip failed tasks, so errors must be reported explicitly.

Candidate existing tasks, selected by inspecting task instructions and dependency files rather than generating synthetic tasks:

| Task | Why it exercises the architecture | Services |
| --- | --- | --- |
| [admin-ask-for-meeting-feedback](https://github.com/TheAgentCompany/TheAgentCompany/blob/main/workspaces/tasks/admin-ask-for-meeting-feedback/task.md) | Locate attendees, collect individual replies, produce an Excel file with missing responses blank. | Rocket.Chat, filesystem |
| [admin-collect-requests-and-compute-total-price](https://github.com/TheAgentCompany/TheAgentCompany/blob/main/workspaces/tasks/admin-collect-requests-and-compute-total-price/task.md) | Gather several equipment requests, retrieve a PDF price list, compute and write an artifact. | Rocket.Chat, ownCloud, filesystem |
| [pm-ask-issue-assignee-for-issue-status-and-update-in-plane](https://github.com/TheAgentCompany/TheAgentCompany/blob/main/workspaces/tasks/pm-ask-issue-assignee-for-issue-status-and-update-in-plane/task.md) | Look up an assignee, ask about status, conditionally update a project issue. | Plane, Rocket.Chat |
| [ds-merge-multiple-sheets](https://github.com/TheAgentCompany/TheAgentCompany/blob/main/workspaces/tasks/ds-merge-multiple-sheets/task.md) | Compare two files, communicate a recommendation, conditionally generate a local spreadsheet and obey the upload constraint. | ownCloud, Rocket.Chat, filesystem |

The meeting task closely resembles the earlier simulated acceptance workflow; it should be treated as familiar development material, not a held-out test. The other candidates require capabilities beyond the current retail adapter.

Concrete adapter sequence:

1. Freeze A3 and install the benchmark's isolated service containers and selected official task images; do not run their evaluator or expose checkpoint files in agent context. Confirm service health, initialize each task and authenticate through the documented environment.
2. Register browser/desktop, terminal and file actions behind the existing externally delegated action interface. Implement a tool broker that yields actions to the benchmark environment and records complete raw observations and IDs without copying evaluator files into prompts. A3 currently has no such workplace-action adapter.
3. Deliver only `/instruction/task.md`, available public environment actions and relevant policy to A3. Route asynchronous coworker replies as observations. Preserve all tool interactions, prompts, model calls, artifacts and context transitions in an evaluator-compatible trajectory.
4. Run the official `/utils/eval.py` separately, outside the agent's context. Report each checkpoint outcome and errors, not only aggregate success; never infer success from a generated artifact alone.
5. Compare against the official baseline using the same image, initialization, credentials, task budgets and model; retain failed setup attempts separately. Inspect the timeouts and user-simulation rules for each selected task before finalizing comparisons.

Local inspection: the Docker client and daemon are available and the workspace reports sufficient free disk, but `docker ps` showed no running service containers. No benchmark images or services were provisioned and no official workplace evaluation was run. The A3 retail prototype currently lacks browser, filesystem and workplace service integrations, so its passing scripted lifecycle tests do not meet the requirements for an honest TheAgentCompany run. The candidate list is an integration plan, not a benchmark result.

## Minimum broker boundary for A3.1

The minimum adapter is a capability broker with four operations: `list_capabilities()` returns the benchmark environment's browser, terminal and file schemas; `execute(capability, arguments, execution_id)` submits one action to that environment and returns its observation or a pending correlation ID; `poll_or_receive(execution_id)` resumes delayed results; and `record_step(execution_id, action, observation)` appends a complete trajectory entry for the official evaluator. A3.1 can use the existing delegated-action continuation for the last three pieces, but it currently has no benchmark-backed browser/terminal/file implementation, no service authentication bridge, and no TheAgentCompany trajectory exporter. Artifact paths must remain in the task workspace, and evaluator code and checkpoints must stay outside the agent's accessible context.

This is a documented integration boundary, not a working broker. The benchmark's official images and services must first be initialized and their exact interaction interface verified; the earlier Docker check found no running services. The selected tasks should be evaluated only after that adapter is implemented and the official evaluator can run separately.
