# Offline hybrid execution and architecture consolidation

This evaluation uses fixture decisions, recorded observations and deterministic operations. It does not run a model, official evaluator, simulator or external service. The attendance and shared-information milestone was checkpointed locally at `0bc6789`, preserving `a732685` and earlier history. A staged pattern scan found no credentials; ignored operational traces and snapshots were not committed. The current evaluation adds scripts, tests and sanitized results, and extends the HR fixture with an optional deterministic prefix; it changes no production controller or information mechanism. The prior attendance manifest continues to identify its frozen source copy, not the modified current fixture script.

## Current execution boundaries

`TulgaAgent.submit(..., execution_mode='reactive')` uses the flat reactive loop. Its model decisions select a **registered action** or return a response; it does not dispatch `SkillExecutor` skills or install a configured workflow as one of its native decisions. A backend may deliberately expose a capability with similar behavior, but that is an action contract, not general built-in skill composition. `TulgaAgent.execute` installs a configured plan into the existing skill executor; autonomous mode asks the existing skill planner for one. `WorkplaceEventAgent` coordinates all three through the same runtime, registry, information objects and event manager.

The [offline composition fixture](../../experiments/offline_hybrid_execution.py) demonstrates a supported host-orchestrated sequence, not automatic mode selection:

1. A fixture reactive decision calls registered `process_table` and finishes.
2. The host starts a configured task and uses `bind_information` to associate the result object's ID with its local input name. The configured task executes a table operation without inference.
3. The agent is saved and restored. The host submits another reactive task, binds the procedure's result object and supplies fixture decisions; the exact table is processed again.

All three tasks completed and the object transfer was exact. Four fixture decisions were supplied; there were zero live model calls and two explicit host handoffs. The procedure did **not** return control to the same reactive task automatically. It returned an object through task outputs, which the host used to start a separate task. The tested capability registry did not expose skill names as actions.

For event-driven execution, the same experiment runs the [historical HR fixture](../../experiments/offline_workflow_evaluation.py): three recorded replies are routed out of order after a snapshot restore, duplicate delivery is rejected, and four recorded semantic outputs are replayed against exact observations. The same configured procedure first executes a deterministic recipient count, then replays the recorded semantic outputs. A separate simulated deadline retains two missing replies; a later event was accepted for recording but did not alter the completed output. The final diagnostic report is written by a separate configured task. The current prompt was not byte-identical to the historical one, so replay does not establish a new model decision or semantic equivalence.

Bounded recovery is covered independently by `tests.test_download_effect_recovery`: a fixture replanning callback corrects a verified pre-effect failure while preserving an earlier result and a snapshot preserves the classification; an uncertain write blocks without a blind second mutation. The callback is host/test-supplied, not evidence of autonomous recovery. The [sanitized hybrid results](offline_hybrid_execution_results_20261205.json) record these fixture limitations.

## Configured versus autonomous plans

