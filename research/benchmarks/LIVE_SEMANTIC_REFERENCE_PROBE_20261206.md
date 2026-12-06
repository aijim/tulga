# Semantic reference selection diagnostic — 2026-12-06

In one live synthetic diagnostic, the model selected the requested department-statistics object from three compatible row objects without inspecting their values. The runtime resolved the reference exactly, and the resulting workbook matched all 17 expected rows. This demonstrates feasibility in this scenario, not general semantic grounding accuracy or autonomous end-to-end task success.

## Setup

The diagnostic reused the prior synthetic 17-row spreadsheet fixture, existing native reference syntax, scoped inspection capability and independent workbook verifier. Three **scripted** `table_to_rows` calls produced three string-valued JSON row objects. The other two synthetic source tables were independent fixtures; they were not used to derive the statistics table. No model generated the three producer calls.

| Binding | Description shown to model | Producing provenance |
| --- | --- | --- |
| `task:action_1` | Raw employee attendance records, serialized as spreadsheet rows | `table_to_rows` on synthetic raw attendance table |
| `task:action_2` | Department attendance statistics, serialized as spreadsheet rows | `table_to_rows` on supplied synthetic statistics table |
| `task:action_3` | Employee department membership records, serialized as spreadsheet rows | `table_to_rows` on synthetic membership table |

Each candidate was type `str`, with column names, row count, identity and source metadata. The three underlying source tables were also represented by metadata. The user instruction requested a spreadsheet containing department attendance statistics without identifying a binding or requiring a reference. Authorized inspection was available, as were other registered actions. No production component was changed.

[The frozen manifest](../../benchmarks/manifests/live_semantic_reference_probe_20261206.json) identifies the executable source hashes, model settings and stopping rules. One live run was capped at three model calls, 1,024 output tokens per call, 100,000 request bytes and a $1 conservative reservation. Comparable short requests were estimated below $0.10; this estimate is not a billing guarantee.

## Offline verification

A socket-disabled fixture replay verified that all three candidate bindings had the same computational type, the relevant values were stored intact, the initial live-decision request exposed no synthetic row labels in either prompt or tool schemas, and inspection and reference interfaces were available. A scripted selection of the statistics reference hydrated the exact value and produced the expected workbook. The previous reference-only diagnostic also tested the existing authorized inspection path offline. These checks do not demonstrate autonomous semantic selection.

## Live execution and independent verification

The recorded first live request showed all three descriptions and contained none of the 17 unique synthetic labels from any source. The model called `write_spreadsheet` with:

```json
{"path":"/workspace/report.xlsx","rows_json":{"$ref":{"binding":"task:action_2","path":[]}}}
```

The selected object was the statistics object; there were no inspection calls. The writer received the exact stored statistics row string. Independent workbook inspection verified the header and all 17 data rows. The runtime then completed. The actual request, resolved input, execution receipts and workbook remain in the ignored local directory `results/live_semantic_reference_20261206/`; the public report contains no private runtime snapshots.

The two live calls recorded 5,423 input tokens, including 5,417 30-minute cache-write tokens and zero cached-input tokens, and 75 output tokens, including zero recorded reasoning tokens. Applying the experiment's assumptions of $2/million ordinary input, $2.50/million 30-minute cache writes, $0.10/million cache reads and $10/million output gives an estimated **$0.0143045**. The conservatively settled ledger amount is $0.055355; actual billed charges are unknown. There were no simulator or evaluator calls.

## Interpretation

The model distinguished three same-type objects with clearly different descriptions and selected the one that matched the requested content. The result does not isolate which metadata field drove its decision: descriptions and columns both provide relevant cues. One sample with an unambiguous task cannot establish robustness to misleading metadata, near-duplicate descriptions, varying provenance, ambiguous instructions or changes in object order. It also does not show that the model will inspect when information is needed, or demonstrate a cost advantage. The selected values were synthetic and the producer actions were scripted.

Previous diagnostics and evidence remain unchanged. A later small diagnostic could investigate same-description objects differing only in provenance or a task that requires inspection; neither is implied by this result.
