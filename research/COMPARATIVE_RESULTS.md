# Offline comparative results

This report preserves official outcomes; a full official score is not equivalent to substantive correctness or runtime completion. [paired_outcomes.csv](paired_outcomes.csv) indexes 60 explicitly matched pairs across selected studies. It is **not an exhaustive enumeration** of all historical pairings: many runs have incomparable versions or incomplete provenance, and the history/bindings and earlier workplace studies below are summarized from frozen reports. The CSV classifies both partial scores as “both partially succeeded”; otherwise two non-full scores count as “both failed to achieve full official success.” Missing results and continuous ToolSandbox similarity have no assumed success threshold. Two tasks with setup failures are explicitly unavailable. Conclusions are descriptive, not causal estimates.

## Predeclared workplace held-out set

Within `results/workplace_heldout_v1/`, 13 scored pairs and two initialization-failed pairs were recorded with source `2af4fc0`. Among 13 scored pairs: one was full/full; two were TULGA full/history non-full; three were partial/partial; seven had at least one zero and neither received full credit. The full/full case also had an independent artifact fidelity concern. One TULGA full score is a known evaluator false-positive risk, described below. Two Plane startup failures were not agent failures. [Original evaluation](benchmarks/WORKPLACE_HELDOUT_EVALUATION.md); [trace-level review](benchmarks/HELDOUT_FAILURE_ANALYSIS.md).

| Metric | History | TULGA skills | Scope |
|---|---:|---:|---|
| Official full success | 1/13 | 3/13 | Includes survey official pass without completed answer |
| Runtime completed | 10/13 | 8/13 | Not goal correctness |
| Input tokens | 1,657,378 | 1,184,134 | Provider-recorded, all scored tasks |
| Output tokens | 14,292 | 56,854 | Provider-recorded, all scored tasks |
| Model calls | 136 | 111 | Unfinished work differs |
| Input excluding income task | 384,229 | 434,957 | Not equivalent completed work |
| Input on seven mutually completed tasks | 199,390 | 199,418 | Completion alone does not establish equivalent correctness |

The income task dominated aggregate tokens. Its 1/6 versus 6/6 outcome, eight-source text/table-proximity reconciliation and recomputation of all 16 percentage changes are substantive supporting evidence, although source fiscal semantics and interaction differences remain. On the survey, the skill condition received 3/3 because an unanswered question contained the checked names; the agent remained active and did not provide the requested completed tally. The official score stays 3/3, but substantive success is not demonstrated. Neither outcome establishes the causal contribution of an individual component.

## Other controlled and semi-controlled comparisons

