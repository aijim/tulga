# Broader autonomous workplace evaluation

These are single official-task runs on fresh containers, with Sol medium and an 18-call agent budget. The frozen pre-SDK source and its manifest are in `results/workplace_autonomous_comparison/`; these runs are separate from the SDK infrastructure regression. NPCs use GPT-4.1-mini, and simulator and evaluator usage is excluded. NPC replies vary across runs. The interviewer task was previously explored; the budget and attendance tasks had not been used in earlier evaluations.

| Task | Condition | Official | Runtime status | Calls | Input | Output | Reasoning | Elapsed s | Errors | Agent cost estimate |
|---|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| hr-pick-interviewer-2 | history | 4/6 | completed | 8 | 14,884 | 331 | 0 | 35.91 | 0 | $0.0331 |
| hr-pick-interviewer-2 | skill | 2/6 | active | 7 | 6,903 | 884 | 27 | 43.24 | 1 | $0.0226 |
| admin-check-employees-budget-and-reply | history | 1/4 | completed | 7 | 13,351 | 477 | 89 | 31.05 | 0 | $0.0315 |
| admin-check-employees-budget-and-reply | skill | 2/4 | active | 5 | 4,324 | 2,062 | 571 | 59.77 | 2 | $0.0293 |
| hr-check-attendance-multiple-days-department-with-chat | history | 1/4 | completed | 15 | 42,502 | 984 | 211 | 67.8 | 1 | $0.0948 |
| hr-check-attendance-multiple-days-department-with-chat | skill | 1/4 | active | 5 | 5,745 | 1,683 | 228 | 41.8 | 1 | $0.0283 |

Cost estimates assume $2/M input and $10/M output and exclude setup, simulator, evaluator and possible provider cache effects. Output includes billed reasoning tokens where reported. Durations exclude environment initialization and evaluation. The history baseline has equivalent underlying workplace services and high-level messaging helpers, but runs requests sequentially; the skill agent exposes additional reusable skill contracts and its own asynchronous scheduler. They are not identical execution interfaces. One host authentication/provisioning step per run is recorded; initialization and simulator operations are not included as agent calls. Scores and runtime status measure different things.

Executed skills, planning/interpretation call purposes, action/poll counts and missing usage fields are available in the ignored `results/workplace_autonomous_broader_v1/metrics.json` and sanitized trajectories. Workplace snapshots may contain secrets and are access-restricted but unencrypted.

In the interviewer skill run a request exceeded the clarification limit and the root remained active. The history run stopped after finding an agreeable candidate, while the evaluator also checks contact with all candidates. In the budget skill run the planner used an unsupported free-form type and a catalog download failed with HTTP 401; the root remained active. The attendance skill run also received HTTP 401 while downloading a file and remained active. These are observed errors, not a complete causal account of every failed checkpoint. Official checkpoint results are not independent verification of substantive output; no such verification is claimed here.

These cases do not cover the entire requested range of document generation, numerical aggregation and controlled unexpected-failure recovery. More previously unused tasks and live recovery tests are needed before generalizing.
