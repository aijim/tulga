# Engineering consolidation

The post-held-out analysis and experimental workbook modification were already committed and pushed together as `78e987b`. That public commit was preserved; splitting it would rewrite published history. Frozen source manifests and benchmark results have not been changed. This stage makes no claim about benchmark improvement and uses no paid model evaluation.

## Artifact-backed table capability

`TableProcessingBackend` is an optional backend for the existing `CombinedBackend` and `WorkplaceEventAgent`. The event agent attaches its existing runtime to backends and the existing frame-activation hook supplies the active scope. It adds one registered `process_table` action; it introduces no scheduler, interpreter, state store, unrestricted Python or SQL. Attach it when constructing the workplace backend, and enable the existing runtime artifact store before executing:

```python
backend = CombinedBackend(existing_workplace_backend, TableProcessingBackend())
agent = WorkplaceEventAgent(client, backend)
agent.runtime.enable_artifacts(artifact_root, threshold=1)
```

A binding must be visible in the active frame and hold an artifact-backed typed table, including a properly authorized shared information object backed by an artifact. The backend accepts a binding ID, not a raw artifact ID. An earlier operation's result descriptor may be used through a visible binding only if its producer is the current frame or an ancestor; sibling result sharing therefore needs an explicit supported publication/export path and is not implied by the content hash. Inputs and output are immutable content-addressed artifacts. Results include schema, byte size, row count, and a provenance record containing input bindings and references, operation specification, frame, execution ID and output reference. Runtime receipts and snapshots remain authoritative. Artifact roots must persist across restarts.

Table representation:

```json
{"schema":{"employee":"string","hours":"integer","cost":"decimal"},"rows":[{"employee":"Alice","hours":4,"cost":"10.25"}]}
```

Values must exactly match the declared schema. Decimal values are strings with at most 24 integer and six fractional digits; numbers cannot be binary floats. Integer values are bounded; results must also fit the input value limits. Aggregation uses Pandas object values and a 64-digit decimal context; decimal output remains a string and no currency rounding is applied. Values and schemas are preserved or validated at every operation. Columns are unique, named and limited to 64; input and output each have at most 10,000 rows and 5 MB of serialized content. Filters and joins have bounded specifications. No implicit truncation occurs. Missing policy is **required**: `reject` fails on any missing input or join result; `drop` drops such rows and reports the count. It is intentionally coarse: it applies to the entire row, not only referenced fields. A left join with unmatched rows therefore fails under `reject` or drops them under `drop`.

`spec_json` contains `operation`, `missing`, and exactly the fields for one operation:

* `select`: `columns` is a list of column names.
* `filter`: `filters` contains `{column, operator, value}` entries combined with AND; operators are `eq`, `ne`, `lt`, `le`, `gt`, `ge`.
* `sort`: `sort` contains `{column, ascending}` entries.
* `group_aggregate`: `group_by` contains column names (an empty list aggregates the whole table); `aggregates` contains `{column, function, as}`, where function is `sum`, `count`, `min` or `max`. Sum requires integer or decimal values. Count counts nonmissing rows after the missing policy.
* `join`: `join` is `{keys, how, cardinality}`, using same-named, same-typed keys, `inner` or `left`, and `one_to_one`, `one_to_many` or `many_to_one`. Non-key column name overlap and many-to-many joins are rejected. `right_binding` is required only for this operation; use an empty string for all others. Combined input rows are bounded before joining; Pandas validates cardinality.