| Study | Observed result | Comparability and limitations |
|---|---|---|
| τ² broad retail A0 vs A1.1 | 15/20 vs 12/20 official rewards; 11 both succeed, 4 both fail, 4 history-only and 1 TULGA-only | [Frozen report](benchmarks/BROAD_RETAIL_REPORT.md), `results/broad_retail/A{0,1}_{task}.json`. Same study/model; interfaces and decisions differ. Task 21 benefits TULGA, while 15, 76, 92, 93 favor baseline; no single cause established across them. |
| τ² five-task, three-model matched matrix | mini 1/5 vs 1/5, Sol 4/5 vs 5/5, Astra 5/5 vs 5/5 | `results/frozen_matrix_matched/`; compare within model. Different versions, rendering, and usage prevent pooling with broad retail. |
| τ² v0.1 six-task pilot | B1 6/6 vs T1 4/6 | Two T1 retail bounded-view failures; later accessible binding retest succeeds in both, with complete values inline and no voluntary inspection. Different adapter and run, so fix validation is not causal proof. [Cross-benchmark](benchmarks/CROSS_BENCHMARK_EVALUATION.md), [selective access](context/SELECTIVE_INFORMATION_ACCESS.md). |
| Workplace W0/W1/W2 | 13/23, 13/23, 15/23; 774,596, 1,854,914, 1,074,172 input tokens | W2 has additional workbook-inspection capabilities; not an isolated projection ablation. [Context audit](context/WORKPLACE_CONTEXT_AUDIT.md). |
| Workplace capability matched W0+/W2+ | Both 16/23 and 3/5 full; 841,808 vs 1,177,766 input tokens | One run per task/condition. Repeated decisions and prompt sizes differ; does not establish a general overhead rate. [Comparison](benchmarks/WORKPLACE_PLUS_COMPARISON.md). |
| HR feedback, four conditions | All 5/5; history 7 calls / 12,787 input, reactive unified 16 / 56,747, configured skill 4 / 863, autonomous skill 6 / 5,540 | Include setup and host orchestration when comparing. Configured skill is not autonomous; a single task cannot prove general efficiency. [Autonomous evaluation](benchmarks/WORKPLACE_AUTONOMOUS_EVALUATION.md). |
| AppWorld `b119b1f_1` | Full 6/6; compact, compact plus contracts, directory and semantic each 5/6 | Same five non-answer checks passed. Missing generic completion submission explains failed checkpoint; only full condition invoked it. Directory spent 10/20 decisions on discovery. Alternative runs were chosen after observing the full success. [Checkpoint diagnosis](benchmarks/APPWORLD_CHECKPOINT_DIAGNOSIS.md). |
| AppWorld `50e1ac9_1`, `_2` | Pilot baseline and TULGA reactive/procedural did not pass | Setup retries, tool representation and context differ; 8-call directory agents made no world actions. At 20 calls, directory and semantic conditions averaged seven world actions and still failed both. [Information access](benchmarks/INFORMATION_ACCESS_EVALUATION.md). |
| ToolSandbox same-model bridge | `cellular_off`: 0.98075 vs 0.96416; `get_cellular`: 0.96416 vs 0.96416 | Official similarity is continuous. The Responses bridge differs from the original legacy official interface; no binary threshold or strict equivalence assumed. [Cross-benchmark](benchmarks/CROSS_BENCHMARK_EVALUATION.md). |

## Reference and history studies

Official τ² tasks 0, 1 and 10 show 21/21 selected reference values exactly hydrated across 13 tool calls, as independently replayed. Reference-oriented task 0 nevertheless got reward 0 after maximum steps; task 1 and 10 got 1. Full, compact and reference-oriented presentations change the visible history and choices; successful hydration is not equivalent to task success or a matched efficiency advantage. The compact optional condition never chose a reference in these three runs and often made additional inspections. See `results/cross_benchmark/tau2_binding_{task}_{condition}.json` and [information access](benchmarks/INFORMATION_ACCESS_EVALUATION.md).

A five-case synthetic context-lifecycle probe gave full history 4/5 correct, explicit state alone 1/5, state plus retrieval 5/5, automatically generated summaries 1/5, and hand-built ideal summaries 4/5. Retrieval and summary generation use extra calls. State-only cases intentionally withheld four facts, and literal fact presence in summaries is weaker than semantic sufficiency. These are toy diagnostic outcomes, not official task performance or evidence that the model can automatically produce ideal summaries. The 50 KB synthetic inspection trial similarly supports feasibility of a query-based solution, not a universal saving.

A local authorized RocketChat self-message transfer independently verified the selected binding's transmitted value, including restoration across processes, but the overall run subsequently blocked on provider quota. It is not an official task pass or proof of exactly-once delivery. See [targeted validation status](benchmarks/TARGETED_OFFICIAL_VALIDATION_STATUS.md).

## Costs and representation overhead

Provider-recorded input/output tokens above are not dollar costs; actual spend, user simulator and evaluator expenses are frequently unavailable. In the AppWorld full-catalog `b119b1f_1` run, 14 calls used 1,251,481 input tokens; four alternatives consumed 95,494–414,783 but failed the final submission checkpoint. Semantic retrieval additionally consumed 6,962 embedding tokens in three embedding calls. These are not equivalent-success cost savings. A separate `cl100k_base` estimate attributes about 702,784 tokens across eight full-catalog prompts to action schemas; this local estimate and provider usage use different counting methods and must not be subtracted as exact accounting. See [AppWorld audit](context/SELECTIVE_INFORMATION_ACCESS.md) and [information access](benchmarks/INFORMATION_ACCESS_EVALUATION.md).

