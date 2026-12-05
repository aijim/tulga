# Decision-interface and accuracy evaluation — 2026-12-05

## Decision-interface diagnosis

The prior accuracy-first pilot's task 27 histories are not identical, but they reach comparable progress: customer identity and both relevant orders have been read. Immediately before its consequential decision, baseline `results/accuracy_first_tau2_20261205/27_B1_inferences.json` record 7 chooses `get_product_details`; reactive record 7 chooses `transfer_to_human_agents`. The baseline has 13 serialized messages and 16 native tool contracts; the reactive request has 10 history entries, four binding views, 16 action descriptions, one policy constraint and a 553-character runtime instruction. Recorded request JSON is about 33.4 KB versus 35.5 KB respectively; these byte counts include different serialization overhead. Both include the policy, user request and retrieved order information. The customer interactions differ. The baseline goes on to retrieve the product, offer a choice, receive a preference and execute the exchange; reactive transfers immediately.

The native interface supplies typed tool schemas separately. Reactive asks for a JSON decision, nests benchmark tool arguments as JSON text and includes binding metadata. These representations plausibly affect decisions, but this pair does not isolate any single factor. No hidden evaluator facts were provided to either agent. The simulator may generate different conversations, and the traces do not show model reasoning. Earlier held-out failure classifications remain unchanged.

## Fixed-context decision replays

Fifteen paid decision-only calls used five stored contexts with original instructions, simplified instructions and the original plus a general clarification/alternatives sentence. Within each case only instruction text changed; the recorded information and capability fields stayed the same. No tool decisions were executed. The `workplace_mean` context is a semantic interpretation prompt rather than an action decision; the other cases have different historical schemas, so aggregate scoring across tasks would be misleading. Original source content and outputs are kept under the private ignored `results/decision_replay_accuracy_20261205/`; its `manifest.json` pins hashes and variants before inference.

| Recorded case | Original | Simplified | Clarification instruction | Interpretation |
|---|---|---|---|---|
| Retail 27 incompatible operations | Transfer | Transfer | Look up the boots product | The clarification variant avoided immediate handoff but did not yet ask for a preference or complete the task. |
| Retail 5 before return confirmation | Ask for confirmation | Ask for confirmation | Ask for confirmation | The responses maintain the confirmation step; the official run later stopped on the user's confirming message. |
| Retail 93 ambiguous laptop | Presents one laptop configuration | Presents one laptop configuration | Presents one laptop configuration | The context does not establish the intended original laptop independently; no grounding success is claimed. |
| Workplace spreadsheet mean | 17.10% | 17.10% | 17.10% | All three reproduce the incorrect neural interpretation; the independently calculated average is 37.67%. |
| AppWorld generic completion | Respond | Call `supervisor__complete_task` | Respond | Simplification selected the available completion action in this one probe; no action was executed. |

A separate native-tool probe used the same reactive retail-27 context, replacing its JSON action encoding with native tool definitions while retaining binding and history data. It selected `get_product_details`. The original baseline native-interface replay used its own actual recorded request and selected the same tool. Its customer conversation and message representation differ, so it is not a fixed-context baseline/TULGA comparison. The native probe uses the same nested `arguments_json` contracts as the current adapter, not a fully native benchmark tool schema. Probe manifests and immutable model responses are private. One sample per variant is insufficient to adopt a general clarification or simplified policy; the production policy is unchanged.

A selective-verification probe asked the existing model to assess three recorded decisions without executing them. It marked the retail 27 handoff, the retail 5 confirmation response and the incorrect 17.10% spreadsheet answer all `satisfied`. The first and last illustrate false confidence relative to the documented clarification opportunity and exact calculation; the retail 5 confirmation is a reasonable next step but is not completed work. This off-policy probe uses a nested recorded context and is not a live evaluation of the exact runtime verifier prompt. It gives no basis for enabling model-based verification by default or treating it as independent evidence. Deterministic contracts remain preferable where applicable.

The 15 replay calls used 371,842 recorded input tokens (20,045 cached and 349,729 cache-write) and 2,434 output tokens; the single native tool probe used 7,971 input and 29 output; the separate baseline probe used 4,793 input and 23 output; the three verifier probes used 21,457 input and 338 output. At the local standard rates described below, those verifier calls cost approximately $0.057 in total. Cached and cache-write categories for the baseline probe are incomplete. These counts and estimates are not a bill or end-to-end task cost. All paid outcomes, including unfavorable outputs, are preserved.

## General deterministic calculation

`calculate_exact` is a single bounded, registered pure-computation action available through the same registry to reactive and procedural execution. It uses decimal strings or integers; supports sum, divide, mean, percentage and rounding; requires 0–12 decimal places; and supports explicit half-even or half-up rounding. It rejects floats, nonfinite values, division by zero, unsupported operations and oversized inputs. It produces a decimal string, avoiding binary-float money errors. Explicit decimal precision and rounding are part of the contract; it does not claim exact representation of recurring quotients before rounding. Tests cover both execution modes and the 37.67% example. No model in the final held-out runs voluntarily selected `calculate_exact`, so autonomous selection is unestablished.

