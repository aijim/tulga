# Offline workflow and runtime evaluation — 2026-12-05

This evaluation uses no paid inference or external service. The [executable experiment](../../experiments/offline_workflow_evaluation.py) disables socket connections and uses isolated temporary workspaces; [sanitized results](offline_workflow_results_20261205.json) and the [source/fixture hash manifest](../../benchmarks/manifests/offline_workflow_20261205.json) identify this dirty working tree and the selected local evidence. The manifest is not a complete dependency lock or an assertion that HEAD contains the uncommitted code. Historical official scores and results remain unchanged. Fixture-based outcomes are not autonomous benchmark successes.

## Attendance: complete deliverable, incomplete configured runtime workflow

The recorded source contains 170 rows for 17 employees. The original task asks for six department rows in `/workspace/department-april-attendace.xlsx`, with `Name`, `Department Average Work Length`, `Departmetn Average On-time Departure Count`, and `Department Average Late Arrival Count` columns. The oracle follows the original inclusive departure interval 17:30–18:00 and treats arrival after 09:00 as late. Department membership comes from rosters transcribed from recorded messages; the roster fixture remains in ignored local `results/`.

The experiment executes acquisition and reading through `TulgaAgent.execute`, using the registered `download_document` and `read_file` contracts with an isolated authorized transport fixture. It then parses the recorded CSV on the host and supplies the resulting table as an artifact-backed binding through the underlying runtime interface. This is explicit host intervention: `TulgaAgent.execute(inputs=...)` currently passes inputs to a workflow factory, rather than creating table bindings for an already configured task. The `process_table` first step groups by employee and succeeds.

A second dependent configured `process_table` step groups the first output by department. **It blocks with `PermissionError: table artifact not authorized`.** The first output binding is exported to the root, but the table authorization record identifies the producing child frame. `TableProcessingBackend._input` permits a table grant only when its producing frame is the consuming frame or one of its ancestors. The second configured step is a sibling of the first, so its ancestor chain does not include the producing child, even though the output binding was exported. See [table backend](../../adapters/workplace/table_processing.py) `_input` and `execute`, and [skill executor](../../runtime/unified/skills.py) output/export lifecycle. This is a reproducible integration defect in this configured chain, **not** a reason to bypass authorization; a fix needs to distinguish a legitimately exported binding from a cross-task artifact leak and be separately tested. No runtime behavior was changed in this evaluation.

To assess the remaining output, the host invokes the existing deterministic table operation directly as a fallback, computes department ratios, and submits a separate configured `write_spreadsheet` task through the public API and isolated workspace fixture. The saved workbook has the exact requested filename and column names, six unique department rows and all 18 numerical metrics match the earlier independent CSV/roster calculations. The fixture's XLSX writer uses openpyxl and an isolated workspace; it does not test Docker, ownCloud or delivery to a live external service. The ratio computation and cross-task handoff are host work, so **this is not one complete configured TULGA workflow**, even though the resulting artifact is independently verified. The registered runtime arithmetic capability was not used for these host ratios. The result does not establish autonomous capability selection.

The historical official 1/4 is retained. The evaluator has a differently spelled destination and stricter column naming, and its strict departure bounds exclude exact endpoints contrary to the user instruction. Those discrepancies are evaluator limitations, separate from the present configured-runtime authorization failure.

## Recorded HR information collection

A configured public-API workflow reuses the historical three-recipient collection and interpretation steps from `results/workplace_autonomous_hr_v2/resume.json`. Contact routes are isolated fixtures; messages are not sent externally. We replay the **four previously recorded interpretation outputs** only when their observations match exactly, the recorded type is equivalent (`string`/`str`), and the original requirement remains in the request. The current prompts are not byte-identical to historical prompts, and replaying a recorded answer under a changed prompt is a fixture assumption, not evidence of equivalent model behavior. No new semantic answer is fabricated.

The runtime issued three fixture requests, was snapshotted while waiting, restored in a new agent instance, received all three recorded replies in reverse order, correlated them with recipients, and rejected duplicate deliveries. The recorded combined interpretation was replayed only when its input observations matched; the resulting recorded summary was written by a separate configured `write_file` task to a fixture JSON report and checked against the historical recorded interpretation. This is a generated diagnostic report, not a replay of the original external notification or an independently verified new HR assessment.

