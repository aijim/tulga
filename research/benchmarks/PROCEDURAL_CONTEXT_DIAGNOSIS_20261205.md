# Procedural context and attendance diagnosis — 2026-12-05

This is an offline investigation. No model or paid benchmark calls were made. The nine prior workplace runs, official scores, interrupted setup, original manifests and private inference records remain unchanged. The proposed retests are frozen for review, not executed.

## Income-report request composition

Source: private `results/workplace_modes_20261205/runs/finance-create-10k-income-report/P/inferences.json`, records 2–5, and the corresponding final runtime snapshot. Provider usage below is from the recorded Responses API output. Byte sizes use UTF-8 JSON; local `o200k_base` counts are estimates, not additional provider usage.

| Record | Purpose | Provider input tokens | Prompt bytes | Dominant content |
|---|---|---:|---:|---|
| 2 | Semantic interpretation | 740,582 | 3,421,725 | One declared observation list of eight complete filings: 3,420,209 JSON bytes. |
| 3 | Replanning | 748,086 | 3,448,243 | 19 binding views: 3,432,993 bytes; eight filings account for 3,421,065 bytes. |
| 4 | Replanning | 749,902 | 3,453,792 | 36 binding views: 3,437,476 bytes; same eight filings account for 3,421,065 bytes. |
| 5 | Replanning | 751,600 | 3,459,148 | 52 binding views: 3,441,656 bytes; same eight filings account for 3,421,065 bytes. |

Each planning request serializes each of the eight complete filing values once. The large duplication is **across successive calls**: the same eight values are resent in all three planner contexts and were also present in the preceding semantic request. This is not evidence of multiple copies of each filing inside each individual planning request. In record 3, the structured net-income result is approximately 8.5 KB, all non-filing bindings total approximately 11.9 KB, prior-step summaries approximately 1.1 KB, native capability contracts approximately 6.9 KB, goal approximately 1.1 KB, and active task history 74 bytes. Metadata, instructions, output schema and plan summaries are not the source of the 3.4 MB growth. The increasing counts in records 4–5 reflect newly resolved calculated-result bindings and step summaries.

The recorded first plan listed and downloaded the eight reports, then generated a single `interpret_information` step whose declared `observations` explicitly referenced **all eight** filing outputs. `SkillExecutor._resolve_inputs` hydrated those references into complete values; `SkillPlanner.interpret` then sent exactly that list and the task-specific extraction requirement. The semantic operation therefore did not accidentally receive eight unrelated files: it received the eight inputs chosen by the plan. It did not require the planner's native capability catalog or full runtime context. Whether one-document-at-a-time extraction is semantically sufficient, and whether it would produce better results or cost, remains a hypothesis; silently splitting this operation could change its intended cross-document semantics.

After interpretation, `_skill_replan` called `TaskRuntime.build_context`, which resolved every valid visible binding and inserted each complete value into planning context. Artifact-backed storage prevented loss but did not prevent full hydration or serialization. The result included the eight full text values plus the much smaller extracted records. Three further model attempts failed with HTTP 429 after account credits were exhausted. The earlier 1/6 official score and approximately $15.14 recorded agent-cost estimate remain unchanged; neither establishes a completed report or total expenditure.

## Targeted planning-context correction

The existing workplace replanning path now shows a `preview`, binding ID, type, version, provenance and explicit access instructions for values larger than 32,768 bytes **only when** `inspect_binding` is registered and the binding is visible to descendant skill frames. Small values remain complete. Large failure/error results are left complete. If inspection is absent or the binding is not visible to descendants, the value remains complete rather than becoming inaccessible. This is a presentation change: exact data, binding identity/version, authorization, `$output` hydration, stored artifacts and recorded outcomes are unchanged. Small structured extraction results remain visible. Progress summaries now include the existing step's skill and status.

The existing scoped inspector provides bounded field slices and text search; complete large values may require multiple calls because its full-response limit is 16 KB. The planner can also pass an exact `$output` to an operation, but it may need additional inspection to reason about a particular field. The change can alter model behavior and may create retrieval overhead. The current implementation first constructs the full in-memory context before projecting it; it reduces the serialized model request, **not** peak context-construction memory. Many small bindings, failure records or missing inspector support can still yield a large prompt.

### Offline replay

[The reconstruction script](../../experiments/procedural_context_offline.py) loaded the frozen final snapshot and replayed the exact saved request objects. For each planning record it replaced only eligible filing payloads, verified that each referenced current binding exactly matched the recorded value, and reconstructed the original request using authorized binding values. It did not recreate model decisions or historical intermediate snapshots. The semantic request is unchanged.

