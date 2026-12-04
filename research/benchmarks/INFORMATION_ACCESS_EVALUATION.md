# Information access and context lifecycle evaluation

## Scope and preservation

TULGA v0.1 remains frozen at `c840ef5`. The prior pilot commits `3da2c83` and `152e0d8` are preserved; the previous binding/context diagnostics were committed separately as `d0aabcf`. The work below uses adapter-level experiments, the existing runtime, scoped bindings, artifact store and reactive controller. It does not introduce a new memory model or controller. The official evaluators were unchanged and their hidden criteria were not supplied to agents.

Results are small, single-run development diagnostics, not a held-out benchmark or proof of general superiority. Conditions, source hashes and task choices were recorded before each comparison in `benchmarks/manifests/`; the AppWorld alternatives were predeclared **after** observing the successful full-catalog baseline, introducing selection bias. Raw model and tool trajectories, including unsuccessful runs, are retained in ignored `results/cross_benchmark/`. Reported input/output/reasoning are provider usage. Agent monetary costs and simulator/evaluator costs were not captured. Runtime completion is recorded separately from official evaluation; simulator interactions and agent decisions can vary across conditions.

## Autonomous action-to-action transfer

A τ² adapter prototype allows a model to place `{"$ref":{"binding":"...","path":[...]}}` inside the existing JSON argument envelope. The adapter resolves values through the frozen scoped binding store and validates the fully hydrated values against the official action contract before delegating to the official orchestrator. This is an adapter-specific bridge: the original AppWorld and ToolSandbox JSON-string adapters do not automatically hydrate nested references. A deterministic test rejects an unrelated task's binding and verifies correct hydration after restoring an artifact-backed snapshot. Model runs below use authorized official τ² tools, not a task-specific transfer skill.

The `full_history` condition includes normal full result views; `compact_optional` replaces original result values with schema views and allows references; `reference_contract` uses the same bounded views plus explicit reference syntax and preference. Compact modes suppress earlier tool-result content in the conversation goal; this and the extra prompting/inspection options are part of the intervention, and may affect information availability across user turns. Each task has a 30-step official budget, not a guaranteed 30 agent decisions. Tasks 0 and 1 are regression cases; task 10 was absent from the current selection manifests, though earlier exposure outside those manifests cannot be ruled out.

| Retail task | Condition | Official reward | Agent calls | Input / output tokens | Successful inspection calls | References selected | Termination |
|---|---|---:|---:|---:|---:|---:|---|
| 0 | Full history | 1.0 | 10 | 86,892 / 675 | 0 | 0 | User stop |
| 0 | Compact, optional references | 1.0 | 22 | 212,397 / 1,320 | 9 | 0 | User stop |
| 0 | Reference-oriented contract | 0.0 | 25 | 260,349 / 2,029 | 10 | 11 | Max steps |
| 1 | Full history | 1.0 | 9 | 82,590 / 601 | 0 | 0 | User stop |
| 1 | Compact, optional references | 1.0 | 19 | 183,211 / 1,086 | 8 | 0 | User stop |
| 1 | Reference-oriented contract | 1.0 | 22 | 210,226 / 1,506 | 9 | 7 | User stop |
| 10 | Full history | 0.0 | 12 | 100,058 / 837 | 0 | 0 | User stop |
| 10 | Compact, optional references | 1.0 | 12 | 91,577 / 752 | 4 | 0 | User stop |
| 10 | Reference-oriented contract | 1.0 | 12 | 97,069 / 843 | 4 | 3 | User stop |

An independent replay, `experiments.verify_tau2_references`, resolved each selected path from its saved binding and compared the resulting arguments against official delegated tool calls: **21/21 selected reference values across 13 action calls matched exactly**, with no mismatches or unverifiable calls in these runs. No invalid-reference decisions were recorded in these traces. This verifies value hydration, not that every referenced field was semantically appropriate. Task 0's zero reward was attributed by the official result to premature max-step termination; it is not proof that its exchange arguments were semantically wrong. Task 1 and task 10 show successful model-selected reference use in official execution. User-simulator cost is excluded, no independent end-to-end correctness review was performed, and simulator trajectories differ.