A separate deadline branch delivered one recorded reply, fired the existing timer with a simulated future time, and completed with two missing values instead of inventing replies. A later reply was accepted by the observation interface (`True`) but **did not change the completed collection output** in this test. Whether acceptance is the desired public API signal for a late event requires a separate interface decision; it is not evidence that the late reply was incorporated. The clock was advanced through the event manager for the fixture rather than waiting for a real deadline. This test does not establish multi-day service availability.

## Artifact workflows through the runtime

Both procedures use recorded action arguments and `TulgaAgent.execute` with two registered actions: fixture `download_document`, then the actual existing bounded edit library behind the recorded action contract. Source and output are distinct; temporary workspace validation rejects path escape and the remote source is explicitly allowlisted. This validates the fixture boundary, not live authentication, ownCloud ACLs or Docker permissions.

| Workflow | Runtime | Independent artifact check | Limits |
|---|---|---|---|
| PDF removal | Two actions completed; source bytes preserved | 39 → 17 pages; each retained page's extracted text matches the corresponding source page and the historical output | Page text is not a full rendering, signature, document catalog or attachment fidelity check. |
| Workbook correction | Two actions completed; source bytes preserved | 26 requested changes match recorded output; 1,078 unrelated cell values/styles and 25 formulas preserved; sheet names match | Supported openpyxl features only; formulas are not recalculated. |

The output names come from the original recorded action arguments, not from a hidden evaluator. These are complete *fixture runtime procedures*; they do not establish autonomous selection or authenticated external delivery.

## Reference utility

The experiment inspects literal arguments of successful recorded PDF and workbook action receipts against earlier recorded result values. It only treats unique exact candidates as eligible, verifies hydration and provenance/version in an isolated scope, and verifies rejection from another root. Matches may be incidental, including a path or common value; they do **not** prove semantic grounding.

| Observed argument category | Literal occurrences | Prior exact candidates | Unique / ambiguous | Unique literal / reference bytes | Exact hydration |
|---|---:|---:|---:|---:|---:|
| Short strings or identifiers, 8–64 characters | 31 | 18 | 7 / 11 | 246 / 421 | 7 / 7 |
| Longer strings, 65–4,096 characters | 2 | 0 | 0 / 0 | — | — |
| Structured objects | 25 | 0 | 0 / 0 | — | — |
| Numeric or boolean scalar, table, document >4,096 characters, binary artifact | No eligible literal argument observations in this sample | Unknown | Unknown | Unknown | Not tested here |

The action contracts in these traces encode paths and JSON arguments as strings, so the table does not measure binary transfer, embedded JSON documents, or all potential larger-object references. Longer strings are classified by size, not asserted to be identifiers. The [earlier sample](OFFLINE_ARCHITECTURE_EVALUATION.md) has a different trace selection and match threshold; do not add its counts to these. Existing `$ref` resolves already available authorized binding values. Procedural `$output` instead names an output that will exist after a declared predecessor; the current skill validator enforces dependency ordering, but that separate mechanism does not establish semantic identity or solve the sibling artifact authorization failure above. Scope, exact hydration and representation size were checked only on saved candidates; version and real cross-turn access remain covered by separate deterministic tests, not this two-trace sample.

## Ordinary Python comparison

The experiment also runs direct Python PDF and attendance procedures using the same source artifacts and libraries. The PDF procedure checkpoints the source and a JSON instruction file, then simulates restart by re-reading them before editing; the attendance procedure checkpoints parsed rows to JSON, restores them, calculates 18 metrics with standard Python and `Decimal`, and writes an XLSX. Both checks pass. Their checkpoints and local files are application-managed; there is no automatic task state, authorization boundary, event correlation, runtime receipt, external-effect reconciliation or provenance. The PDF editor itself still validates its input. These are simple offline examples, not implementations of every requested TULGA guarantee.

