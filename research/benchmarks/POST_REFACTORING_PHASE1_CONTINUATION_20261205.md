# Post-refactoring Phase 1 continuation

The user authorized a $12 budget. The original Phase 1 was stopped at its reservation guard; its H workbook result and interrupted R result are preserved in the [original report](POST_REFACTORING_BENCHMARK_EVALUATION.md). The continuation used the separately frozen source `2691adb0cf93464513d867901cf31b51d6535698` and [manifest](../../benchmarks/manifests/post_refactoring_phase1_continuation_20261205.json). Changes since the original frozen source `e2a9eb6` affect only experiment recording and guardrails, not runtime, adapters, actions or agent code. The continued R run started from a fresh environment. No Phase 2 or held-out tasks were launched.

The shared conservative reservation cap was $12, with $1 reserved for previous smoke usage and uncertainty. For successful calls with validated provider usage, the guard released the unused worst-case reservation after durably recording the response. Failed or unaccounted calls retained their full reservations. At completion the ledger showed $2.55280, including the $1 allowance; this is a conservative reservation using assumed rates, **not actual billing**. Uncaptured or unexpected charges cannot be ruled out. Seventy-one selected deterministic tests passed with network connections blocked before the continuation.

## Results

| Task | Condition | Official | Runtime / termination | Agent calls | Input / cached / cache-write / output / reasoning | Agent cost estimate |
| --- | --- | --- | --- | ---: | --- | ---: |
| Workbook | H | 4/6 | completed | 13 | 63,389 / 0 / 63,350 / 1,411 / 490 | $0.17256 |
| Workbook | R | 4/6 | completed | 13 | 89,817 / 2,221 / 87,557 / 1,133 / 238 | $0.23052 |
| Workbook | P | 4/6 | completed | 7 | 40,562 / 0 / 40,541 / 3,526 / 989 | $0.13665 |
| Retail 0 | H | 1.0 | user stop | 9 | 44,872 / 25,963 / unknown / 669 / 26 | unknown on matched basis |
| Retail 0 | R | 1.0 | user stop | 11 | 115,804 / 0 / 115,771 / 880 / 45 | approximately $0.2982 |

Workbook estimates and the retail R estimate apply the prior workplace experiment's local per-token pricing assumptions, including cache-write categories. They are not invoices. Retail H's native interface has missing cache-write information, so a comparable cost is unknown; its benchmark/LiteLLM reported cost was $0.04710, calculated using that interface's own pricing assumptions. Retail simulator recorded five calls for H (3,874 input, 227 output) and six for R (5,007 input, 308 output), with benchmark-reported estimates of $0.00191 and $0.00219 respectively; those are not invoices. These costs are additional to agent estimates. Provider cache-write information was unavailable for the retail simulator. No matched inference-cost ratio or general 1.5× conclusion is supported.

Workplace H took 53.8 seconds, R 40.0 and P 59.6; retail H took 31.4 seconds and R 38.4. Timings are single-run observations. The workbook P calls were all recorded as procedural planning; no separate semantic-interpretation calls were recorded. The two retail conditions made the same five external tool calls by name: user lookup, order details, two product-detail calls and an exchange. Their simulator conversations and interfaces differed. R recorded five successful delegation events with zero selected binding references. Therefore this run does not validate autonomous reference selection or reference-based hydration.

## Independent workbook checks

The requested output existed in all three completed workplace runs. Openpyxl checks compared captured source and output files; they cover selected workbook properties and do not prove full Excel-feature preservation.

| Check | H | R | P |
| --- | --- | --- | --- |
| 24 marked cells set to zero | yes | yes | yes |
| Original source bytes unchanged | yes | yes | yes |
| Sheet names retained | yes | yes | yes |
| Existing formulas changed | 0 | 1, B90 | 0 |
| Original-cell style changes | 0 | 0 | 0 |
| Second question B91 retained | yes | yes | **no** |
| First answer B24 | 2809 | 2809 | 2809 |
| Second answer B92 | empty | empty | empty |

The deliverables were therefore incomplete in all three conditions, despite equal official 4/6 scores. R changed an existing formula, and P changed the question cell; the checks establish the changes but do not establish why the models chose those cells. First consequential output errors include the missing B92 answer and, where applicable, the changed content. H recovered from an initial source-path 404 by discovering the actual folder. R selected `modify_workbook` after file discovery and inspection; P also selected it through its generated procedure. Neither independently verified output establishes a complete user-goal success. No architecture-wide causal claim follows from one task and one run per mode.

Both retail official database evaluations returned 1.0 and both runs executed an exchange. Independent post-run validation of the resulting database beyond the official evaluator has not been performed, so independent substantive correctness remains unverified. Exact reference selection was not exercised.

## Evidence and limitations

Private raw files remain outside version control under `results/post_refactoring_phase1_continuation_20261205/`: workbook `runs/.../{R,P}/trajectory.json`, `inferences.json`, `official_evaluation.json`, and `independent_workbook_check.json`; retail `retail/0_{history,full_history}.json` and matching `_inferences.json`; and `budget_ledger.json`. The earlier H evidence remains under `results/post_refactoring_phase1_20261205/`. These records can contain sensitive operational information and must not be published unreviewed.

This smoke verifies compatibility with the real model for these paths, not a general accuracy advantage. Interfaces differ: the retail history baseline uses native tool calls while R uses the TULGA JSON/reference adapter; procedural workplace execution additionally exposes skills. There was one run per condition, and different conversations can influence outcomes. The original interrupted R remains a separately preserved infrastructure-stopped observation. The next proposed stage is attendance and spreadsheet questions under H/R/P, with a newly frozen, reviewed budget and unchanged runtime; this report does not authorize or include those runs.
