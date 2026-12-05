# Final regression and held-out pilot

This report covers the final attendance R/P regression and a single held-out retail H/R pair. It is not the complete ten-task matrix. The corrected runtime was frozen at `61f7e5971a3cd53395c44ac0c7f037dfeedf588d`; attendance used the [frozen attendance manifest](../../benchmarks/manifests/attendance_contract_retest_v2_20261205.json). The [ten-task selection](../../benchmarks/manifests/final_heldout_selection_20261205.json) was frozen before pilot inference. The [retail pilot manifest](../../benchmarks/manifests/final_heldout_pilot_20261205.json) identifies a separately frozen harness checkpoint `07e5502`: its only executable change from the runtime checkpoint was generalizing the experimental CLI beyond old retail task IDs. Production runtime, capability contracts and the official evaluator were not changed.

## Outcome and independent correctness

| Task and condition | Official result | Runtime or termination | Independent result |
| --- | ---: | --- | --- |
| Attendance H, earlier reference | 1/4 | completed | Requested workbook, six rows, headers and all 18 department metrics checked against the previously verified calculation |
| Attendance R, current | 1/4 | blocked after 18 calls | No requested workbook; final metrics and source preservation unverified |
| Attendance P, current | 1/4 | active at the soft deadline | No requested workbook; final metrics and source preservation unverified |
| Retail 7 H, held-out pilot | 1.0 | user stop | Exchange call had an executed, non-error tool response; independent goal and final-state correctness not established |
| Retail 7 R, held-out pilot | 1.0 | user stop | Exchange call had an executed, non-error tool response; independent goal and final-state correctness not established |

The attendance H record is historical and was not rerun; it used an earlier code checkpoint and separate simulated replies. The known official attendance evaluator filename/header discrepancies are preserved in [the previous report](WORKPLACE_REGRESSION_EVALUATION.md). The two retail official database checks each reported a match; that is evaluator evidence, not an independent database verification. Both retail conversations reached user-stop termination and produced non-error exchange tool responses. There was no independent verification that the exchange matched all user intent.

The selected five workplace and five retail tasks have no matching evaluation records in the specific local sources audited; prior exposure outside those sources remains unknown. The historical failure matrix missed later completed retail tasks 6 and 8; those were excluded using later raw records. The five workplace images' immutable registry manifest digests were obtained, but the images are not installed locally. The current pilot covered retail task 7 only; the other nine selected tasks were not run. The pilot's retail simulator and model settings were matched, while H uses native tool calling and R the TULGA JSON/reference interface. Different simulated conversations are an unavoidable confound.

## Failure and capability evidence

Attendance R and P both invoked `parse_csv_table` successfully: the prior file-result and raw-header mismatch did not recur in these two runs. Neither completed department aggregation, valid division or the requested workbook. R made nine distinct failed `process_table` attempts after parsing. Its first failure was `unsupported derived operation` (R timeline event 43); some derived rules omitted the required `function` field. P's first derived table operation failed with the same category (P event 45): planner inference 5 used `kind` in place of `function`. Subsequent plans tried additional alternate fields, encountered `invalid time difference`, and P remained active at the deadline. R's nine attempts had different argument signatures, so the new identical-repeat limit did not apply. This identifies actionable operation selection/contract-utilization failures, but one pair cannot establish whether wording or model reasoning caused them.

In retail task 7, H issued eight external tool calls and R six; both included one exchange and no tool-error flag. Both had six simulator calls. Neither selected `$ref` syntax, so the pilot supplies no new evidence about autonomous reference selection or reference hydration. P's attendance plans contained `$output` references, but proposed references alone do not establish grounding or successful data transfer. There was no independent final financial or artifact output for the two attendance agents.

## Usage and cost

| Run | Agent calls | Agent input / cached / cache-write / output / reasoning tokens | Agent estimate | Simulator calls / input / output |
| --- | ---: | --- | ---: | --- |
| Attendance R | 18 | 229,737 / 0 / 229,683 / 1,713 / 387 | $0.59145 | 3 / 2,340 / 137 |
| Attendance P | 15 | 173,420 / 0 / 172,805 / 27,940 / 9,049 | $0.71264 | 3 / 2,307 / 156 |
| Retail 7 H | 13 | 69,108 / 43,437 / unknown / 799 / 100 | $0.06368 benchmark-reported estimate | 6 / 4,650 / 230 |
| Retail 7 R | 12 | 124,928 / 0 / 124,892 / 857 / 37 | $0.32087 local-price estimate | 6 / 4,582 / 202 |

Attendance P made 11 planning and four semantic-interpretation calls. Simulator estimates were about $0.00116 and $0.00117 for attendance, and $0.00223 and $0.00216 as reported by the retail simulator for H/R. Agent estimates use the prior local price assumptions except the retail H figure, which is the benchmark/LiteLLM estimate; H's cache-write usage was unavailable. These are not invoices, and failed-request or other unknown charges cannot be assumed zero. A defensible aggregate comparison with the 1.5× target is unavailable: there is only one completed official held-out pair, independent goal correctness is unverified, and some usage categories and actual billing are missing. Attendance costs are for incomplete work and must not be treated as efficiency gains.

The pilot was predeclared for task 7 H/R only. The earlier $12 conservative reservation ceiling was retained, reallocating the separate agent/retail-simulator and workplace-simulator caps to $11 and $1 for the pilot. The shared agent/retail ledger ended at $10.1744 including the $1 earlier-usage allowance; the separate workplace simulator ledger was $0.0096. Reservations use assumed prices and are not an account-wide billing limit.

## Research questions and limitations

* **RQ1, accuracy:** The one retail pair achieved equal official scores. Attendance R/P did not complete the requested deliverable; the earlier H did. Sample size, incomplete work, simulator differences and evaluator issues prevent a general accuracy conclusion.
* **RQ2, reactive versus procedural:** Both attendance modes parsed the source and failed to produce the workbook, with different call and output-token profiles. One task cannot establish which mode is better for a class of work.
* **RQ3, information management:** CSV acquisition and binding use worked in these trajectories. No retail `$ref` was selected and no controlled ablation isolates shared information or purpose-specific contexts; effects remain unknown.
* **RQ4, operation contracts and recovery:** Recorded derivation proposals used the wrong rule field and later excess fields. The duplicate guard did not trigger because R changed arguments. These are concrete observed failures; it remains unproven whether contract revision alone would improve autonomous results.

An empirical article could accurately describe the observed operational and evaluator distinctions as a case study, but an architecture-superiority paper would require a larger independently verified held-out sample, repeated matched conditions, complete cost accounting and component-level controls. Do not tune the frozen runtime against the selected held-out tasks. The next step is to review this pilot, check remaining budget and image/tool availability, then predeclare any additional small batch before running it.

Private raw evidence is retained in `results/attendance_contract_retest_v2_20261205/` and `results/final_heldout_pilot_20261205/`; it is excluded from Git. For exact references see [the attendance analysis](FINAL_ATTENDANCE_REGRESSION_20261205.md), retail `7_history.json` and `7_full_history.json`, their `_inferences.json` files, and the corresponding frozen manifests. No further tasks were automatically launched.
