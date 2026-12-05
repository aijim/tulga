# Offline architecture evaluation — 2026-12-05

This is an offline, fixture-based investigation, not a new benchmark or estimate of autonomous accuracy. No model, simulator, embedding or evaluator inference was invoked. Official scores remain unchanged. Raw traces and artifacts remain in the ignored `results/` directory. The current working tree contains substantial earlier uncommitted work; the [manifest](../../benchmarks/manifests/offline_architecture_20261205.json) records the Git HEAD and hashes of the selected executable files and private fixtures. It does **not** claim the working tree is identical to that commit. Historical frozen manifests remain authoritative for their respective runs.

## Inventory and replay boundaries

The existing [log inventory](../LOG_INVENTORY.md), [condition matrix](../task_failure_matrix.csv), [paired outcomes](../paired_outcomes.csv), and [focused failure analysis](../FOCUSED_FAILURE_ANALYSIS.md) cover TheAgentCompany, τ², AppWorld, ToolSandbox, reference transfer and context-lifecycle studies. The 693 indexed condition records include repeated snapshots and synthetic probes, not 693 independent benchmark runs. Source versions, models, simulators, budgets and outcome availability vary; do not pool them. Several historical workplace baseline prompt objects reflect mutable final history, so exact model-visible context cannot be reconstructed for those calls. Some maximum-step τ² runs have no final database-check breakdown, and many runs lack artifact bytes, complete state or detailed provider billing.

This representative sample uses immutable workplace PDF records, saved workbook edits and artifacts, historical attendance observations and prior independent checks, τ² task 27 immutable records, and recorded income contexts. The [sanitized result JSON](offline_architecture_results_20261205.json) records aggregates. The executable [offline fixture experiment](../../experiments/offline_architecture_evaluation.py) does not make network calls. It replays **11 successful saved PDF action receipts** through current `TaskRuntime`, substituting isolated fixture actions which return the recorded result. Each argument matches the receipt; bindings, execution records, idempotency and restoration of six bindings were checked. The failed PDF read and original external effects are not replayed. The fixture signatures are inferred from the saved arguments, rather than reconstructed official contracts. This establishes current runtime behavior over those recorded inputs, **not** that the old model responses would be appropriate under today's prompts or contracts. No full historical model-decision replay is claimed: prompt/contract equivalence is not established. Unsupported and absent state remains unknown rather than being synthesized.

## Context and coverage

| Evidence / rendering | Local measurements | What is established |
|---|---|---|
| τ² task-0 recorded full history and existing lossless deduplication | 11 calls: 97,789 → 95,961 estimated tokens; four duplicated event payload occurrences replaced; seven calls unchanged | Exact prompt restoration under the saved visibility/version evidence. Provider recorded 97,855 input tokens before rendering; local counts are estimates, not billed usage. See [per-call replay](../LOSSLESS_CONTEXT_REPLAY.csv) and [method](../LOSSLESS_CONTEXT_DEDUPLICATION.md). |
| Historical aggressive compact trajectory and deduplication | 25 calls: 247,603 → 226,709 estimated tokens, 36 payload occurrences | Removes duplicates in these recorded prompts; it does not restore information hidden by the compact policy or establish equal decisions. |
| Income semantic request | 3,421,725 bytes, approximately 740,576 local tokens; provider 740,582 input tokens | Eight source document contents were sent to a single interpretation operation. The requested semantic input itself is unchanged by the planning projection. |
| Income planning requests | Provider 748,086 / 749,902 / 751,600 input tokens. Reconstructed planning estimates 748,080 / 749,896 / 751,594 → 10,792 / 12,608 / 14,306 | The existing offline projection replaces eight large authorized binding values with explicitly partial previews while preserving accessible source values; exact restoration was checked. It is **not** evidence of autonomous accuracy or equivalent reasoning. [Per-call measurements](procedural_context_offline_measurements.csv); [diagnosis](PROCEDURAL_CONTEXT_DIAGNOSIS_20261205.md). |

