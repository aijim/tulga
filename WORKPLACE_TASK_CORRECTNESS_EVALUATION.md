# Workplace task-correctness evaluation

The runs used the frozen capability source and its manifest in `results/workplace_task_correctness_v1/`, Sol medium, an 18-call agent budget, independently initialized official task containers, and the official evaluator. NPC responses were independently generated. The budget workflow was configured by the host; the two other plans were model generated. These runs predate and do not exercise the new skill completion-contract integration.

| Task | Condition | Official | Runtime | Calls | Input | Output | Reasoning | Agent seconds | Errors |
|---|---|---:|---|---:|---:|---:|---:|---:|---:|
| budget | configured | 1/4 | completed | 9 | 3,371 | 601 | 0 | 38.62 | 0 |
| interviewer | skill | 4/6 | completed | 10 | 13,164 | 1,358 | 140 | 62.71 | 0 |
| attendance | skill | 1/4 | blocked | 7 | 27,029 | 14,494 | 2,770 | 305.68 | 2 |

For the budget run the host supplied the full workflow and five authentication/contact setup calls; nine agent model calls interpreted three replies, three price sets and three messages. Independently checked observed replies, PDF prices, arithmetic and messages matched the three requested department totals and budget judgments. The 1/4 evaluator result is explained in [the checkpoint diagnosis](BUDGET_CHECKPOINT_DIAGNOSIS.md).

The interviewer run independently wrote a name matching an affirmative interpreted reply. Its official score also reflects the evaluator requirement to contact all candidates; see [the earlier analysis](WORKPLACE_AUTONOMOUS_EVALUATION.md).

Agent elapsed excludes environment initialization and evaluator execution; input and output usage excludes simulator, evaluator and host setup calls. Configured execution is not evidence of autonomous planning. Full raw records and operational snapshots remain in ignored results and may contain sensitive data. A runtime completed state does not establish full semantic goal satisfaction.

In the attendance run, the authorized source file was downloaded and read successfully. The agent then proposed a combined plan with 34 steps, exceeding the existing 30-step plan limit; two validation attempts failed and the root ended blocked. The official score was 1/4. No completed final attendance artifact was independently verified. The 305.68-second agent duration exceeded the driver’s nominal 240-second resume window because a single `run_until_idle` call can continue past that window.
