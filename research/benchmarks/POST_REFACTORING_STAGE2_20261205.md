# Targeted workplace regression: interrupted on initialization

The stage was frozen at source `700cf353e43a70dbf756a5b46fef8b73c4067457` in the [manifest](../../benchmarks/manifests/post_refactoring_stage2_20261205.json). The maintained runtime remains the Phase 1 continuation runtime; changes add experimental metering for NPC and evaluator inference. The plan was attendance H/R/P followed by spreadsheet questions H/R/P if no infrastructure, recording or budget failure occurred. The batch stopped after reactive attendance failed initialization. No procedural attendance or spreadsheet-question runs were started.

## Workbook decision diagnosis

The recorded question, its 98.8% source value and a cell-range response were visible in each agent's decisive edit prompt, but the literal coordinate B92 was not. The row location could potentially be derived from the returned range and row ordering; this is not evidence that the information was completely unavailable. The official task did not provide an explicit B92 coordinate. Each agent chose a different nearby cell for the second answer:

| Mode | Recorded decisive inference | Inspected range visible in prompt | Chosen cell | Observed consequence |
| --- | ---: | --- | --- | --- |
| H | 11 | A79:L105 | B93 | B92 remained empty |
| R | 11 | A66:D110 | B90 | Existing formula at B90 changed; B92 remained empty |
| P | 6 | A39:F204 | B91 | Question at B91 changed; B92 remained empty |

Inference IDs are zero-based within the private `inferences.json` files referenced in the [Phase 1 continuation report](POST_REFACTORING_PHASE1_CONTINUATION_20261205.md). The values and range were visible, but direct coordinates were not; this is consistent with a row-grounding or counting problem. The traces do not establish whether response representation, model reasoning or another factor caused it. A capability-interface improvement such as including explicit row coordinates is a hypothesis, not a tested fix. No planner or runtime changes were made to optimize this task.

## Attendance results

| Mode | Official | Runtime | Independent verification |
| --- | --- | --- | --- |
| H | 1/4 | completed | Requested workbook present; six rows, requested headers and all 18 metrics matched the prior independent reference |
| R | unscored | initialization failed | No agent inference or task execution |
| P | not run | batch stopped | not available |

For H, the 170-row source acquired in its trace exactly matches the previously independently checked source. All six prior department rosters' names co-occurred with their department in recorded replies; this check does not establish full semantic equivalence of all replies. The output contained six rows, the exact requested four headers and requested filename. All 18 numeric cells matched the prior independent calculation, which used the inclusive 17:30–18:00 departure interval and arrival after 09:00 as late. The private check is `results/post_refactoring_stage2_20261205/runs/hr-check-attendance-multiple-days-department-with-chat/H/independent_attendance_check.json`. The official 1/4 is preserved. The pinned evaluator has known filename/header differences from the task instruction, as documented in [the earlier regression](WORKPLACE_REGRESSION_EVALUATION.md); no scoring rules were changed.

H made 13 agent calls (69,801 input, 0 cached, 69,762 cache-write, 4,412 output and 3,602 reasoning tokens) over 98.65 seconds. The agent-cost estimate under the previous local pricing assumptions is approximately $0.2186. Three recorded simulator/evaluator calls used 2,322 input and 146 output tokens, with a conservative ledger settlement of approximately $0.00116. These are estimated charges, not billing; unknown charges cannot be ruled out. H made three information requests and produced the workbook using spreadsheet-writing actions; it did not exercise an autonomous grouped-table procedure. It was a history baseline, not evidence of TULGA procedural performance.

## Initialization failure and preservation

The official environment's RocketChat reset endpoint on port 2999 was unreachable while initializing R. Its runner returned initialization code 7, and no agent inference record exists. Inspection found the `ochs4-tac-controller` container had exited with code 137 and `OOMKilled=true`. The stopped controller was restarted, and the local endpoint subsequently responded. This does not explain the underlying memory pressure or establish that another run would be stable. The frozen stop rule precluded silently retrying after the initialization failure; the failed record remains under `results/post_refactoring_stage2_20261205/runs/hr-check-attendance-multiple-days-department-with-chat/R/runner.json` and `initialize.log`.

At the stop, the agent reservation ledger contained approximately $2.968 including the $1 allowance for previous usage and uncertainty, and the separate simulator/evaluator ledger contained approximately $0.00116. The split caps of $10 and $2 keep assumed reservations within the authorized $12, but are not account-wide billing guarantees.

The benchmark's NPC and evaluator processes were routed through a loopback-only experimental proxy, which records sanitized requests and responses, applies a 1,024-token output cap and reserves simulator/evaluator usage independently. The cap applies equally to all planned conditions but differs from historical workplace runs. Nineteen selected offline deterministic tests passed after the proxy change; a separate local mock-upstream check verified bounded forwarding, durable response capture and ledger settlement. Raw task observations, prompts and snapshots remain private under `results/` and were not committed.

## Next step

Review the controller's memory pressure and verify service readiness before a separately frozen retry. Resume with a fresh R attendance attempt, preserving this initialization failure, followed by P if the stop conditions remain clear. Proceed to spreadsheet questions only after the attendance comparison is intact. Do not treat H's verified configured output as autonomous procedural success or draw architecture comparisons without the missing matched conditions.

The [subsequent retry](POST_REFACTORING_ATTENDANCE_RETRY_20261205.md) preserves separate R/P outcomes after controller restoration.
