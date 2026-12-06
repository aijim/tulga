# Reference-only presentation diagnostic — 2026-12-06

One live synthetic run demonstrates that the model can select an optional reference and transfer the exact 17-row intermediate value without the rows appearing in its initial live request. It requested no inspection. This is feasibility evidence for this fixture, not general reference-selection accuracy, autonomous end-to-end planning, or a demonstrated token saving.

## Setup

The source table and spreadsheet fixture are the same synthetic data used in the [full-value diagnostic](LIVE_REFERENCE_TRANSFER_PROBE_20261206.md). The first `table_to_rows` decision was scripted, and only subsequent decisions used `gpt-6.2-sol` with medium reasoning. A replaceable experimental input mapper presented both source and intermediate bindings as metadata, including identity, type, structure, provenance, and incomplete-view notice. The underlying values and existing native `$ref` syntax remained available. The existing scoped `inspect_binding` operation was also offered; the task instruction did not require the model to use a reference.

Adding the inspection capability changes the available interface relative to the prior diagnostic, so this is not a strictly controlled presentation-only comparison. The frozen conditions, source hashes, safeguards and estimated cost are in the [manifest](../../benchmarks/manifests/live_reference_only_probe_20261206.json). No production code was changed.

## Offline checks

With socket connections disabled, fixture replays verified (1) direct reference transfer and (2) authorized full inspection followed by reference transfer. Both completed, preserved the exact underlying value and produced a workbook matching all 17 source rows. The first live-context request from the rehearsal contained none of the 17 unique synthetic row labels and included both reference syntax and the inspection capability. These are deterministic checks, not autonomous model results.

## Live result

Independent examination of the recorded first live request confirmed that none of the 17 unique row labels appeared anywhere in its prompt or tool schemas. The initial operation was scripted and is excluded from the live-call count.

1. The model called `write_spreadsheet` with `rows_json` set to `{"$ref":{"binding":"task:action_1","path":[]}}` and destination `/workspace/report.xlsx`.
2. The runtime resolved the reference to the exact serialized rows expected by the writer. The actual hydrated argument and complete request and response records are retained in the ignored local result directory.
3. The model completed after the write. Independent workbook inspection confirmed the header and all 17 rows exactly matched the source. There were no inspection calls.

The runtime reported completion. The run made two live model calls, with provider-recorded 3,423 input tokens, including 3,417 30-minute cache-write tokens and zero cached-input tokens, and 67 output tokens including zero recorded reasoning tokens. Under the experiment's stated pricing assumptions, estimated inference cost is **$0.0092245**; actual billed cost is unknown. The conservative settled budget ledger records $0.035235. There was no simulator or official benchmark evaluator.

Private execution evidence: `results/live_reference_only_20261206/` (`guard_journal/inferences.jsonl`, `provider_inferences.json`, `runtime.snapshot.json`, `result.json`, `independent_verification.json`, and workbook). These local records are not published. The pre-existing full-value run and all historical records remain unchanged.

## Interpretation and limits

The model chose the appropriate intermediate reference while its row values were absent from the first live context, and the writer received and preserved those values. It had a single suitable intermediate, meaningful task-specific metadata, a scripted producer operation, and a small synthetic task. The result does not establish reliable selection among competing objects, inspection behavior under ambiguity, autonomous procedure discovery, benchmark success, or a causal efficiency advantage. The offline inspections demonstrate operation feasibility only; they do not demonstrate that the live model would choose inspection when needed.
