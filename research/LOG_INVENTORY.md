# Offline log inventory

This is an index of the existing local archive, not a new benchmark. `results/` remains Git-ignored: it can contain operational data and is **not** included in this report. No raw prompts, credentials, tool values or message contents are copied into these indexes. Run `python research/tools/offline_inventory.py` to rebuild the file-level metadata index and `python research/tools/build_failure_matrix.py` followed by `python research/tools/build_action_timeline.py` to rebuild the condition and event indexes. Rebuilding reflects the then-current local files, not an immutable benchmark manifest.

The scan found **6,596 files in 104 top-level results entries**, about 626 MiB. It parsed 1,360 JSON files without JSON parsing errors; these figures include frozen source copies, documents and supporting files, not 6,596 independent runs. [log_inventory.csv](log_inventory.csv) has a row per discovered file with extracted metadata and availability flags. [task_failure_matrix.csv](task_failure_matrix.csv) indexes 693 identifiable condition records, including synthetic trials and repeated snapshots; these are not 693 independent benchmark tasks. [action_timeline.csv](action_timeline.csv) indexes 22,601 action/message metadata entries, and deliberately does not contain argument values or observation text. Snapshots and trace/call representations can repeat the same event; do not sum the rows as unique actions. Files and events not recognized by these parsers require manual review.

`supporting_log_reference` is relative to the repository root. If several records reproduce the same snapshot, each is an evidence pointer rather than an independent run. Raw argument values, prompts, evaluator data, full source artifacts and private service messages remain only in the ignored local records. Where these records are missing, the published reports are secondary evidence, not substitutes for the original trajectory. See the [comparative results](COMPARATIVE_RESULTS.md) and [failure analysis](TASK_FAILURE_ANALYSIS.md) for specific interpretations.

## Collection index

| Evidence family | Main local paths | Use and limits |
|---|---|---|
| TheAgentCompany | `results/workplace_heldout_v1/`, `workplace_five/`, `workplace_baseline/`, `workplace_w2/`, `workplace_plus/`, `workplace_*` | Per-condition `evaluation.json`, trace/start/resume snapshots, manifests, and some artifacts. Some source versions are frozen copies; live service state may no longer exist. Paired Plane initialization failures are unscored. |
| τ²-bench | `results/frozen_matrix_matched/`, `broad_retail/`, `tau2_*`, `cross_benchmark/tau2_*` | Official messages, rewards and simulator records where saved. Versions, model, agent transport and max-step limits vary; compare within each manifest, not across releases. |
| AppWorld | `results/cross_benchmark/appworld_*` | Pilot, catalog, discovery and contract conditions; errors and API/budget usage where saved. Dev task `b119b1f_1` was selected for further comparisons after its full-catalog success. |
| ToolSandbox | `results/cross_benchmark/toolsandbox_*` | Official similarity results and some serialized execution contexts; the original official baseline and Sol agent were not always model matched. A later Responses bridge is same-model but not interface-identical. |
| Bindings and lifecycle | `results/execution_binding_*`, `history_bindings/`, `cross_benchmark/tau2_binding_*`, `state_sufficiency/`, `cross_benchmark/*context*` | A mixture of deterministic, synthetic model and official-task studies. The experimental unit and actual model usage must be read in each manifest. |
| Information access | `results/cross_benchmark/*inspection*`, `*targeted*`, `*reference*`, `workplace_artifact_offline/` | Includes forced bounded views, natural-size outputs, incomplete quota-failed runs, and external-service diagnostics. Successful hydration is not proof of end-to-end completion. |
| Context, procedural and shared state | `results/context_*`, `a3_*`, `a31_*`, `shared_info_workplace/`, `acquisition_audit/`, `skill_live*`, `workplace_event_live*` | Historical architectures, overhead audits and recovery traces. Do not combine them with the v0.1 condition as if one controller. |

### Top-level file counts

Counts include files under nested directories and frozen source trees; they are provided to locate collections, not estimate task count.