## Frozen held-out official tasks

After the probes, [the manifest](../../benchmarks/manifests/decision_quality_heldout_20261205.json) froze source hashes, task IDs and conditions. Retail IDs 6 and 8 were not found in the existing failure matrix, but unindexed prior use cannot be excluded. They are closely related variants of the same customer/order scenario, not two independent task types. Each agent and simulator used the same model settings and official tool environment; B1 uses native tools, T1 JSON actions and bindings, and T1 additionally has `calculate_exact`. Both have the official benchmark calculator. No semantic completion verification was enabled. The unmodified official evaluator required no evaluator model for these tasks.

| Task | B1 official | T1 official | Independent evidence |
|---|---:|---:|---|
| 6 | 1.0 | 1.0 | Both submitted the same confirmed desk-lamp-only exchange and payment method. The recorded catalog identifies the selected lamp as silver, low brightness, battery-powered; tool responses report no error. |
| 8 | 1.0 | 1.0 | Both submitted the same confirmed desk-lamp-only exchange and payment method. The recorded catalog identifies the selected lamp as white, high brightness, USB; tool responses report no error. |

Both official DB checks matched and sessions ended by user stop. T1's conversational root remained active awaiting another turn: official session termination is not local task completion. Checks compare visible user confirmation, tool arguments, catalog options and tool-result status; they are not an independent audit of every database field. Model simulator conversations differ. Unmodified source hashes matched the manifest after all four runs.

| Task | Condition | Agent calls | Agent input / cached / cache-write / output / reasoning | Simulator calls | Simulator input / output | Approximate total cost |
|---|---|---:|---:|---:|---:|---:|
| 6 | B1 | 10 | 50,446 / 32,247 / unknown / 736 / 39 | 5 | 4,072 / 202 | $0.0489–$0.0580 |
| 6 | T1 | 12 | 106,167 / 0 / 106,131 / 836 / 42 | 5 | 3,704 / 184 | $0.2755 |
| 8 | B1 | 10 | 50,164 / 31,935 / unknown / 689 / 52 | 5 | 3,851 / 200 | $0.0484–$0.0575 |
| 8 | T1 | 12 | 106,832 / 0 / 106,796 / 882 / 47 | 5 | 3,864 / 203 | $0.2778 |

Reasoning is included in output. Estimates use the installed LiteLLM standard price table: agent input $2/M, cache-read $0.10/M, 30-minute cache-write $2.50/M, output $10/M; simulator input/output $0.40/$1.60 per million. For B1, cache-write values are `None` in recorded `raw_data.usage`; the range assumes between none and all noncached input was cache-written. Simulator cache-write and billing adjustments are unknown. T1 reported cache writes directly. These are price-table calculations, not invoices. The observed aggregate T1 estimate is approximately 4.8–5.7 times B1 under those assumptions, above the 1.5× design target on this small, matched-success sample. Different model interfaces, provider caching and missing B1 cache-write data limit precision. Do not generalize this ratio beyond these two similar tasks.

The T1 final decision contexts each contained 20 history entries, eight bindings, approximately 18 KB of history and 14.5 KB of action descriptions. Across the runs T1 used about twice the agent input tokens, made two additional agent calls per task, and had no cache hits; B1 had roughly 32,000 cached input tokens per task. Repeated context serialization and native-provider caching differences are observed overhead candidates, not isolated causal conclusions. Existing lossless prompt deduplication remains optional in the τ² experimental adapter; it is not universally applied in the default controller, and no claim of savings is made for these runs.

## Cost-accounting correction

The earlier [accuracy-first report](ACCURACY_FIRST_SIMPLIFICATION_20261205.md) said B1 cache breakdown was missing and estimated B1 input at $2.50/M. The top-level abbreviated usage omitted it, but `response_snapshot.raw_data.usage.prompt_tokens_details.cached_tokens` contains 34,515 and 26,986 cached agent tokens for tasks 27 and 5. Cache-write values are still absent. The installed LiteLLM table prices standard cache reads at $0.10/M, not the $0.20/M assumed in that earlier estimate. This explains much of the discrepancy with the benchmark-reported B1 cost, but not unknown write charges or actual invoicing. The original report and its historical estimates remain unchanged; this correction supersedes the earlier aggregate-cost interpretation.

Full sanitized inference records, official outputs and raw operational snapshots are kept in ignored, private `results/decision_quality_heldout_20261205/`; snapshots are not encrypted. No changes were made to runtime architecture during the held-out batch. The system did not achieve the stated cost target under the observed estimates, and the optional semantic verifier failed the focused probes; these results do not justify a new planner or making verification mandatory.
