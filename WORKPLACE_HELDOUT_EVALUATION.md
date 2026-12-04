# Held-out workplace comparison

Selection and frozen source are recorded in `results/workplace_heldout_v1/selection.json` and `source_commit.txt`. Each cell is one official-task run; missing results are retained. Model and NPC costs are separated: usage below counts agent calls only. Independent correctness checks are limited as described below.

| Task | Condition | Official | Runtime | Calls | Input | Output | Reasoning | Time s | External action starts | Completed frames | Recovery outcomes | Max active plan |
|---|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| admin-remove-pages-pdf | history | 0/3 | completed | 4 | 37687 | 426 | 215 | 20.89 | 3 | — | — | — |
| admin-remove-pages-pdf | skill | 0/3 | completed | 4 | 39477 | 1416 | 396 | 56.65 | 4 | 5 | 0 | 2 |
| admin-read-survey-and-summarise | history | 0/3 | completed | 8 | 16477 | 459 | 181 | 31.64 | 7 | — | — | — |
| admin-read-survey-and-summarise | skill | 3/3 | active | 12 | 78847 | 4903 | 1233 | 326.33 | 28 | 26 | 2 | 12 |
| admin-mass-forms-filling | history | 0/5 | completed | 7 | 18209 | 590 | 241 | 27.75 | 6 | — | — | — |
| admin-mass-forms-filling | skill | 0/5 | active | 9 | 40047 | 4843 | 1044 | 360.76 | 11 | 8 | 4 | 5 |
| ds-answer-spreadsheet-questions | history | 4/5 | completed | 7 | 17056 | 246 | 15 | 23.92 | 6 | — | — | — |
| ds-answer-spreadsheet-questions | skill | 3/5 | completed | 4 | 11195 | 1307 | 158 | 40.89 | 8 | 9 | 0 | 5 |
| ds-fix-table-values-and-missing-answers | history | 6/6 | completed | 12 | 54444 | 2752 | 232 | 110.48 | 9 | — | — | — |
| ds-fix-table-values-and-missing-answers | skill | 6/6 | completed | 10 | 51980 | 5633 | 966 | 158.23 | 12 | 12 | 1 | 4 |
| ds-janusgraph-exercise | history | 0/6 | completed | 5 | 14096 | 1808 | 664 | 53.43 | 3 | — | — | — |
| ds-janusgraph-exercise | skill | 0/6 | completed | 5 | 10995 | 3629 | 727 | 120.22 | 4 | 4 | 1 | 2 |
| finance-nonqualified-bill-ask-for-reimburse | history | 0/2 | completed | 11 | 30489 | 679 | 220 | 44.07 | 10 | — | — | — |
| finance-nonqualified-bill-ask-for-reimburse | skill | 0/2 | completed | 6 | 21854 | 2923 | 732 | 107.73 | 10 | 10 | 1 | 9 |
| finance-revenue-reconciliation | history | 0/4 | completed | 10 | 24131 | 385 | 50 | 29.14 | 8 | — | — | — |
| finance-revenue-reconciliation | skill | 0/4 | completed | 13 | 57946 | 5011 | 1162 | 155.13 | 20 | 19 | 3 | 6 |
| finance-create-10k-income-report | history | 1/6 | blocked | 18 | 1273149 | 792 | 89 | 55.18 | 18 | — | — | — |
| finance-create-10k-income-report | skill | 6/6 | completed | 12 | 749177 | 6472 | 741 | 181.55 | 21 | 30 | 0 | 28 |
| hr-resume-screening | history | 2/4 | completed | 8 | 16623 | 661 | 0 | 124.95 | 7 | — | — | — |
| hr-resume-screening | skill | 2/4 | active | 6 | 12429 | 2782 | 424 | 255.43 | 11 | 6 | 1 | 4 |
| hr-new-grad-job-description-3 | history | 2/5 | blocked | 18 | 80110 | 1531 | 188 | 100.17 | 14 | — | — | — |
| hr-new-grad-job-description-3 | skill | 2/5 | blocked | 18 | 57403 | 7340 | 1853 | 227.32 | 25 | 18 | 4 | 5 |
| hr-salary-analysis | history | 0/2 | completed | 10 | 21487 | 2723 | 1572 | 81.79 | 8 | — | — | — |
| hr-salary-analysis | skill | 0/2 | completed | 3 | 5971 | 4277 | 1472 | 100.31 | 7 | 11 | 1 | 6 |
| pm-plan-personnel-for-new-project | history | 1/7 | blocked | 18 | 53420 | 1240 | 317 | 90.69 | 15 | — | — | — |
| pm-plan-personnel-for-new-project | skill | 0/7 | blocked | 9 | 46813 | 6318 | 1136 | 236.92 | 18 | 17 | 2 | 6 |
| pm-update-gitlab-issue-from-plane-status | history | unavailable | setup_failed | — | — | — | — | — | — | — | — | — |
| pm-update-gitlab-issue-from-plane-status | skill | unavailable | setup_failed | — | — | — | — | — | — | — | — | — |
| pm-check-backlog-update-issues | history | unavailable | setup_failed | — | — | — | — | — | — | — | — | — |
| pm-check-backlog-update-issues | skill | unavailable | setup_failed | — | — | — | — | — | — | — | — | — |