| Case | Configured or verified procedure | Earlier autonomous evidence | Supported diagnosis |
|---|---|---|---|
| Attendance | Current oracle uses 14 native steps: fixture acquisition, typed CSV parsing, join, bounded time derivation, employee and department aggregations, explicit decimal division, row rendering and workbook writing. Zero model calls; 18 metrics checked. | In `results/workplace_modes_20261205/runs/hr-check-attendance-multiple-days-department-with-chat/P/trajectory.json`, trace 11 proposed 17 individual calculations; traces 13–14 proposed 30/26 steps, including 23 exact calculations, 17 using `division`; trace 15 proposed 24 steps. The run produced no requested workbook. | Earlier `process_table` was visible, but generic CSV parsing, time derivation and table-to-workbook data flow were not all available. The alias `division` was then rejected. Clarification exhaustion and invalid dependencies also occurred. This is both a capability/contract limitation and a model-generated expansion; the reason the model did not choose grouping is unknown. The new capabilities and alias are verified deterministically, not retested autonomously on this task. |
| Attendance, earlier task-correctness regression | The later configured task completes with one task and no native export. | The rejected earlier combined plan exceeded 30 steps; later active-fragment archival avoided that exact rejection. Another procedural run wrote formulas, but spreadsheet recalculation was not independently verified. | Plan-size validation and unverified formula recalculation are separate from grouped-data capability selection. |
| Workbook correction | The deterministic editor preserved 25 formulas and 1,078 checked unrelated cells in a recorded oracle replay. | Current P scored 6/6 and preserved checked content; H/R scored 4/6 and missed an answer. | One procedural run provides a promising artifact result, not a causal attribution to shared state. |
| Employee budget | Earlier independent check found three observed totals and budget judgments correct. | Both agents scored 1/4 with task-specific evaluator formatting/navigation issues. | Do not infer plan superiority or replace official scores. |
| Income report | The configured attendance workflow says nothing about semantic extraction of financial reports. | P sent eight full filings to one interpretation and then repeated the same large material in three replans. Provider-reported inputs were 740,582, 748,086, 749,902 and 751,600 tokens; the task did not finish. | Document selection and planner projection were concrete costs; the offline projection has not been validated as an equally accurate autonomous run. |

Detailed source references and caveats are preserved in [procedural diagnosis](PROCEDURAL_CONTEXT_DIAGNOSIS_20261205.md), [workplace comparison](WORKPLACE_EXECUTION_MODE_COMPARISON_20261205.md), and [shared-information completion](SHARED_INFORMATION_COMPLETION_20261205.md). Official results are unchanged, and runs from different source versions or simulator replies are not treated as matched.

## Large-object transfer and context

The [offline reference fixture](../../experiments/offline_hybrid_reference.py) creates seven synthetic objects, binds them in a task, and substitutes an oracle-selected `$ref` into a registered deterministic action. Each value hydrates exactly; authorized object retrieval matches, another task's local binding lookup and a different principal are denied, and provenance exists. This is **oracle substitution**, not voluntary model reference selection. The reference is to a local binding which points to an object, not a bare object ID. No external side effect is executed. [Machine-readable measurements](offline_hybrid_reference_results_20261205.json) contain no raw data.

| Synthetic value | Literal argument bytes | Binding-reference argument bytes | Full context estimated tokens | Auto view estimated tokens | Complete in auto view? |
|---|---:|---:|---:|---:|---|
| Scalar | 14 | 55 | 39 | 52 | Yes |
| Short identifier | 25 | 55 | 44 | 57 | Yes |
| Structured record | 73 | 55 | 60 | 73 | Yes |
| Small table | 365 | 55 | 162 | 175 | Yes |
| Large table | 163,955 | 55 | 59,054 | 211 | No |
| Document text | 200,014 | 55 | 32,038 | 122 | No |
| Eight-document collection | 192,117 | 55 | 48,064 | 439 | No |

Token counts are local `o200k_base` estimates of synthetic JSON, not provider usage, cost or evidence that a model would choose the same action. The generated data are repetitive, so savings do not generalize automatically. The complete objects remain accessible to the authorized fixture through the resolver even when the auto view is explicitly incomplete. The experiment does not establish that an LLM can identify missing information, inspect it, ground a reference correctly or complete a real task. Small values can cost more when represented by a reference or view metadata.

## Production consolidation audit

The public path is `TulgaAgent` → `WorkplaceEventAgent` → one `TaskRuntime`, its action registry, information resolver, artifact store and event/skill/reactive logic. `runtime/execution_binding/store.py` and the standalone value-backed `BindingStore` interface also serve historical/prototype paths; the unified runtime uses the information-object resolution path. The current binding retains IDs, names, type, scope, visibility, validity, version, data references and some meaning/provenance state; old intention and semantic bookkeeping fields were removed. `Binding.meaning` can still duplicate `DataObject.description`.

