# Shared information data flow and configured attendance

## Checkpoint and scope

The pre-change migration is locally committed as `a732685` (parent `825573d`). The checkpoint contains no ignored `results/` files; a staged credential-pattern scan found no matches. It is a local checkpoint, not a push. Historic scores, reports and private fixtures remain unchanged. This evaluation makes no paid inference or external service calls.

## Information and execution audit

The maintained unified runtime creates immutable `DataObject` records when resolving or updating ordinary bindings. A successful table transformation also registers an object. A binding contains task-local naming, scope, lifecycle and version metadata plus a reference; its value and object provenance are materialized when read. A later binding update creates a new object; earlier objects remain in the information store. Input values, semantic results and normal action results use this path. Receipts with an output binding generally contain `result_ref`; synchronous table receipts contain compact operation metadata and the object ID. Actions without an output binding may still put a result in a receipt. `DataObject.description` describes the object; `Binding.meaning` remains and can duplicate that description. No acquisition-intention field is required.

The resolver and artifact store are the authoritative object representation for unified-runtime binding values. This does **not** mean all access flows call the same authorization function on every read. A trusted host checks authorization before binding an object; subsequent `TaskRuntime.retrieve_binding` checks local scope and its internal loader materializes the bound value without repeating `InformationResolver.get_data`. The table backend and public artifact access perform additional checks. Those paths depend on the host maintaining a single trusted workspace and do not implement dynamic principal revocation or a multi-tenant security boundary. The legacy standalone `BindingStore.resolve_binding` is still used by the earlier prototype and its tests; it is not the unified runtime's value-resolution path. Historical τ² binding representations and several context builders remain. Nothing was deleted or archived merely because it looked old.

A supplied object ID or content hash is not treated as an access grant. The public `bind_information` API lets trusted host code authorize and associate a known object with an independent root task; it doesn't require the producing task to remain active. Direct model-supplied object IDs are not accepted by `process_table`, because the current runtime has no independent per-call trusted authorization context for that interface. Adding an unguarded direct-ID path would make an ID a bearer credential; a second permission or grant framework was outside scope. A local binding is therefore still required for host-to-task transfer. This is a limitation, not proof that direct authorized object access is impossible.

## Output flow

The audit found consumers of exported bindings in `$output`, public named outputs, completion contracts, collection partial outputs and general frame completion. This change does not add a second receipt-based output resolver. For **synchronous native skill steps**, the named output binding is created directly in the root task, rather than created in the child and transferred to the parent. The existing `$output` resolver consumes that binding after its declared predecessor completes; the bound value is the exact immutable result object. Failure leaves no resolved successful output. An explicit test patches `export_binding` to raise and verifies zero calls for the 14-step native workflow.

Asynchronous collection, information requests, partial-output recovery and general `TaskRuntime.complete_task` still export bindings; their existing lifecycle and completion contracts were not removed. Task hierarchy still controls child execution and cancellation, and named local bindings remain necessary for model context and existing output contracts. A future receipt-only resolver would have to replace—not coexist with—these consumers and preserve authorization, historical evidence and restoration. It was not introduced here.

## Generic deterministic operations

The existing table backend now provides bounded `parse_csv_table` and `table_to_rows` registered capabilities, and the existing `process_table` operation supports bounded derived time differences, time ranges, time comparisons and decimal division. CSV requires an explicit exact schema and rejects missing, malformed and oversized input. Time operations accept same-day `HH:MM` values and reject negative/overnight differences rather than guessing dates. Decimal division requires an explicit scale and rounding precision (0–12 places, half-even). Spreadsheet numeric conversion is explicit, rejects values exceeding 15 significant digits or failing a decimal round-trip, and uses the existing `write_spreadsheet` action. Text beginning with spreadsheet formula triggers is escaped. XLSX numeric cells use binary floating point, so this is bounded decimal rounding followed by Excel-compatible representation, not arbitrary-precision storage in XLSX.

These are general reusable capabilities; no attendance-specific runtime action or generated Python/SQL was introduced. Existing Pandas and OpenPyXL dependencies were already present in the workplace configuration. Capability registration and deterministic tests do not demonstrate autonomous selection or general task accuracy.

## One-task configured attendance

[The executable oracle fixture](../../experiments/configured_attendance_offline.py) uses one public `TulgaAgent.execute` task with 14 registered native steps: acquire/read both source files, parse CSV, join the recorded roster, derive time metrics, aggregate employees, compute employee means, aggregate departments, compute department means, render workbook rows and write the requested XLSX. Intermediate values travel through runtime object-backed `$output` bindings. The only host preparation is the roster input fixture, transcribed from previously recorded replies before execution. No host parsing, intermediate binding injection, fallback aggregation or ratio calculation occurs after task submission. The local fixture backend substitutes for workplace services; real authentication and service availability are not tested.

The [sanitized result](configured_attendance_20261205.json) records runtime completion, zero model calls, zero native export calls, the exact requested filename and headers, six department rows, 18 independently checked metrics and unchanged source bytes. The inclusive 17:30 and 18:00 boundaries are also tested independently. Output metrics match the prior independent calculations to `1e-8`; the source roster and expected checks are frozen private fixtures. This is a configured oracle execution, not evidence of model planning or an official benchmark success. The historical attendance score remains 1/4. The task's filename, column spelling and inclusive time boundaries differ from the archived evaluator's assumptions; no evaluator was modified.

## Complexity and remaining work

Physical Python-line counts by directory, comparing pre-migration `825573d`, the shared-object checkpoint `a732685`, and the current working tree:

| Directory | Before | Checkpoint | Current |
|---|---:|---:|---:|
| `runtime` | 2,746 | 2,840 | 2,887 |
| `tulga` | 168 | 184 | 184 |
| `adapters` | 2,644 | 2,640 | 2,709 |
| `agent`, `workflows`, `actions`, `context` combined | 404 | 404 | 404 |

These simple directory counts include prototype or adapter code and are not a precise maintained-production SLOC metric. The current runtime/facade/adapter total is 222 lines higher than the pre-migration snapshot, largely due to object handling and new data operations. The object model and native handoff are clearer, but the implementation has **not** been shown to be smaller. Redundant binding meaning, authorization checks, generic frame exports, historical standalone bindings and overlapping context constructors remain. Keep them until their actual consumers are replaced and their security semantics tested; a conceptual cleanup alone is not a justification to remove them.

## Verification and reproduction

The offline suite ran 335 tests with one opt-in test skipped; the isolated Temporal prototype module was excluded. After the final table-output validation check, 79 focused regression tests passed. Socket connections were disabled; LiteLLM's attempted public price-map fetch was blocked and it used the local fallback. No paid calls were made. The [manifest](../../benchmarks/manifests/configured_attendance_oracle_20261205.json) records the checkpoint and hashes of current sources and selected local fixtures; the current sources are uncommitted and the manifest is not a complete environment lock. A frozen executable source copy is stored under ignored `results/configured_attendance_oracle_20261205/source`; its fixture links point to the existing ignored local records. The frozen copy was executed from outside the repository. Original private fixtures are not committed.

```bash
env -u OPENAI_API_KEY -u RUN_MODEL_TESTS .venv/bin/python -m experiments.configured_attendance_offline
```