This interface is deliberately narrower than Pandas. It does not infer table types or extract tables from spreadsheets, handle arbitrary formulas, accept nullable output, compute means or round currency. Output artifact references must not be accepted as authority without a visible binding and a recorded grant. This local prototype does not provide OS-level CPU or memory isolation, a multi-tenant identity system, or guarantees against hostile input exhausting resources inside third-party parsers. [Pandas documents merge validation](https://pandas.pydata.org/docs/reference/api/pandas.merge.html); this implementation imposes its own stricter bounds and missing policy.

## Artifact operations and library assessment

* **Creation versus modification:** `write_spreadsheet` creates a workbook. `modify_workbook` makes explicit cell edits to a new output file, leaving the source intact; supported formulas, sheet names and basic formatting are covered by tests. The destination is created exclusively, not overwritten. The operation rejects several unsupported workbook features, but this is not comprehensive lossless preservation; [openpyxl warns that some existing shapes may be lost](https://openpyxl.readthedocs.io/en/stable/tutorial.html).
* **PDF page removal:** `remove_pdf_pages` uses pypdf to copy retained pages into a distinct new file and retain ordinary string metadata. It validates 1-based page numbers, bounds sizes/counts, rejects encrypted files and any AcroForm, refuses overwrite and does not mutate the original. It does not promise to preserve the original document catalog, outlines, attachments, tags, signatures or all annotations. It is a page-copy operation, not a fidelity-certified editor. For documents needing those structures, use a specialist tool and independent validation.
* **PDF forms:** pypdf supports [form-field updates](https://pypdf.readthedocs.io/en/stable/user/forms.html), but supported fields, appearance generation, XFA, signatures and viewer compatibility need explicit handling and validation. No form-filling capability is implemented; do not substitute page cloning for it.
* **Text and visual document access:** existing `read_pdf`/`read_pdf_page` and `VisualDocumentBackend` use text extraction and bounded `pdftoppm` rendering respectively; visual interpretation is model-assisted. Extracted text does not establish handwritten recognition. Original PDFs and rendered images can be held as artifacts. PDF parser and rendering bounds do not constitute sandboxing.
* **Spreadsheet inspection:** `inspect_workbook` supports bounded worksheets/cell ranges and uses cached formula values (`data_only=True`). It is not formula evaluation; caches can be stale or absent. The modification operation preserves formulas on supported files but does not recalculate them.

`requirements-workplace.txt` now includes Pandas and pypdf; install the existing runtime/analysis dependencies as well. These new capabilities are post-baseline; none was used in the frozen comparison.

## Reactive backend and control ownership

The history benchmark is an independent sequential history loop; the existing `WorkplaceAgent` and `WorkplaceEventAgent` have different controllers but can share the same capability backends. The small `CombinedBackend.attach_runtime` integration reduces backend-specific runtime wiring and uses the existing frame activation. It does not merge controllers or make the history baseline part of the unified runtime. Callers still choose the execution path explicitly.

An isolated [OpenAI Agents SDK](https://openai.github.io/openai-agents-python/agents/) reactive adapter is a plausible future replacement for the history control loop: map only registered, authorized capabilities to [function tools](https://openai.github.io/openai-agents-python/tools/), route every invocation through existing validation/broker and evidence recording, and disable SDK sessions as an independent authoritative task store. The SDK runner would own only transient model/tool iteration; TULGA would own durable bindings, artifact references, receipts, policy and authorization. Provide a bounded model/action budget, redaction, and an explicit handoff of waiting operations. The SDK is not installed and this adapter is not implemented or verified here. Before adopting it, compare prompt and model settings, tool schemas, side-effect reconciliation, asynchronous handoff, snapshot behavior and output accounting against the existing reactive path. Do not wrap a second persistent conversation store around TULGA by default.

## Temporal assessment

The isolated `experiments/temporal_prototype` already maps correlated events to signals, independent reply waits to child workflows, deadlines to durable timers, and TULGA skill execution to activities carrying a runtime snapshot. Tests exercise restart, timeout and event correlation with a synthetic interpreter and simulated messenger. Temporal [records workflow events and timers for replay](https://docs.temporal.io/workflows); it could replace parts of the custom scheduler's waiting, timer persistence and process-restoration plumbing, not semantic planning or information validation.

The prototype does not establish workplace equivalence: it serializes snapshots through workflow/activity data, uses synthetic services, and configures a single activity attempt. Real migration must address snapshot size, event and action correlation, frame/resource ownership, authorization, budget persistence, ordering, partial-result recovery, safe read retry, and reconciliation of uncertain external side effects. Temporal does not make a non-idempotent external action exactly once. Decide which component is authoritative for each lifecycle transition before integration; avoid concurrent authoritative schedulers. Compare operational complexity, observability, dependency management and failure recovery before replacing the native path. No migration was performed.

## Complexity and remaining duplication

The change adds two narrow operations and one backend integration hook; it does not remove an existing controller. Shared broker, action contracts, artifact store, redaction and evidence remain the desired boundaries. The standalone history loop still duplicates contact discovery and request handling from the workplace event agent; extracting them safely requires equivalent authorization, receipts, timeout and benchmark-interface behavior, and was not attempted here. Skill and reactive control loops remain separate. A model SDK adapter, PDF form filling, richer grouped operations, durable multi-process processing, and formal semantic verification are not implemented. The added processing code and dependencies are a maintenance cost, not a demonstrated simplification or efficiency win.