Authorization remains distributed: trusted workspace context and object authorization hashes, task-local binding scope, table input checks, public artifact checks and external adapters each protect different boundaries. Internal binding materialization follows a previously authorized association and does not call `get_data` on every read; it is not a multi-tenant or revocation boundary. Artifact hashes do not grant access. Merging these checks without a demonstrated equivalent authorization contract would weaken isolation.

Several context serializers exist: the flat reactive prompt, `TaskRuntime.build_context`, hybrid planner context, workplace procedural projection and benchmark-specific renderers. They serve different consumers and have different visibility guarantees. Procedural large-object previews are conditional on available inspection; exact stored values remain accessible. Automatic native step-output export was removed in the checkpoint, but asynchronous and general frame exports still support reply and completion lifecycles. Automatic acquisition caching is opt-in and is not required for normal shared-object creation. No production code was removed during this evaluation because the audit did not establish a safe replacement for these remaining responsibilities. The earlier [complexity assessment](SHARED_INFORMATION_COMPLETION_20261205.md) reports that the migration and new capabilities increased runtime/facade/adapter physical line counts by approximately 222 versus `825573d`; the conceptual design is clearer, but a smaller implementation is not demonstrated.

## Local model preparation and priorities

`OpenAICompatibleClient` accepts a configurable base URL and uses the OpenAI SDK's chat-completions text interface; its `complete` method does not expose a native-tool-call response as a TULGA decision. Native tool versus JSON transport would need a small separate diagnostic adapter or direct SDK invocation with a compatible server; it must not be represented as already supported by the current controller. `OpenAIResponsesClient` likewise expects a compatible Responses endpoint. Local Hugging Face cache inspection found Qwen model weights, and no `ollama` or `llama-server` executable was found; running endpoints and model suitability were not checked. No local inference was launched.

The [local probe protocol](../../benchmarks/manifests/local_decision_probe_protocol_20261205.json) freezes seven historical context pointers and hashes for clarification, grounding, deterministic arithmetic, grouped planning, large-document context, reference arguments and inspection. It specifies paired transport/access conditions but does not itself render all variants or implement a native-tool bridge. Raw contexts stay in ignored results. The [probe preparation script](../../experiments/prepare_local_decision_probes.py) only reads and hashes records; no model is called. Future local experiments must use fixed equivalent authorized capabilities and evidence within each pair, report interface and context differences, measure decision accuracy separately from task success, and avoid comparing local-model outcomes as if they were matched to historical paid-model runs.

Prioritize future experiments as follows: (1) replay a small set of fixed decisions with equivalent evidence and inspect actual request snapshots; (2) compare voluntary literal/reference choice against forced-oracle hydration on large data; (3) compare reactive and procedural modes on matched completed repetitive tasks; (4) test live event restoration only under an explicitly authorized service setup. Freeze models, source and conditions beforehand. No broad benchmark batch is implied.

## Verification and reproduction

The selected offline suite excluding the isolated Temporal prototype module ran 337 tests with one opt-in test skipped. The recorded HR fixture is available locally; when absent its hybrid test skips rather than fabricating responses. Python socket connections were disabled; a LiteLLM import attempted to fetch its public pricing map, the connection was blocked, and the local fallback was used. No local, paid, simulator or evaluator inference was invoked. The [source and fixture manifest](../../benchmarks/manifests/offline_hybrid_evaluation_20261205.json) hashes the checkpoint, scripts and selected private source records; private content is not committed. It is not a complete environment lock.

```bash
env -u OPENAI_API_KEY -u RUN_MODEL_TESTS .venv/bin/python -m experiments.offline_hybrid_execution
env -u OPENAI_API_KEY -u RUN_MODEL_TESTS .venv/bin/python -m experiments.offline_hybrid_reference
env -u OPENAI_API_KEY -u RUN_MODEL_TESTS .venv/bin/python -m experiments.prepare_local_decision_probes
```