The income projection is purpose-specific context construction, not lossless deduplication: the raw documents stop being directly visible to the planner and require inspection. Existing capability contracts and original task remain available, but the presence of an inspector is not proof that the planner will retrieve enough. We did not derive a complete token-by-component accounting for every saved request: action definitions, binding metadata, plans and history can overlap, and raw artifact text cannot safely be categorized by string matching. The proposed minimal-runtime-metadata renderer was not independently validated for structural and semantic preservation; no savings are claimed for it. The full-history τ² comparison and workplace income request are different tasks/controllers, not matched policy experiments.

As a prefix diagnostic, JSON-serialized saved task-27 **messages** (not complete provider wire requests) have successive common-prefix character lengths ranging from 29 to 7,267 for B1 and 0 to 26,003 for T1. These ranges reflect message formatting and differing conversations, not model cache keys or cache hits. No provider caching benefit can be inferred.

| Decision and source | Required evidence | Directly visible / accessible | Coverage and unresolved issue |
|---|---|---|---|
| Retail 27, [focused report](../FOCUSED_FAILURE_ANALYSIS.md) and `results/accuracy_first_tau2_20261205/27_{B1,T1}_inferences.json` | Conflicting operations, order status, applicable policy, a way to ask for preference | Both agents had enough information to notice the conflict and the ability to ask; the customer's conditional preference was not revealed | A clarification opportunity, not proof that either model knew the hidden preference. Exact retrieval burden is not established. |
| Retail 93, `results/broad_retail/A1_93.json#/calls/6` | Which *owned* laptop the user intends, order and variant identifiers | Account list, two of three order records and variant catalog visible; the intended original laptop was not established by those observations | Source information required further order lookup or clarification. A matching catalog identifier does not prove grounding. Baseline conversation differs. |
| Historical spreadsheet, `results/workplace_heldout_v1/ds-answer-spreadsheet-questions/skill/resume.json#/runtime_snapshot/agent_state/__skills__/traces/3` | 35.3, 41.8, 35.9; sum 113; divide by three | Values, sum and explicit operation appear in recorded semantic prompt | Direct structural coverage, but the recorded model returned 17.10. No context omission is required to explain the observed error; its precise internal cause is unknown. |
| AppWorld `b119b1f_1`, `results/cross_benchmark/appworld_action_b119b1f_1_compact_signatures.json` | User-visible changes and generic completion submission | Five world-state checks satisfied in compact conditions; supervisor completion omitted | Whether the completion obligation was sufficiently visible at the crucial decision remains uncertain. Do not expose hidden evaluator requirements as task instructions. |
| Income P, [context diagnosis](PROCEDURAL_CONTEXT_DIAGNOSIS_20261205.md) | Eight documents and extracted metrics; report goal | Documents were directly visible in the historical request; projection makes them retrievable to an authorized inspector | Structural access is preserved in offline tests, but required fields, minimum inspection count, relevance and actual utilization remain unknown. |

These are qualitative evidence-coverage judgments, not a numerical semantic-sufficiency score. For other historical calls, exact requirements, accessible scope and retrieval burden are unknown.

## Oracle references and procedures

In the receipt sample, eight string argument occurrences matched some earlier recorded binding leaf; two had a single exact candidate and six had multiple candidates. We constructed two fixture invocations using `$ref`; `TaskRuntime.check_preconditions` hydrated arguments exactly, checked version/provenance and rejected an unrelated scope. A literal string match can be incidental: these are **oracle mechanical opportunities**, not measured semantic grounding, model-selected references or proven cross-turn transfer. The restoration test retained six earlier bindings; it is not a historical user-turn replay. Tests separately cover cross-turn availability and version restoration.

Offline oracle transformations use known historical requirements and recorded changes, and never send those values to a model:

