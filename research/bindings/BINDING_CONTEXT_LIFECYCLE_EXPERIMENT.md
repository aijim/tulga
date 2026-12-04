# Binding transfer and completed-context lifecycle

The preceding selective-access and discovery work was committed as `152e0d8`. These follow-ups use the existing TULGA v0.1 runtime at `c840ef5`; no production runtime, planner, or official benchmark evaluator was changed. The model probe is a small **synthetic controlled diagnostic**, not an official benchmark task or a general performance result. The one-run-per-condition sample is too small for statistical claims. Raw model traces are retained in the ignored `results/cross_benchmark/context_lifecycle_probe_v01.json`.

## Direct transfer between actions

`experiments.binding_transfer_diagnostic` uses the existing task runtime, scoped bindings, artifact store and `$ref` argument resolution. A synthetic source action produces a 2,000-row table (89,859 serialized bytes). A completed child exports the table binding to its parent; the runtime is saved and restored; a destination action receives the complete data through an explicit binding reference. The host verifies exact equality and a SHA-256 digest, one successful destination call, artifact-backed storage and rejection of access by an unauthorized sibling. The illustrative semantic binding view contains only identity, type and size.

No model was invoked in this test. It demonstrates exact **host-configured** runtime data transfer without a model seeing the table; it does not demonstrate autonomous reference selection, an external service or spreadsheet write, efficiency against another agent, or exactly-once delivery. The current workplace capability wrapper exposes string arguments, and the AppWorld adapter packages API arguments inside a JSON string; `$ref` inside that string is not automatically expanded by the frozen runtime. This remains an integration limitation for autonomous cross-service transfer.

## Large observed value and bounded inspection

A previously saved official workplace `service_request` observation from `results/workplace_w2/admin-make-spreadsheet/trace.json` contains a 101,134-byte serialized response with a 100,000-character body. Using the existing scoped binding inspector, `experiments.large_observation_inspection` verified that full retrieval exceeded the current limit, read the `status_code` field exactly, and reconstructed the saved body exactly in 25 bounded 4,000-character slices. This is a deterministic offline replay of a captured observation. It does not establish that the upstream source was complete, that the body was semantically useful, or that a model would choose the field, recognize relevant omissions, or select offsets correctly. No full observation or sensitive values are reproduced here.

## Completed-subtask context probe

A predeclared two-case probe constructed real runtime task frames, completed a child and archived its events. In the first case, both required values were exported in task bindings. In the second, the report-format observation remained only in the child's archived history. The planner was instructed to abstain rather than guess. D4 could request the existing authorized history retrieval once, followed by one more model call. The D2 summary was a deliberately ideal, deterministic summary constructed from the fixture; it is an oracle, not a tested automatic summarizer. The two cases and four conditions were fixed in `benchmarks/manifests/context_lifecycle_probe_v01.json` before the model requests.

| Case | Context policy | Outcome | Model calls | Input / output / reasoning tokens | History retrievals |
|---|---|---|---:|---:|---:|
| Exported state sufficient | D1 full completed history | Correct | 1 | 238 / 19 / 0 | 0 |
| Exported state sufficient | D2 oracle summary | Correct | 1 | 125 / 19 / 0 | 0 |
| Exported state sufficient | D3 state and bindings | Correct | 1 | 101 / 19 / 0 | 0 |
| Exported state sufficient | D4 state and retrieval access | Correct | 1 | 150 / 19 / 0 | 0 |
| Required observation only in history | D1 full completed history | Abstained | 1 | 203 / 42 / 31 | 0 |
| Required observation only in history | D2 oracle summary | Correct | 1 | 117 / 19 / 0 | 0 |
| Required observation only in history | D3 state and bindings | Abstained | 1 | 93 / 9 / 0 | 0 |
| Required observation only in history | D4 state and retrieval access | Correct | 2 | 393 / 119 / 84 | 1 |

Correctness was checked against the synthetic fixture. An answer to the missing-observation case without supporting history is classified as unsupported even if its value happens to match. In the actual D1 missing-observation run, the model abstained despite the archived observation being present; the trace does not establish why. D3 abstention was appropriate for its incomplete evidence. D4 obtained the omitted evidence with an extra retrieval and inference. This result illustrates sufficiency and retrieval costs, but neither demonstrates that state can generally replace history nor that full history is ineffective.

## Verification and next limitations

The main regression suite ran 277 tests: 276 passed and one paid live-model test was skipped. Additional deterministic checks verified that archived child history is unavailable to an unrelated task, exported state survives child completion, and the transfer preserves exact data after restoration. A bounded credential-pattern scan should be repeated before any future commit; raw traces stay outside Git. Model and evaluator costs were not captured.

Still open: model-driven field-level access to naturally large benchmark outputs; autonomous selection of binding references; a genuine external action-to-action transfer; longer-horizon or official-task D1–D4 comparisons with independently evaluated outcomes; automatic summaries; and recovery/latency accounting at task scale. A working full-catalog AppWorld baseline on the selected tasks and the compact-signature comparison are also not established. These remain separate follow-up experiments rather than conclusions from the synthetic probe.
