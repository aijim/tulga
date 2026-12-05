# Native reactive autonomous retail smoke

Three sequential runs on previously examined retail task 27 completed under the [frozen manifest](../../benchmarks/manifests/native_autonomous_smoke_20261205.json), using runtime candidate `2ad5f11`, experimental harness `9c76f5f`, pinned τ² commit `eb922f20204e3ed2e639699c87c6844f294d48e2`, `gpt-6.2-sol` with medium reasoning, and the same simulator model and seed. This is a development smoke, not a held-out sample. The simulator generated different conversations. H uses the benchmark's native tools; both TULGA conditions use the same runtime action registry and nested `arguments_json` capability contracts. No architecture or evaluator changes occurred during the runs.

| Condition | Official reward | Runtime termination | Agent calls | Official tool calls | Agent input / output tokens | Simulator calls |
|---|---:|---|---:|---:|---:|---:|
| H history baseline | 1.0 | User stop | 10 | 6 | 47,549 / 561 | 5 |
| R-JSON | 0.0 | User stop | 7 | 5 | 56,854 / 454 | 3 |
| R-Native | 1.0 | User stop | 11 | 6 | 119,008 / 791 | 6 |

All reported official tool results had `error=false`. H and R-Native looked up the product and performed the exchange; their official database checks matched. R-JSON acquired the two orders then transferred to a human, without the exchange; its database check did not match. In R-Native, the assistant presented a choice involving the incompatible requested operations before the customer selected an exchange; after the exchange, the transcript also contains further discussion of the return and a human handoff. The official success score should not be treated as independent proof that both original user requests were satisfied: the service permits only one of the operations on that order, and the complete user-goal outcome is not independently established. H and R-Native received different customer messages, and the history baseline was supplied information in a different order; this run cannot isolate the native interface as the cause of the outcome.

For exact private evidence, refer to `results/native_autonomous_smoke_20261205/27_history.json` simulation message indices 14–19, `27_full_history.json` indices 8–15, and `27_native_history.json` indices 12–23. The corresponding `_inferences.json` files contain durable request/response and usage records. These operational records are ignored by Git. The runs used no `$ref` selections, so this experiment provides no autonomous reference-selection or hydration evidence. Neither run assessed artifact output. All model and simulator responses in these runs were recorded, but provider charges not exposed by usage remain unknown.

## Cost and usage

| Condition | Agent cached input | Agent reasoning output | Simulator input / output | Agent + simulator ledger estimate |
|---|---:|---:|---:|---:|
| H | Unknown in recorded usage | Unknown | 3,694 / 215 | $0.248 |
| R-JSON | 0 | 90 | 1,664 / 92 | $0.292 |
| R-Native | 41,630 | 72 | 5,077 / 280 | $0.609 |

Input and output counts come from provider or simulator usage fields; reasoning tokens are included within output tokens. The existing ledger estimates conservatively using its assumed rates, charging agent input at the full rate including cached input; this is not billed cost and does not capture all cache-write or failed-request charges. Simulator usage does not provide cache categories. The different conversations, numbers of calls and incomplete JSON work make the ratios unsuitable as an efficiency claim on equivalent completed work. R-Native's recorded agent input was approximately 2.5 times H's, but caching and pricing cannot be fairly reconstructed for H.

The fixed decision probes cost an additional $0.309 in the same conservative ledger. After this smoke, combined agent and retail simulator reservations total $11.6325856 against the reallocated $11.99 limit; the separate prior workplace simulator ledger holds $0.009596 against the remaining $0.01. Their sum remains below the previously authorized $12.00 reservation ceiling, but unknown actual charges mean these figures do not prove actual billing stayed below $12. No further runs were launched.

## Interpretation

The native interface has now been exercised through the public TULGA reactive controller and the official retail orchestrator, including a product lookup, external result delivery, a user clarification turn and an exchange. This demonstrates compatibility on one scenario, not a general accuracy improvement. The native outcome is consistent with the earlier fixed-context decision probe, but the conditions did not receive identical simulated conversations and include different tool schemas. A fixed regression with more tasks, repeated trials and explicit cost controls is needed before drawing architectural conclusions. The known action-contract and core-adapter dependency issues remain separate follow-up work.
