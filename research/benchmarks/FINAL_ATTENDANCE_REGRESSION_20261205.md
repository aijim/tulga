# Final attendance regression

Source was frozen at `61f7e5971a3cd53395c44ac0c7f037dfeedf588d` under the [manifest](../../benchmarks/manifests/attendance_contract_retest_v2_20261205.json). The original official task image, model settings, 18-call agent budget, 330-second soft deadline and metered simulator were retained. The configured oracle plan was not supplied to either autonomous agent. No architecture change was made during this batch. Forty-three relevant deterministic tests passed with Python network connections blocked before the run, and all 364 frozen Python file hashes matched.

| Condition | Official score | Runtime | Requested workbook | Independent correctness |
| --- | ---: | --- | --- | --- |
| H, earlier same-image run | 1/4 | completed | present | All 18 metrics, six rows, requested headers and filename checked against the prior source calculation |
| R, final candidate | 1/4 | blocked; 18 calls used | absent | final metrics unavailable |
| P, final candidate | 1/4 | active when soft deadline elapsed | absent | final metrics unavailable |

H is a historical reference, not a newly repeated matched run; source checkpoints and simulated conversations differ. The official 1/4 scores remain unchanged. The pinned attendance evaluator has known filename/header differences from the task instruction, documented in [the earlier regression](WORKPLACE_REGRESSION_EVALUATION.md). No scoring semantics were changed.

Both R and P successfully used `parse_csv_table`, so the formerly observed raw-header schema failure did not recur in these runs. Neither reached a successful department aggregation, valid division, or workbook creation; source preservation and 18 final values cannot be verified for them. This is not evidence that those stages are generally impossible, or that the corrections caused improvement in accuracy.

## First consequential failures

R completed its CSV parse, then issued nine `process_table` attempts with nine distinct argument signatures. The first failed at event 43 with `unsupported derived operation`: the proposed derived rules used fields other than the required `function`. Later variants also failed with `invalid time difference`. Because the decisions were distinct, the newly added identical-repeat limit did not apply; the existing 18-call budget ended the run. The available model prompt included the action contract, but the trace does not establish why the model chose different field names.

P completed two CSV parse actions, then its first `process_table` derivation failed at event 45 with `unsupported derived operation`. In planner inference 5 the derived rules used `kind` instead of the required `function`. Subsequent proposals included additional alternate field names and failed validation; the plan had ten fragments and a maximum of 14 active steps. P remained active at the deadline after 15 model calls. Proposed plans contained `$output` references, but proposed reference counts do not establish correct execution or semantic grounding. Neither run selected `$ref` syntax. These are observed argument and plan-validation failures, not a controlled demonstration that shared information caused them.

## Usage

| Condition | Agent calls | Input / cached / cache-write / output / reasoning | Agent estimate | Simulator calls / input / output | Elapsed |
| --- | ---: | --- | ---: | --- | ---: |
| R | 18 | 229,737 / 0 / 229,683 / 1,713 / 387 | $0.59145 | 3 / 2,340 / 137 | 72.27 s |
| P | 15 | 173,420 / 0 / 172,805 / 27,940 / 9,049 | $0.71264 | 3 / 2,307 / 156 | 345.41 s |

P made 11 planning and four semantic-interpretation calls; R made 18 action-decision calls. Cost figures are estimates under the prior local pricing assumptions, not invoices. Simulator estimates were approximately $0.00116 and $0.00117, respectively; failed-request or otherwise unknown charges cannot be assumed zero. Both agent estimates are for incomplete work, so no efficiency advantage is inferred. P's elapsed time exceeded the soft deadline because in-flight work can finish after it.

The private runtime snapshots, inference records, official outputs and simulator records are under `results/attendance_contract_retest_v2_20261205/`; the relevant traces are R timeline events 43–59 and P events 45–59, with decision/planning calls in their respective `inferences.json`. Raw observations and operational data remain outside the published repository. There were no recorded provider, budget or proxy guard failures in this batch.

## Implications

The specific CSV representation and whitespace failures did not recur, while both agents still failed to specify the next deterministic operation. This single regression does not establish an accuracy improvement. A subsequent held-out pilot should use the existing frozen runtime without task-specific tuning, with missing capabilities, model decisions, simulator differences and evaluator limitations reported separately. The [held-out selection](../../benchmarks/manifests/final_heldout_selection_20261205.json) records ten predeclared tasks and exposure uncertainty.