* **PDF:** Reapplied the saved page-removal arguments to the saved 39-page source. The 17 retained pages' extracted text matches both the source prefix and recorded output; the saved source and source-after hashes match. Page text checks do not establish identical rendering or full PDF fidelity; page cloning does not guarantee document catalog, outlines, attachments, signatures or tags. Earlier independent checks rendered first and last pages.
* **Workbook:** Reapplied the 26 saved changes. Compared 1,078 unrelated cells' values and styles, including 25 preserved formulas, and sheet names; all specified values matched the recorded output. Source was unchanged. This is not exhaustive feature fidelity or formula recalculation; unsupported embedded features are rejected by the editor.
* **Attendance:** Grouped 170 saved CSV rows into 17 employees and six departments with the existing table operation. The three metrics for each department matched all 18 prior independently computed numbers using recorded rosters and ten days per person. This is an oracle calculation over known inputs, not a completed runtime workflow or generated workbook. The original user instruction includes departures exactly 17:30 and 18:00; the archived evaluator uses strict `>` and `<` in `readiness/hr-check-attendance-multiple-days-department-with-chat.evaluator.py` lines 79–83. This is a concrete evaluator boundary mismatch, independent of the previously reported output-path mismatch. Official 1/4 is unchanged.
* **Arithmetic:** An oracle configured procedure through `TulgaAgent.execute` and the registered `calculate_exact` action completed with zero model calls and returned 37.67 for 35.3, 41.8 and 35.9. Grouped processing also passes a small attendance-shaped fixture. This proves numerical behavior when invoked, not autonomous operation selection.
* **Collection and document interpretation:** Existing deterministic collection tests use fixture replies, out-of-order delivery, restoration and partial/ambiguous results. No separate full historical collection procedure or source-reconciled income extraction was reconstructed. The income reports' underlying financial values remain incompletely reconciled against all eight documents; no fabricated semantic extraction is used.

## Fault injection and safety

Ran 75 selected deterministic tests, all passing, zero skipped, with the API key and live-model flag removed and `socket.socket.connect` blocked. A LiteLLM import attempted to fetch its public price map; the block prevented the connection and it used a local fallback. Thus the tests made no network connection. Coverage includes:

| Fault | Offline observation / limit |
|---|---|
| Pre-write 404 and corrected path | Adapter test verifies unchanged destination and explicit pre-effect marker; procedural recovery and snapshot restore tested. This does not make every HTTP failure retryable. |
| Unknown write effect and authentication error | Conservative blocking and bounded retries; ambiguous authentication text is not treated as proof of no mutation. |
| Invalid arguments, arithmetic, missing/invalid bindings, scoped access | Rejected by current contracts and scoped resolver in tested paths. |
| Duplicate events, out-of-order and late/time-limited replies | Correlation, duplicate collision, deadlines and fixture restoration covered in event/collection tests. No actual long-running service was involved. |
| Interrupt / snapshot restoration | Tests and receipt replay restore state and bindings; external uncertain side effects still need reconciliation. |
| Oversized prompt | Experimental driver rejects before submission when configured; no universal provider-level hard budget is asserted. |
| Artifact revision conflict | Existing workbook tests cover unsafe writes and distinct output; a complete authorized atomic publication/replacement workflow was not established. |

Test modules: `tests.test_download_effect_recovery`, `test_procedural_context`, `test_workbook_modification`, `test_flat_reactive`, `test_tau2_reference_reactive`, `test_exact_arithmetic`, `test_workplace_skill_collection`, `test_events`, `test_pdf_edit`, `test_table_processing`, `test_artifact_bindings`, `test_execution_binding`, `test_lossless_context_dedup`, `test_workplace_regression_driver`. This is a selected suite, not a claim that the entire project regression suite was rerun.

## Independent correctness matrix

The [condition-level CSV](offline_correctness_matrix_20261205.csv) preserves the selected results separately.

| Recorded task / condition | Official | Independent outcome | Runtime / uncertainty |
|---|---:|---|---|
| PDF removal, H/R/P previous regression | 2/3 each | Requested 17 pages retained; source preserved, subject to stated PDF fidelity | Completed; evaluator reference/text checkpoint discrepancy remains unresolved. |
| Spreadsheet questions, current H/R/P previous regression | 4/5 each | Previously problematic average 37.67 verified; P used neural division | Not evidence that future arithmetic will be correct. |
| Attendance, current H/R/P comparison | 1/4 each | H/R 18 metrics match independently checked values; P produced no requested workbook in this comparison | R blocked, H completed, P incomplete; old P formula result is a different run. Boundary and filename evaluator mismatches documented; official scores unchanged. |
| Workbook correction, current H/R/P comparison | 4/6, 4/6, 6/6 | P output and preservation verified; H/R missed requested edits | Single runs; recorded P source preserved. |
| Income, current H/R/P comparison | 1/6 each | No completed report demonstrated | Do not compare cost on these incomplete executions with a completed-work cost claim. |
| Retail 27 prior H/TULGA | 0/0 | Both transferred after discovering conflict; opportunity to ask for preference | Counterfactual simulated reply unknown. |
| Retail 93 prior H/TULGA | 1/0 | TULGA exchanged a different owned laptop relative to frozen scenario | User conversations differed; cause not established as binding architecture. |