A separate **synthetic local** transfer used the same reactive controller and tools in all three view conditions. It copied an exact 450-row, 27,473-byte dataset to a local file, using a model-selected `write_records_from_binding` in every condition. All three completed in three model calls and passed exact destination comparison. Full history used 52,440 / 79 input/output tokens; compact optional 1,920 / 72; reference-oriented 1,983 / 77. Elapsed times were 6.3, 5.6 and 5.4 seconds respectively. Separately reloaded snapshots retained the exact source artifact in all three conditions; this was object restoration in the same host process, not a cross-process live external-action test. Authorization isolation and malformed-reference behavior were checked deterministically. The source/destination were synthetic and local; the full-history run also chose a binding rather than regenerating data, so this measures context presentation, not a conventional-agent baseline.

## Autonomous bounded inspection

A four-condition **synthetic** 49,758-byte, 450-record fixture asked for one record's status. No required field or target record was encoded in the inspector; the task supplied the record ID. The full condition exposed the whole value; `bounded_none` had no inspector; `bounded_inspect` offered bounded field/row/search operations but not filter or aggregate; `bounded_query` additionally offered the existing deterministic query operations. Budget was six reactive decisions.

| Condition | Exact answer | Target evidence visible | Runtime | Calls | Input / output tokens | Successful inspection operations | Errors |
|---|---|---|---|---:|---:|---|---:|
| Full observation | Yes | Yes | Completed | 1 | 15,135 / 27 | None | 0 |
| Bounded, no inspection | No | No | Completed | 1 | 463 / 48 | None | 0 |
| Bounded, inspection only | No | No | Blocked | 6 | 4,684 / 691 | `rows` | 5 |
| Bounded, inspection plus query | Yes | Yes | Completed | 5 | 5,356 / 323 | `filter`, `rows`, `filter` | 1 |

The query run made one filter selection matching the target ID; an earlier invalid binding selection produced an error before recovery. The inspection-only run made invalid path, binding and search requests and did not expose the target. Evidence visibility was separately checked by locating a matching record in the actual captured prompts; an exact answer without visible supporting evidence is not sufficient to prove correct retrieval. This is one synthetic fixture, not evidence of general selection accuracy. The two earlier forced-bounded official retail regressions each called `inspect_binding` once and obtained reward 1.0, but both retrieved the complete 3,151-byte product rather than selecting a field.

Two additional predeclared official retail tasks, 10 and 11, were run under all four view/inspection conditions. All eight runs received reward 1.0, but their largest individual official tool outputs were only 1,376 and 1,452 bytes; no result was bounded at the 2,048-byte experimental threshold and no inspection call occurred. They therefore do **not** validate autonomous inspection or >16 KB access. To investigate task availability without using evaluator answers, the published GPT-4.1-mini τ² baseline traces were scanned for tool-output size: 3,643 retail results (maximum 3,370 bytes), 1,587 airline results (maximum 8,117), and 13,521 telecom results (maximum 1,901); none exceeded 16,000 bytes. This describes those saved trajectories, not every possible benchmark execution. The previously saved 101 KB workplace observation can be reconstructed deterministically in slices, as documented in `BINDING_CONTEXT_LIFECYCLE_EXPERIMENT.md`, but no autonomous official large-object trial has yet been completed.

## Completed-subtask context lifecycle

A predeclared synthetic probe used real completed runtime frames and authorized archived-history retrieval. Five cases covered fully exported state, a constraint only in history, an earlier authorization failure, an exact case identifier and a procedure hint. The five conditions were full history, state only, state with on-demand history retrieval, an automatically generated summary and an ideal hand-constructed summary. Summary generation is a separate model call; D4 has an extra decision call after retrieval. Consequently, the conditions have different call counts and the result is a controlled diagnostic rather than a matched end-to-end benchmark.

| Context policy | Correct / 5 | Abstained | Model calls, including summaries | Input / output tokens | History retrievals | Cases with required fact visible |
|---|---:|---:|---:|---:|---:|---:|
| Full history | 4 | 1 | 5 | 843 / 85 | 0 | 5 |
| Explicit state only | 1 | 4 | 5 | 398 / 49 | 0 | 1 |
| State with retrieval | 5 | 0 | 9 | 1,450 / 332 | 4 | 5 after retrieval |
| Automatically generated summary | 1 | 4 | 10 | 1,421 / 841 | 0 | 5 by literal-fact check |
| Ideal summary | 4 | 1 | 5 | 467 / 293 | 0 | 5 |