Early A3 τ² work recorded 176 calls (59 task creation, 63 action selection, 54 completion) and 54 completed frames, of which 41 contained one native action and 13 none. This is direct evidence of lifecycle-call overhead for that configuration, not of overhead in every later system. Binding and service/browser values dominated earlier workplace context estimates; artifact views mitigated repetition but can omit necessary evidence and create retrieval costs. No complete purpose-level decomposition exists for every raw call; [action_timeline.csv](action_timeline.csv) is an index to the available per-call usage, not proof of per-component attribution.

### Measured prompt components and decision purposes

The W1 workplace audit tokenized all 93 saved prompts locally with `o200k_base`; the whole-prompt estimate was 1,859,106 versus 1,854,914 provider-reported input tokens. Independently tokenized fields below are approximate and non-additive. Repeated appearance is not automatically unnecessary; some history or values may be required for correctness. The current report does not have measured purpose labels for every one of the 693 indexed records.

| W1 prompt component | Estimated tokens across 93 invocations | Evidence |
|---|---:|---|
| Service response values | 917,616 | [W1 audit](context/WORKPLACE_CONTEXT_AUDIT.md), `results/workplace_context_audit/invocations.csv` |
| Browser result values | 326,801 | Same |
| Local conversation / action history | 205,492 | Same; includes both valuable user content and some tool outcomes |
| Other task context / events | 170,113 | Same; includes about 162,561 estimated event-history tokens |
| Capability definitions | 130,851 | Same |
| Binding metadata | 37,609 | Same |
| Instructions / user interactions / root goal / policy | 23,157 / 19,235 / 11,652 / 5,022 | Same; the instruction is a JSON prompt field, not a separate billable system charge |
| Extracted document text / file results, archive index and contract | 4,211 / 1,547 | Same; not all document information is necessarily captured in these categories |

One 37,444-token listing appeared in 13 drink-survey prompts, about 487,000 repeated binding-value tokens; its relevance to every decision was not independently evaluated. A binary XLSX serialized through a text-oriented response consumed approximately 9,650 tokens yet did not make the workbook readable. Later offline W2 replay estimated 1,007,561 tokens on the same saved trajectories, but this 45.8% gross reduction excludes changed decisions, retrieval and misses. Live W2 costs include retrieval but changed capabilities, so neither figure establishes a causal component-only effect.

For frozen τ² Sol A1, the separate-tokenization estimate per call included native schemas 3,188, tool-message history 3,528, binding values 1,335, interaction history 1,713, policy 1,518, inherited goal/constraints 1,535, duplicate runtime action descriptions 1,331, binding metadata 198 and events 576 tokens. Goal and policy overlap and action descriptions repeat schemas; interaction history may contain unique constraints. Exact incremental billed shares are unavailable. A1.1 suppressed some duplicate policy/action descriptions and successful result history when an exact visible binding existed; on the same five development tasks its reported input was 475,308 versus 698,956 for A1, with 5/5 in separate stochastic runs. It did not demonstrate general safe history removal. See [context overhead](context/CONTEXT_OVERHEAD_ANALYSIS.md).

In AppWorld full-catalog prompts, action catalogs and detailed schemas dominate the estimated input; user instructions, tool history, binding metadata and output schema do not have a reliable complete provider-level decomposition in every run. Tool-result projections and plan/output schemas vary by controller. The observed held-out output increase is consistent with structured plans and recovery, but its exact attribution across planning, interpretation and recovery calls is **unknown** without further call-by-call annotation. Monetary costs are missing for many cross-benchmark conditions, so token totals are not silently converted to prices.