See [workplace comparison](WORKPLACE_EXECUTION_MODE_COMPARISON_20261205.md), [regression report](WORKPLACE_REGRESSION_EVALUATION.md), and [forensics](../FOCUSED_FAILURE_ANALYSIS.md) for exact source locations and other evaluator limitations.

## Complexity and simplification

Simple directory counts of Python files / physical lines in this dirty workspace: `tulga` 2/168, `runtime` 36/2,746, `agent` 4/114, `adapters` 40/2,644, `workflows` 3/221, `actions` 4/30, `context` 6/39; `experiments` 142/5,945 and `tests` 73/3,993. These are directory totals, not a precise production SLOC audit: some adapters, historical modules and scripts are included in package discovery but are not all maintained production paths. Public package exports `TulgaAgent` and version; internal surfaces include `StatefulAgent`, `HybridAgent`, `WorkplaceEventAgent`, `SkillExecutor`, `WorkflowController`, and flat reactive execution. State lives in `TaskRuntime` frames/bindings/events/receipts plus controller-specific `agent_state`, with separate historical binding implementations. Context construction exists in runtime, hybrid agent, workplace skill projection and benchmark adapters. This overlap is a maintenance concern, not proof that any is safe to delete.

Core requirements in `pyproject.toml` are Pydantic, OpenAI and openpyxl; pandas, pypdf and Playwright are workplace extras, Temporal and tokenization are optional. Runtime does not thereby require adoption of Temporal or another orchestration framework.

Prioritized low-risk work, **proposed, not implemented**:

1. Keep one authoritative runtime and explicit reactive/procedural modes. Inventory actual importers and contracts before removing or unifying any historical controller. Avoid mandatory hierarchy.
2. Consolidate duplicated context serialization only where equivalence, authorization, provenance and historical compatibility are verified. Keep full values for manageable inputs and exact references independent of presentation. Review the new planning projection with live evidence before making it a default.
3. Share deterministic calculation/table and artifact contracts across modes, keeping strict validation, pre-effect/unknown-effect distinctions and side-effect reconciliation.
4. Keep experimental adapters and diagnostics outside the public API; preserve archived implementations, source manifests and frozen evidence. No repository deletions are warranted by this sample.
5. Investigate recorded inference and cache usage with immutable snapshots; preserve unknown pricing and simulator costs instead of asserting 1.5× compliance.

## Minimal future paid protocol — not launched

After this report is reviewed, freeze source hashes, exact tool contracts, models, simulator versions, stopping conditions, price assumptions and a separately agreed spending cap. First run a small matched history/reactive/procedural sample on one short task and one repetitive task; preregister additional tasks separately. Keep authorized capabilities and information comparable, record unavoidable interface differences, and log all agent and simulator calls, actual/cached input, output, reasoning, unsuccessful requests and billing where available. Record official success, substantive output, runtime termination, first error and reference grounding. Evaluate completion before comparing cost; report unknown charges. A configured oracle remains a diagnostic, not an autonomous competitor. Use the 1.5× ratio as an aggregate target only for comparable completed work, not as a per-task or billing guarantee. Do not expand automatically or change architecture mid-batch.

## Reproduction

```bash
env -u OPENAI_API_KEY -u RUN_MODEL_TESTS .venv/bin/python -m experiments.offline_architecture_evaluation
env -u OPENAI_API_KEY -u RUN_MODEL_TESTS .venv/bin/python -m experiments.run_offline_regressions
```

The script requires the original ignored local records listed in the manifest and prints only aggregate results and hashes. The selected tests were run with a network-denying socket patch; raw historical observations were not published. Source artifacts were read, and new outputs were kept in memory or temporary directories. Nothing in this report establishes general autonomous superiority or real billed-cost savings.
