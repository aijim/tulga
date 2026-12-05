# Post-refactoring benchmark smoke: interrupted by reservation guard

Date: 2026-12-05. This is a partial Phase 1 smoke, not a matched evaluation or evidence of relative accuracy. The executable source is frozen at `e2a9eb624d14f6cb4c0ef5ecf479d7e9501002a2`; the earlier local decision study was checkpointed at `3bedd0f`, preserving `33220d1`. The frozen [manifest](../../benchmarks/manifests/post_refactoring_phase1_20261205.json) records the image digest, task, model, settings, source hashes, conditions and stopping rules. Private records and the frozen source are under `results/post_refactoring_phase1_20261205/` and are not published. Historical results are unchanged.

## Readiness and safeguards

Interactive-shell credentials authenticated successfully and one minimal inference succeeded (9 input, 5 output tokens). Seventy selected deterministic tests passed with socket connections blocked. The earlier invocation with a nonexistent test module failed at test discovery; the corrected suite passed. The frozen workbook image exists locally. Static inspection found no NPC scenario and no direct model-assisted evaluator references for this image; indirect calls and charges have not been independently ruled out. API access was verified, but full independent accounting of every possible benchmark service call is unavailable.

Experimental recording now writes sanitized inference snapshots atomically before and after calls; a deterministic interruption test verifies the previous complete snapshot survives a failed replacement. The history runner checkpoints its partial action history, while reactive execution retains the runtime snapshot on reservation rejection. The prompt cap is 1,000,000 UTF-8 bytes, the conservative reservation cap is $5 per workplace run and $20 across the batch, and the output cap is 16,384 tokens per workplace call. Reservations use byte-based worst-case input and maximum output, are not refunded, and are not billed cost or an account-wide hard limit. Failed-request charges remain unknown. The selected workbook setup contains no NPC scenario; no retail simulator was started.

## Initial results

| Condition | Official score | Runtime | Completed calls | Input / cached / cache-write / output / reasoning tokens | Duration | Agent cost estimate |
| --- | --- | --- | ---: | --- | ---: | ---: |
| H | 4/6 | completed | 13 | 63,389 / 0 / 63,350 / 1,411 / 490 | 53.79 s | $0.17256 |
| R | 0/6 on interrupted partial state | stopped by reservation guard; task remained active | 12 | 83,700 / 0 / 83,664 / 637 / 183 | 42.09 s | $0.21560 |
| P | not run | not run | — | — | — | — |
| Retail 0 H / R | not run | not run | — | — | — | — |

The official evaluator was run on the partial R state and recorded 0/6. This is preserved as the official outcome for that interrupted execution, **not** a full-run measurement of R. No output workbook existed at interruption. The R task still had active status; a budget-stopped experiment is distinct from an agent completion or definitive task failure.

Cost estimates use the same experiment-local pricing assumptions as the [previous comparison](WORKPLACE_EXECUTION_MODE_COMPARISON_20261205.md): per-call input, cache-write, cached input and output rates from `experiments/workplace_modes_analysis.py`. They are estimates rather than invoices, and exclude possible unknown charges. The 1.5× target cannot be assessed: the conditions performed different amounts of work, one did not complete, and full costs are unknown. Preflight is additional expenditure.

## Independent workbook verification

For H, the requested output was present. Independent openpyxl inspection found all 24 marked missing cells set to zero, unchanged source bytes, preserved sheet names, no changed existing formulas and no changed original-cell styles. The first answer cell B24 contained 2809; the second required answer cell B92 was empty, so the requested deliverable was incomplete. These checks do not guarantee fidelity of all Excel features. The verification result is saved privately as `runs/ds-fix-table-values-and-missing-answers/H/independent_workbook_check.json`. Runtime `H/trajectory.json`, `H/inferences.json`, `H/runner.json` and `H/official_evaluation.json` support the reported result. For R the corresponding files and snapshot preserve its incomplete evidence; there is no artifact to verify.

H initially attempted the instruction's source folder and received a pre-write 404; it then discovered the available folder, downloaded the file, inspected it and used `modify_workbook`. The first identified consequential output error is that the second requested answer was not written into B92. The visible evidence does not establish why the model selected the wrong cell. The reactive run completed nine actions and recorded two action failures before the guard stopped further inference; no claim about its eventual answer is justified. Reference selection and exact hydration were not established in these partial runs.

For historical context only, the prior workplace comparison recorded H/R/P workbook scores of 4/6, 4/6 and 6/6, with a verified complete procedural workbook. Those runs used an earlier implementation and cannot be treated as a matched current P result.

## Why the batch stopped

The guard rejected the next R reservation after $4.7756 had already been conservatively reserved for that run. The estimate over-reserves each request using its UTF-8 byte length and a 16,384-token maximum output; actual recorded R agent usage corresponds to an estimated $0.21560 under the previous price assumptions. The guard did exactly what the predeclared stop rule required, but the generous per-call maximum and nonrefundable worst-case reservations make the $5 run limit restrictive for this smoke. This is an experimental safeguard issue; it does not establish that account credits were exhausted. The runner stopped before the next model request, saved the partial runtime and official evaluation, and did not start P or the retail comparisons.

No runtime or controller change was made after the source freeze. Before resuming, review a separately frozen experiment protocol with a less wasteful reservation policy or higher explicit reservation ceiling, while retaining per-request caps, a hard stop on rejection and durable partial evidence. Do not treat a larger reservation as an estimate of actual spending. Review the simulator and evaluator recording coverage before running tasks that use them. Only after a complete Phase 1 review should later task batches be considered.

Continuation: the [subsequent Phase 1 report](POST_REFACTORING_PHASE1_CONTINUATION_20261205.md) records the restarted R run and remaining P and retail smoke conditions.