Selection was stratified on public task-name prefixes, not on verified execution patterns. Missing or unsupported capabilities, setup failures and timeouts must not be silently dropped. The history condition executes requests sequentially; the skill condition has reusable skill contracts and asynchronous waits. Both use the same registered workplace service capabilities, but interfaces and host setup are not identical. History uses a single 330-second soft deadline; skills use 90 seconds in the first process and 240 after restart. Neither is a hard deadline. History action counts are high-level selections, whereas skill counts include nested service actions; they are not directly comparable. Completed frames include skill and collection-child frames and do not count every internal operation. Host initialization and authentication are required for each condition.

| Condition | Official full successes / scored | Runtime completed / observed | Input tokens | Output tokens | Calls |
|---|---:|---:|---:|---:|---:|
| history | 1/13 | 10/13 | 1,657,378 | 14,292 | 136 |
| skill | 3/13 | 8/13 | 1,184,134 | 56,854 | 111 |

Unreported provider usage and missing official scores are not assumed to be zero; totals are sums of recorded usage, and must not be treated as complete if records are missing.

| Condition | Mean input per recorded call | Mean input per runtime-completed task |
|---|---:|---:|
| history | 12,186.6 | 25,069.9 |
| skill | 10,667.9 | 118,574.4 |

Runtime completion does not establish official success or substantive correctness. Incomplete tasks are excluded only from the second column, and must not be interpreted as successful work.

For the 7 tasks where both runtimes reported completion, recorded input totals were 199,390 for history and 199,418 for skills. Only 1 of these pairs had full official success in both conditions. Runtime completion still does not establish semantic correctness.

| Condition | Recorded failure signals |
|---|---|
| history | external_execution: 4, invalid_decision_or_schema: 2 |
| skill | budget: 1, external_execution: 3, semantic_clarification: 8, timeout: 3 |

These are coarse, nonexclusive keyword signals from recorded errors, not adjudicated root causes; official failures without recorded errors need separate review.

## Limited independent checks

For the official 6/6 spreadsheet-cleaning task, both generated workbooks replaced all 24 source `x` markers with zero. Both wrote a sheet named `Sheet` whereas the input sheet was named `data`, and both replaced other source formulas with values. Answer correctness, formatting and whether those changes violate the intended deliverable were not fully assessed. The official scores remain 6/6.

For the official 6/6 skill-run income report, a separately opened CSV had the six requested column names and eight rows; all sixteen reported percentage changes matched independent decimal arithmetic from the values in that CSV. The underlying values were not independently reconciled to all eight 10-K source documents, and the final recommendation was not independently adjudicated.

The skill survey run received 3/3 officially but its root remained active when the deadline was reached, with no pending waits and recorded timeout and clarification errors. Official success does not establish semantic correctness or completed runtime execution. Other held-out task outcomes have not received independent substantive correctness review.

Two Plane-dependent tasks failed initialization for both architectures: the health endpoint returned HTTP 400 until the 180-second setup timeout. They have no official results and are not treated as scored failures. Several scored tasks reported missing files, tool errors or semantic clarification; error signals above are not a substitute for a complete per-task root-cause review. The 10-K input-token totals are unusually large and materially affect aggregate token sums.
