# Execution strategy, overhead, and consolidation

This exploratory review uses the 13 scored held-out pairs at `2af4fc0`. It is not a prospective strategy selector, an ablation, or evidence that one controller is universally preferable. See `HELDOUT_FAILURE_ANALYSIS.md` for task-level evidence, the two unscored initialization failures, and the important survey evaluator limitation. No model calls were made for this analysis.

## What the measurements actually establish

| Measure | History | Skills |
|---|---:|---:|
| Official full success | 1/13 | 3/13 |
| Runtime completed | 10/13 | 8/13 |
| Input tokens | 1,657,378 | 1,184,134 |
| Output tokens | 14,292 | 56,854 |
| Calls | 136 | 111 |
| Input excluding income report | 384,229 | 434,957 |
| Input on seven mutually completed tasks | 199,390 | 199,418 |

The three skill-agent official passes include the survey keyword false positive documented in the companion report. The scores are still the official scores, but are not three independently verified substantive successes. Only one of the seven mutually completed pairs achieved full official success in both conditions. Different progress and deadlines make the aggregate measures unsuitable for claiming efficiency for equivalent completed work. Skill-agent wall time was longer for each scored pair, but differences in progress, control and timeout policies preclude a clean causal latency comparison.

### Recorded model-call purposes

| Purpose | Calls | Provider input | Provider output |
|---|---:|---:|---:|
| History decisions | 136 | 1,657,378 | 14,292 |
| Skill planning | 80 | 416,016 | 47,456 |
| Skill semantic interpretation | 31 | 768,118 | 9,398 |

The planner accounts for 83.5% of recorded skill output tokens. Provider output usage includes reasoning tokens, so this is not a measurement of JSON text alone or a decomposition into plan parameters versus recovery. The semantic-interpretation bucket is dominated by full-document 10-K prompts. Offline reproduction: `.venv/bin/python -m experiments.heldout_context_audit`, which uses existing saved trace fields and produces a local ignored `context_purpose_audit.json`.

### Estimated prompt composition

The audit applies `cl100k_base` to the *redacted saved prompt JSON*; per-field counts are non-additive. It is not the provider tokenizer for this model and does not reconstruct original provider inputs: e.g., history saved-prompt estimate is 2,352,457 tokens versus 1,657,378 billed. These figures identify likely concentrations only, not exact provider cost or removable duplication.

| Call purpose | Largest estimated fields in saved prompts |
|---|---|
| History | history 2,198,777; action definitions 145,656; task instruction 6,936 |
| Skill planning | context 241,322; native action descriptions 76,560; skill contracts 49,120; decision schema 20,320; task instruction 13,686; planning instruction 11,360 |
| Skill interpretation | observation 765,478; requirement 4,105; instruction 961 |

The repeated definitions and history are measurable prompt components, but the audit does not establish exactly how much is semantically redundant or safely removable. The skill plan uses substantially more output and the skill interpreter sees large raw source content; not every call has equal purpose. Correctness and net costs of any context pruning must be measured rather than inferred.

## Exploratory suitability hypotheses

The task descriptions and actual execution requirements, not the final scores alone, suggest the following candidate control choices. These are not learned rules or retrospective predictions of outcomes.

* **Reactive:** short, exploratory document questions; one-off discovery where the next action depends heavily on observation. Escalate to a procedure only if repeated work becomes clear.
* **Parameterized procedure:** the form-filling and spreadsheet tasks have repeated record operations; income reporting repeats document extraction across eight entities. Bound inputs and output, preserve provenance, and return control for ambiguous interpretation. The recorded income success is consistent with this hypothesis but cannot isolate the mechanism.
* **Persistent/event driven:** resume screening, job-description collection and personnel planning can require external replies, independent dependencies or deadlines. Waiting behavior is useful only when it is actually needed; most scored tasks did not establish a persistent-execution advantage.
* **Deterministic data processing:** income percentages, attendance-style grouped totals, spreadsheet questions and salary analysis have potentially mechanical calculations after inputs and semantics are established. The attendance 17 individual employee calculations and three department calculations illustrate representational expansion, not proof that the encoded calculations would have succeeded.
* **Mixed:** most multi-document tasks combine semantic extraction with deterministic operations, and could begin reactively and extend a bounded procedure when required.

