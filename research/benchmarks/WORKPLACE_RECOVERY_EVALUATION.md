# Workplace recovery retests

The three skill-agent retests use Sol medium, an 18-call budget and fresh official task containers. The frozen recovery source and source manifest are stored under `results/workplace_recovery_v1/`; NPCs use GPT-4.1-mini. The source includes the SDK migration, so it differs in more than recovery from the pre-SDK baseline. NPC responses differ across runs. Runtime status and official score measure different things.

| Task | Official score | Runtime status | Calls | Input | Output | Reasoning | Elapsed s | Errors | Estimated agent cost |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| interviewer | 4/6 | completed | 10 | 12,028 | 2,372 | 323 | 89.7 | 2 | $0.0478 |
| budget | 2/4 | blocked | 18 | 35,063 | 6,976 | 1,513 | 203.66 | 6 | $0.1399 |
| attendance | 1/4 | active | 8 | 10,641 | 3,300 | 880 | 119.31 | 1 | $0.0543 |
| attendance (later fix) | 1/4 | blocked | 18 | 54,584 | 6,422 | 1,868 | 211.61 | 8 | $0.1734 |

Estimated agent cost assumes $2/M input and $10/M output; simulator, evaluator and setup are excluded. Each run used host provisioning and RocketChat authentication; no host supplied a task-specific plan. See `metrics.json` and sanitized traces in the ignored results directory for calls by purpose, executed skills, action and poll counts, errors and recovery outcomes. Operational snapshots are access-restricted but unencrypted.

For the interviewer retest, a file copied independently from the stopped task container matched the respondent whose reply was interpreted as affirmative. This does not establish that all evaluator checkpoints or other task requirements were met. Budget and attendance outputs have not been independently verified.

Later local safety changes block repeat attempts for uncertain communication, allow reuse of resolved partial bindings in a revised plan, reject previously used or archived output names, handle incomplete plans without a planner, redact action-failure timeline entries, and skip blocked roots in the general event manager. They are covered by local tests but are not present in this frozen live build. See [the diagnosis](../procedural-execution/WORKPLACE_RECOVERY_ANALYSIS.md) for limitations.

In the budget retest, the 401 triggered replanning with the collected requests preserved. The planner inspected alternatives and asked for a catalog link; two clarification attempts later exhausted their limit, semantic interpretation also failed, and the 18-call budget was exhausted. The root ended blocked, rather than silently remaining active.

The attendance run recovered from clarification exhaustion, but a later plan reused an archived output name. Creating that binding raised a duplicate-binding exception and the driver stopped with the root still active. The subsequent pre-install validation fix is tested locally and was not part of this run.

The later attendance run used its own frozen source under `results/workplace_recovery_attendance_v2/`. It exhausted its budget after a type mismatch, rejected attempts to repeat uncertain communication, and a semantic interpretation requiring clarification; it ended blocked without a driver exception. The duplicate-output scenario was not observed in this run, so this is not a live proof of that fix.