| Concern | Direct Python examples | TULGA configured paths tested |
|---|---|---|
| Workflow definition | 13 physical lines for PDF, 24 for attendance in this experiment | 31-line shared artifact case and 48-line attendance harness include fixture setup and verification; not directly comparable line-for-line. |
| Shared infrastructure | Python standard library, pypdf/openpyxl and application-authored checkpointing; no framework | Runtime, skill executor, bindings, event system, backend and artifact store; prior [complexity audit](OFFLINE_ARCHITECTURE_EVALUATION.md) counts 2,746 runtime and 2,644 adapter physical lines, including non-core code. |
| Validation and authorization | Editor-level PDF validation; application would need to add service/path permissions | Registered action contracts, scoped bindings and fixture path checks; the table grant is currently too restrictive for the tested sibling handoff. |
| Intermediates / provenance | Local data structures and explicit JSON; no automatic provenance | Bindings, action receipts, event records and artifact references; this attendance chain still requires host injection and fallback. |
| Waiting / restoration | Manual checkpoints in examples; no asynchronous reply workflow | Recorded collection restored while waiting and correlated out-of-order replies; expiration injected through the event manager. |
| Recovery | Application must implement it | Existing bounded recovery and effect classification; the table failure blocks rather than being silently ignored. |

These line counts include different scope and do not prove one approach is simpler overall. The plain examples do not provide feature parity. Conversely, TULGA's shared infrastructure and fixture backend are real maintenance costs and must not be excluded when assessing simplicity.

## Production dependency map and consolidation

The maintained public entry point is [`TulgaAgent`](../../tulga/agent.py), which instantiates [`WorkplaceEventAgent`](../../adapters/workplace/event_agent.py). The latter owns an existing [`TaskRuntime`](../../runtime/unified/core.py), registers backend action contracts, creates a `StatefulAgent`/`EventManager`, attaches `SkillExecutor`, and routes explicit reactive or procedural execution. Its actual dependencies are:

```text
TulgaAgent
  └─ WorkplaceEventAgent
      ├─ TaskRuntime → BindingStore → Binding / FileArtifactStore
      │   ├─ ActionRegistry / Action; ScopedStore → reference resolver
      │   ├─ frames, observations, receipts, events, agent_state, snapshot
      │   └─ information resolver and context builder
      ├─ reactive functions → task-local history, context views and actions
      ├─ SkillExecutor → SkillPlanner / EventManager → scoped child frames
      ├─ StatefulAgent → HybridAgent / EventManager (persistent event path)
      └─ registered workplace backend(s) → table, PDF, workbook capabilities
```

`runtime/execution_binding/store.py` also defines `ExecutionBindings`, used by historical diagnostics and benchmark paths; it is not the `TaskRuntime`'s authoritative binding store. `HybridAgent`, older workflow modules and benchmark adapters still have importers, so classifying all of them as dead code or deleting them would be unsafe. `SkillExecutor`'s recovery outcomes and the reactive error path are separate control implementations over the same runtime; no single uniform recovery implementation was established. Context builders exist in `TaskRuntime`, `HybridAgent`, workplace skill projection and reactive context; they have different consumers and cannot be merged safely merely because they share names. Artifact-backed table records and output descriptors add their own authorization tracking, which is the source of the demonstrated sibling handoff issue.

Low-risk priorities, without a new controller:

1. Reproduce the table output export/authorization mismatch in a focused deterministic test; design a narrowly scoped grant transfer tied to the already exported binding and verify denial across unrelated roots, stale versions and snapshot restore. Do not remove the grant check. This is a proposal, not a fix in this evaluation.
2. Consider a public, validated way for configured workflows to accept caller-provided artifact-backed inputs, using the same runtime store. Separately assess whether a general CSV-to-table action and deterministic output-to-workbook handoff are justified; do not disguise fixture parsing as an existing capability.
3. Review late-event API semantics and document whether `observe=True` means accepted for recording or consumed by a waiting task. Keep completed outputs immutable unless an explicit revision is requested.
4. Inventory callers and contract tests before consolidating context builders or recovery code. Keep historical modules and frozen source manifests until reproducibility has been demonstrated; no deletions are recommended from this investigation.

## Reproduction and limits

```bash
env -u OPENAI_API_KEY -u RUN_MODEL_TESTS .venv/bin/python -m experiments.offline_workflow_evaluation
env -u OPENAI_API_KEY -u RUN_MODEL_TESTS .venv/bin/python -m experiments.run_offline_regressions
```

The workflow script requires the ignored historical data and roster fixture in the manifest. It uses temporary directories, disables socket connection calls, and runs no official evaluator. The selected deterministic suite passed 75 tests with none skipped; during import LiteLLM's attempted public price-map connection was denied by the network guard and it fell back locally. This does not constitute a full regression suite. The fixture driver records four replayed historical model responses, not live model invocations. Source and outputs are kept local; no raw employee messages are included in this report.