The task-by-task table identifies actual information dependencies, repetition, document handling and uncertainty. The single small, selected sample has no controlled complexity measure, no randomization or component ablation. Do not use it to train or validate an automatic mode selector.

## Consolidating control paths

The existing reactive unified path uses `StatefulAgent` / `HybridAgent` with `TaskRuntime` and `EventManager`; the workplace skill path uses `WorkplaceEventAgent`, `SkillExecutor`, the same core runtime/events and registered workplace capabilities. The history comparison is a separate conventional loop and does not itself use the unified runtime. `CompositeExecution` serves the separate delegated/retail path; its presence is not evidence it should be wired into workplace execution.

Keep different control strategies but converge capability contracts, service adapters, artifact and information access, evidence recording, budget accounting and authentication at their existing shared boundaries. A reactive operation need not allocate a hierarchy, and a skill controller may use existing tasks/events only when useful. Inventory persisted snapshots and action IDs before changing ownership. Adopt no new authoritative scheduler; do not merge loops merely for symmetry. Migrate a path only when it removes duplication while preserving behavior, recovery, action correlation, snapshots and trace compatibility, demonstrated with regressions. Callers can explicitly select an existing mode; no automatic selection is implemented here.

## Bounded general data processing

Pandas is already available locally and offers mature grouping and aggregation; Polars and DuckDB are not required by this change. [Pandas groupby documentation](https://pandas.pydata.org/docs/user_guide/groupby.html) describes grouping and aggregating without expanding one operation per employee. A future registered operation could accept an artifact reference, declared grouping columns, and a small allowlist of aggregation specifications (`sum`, `count`, `min`, `max`), returning a new artifact plus schema, input hashes, column mapping and operation provenance. Validate schema, missing-value policy, output size, row/group limits and overflow. Reject arbitrary Python, expressions, and SQL. Use integer minor units or `Decimal` with specified rounding for money; pandas floating aggregates alone do not provide exact currency semantics. For attendance, validate semantic interpretation and employee/department mapping first; a grouped operation then replaces the 17 and 3 repeated numerical steps, not the semantic work.

DuckDB may be useful for larger on-disk data but arbitrary SQL is an extensive capability; its own [security guidance](https://duckdb.org/security) stresses isolation and restriction of untrusted queries. It is not necessary for this bounded prototype. This is an assessment and proposed contract, not an implemented grouped capability or a benchmark result.

## Artifact preservation

The current `write_spreadsheet` creates a new workbook and must not be described as preserving an existing workbook. A new experimental `modify_workbook` operation takes a source XLSX, a distinct new output path and up to 1,000 explicit cell edits. It preserves the original file and tested worksheet names, unrelated formulas, basic cell formatting, merged ranges and other sheets for supported workbooks. It rejects certain known unsupported features and protected/merged non-anchor edits, bounds input and expanded ZIP size, and refuses to overwrite the destination. Formula calculation is not performed. Tests cover those specific properties; they do not establish byte-for-byte preservation or complete support for every XLSX feature. [openpyxl documents](https://openpyxl.readthedocs.io/en/stable/tutorial.html) that some workbook elements may be lost on open/save. Treat unknown advanced workbook features and externally linked content as fidelity limitations, not a universal preservation guarantee. The capability is added after the frozen benchmark and was not exercised in that evaluation.

## Roadmap and framework boundary

1. Preserve frozen data and first review evaluator false positives and independent correctness for the existing batch.
2. Add the bounded grouped operation only after fixing its schema, resource, exact arithmetic and provenance contract; test on synthetic data including the attendance-shaped case before any live task.
3. Verify supported artifact editing against more real workbook features or use a fidelity-preserving client when required. Report unsupported features to the caller.
4. Consolidate duplicated adapter/evidence/budget code under the existing controllers, with snapshot and side-effect regressions; provide explicit mode selection rather than another controller.
5. Evaluate Temporal separately for durable execution only if it replaces existing responsibilities and matches event correlation, timers, restart, idempotency and recovery. Keep the SDK client. Adopt LangGraph or Agents SDK only for a specific replacement, not as an additional overlapping orchestration layer.
6. Pre-register task properties, comparable budgets and independent outcome checks before any further experiment. Use capability-matched runs and ablations. Incomplete work, official scores and substantive correctness must be analyzed separately.