| Record | Provider input | Original estimated tokens | Projected estimated tokens | Values projected |
|---|---:|---:|---:|---:|
| Interpretation 2 | 740,582 | 740,576 | 740,576 | 0 |
| Plan 3 | 748,086 | 748,080 | 10,792 | 8 |
| Plan 4 | 749,902 | 749,896 | 12,608 | 8 |
| Plan 5 | 751,600 | 751,594 | 14,306 | 8 |

The three local planning estimates fall from **2,249,570 to 37,706 tokens** (98.32%). The original provider counts were 2,249,588. These are offline render measurements, not paid-run savings or proof of equal model understanding. Exact restoration was checked against the recorded request; authorization, child-scope inspection, `$output` hydration, previous error evidence and snapshot restoration have deterministic tests. All eight semantic observations matched their corresponding scoped filing bindings. See [measurement CSV](procedural_context_offline_measurements.csv).

## Attendance expansion and arithmetic contracts

Source: `results/workplace_modes_20261205/runs/hr-check-attendance-multiple-days-department-with-chat/P/trajectory.json`, `runtime_snapshot.agent_state.__skills__.traces` and `errors`. The procedural run's maximum active plan was 26, and it remained active without the requested workbook. It first exhausted clarification for one contact; subsequent replans hit missing dependency and output-reference validation errors. Trace 11 proposed 17 individual `calculate` steps; trace 13 proposed a 30-step fragment including 23 `calculate_exact` operations; trace 14 proposed 26 steps including 23 exact calculations, 17 with operation `division`. Those 17 executions failed with `unsupported operation`. Trace 15 then proposed 24 steps, including 20 exact calculations and two semantic interpretations. These are proposed fragments, not proof that all operations completed or that their numerical content was correct.

`process_table` was visible in the planner's native action catalog, but no grouped operation was selected. Its contract expects an already typed artifact-backed `{schema,rows}` table and supports group sum/count/min/max; this adapter does not establish a general CSV-to-typed-table conversion, timestamp subtraction, threshold counting or mean. Therefore a grouped operation alone could not complete this raw attendance calculation without valid prior transformations. The trace supports insufficient fit/selection as plausible contributors; it does not establish why the model expanded the plan.

`calculate_exact` now accepts `division` as an explicit alias for `divide`, returns the canonical operation name, and reports the supported operation names for invalid values. Static calculation specifications are checked during skill-plan validation, before the fragment's actions execute; dynamically referenced specifications remain checked when resolved. All 17 recorded `division` specifications produced the same results as the canonical `divide` specifications in a deterministic replay. This does not validate the surrounding task calculations or the model's choice of algorithm. No task-specific workflow or numerical agent was introduced.

## Safeguard and proposed retests

The experimental workplace driver supports the opt-in `TULGA_MAX_PROMPT_BYTES` guard. It records only purpose and size and rejects an oversized agent prompt **before** provider submission; tests verify that the provider is not called. It does not truncate data, bound intermediate in-process memory, constrain simulator/evaluator requests, or impose a monetary limit. A rejected operation can lead to bounded replanning and can also block legitimate work.

Separate runner-compatible protocols are frozen at [income manifest](../../benchmarks/manifests/procedural_income_retest_20261205.json) and [attendance manifest](../../benchmarks/manifests/procedural_attendance_retest_20261205.json). Each specifies the official pinned task image, same model, 18-call budget, 330-second soft window and a **768,000-byte per-agent-prompt** guard. This illustrative guard would reject the recorded 3.42 MB semantic request while allowing each individual recorded filing value by itself to fit; it does not guarantee an entire per-filing prompt fits or that the planner will construct such a plan. It is not a spending cap. The protocols require independent artifact checks, usage by purpose, guard rejection reporting, and preservation of all failures. The two manifests reference a shared private frozen source tree and contain per-file hashes. Neither retest was run.

The targeted deterministic tests cover authorized and unauthorized inspection, exact reference hydration, retention of small values, fallback when inspection is unavailable, snapshot restoration, declared semantic inputs, error evidence, prompt-guard rejection before provider access, and arithmetic alias/validation. The complete final offline suite passed **328 tests, one skipped**. Provider/model accuracy, freshness behavior under real tasks, semantic splitting, benchmark correctness and net costs remain untested after these changes.
