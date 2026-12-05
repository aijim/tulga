# Post-fix autonomous attendance retest

The user requested a rerun after the CSV read-result correction. The source was frozen at `d2d56228ffb844b387347f4d09d94d4893dd268a`; the [manifest](../../benchmarks/manifests/post_csv_fix_attendance_20261205.json) fixes the official image, task, model, simulator settings, 18-call budget, 330-second soft deadline, prompt guard and reservation limits. Historical runs and the [diagnosis](ATTENDANCE_PARSING_DIAGNOSIS_20261205.md) remain unchanged. The H result below is from the earlier same-image evaluation and was not rerun; code and sampled conversations differ across runs.

| Condition | Official score | Runtime | Requested workbook | Independently checked intermediate results |
| --- | ---: | --- | --- | --- |
| H, earlier | 1/4 | completed | present | 18 department metrics matched prior independent calculation |
| R, corrected candidate | 1/4 | blocked after 18 calls | absent | none |
| P, corrected candidate | 1/4 | blocked after 12 calls | absent | 170 source rows and all four aggregates for 17 employees matched the recorded source |

The official scores remain unchanged; the pinned evaluator's known filename and header discrepancies are described in the [workplace regression report](WORKPLACE_REGRESSION_EVALUATION.md). Neither corrected-candidate run completed the user goal. The independent procedural check does not verify department membership, department averages or a final workbook.

## Reactive execution

R acquired replies and the attendance source, then invoked `parse_csv_table` with the visible file binding. Its inference 8 supplied schema keys matching the **raw** CSV headers, including leading spaces. The parser trims input header whitespace but does not trim schema keys, and rejected the invocation with `CSV columns do not match schema` (timeline event 41). Independent comparison confirms the proposed schema matches the raw header set but not the parser-normalized header set; trimming both produces a match. The contract asks for exact headers without explaining that normalization. This is an observed contract/normalization mismatch; no conclusion about the model's general reasoning ability follows.

R proposed the same failed action again in nine later decisions; no second parser execution occurred and the action guard rejected the repeats. It exhausted 18 model calls with no grouped calculation or workbook. The first consequential failure was schema validation, not the earlier `bounded CSV text required` error. The model-facing contract and runtime behavior were frozen during this batch.

## Procedural execution

P successfully parsed all 170 attendance records from the live `read_file` binding, demonstrating that the corrected data shape was used in this run. It executed two successful `process_table` operations: a derived per-record table followed by grouped aggregation into 17 employee rows. An independent calculation from the recorded source verified each employee's total work minutes, recorded days, on-time departure count and late-arrival count, including the inclusive departure boundaries. The private check is `runs/hr-check-attendance-multiple-days-department-with-chat/P/independent_employee_aggregate_check.json` under the result root. No configured oracle plan was provided to the model.

The subsequent division action failed (timeline event 69). Inference 8 specified `scale` as approximately 1/60, apparently using it as a multiplier. The registered operation accepts a positive integer and computes numerator divided by denominator **and** scale; the corresponding exact operation for converting minutes to hours would use scale 60. The visible capability description named `scale` but did not explain that formula or integer restriction. The agent then failed during replanning and the runtime blocked with six inference calls remaining. Two earlier information-request steps also failed and later attempts collected replies. The partial progress supports the corrected data path's live feasibility, not overall task success or causal attribution of the remaining failure to any one component.

## Usage and evidence

| Condition | Agent calls | Input / cached / cache-write / output / reasoning | Agent estimate | Simulator calls / input / output | Duration |
| --- | ---: | --- | ---: | --- | ---: |
| R | 18 | 169,888 / 0 / 169,834 / 984 / 110 | $0.43453 | 3 / 2,348 / 153 | 63.89 s |
| P | 12 | 129,183 / 0 / 127,998 / 8,115 / 2,442 | $0.40351 | 6 / 5,054 / 331 | 138.93 s |

Costs use the previous experiment's local price assumptions and are estimates, not invoices. Simulator estimates at the experimental assumed rates are approximately $0.00118 and $0.00255, respectively; unknown charges remain possible. Agent-side conservative reservations including the $1 prior-usage allowance totaled $6.7144 at the end; the separate simulator/evaluator reservations totaled $0.0073. The combined reservation caps remain within the user's $12 authorization, but they are not account-wide billing guarantees. Both conditions' costs are for incomplete work.

Private trajectories, immutable inference records, official evaluator outputs and partial artifacts are retained under `results/post_csv_fix_attendance_20261205/`; they are excluded from version control. No provider, proxy or infrastructure guard was tripped. The next offline review should address header-normalization semantics, division contract clarity and repeated-recovery behavior, with any correction separately frozen and verified before another autonomous retest. These are findings from single runs, not evidence of a general architectural advantage.
