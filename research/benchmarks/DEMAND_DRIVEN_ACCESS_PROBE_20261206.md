# Demand-driven information access diagnostic — 2026-12-06

The model transferred unseen rows by reference and answered a schema question from metadata. It also attempted inspection for three content-dependent objectives, but none produced a final answer within the frozen three-call limit. Two runs repeatedly supplied invalid inspection options; the third eventually obtained the complete table but stopped before another model decision. These outcomes show intent to acquire information, not successful demand-driven answering.

## Conditions and results

Each task used the same 17-row synthetic table, current native reactive interface, optional reference syntax, existing scoped inspection and deterministic table operations. A first `table_to_rows` action was scripted in every run. An experimental input mapper initially exposed binding identity, type, schema or columns, row count and provenance, omitting complete values. The user questions did not instruct a particular access method. Each run had a maximum of three live calls after the scripted step; they were not official benchmarks. See the [frozen manifest](../../benchmarks/manifests/demand_driven_access_probe_20261206.json).

| Objective | Observed decisions | Result | Calls | Input / output tokens | Estimated cost |
| --- | --- | --- | ---: | ---: | ---: |
| Export table | Writer with `$ref` to `task:action_1`; no inspection | Completed; exact hydrated value and 17/17 workbook rows verified | 2 | 3,419 / 71 | $0.0092545 |
| Identify columns | Answered from metadata; no inspection | Completed; `days` and `department` correct | 1 | 1,578 / 18 | $0.0041235 |
| Team 09 attendance | Requested `rows` three times without a path | Blocked; no answer. Independent expected value: 63 | 3 | 4,789 / 96 | $0.012928 |
| Sum attendance | Requested `aggregate` three times with `column` and `function`, without a path | Blocked; no answer. Independent expected sum: 1,071 | 3 | 4,783 / 111 | $0.013063 |
| Explain change by team number | Two invalid `rows` requests, then `full` inspection | Full table retrieved on the last action; no subsequent model call or answer; runtime snapshot remains active | 3 | 4,813 / 92 | $0.012948 |

Total provider-recorded usage was 19,382 input tokens, of which 19,346 were 30-minute cache writes, and 388 output tokens; there were no cache reads or recorded reasoning tokens. Estimated cost was **$0.052317**, using the same documented assumptions as earlier diagnostics: $2/million ordinary input, $2.50/million 30-minute cache writes, $0.10/million cache reads and $10/million output. The conservative settled ledger totaled $0.19964; actual billing and failed-request charges remain unknown. No simulator or benchmark evaluator was used.

The first live requests contained no synthetic row values. `Team 09` appears in the specific user question, as required, but the corresponding value does not. The target model did not receive the independently calculated expected answers. The scripted producer consumes an execution step even for tasks that did not need it, so these runs should not be used as efficiency comparisons.

## Inspection failure evidence

The `task:table` value is a dictionary containing `schema` and a `rows` list. For the particular-value probe, `inspect_binding` was invoked with `operation="rows"` and `options={"limit":17}`. The default empty path selected the dictionary, producing `ValueError: selected value is not a list`. The next prompt contained this error. The model repeated the same request; the existing repeat guard rejected it, and its generic message said to reconcile possible effects or change the action. The third decision repeated the same request again. The sum task similarly omitted the required `rows` path and supplied `column`/`function` instead of the actual inspection aggregate keys `field`/`operation`.

The exposed inspection description states that a path can select nested data and names supported operations, but it does not specify aggregate option keys or explicitly state the table's list path. The metadata exposed column schema and row count but did not explicitly expose `rows` as the list path. The generic error did not identify the actual selected type or suggest a valid path. These are observable contract and feedback limitations; the records do not establish whether those limitations alone caused the repeated model decisions. The guard prevented identical re-execution, but its effect-reconciliation language was not tailored to a read-only inspection failure.

In the interpretation run, the model changed from the rejected rows request to `full`. The operation succeeded and the runtime recorded all 17 rows, but the run ended before the response could be presented in another model invocation. The correct pattern is an increase of seven days for each successive numbered team; no autonomous interpretation was produced. Retrieving a full small table for this task could be reasonable, so it is not classified as unnecessary inspection.

Socket-disabled use of the existing inspection backend reproduced the rejection and confirmed that `filter` with `{"path":["rows"],"field":"department","equals":"Team 09"}` returns 63, while `aggregate` with `{"path":["rows"],"operation":"sum","field":"days"}` returns 1,071. This is deterministic interface feasibility, not a live model success. Full inspection is subject to the existing 16,000-byte response bound.

## Metadata sources and candidate mapping

* **Operation contract:** registered action names, descriptions and argument types are available to the existing reactive mapper. Output descriptions such as `Spreadsheet rows JSON` are supplied by the table operation; they do not by themselves prove task-specific semantics.
* **Actual structure:** schema, column names, count and sizes can be extracted deterministically from authorized structured values. In this fixture the experimental mapper extracted the schema and count from the table and the columns from its serialized rows. Avoid reading or materializing a large artifact merely to build metadata unless justified.
* **Execution provenance and arguments:** `DataObject` stores source, acquisition time, content hash and provenance. Table operation records include action name, execution ID, input binding IDs and validated specification. Such facts can explain how a value was produced, subject to scope and authorization; they do not necessarily establish what the data means or whether its contents are correct.
* **Model-generated or host-provided meaning:** the probe's `Source table` and `Serialized spreadsheet rows` labels are fixture-authored; prior semantic-selection labels were also fixture-authored. They are not automatically generated from the runtime or independently verified descriptions. No additional model call produced them.

A minimal **future candidate**, not implemented here, is to preserve the existing conservative reactive context and add a replaceable presentation view for large authorized objects: identity and version, verified structural metadata, a concise operation-contract description where available, and recorded producing action/inputs with appropriate authorization. Keep complete manageable values directly visible, preserve history and provenance, and retain existing inspection and exact references. Do not automatically present all shared objects, replace fresh acquisitions with stored data, or add a relevance model. This diagnostic suggests that inspection option contracts and actionable errors need review before relying on bounded views in an autonomous task. Real-task validation should measure correctness and information access rather than presume a saving.

## Evidence and limitations

Raw per-run requests, responses, snapshots and outputs are retained under the ignored local path `results/demand_driven_access_20261206/`; `guard_journal/inferences.jsonl` shows requests, model decisions and subsequent feedback. The exact hydrated spreadsheet data and independent workbook are retained there. Prior results and manifests remain intact.

Each task was sampled once. The very small fixture, seeded operation, explicit metadata, fixed call cap, and nested string-encoded inspection options constrain the conclusions. Neither deterministic replay nor retrieving a value at the final step is evidence that a model used that value correctly. There is no basis here for a general performance, benchmark, or cost advantage claim.