| Result entry | Files |
|---|---:|
| `.gitkeep` | 1 |
| `a31_preflight` | 8 |
| `a31_regression` | 8 |
| `a31_revision` | 7 |
| `a3_overhead` | 2 |
| `a3_regression` | 7 |
| `a3_scoped` | 7 |
| `a3_smoke_initial.json` | 1 |
| `acquisition_audit` | 3 |
| `action_contract_repair.json` | 1 |
| `action_contract_replay.json` | 1 |
| `broad_retail` | 41 |
| `candidate_grounding` | 40 |
| `concurrent_live` | 2 |
| `concurrent_stabilization` | 2 |
| `context_overhead` | 19 |
| `context_regression` | 5 |
| `cross_benchmark` | 217 |
| `execution_binding_offline.json` | 1 |
| `execution_binding_pilot` | 22 |
| `execution_binding_smoke` | 3 |
| `execution_binding_smoke2` | 2 |
| `expression_probe` | 3 |
| `focused_capability_20261204` | 3 |
| `focused_capability_20261204_group_requested` | 7 |
| `focused_capability_20261204_shell` | 13 |
| `frozen_a1` | 112 |
| `frozen_a1_1` | 120 |
| `frozen_matrix` | 23 |
| `frozen_matrix_matched` | 31 |
| `history_bindings` | 16 |
| `hybrid_model_current` | 2 |
| `hybrid_model_end_to_end` | 2 |
| `hybrid_model_final` | 2 |
| `hybrid_model_recovery` | 2 |
| `hybrid_model_smoke` | 2 |
| `hybrid_model_smoke_retest` | 2 |
| `hybrid_model_transition` | 2 |
| `hybrid_model_typed` | 2 |
| `hybrid_regression` | 6 |
| `integrated_benchmark` | 13 |
| `meeting_feedback_demo.json` | 1 |
| `meeting_feedback_demo.xlsx` | 1 |
| `meeting_feedback_demo_metrics.json` | 1 |
| `operation_selection_probe.jsonl` | 1 |
| `python_a4` | 9 |
| `python_a4_retest` | 7 |
| `python_context_comparison` | 152 |
| `python_interface` | 49 |
| `reactive_v01_acceptance` | 10 |
| `reference_selection_probe.jsonl` | 1 |
| `shared_info_workplace` | 151 |
| `skill_live` | 3 |
| `skill_live_retest` | 4 |
| `state_sufficiency` | 21 |
| `state_sufficiency_smoke` | 1 |
| `symbolic_selection` | 125 |
| `tau2_comparison` | 29 |
| `tau2_integration` | 4 |
| `tau2_pilot` | 10 |
| `tau2_retest` | 1 |
| `tau2_skill_smoke_mini` | 1 |
| `tau2_skill_smoke_mini_v1` | 1 |
| `tau2_skill_smoke_sol` | 1 |
| `workplace_artifact_offline` | 2 |
| `workplace_async_restart` | 7 |
| `workplace_autonomous_broader_v1` | 68 |
| `workplace_autonomous_comparison` | 239 |
| `workplace_autonomous_hr_v1` | 199 |
| `workplace_autonomous_hr_v2` | 201 |
| `workplace_autonomous_interviewer_v1` | 205 |
| `workplace_autonomous_metrics.json` | 1 |
| `workplace_baseline` | 141 |
| `workplace_capability_comparison_v1` | 227 |
| `workplace_capability_readiness_v1` | 6 |
| `workplace_context_audit` | 3 |
| `workplace_drinks_live` | 5 |
| `workplace_drinks_repaired` | 5 |
| `workplace_drinks_retest` | 5 |
| `workplace_event_live` | 145 |
| `workplace_event_live_v2` | 146 |
| `workplace_event_live_v3` | 146 |
| `workplace_event_live_v4` | 145 |
| `workplace_event_live_v5` | 145 |
| `workplace_event_live_v6` | 145 |
| `workplace_event_live_v7` | 191 |
| `workplace_event_live_v8` | 198 |
| `workplace_event_working_manifest.sha256` | 1 |
| `workplace_five` | 145 |
| `workplace_heldout_v1` | 531 |
| `workplace_hello_live` | 6 |
| `workplace_integration` | 229 |
| `workplace_meeting_live` | 8 |
| `workplace_plus` | 237 |
| `workplace_recovery_attendance_v2` | 214 |
| `workplace_recovery_v1` | 240 |
| `workplace_sdk_hr_v1` | 207 |
| `workplace_security_sanitized_paths.txt` | 1 |
| `workplace_skill_hr_v1` | 198 |
| `workplace_skill_working_manifest.sha256` | 1 |
| `workplace_state_audit` | 8 |
| `workplace_state_eval` | 234 |
| `workplace_task_correctness_v1` | 251 |
| `workplace_w2` | 163 |

## Version, settings and gaps

- The frozen v0.1 tag points to `c840ef5`. The workplace held-out source is `2af4fc0`; its task selection and settings live in `results/workplace_heldout_v1/selection.json` and the [frozen report](benchmarks/WORKPLACE_HELDOUT_EVALUATION.md). Two tasks did not initialize. The source manifest, rather than a later runtime revision, governs each result.
- The cross-benchmark adapters recorded τ² source `eb922f20204e3ed2e639699c87c6844f294d48e2`, AppWorld source `42b5bcf3cd334fee33f0c37c02070a9f5807add5` and ToolSandbox source `c8571d7854316d2e1c5f288e59fe1e34e53f6dd1`; consult [cross-benchmark evaluation](benchmarks/CROSS_BENCHMARK_EVALUATION.md) and [information access](benchmarks/INFORMATION_ACCESS_EVALUATION.md) for versions and task-specific settings. Earlier τ² studies and historical controller versions are separate conditions; some records lack source version or budgets and remain marked unknown in the matrix.
- Models, budgets and component-level token accounting are not present in every raw record. Metadata marked `not recorded` should not be inferred from a nearby run. API spend is absent for several experiments; a token estimate is not an invoice.
- Paired official runs and detailed transcripts are not universally available. Some artifacts are missing, compressed, outside the checkout, or depend on a stopped initialized environment. Initial 401/429 errors, interrupted runs and setup failures do not have comparable official scores. User simulator and evaluator usage/cost are frequently excluded. No exhaustive raw-secret audit is claimed.
- The condition matrix is a conservative index of recognized record shapes, not proof that every result directory yields a condition row or that every failed decision was causally annotated. Aggregate-only logs and unrecognized JSONL shapes remain in the file inventory. The action timeline is a navigation aid, not a substitute for examining full private evidence.
