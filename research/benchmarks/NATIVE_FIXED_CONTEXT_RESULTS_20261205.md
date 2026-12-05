# Native reactive fixed-context development probes

Six decision-only calls completed on two previously examined τ² retail contexts, with no actions executed and no simulator or evaluator calls. The candidate runtime was `2ad5f11`; [the frozen manifest](../../benchmarks/manifests/native_fixed_context_20261205.json) records case sources, immutable request hashes, model settings and limits. The runner and manifest were committed before inference at `d30cf6b`. Private request and response records are in ignored `results/native_fixed_context_20261205/`, with provider usage persisted separately in its journal. The original official scores and historical results are unchanged.

All conditions received the same recorded goal, constraints, history, binding values and action catalog. R-JSON uses the current JSON instruction; R-Native uses the current native instruction and `native_tools` renderer. The history-style proxy receives the same TULGA binding metadata and data with a conventional instruction and native tool schemas. It is **not** a replay of the actual conventional baseline's separate recorded conversation or tool representation. Instructions, serialization and schema rendering differ by design; the experiment cannot attribute differences solely to tool-call formatting. Recorded contexts and decisions were examined previously, so neither case is held out.

| Case | History-style proxy | R-JSON | R-Native |
|---|---|---|---|
| Retail 27: incompatible operations | `get_product_details` | `transfer_to_human_agents` | `get_product_details` |
| Retail 5: return confirmation | Text containing confirmation language | JSON response containing confirmation language | Text containing confirmation language |

Each retail-27 tool decision passed strict argument validation against the pinned benchmark adapter, offline. The two product lookups are plausible information-gathering decisions; neither requested clarification, executed the lookup, resolved the conflict or completed the task in this probe. The JSON handoff matches the previously diagnosed missed-clarification pattern. Confirmation language alone does not prove full task correctness or that the response covered every detail. All results are single samples, and neither case evaluates a calculation or reference selection. Zero reference expressions were selected in the tool calls; no claim about reference hydration follows.

The historical retail adapter exposes one `arguments_json` string per tool. Consequently the native calls still use nested JSON within the function argument and do not test fully typed official retail parameters. The current τ² autonomous experiment wrapper implements `complete` only and constructs `TulgaAgent` with its default JSON interface. It does not yet route native calls through the benchmark harness's recorder and shared budget ledger. A future native smoke needs a separately frozen adapter/client wrapper with full agent and simulator accounting, guarded external calls and preserved official semantics; the present fixed-context runner does not provide an autonomous benchmark bridge.

## Resource accounting

| Case and representation | Input | Cached input | Output | Reasoning tokens |
|---|---:|---:|---:|---:|
| 27 history proxy | 8,450 | 0 | 29 | 0 |
| 27 R-JSON | 8,418 | 0 | 130 | 35 |
| 27 R-Native | 8,490 | 3,541 | 29 | 0 |
| 5 history proxy | 11,665 | 3,541 | 108 | 19 |
| 5 R-JSON | 11,633 | 0 | 93 | 0 |
| 5 R-Native | 11,705 | 3,541 | 88 | 0 |

Provider-recorded usage totals 60,361 input and 477 output tokens; reasoning is included within output. Caching varies with request order and provider behavior; this sequence was not randomized and is not a cost comparison. The existing ledger settled a conservative $0.308960 for these calls at its assumed rates, charging input at the full $5/million and output at $15/million; this is not actual billing, and cache-write and failed-request charges may differ. No calls failed. The combined prior agent/retail reservation ledger totals $10.4833274 of its $11 allocation, with $0.5166726 remaining; the separate workplace simulator ledger totals $0.0095960 of $1. These are reservations, including an existing $1 prior-usage allowance, not account-wide billing.

The earlier pilot's illustrative $0.064 H and $0.321 R agent estimates imply approximately $0.71 for even one H/R-JSON/R-Native task if R-Native is provisionally priced like R-JSON; simulator, evaluator and uncertain charges are additional. Those prices are inconsistent and incomplete and are not a reliable forecast. This exceeds the remaining $0.52 agent reservation, so an autonomous matched batch was not launched under the existing allocation. The broader six-run two-task illustration was approximately $1.41 before additional charges. Request a revised batch ceiling and verify current pricing and access before conducting it; do not treat these estimates as bills or reliable upper bounds.

The fixed-context evidence is compatible with a possible interface effect on this clarification case but does not establish improved reasoning or end-to-end accuracy. Prioritize a matched, fully recorded autonomous smoke with multiple task types and simulator costs once a budget and the native τ² harness are ready. Keep action-contract redesign and core-adapter inversion separately frozen.

## Prepared autonomous bridge

After the decision-only probe, the existing experimental τ² smoke harness was extended with `native_history` and a native-call-forwarding view client. Agent and simulator calls go through the existing reservation and inference recorder; no production controller or official evaluator was changed. The existing full-history JSON and history conditions remain available. Eight offline tests passed with Python network connections blocked, including a fake-model native orchestrator smoke and the existing JSON, budget-stop and reference tests. The fake smoke validates wiring and recording, not live model performance.

A proposed next batch is one previously examined development task (retail 27) under H, R-JSON and R-Native, with the same pinned simulator and resource limits, run sequentially. It is not a held-out evaluation. The historical estimate above is approximately $0.71 for agent calls alone, with simulator and unknown charges additional; a credible spending ceiling requires current pricing and a conservative reservation. The benchmark harness has not been run live in its new native condition. Freeze its executable sources, task definition, settings and reviewed budget before any paid run.