The state-only abstentions were appropriate where the fixture deliberately withheld required evidence. Full history also produced one abstention even though the fact was present. Automatic summaries contained the literal fixture facts, but the downstream model used them successfully only once; this simple literal-presence check does not establish semantic sufficiency. The ideal summary was manually constructed from the fixture and is an oracle, not an automatically achievable baseline. No official task success or practical context-efficiency conclusion follows from these 25 single synthetic decisions.

## AppWorld action representation

A full-catalog reactive baseline was first run on preselected dev task `b119b1f_1`, chosen using only visible instruction length and wording. The eight-call run failed. A separately predeclared 20-call full-catalog run then succeeded (6/6), creating a task on which to run the alternative action presentations. Alternatives were selected after seeing that baseline outcome, and this is one development task.

| Presentation, all at 20-call budget | Official success / checks | Runtime | Model calls | Input / output / reasoning | Official world actions | Discovery calls | Embedding calls / tokens |
|---|---|---|---:|---:|---:|---:|---:|
| Full contracts | True / 6 of 6 | Completed | 14 | 1,251,481 / 978 / 53 | 13 | 0 | 0 / 0 |
| Compact signatures | False / 5 of 6 | Completed | 13 | 414,262 / 1,312 / 0 | 12 | 0 | 0 / 0 |
| Compact plus on-demand contract | False / 5 of 6 | Completed | 13 | 414,783 / 1,329 / 15 | 12 | 0 | 0 / 0 |
| Semantic candidates plus contract retrieval | False / 5 of 6 | Completed | 19 | 95,494 / 1,470 / 46 | 11 | 7 | 3 / 6,962 |
| Hierarchical directory | False / 5 of 6 | Blocked | 20 | 118,273 / 1,296 / 0 | 10 | 10 | 0 / 0 |

Underlying authorized AppWorld APIs, full data views, model, benchmark and evaluator were matched; action presentation and access interfaces were the interventions. The semantic condition retrieved top-k **descriptions**, then contracts on demand and cached them within the run; it was not a direct top-k-full-contract condition and also paid embedding costs. The compact-with-contract run made no contract retrieval call. No model decision errors were recorded in these five runs. All four failed runs share the same evaluator requirement and the label `no_op_fail`; the underlying cause has not been independently established. Elapsed times were 46.4, 44.8, 44.4, 56.5 and 53.9 seconds respectively. The four lower-token runs did not match full official success, so token reduction cannot be interpreted as an efficiency gain for equivalent completed work. No independent end-to-end artifact validation or monetary cost is available.

## ToolSandbox, verification and limits

The prior two official ToolSandbox scenarios and same-model adapted baseline remain recorded in `CROSS_BENCHMARK_EVALUATION.md`. No new reference- or inspection-policy ToolSandbox score was generated: its current adapter also wraps native arguments in a JSON string and does not expose this τ²-specific hydration or scoped inspection bridge. A model-independent process-isolation compatibility test is not evidence of autonomous information use.

The full main-environment suite ran 286 tests: 285 passed and one paid live-model test was skipped. Additional tests cover scope rejection, exact reference hydration after snapshot restoration, compact-view masking, query limits, independent reference replay and the synthetic fixture. Artifact contents and prior run outputs remain outside Git; a bounded key-pattern scan was performed before the preservation commit and is not an exhaustive credential audit.

Remaining work includes official tasks with naturally large inspectable values, autonomous fine-grained reference and field selection at larger scale, real external file/service transfers, cross-process live recovery under reference use, broader matched task samples, component ablations, and actual cost accounting. The 21 verified values and three reference-oriented task outcomes are not a general reference-selection accuracy estimate.

The separate [AppWorld checkpoint diagnosis](APPWORLD_CHECKPOINT_DIAGNOSIS.md) identifies the common missing official completion submission in the four 5/6 runs; all five non-answer music-player checks passed in each run. This does not establish that action-context reduction caused the omission.
