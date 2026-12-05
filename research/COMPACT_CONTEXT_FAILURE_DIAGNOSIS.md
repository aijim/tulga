# Compact-context failure diagnosis

This is an offline analysis of the frozen task-0 pair in ignored `results/controlled_tau2_smoke_20261205_revised/`. It makes no model or benchmark calls. Full history scored **1.0** and compact optional **0.0**; the compact run reached the benchmark's 30-step limit and has no database-check breakdown. Both submitted the evaluator's expected exchange arguments and received a non-error service result. That proves neither equivalent goal completion nor the final DB state of the compact run. The earlier interrupted run and both [original](../benchmarks/manifests/controlled_tau2_smoke_20261205.json) and [revised](../benchmarks/manifests/controlled_tau2_smoke_20261205_revised.json) manifests remain unchanged.

`calls[N]` in the raw run JSON is zero-based; this report uses **one-based agent-call numbers** and includes the corresponding zero-based array index. Model requests were saved immutably in `<condition>_inferences.json`; `calls[N].actual_prompt` matched the corresponding sanitized request snapshot on all 36 agent calls. These requests and runtime snapshots include synthetic customer data and remain outside Git. Byte sizes below are UTF-8 lengths of `json.dumps(value, ensure_ascii=False)` over saved, redacted values; the inspection-return size is the inspector's value payload including `complete` and other fields, not transport framing.

## Ten completed inspections

For each operation the model saw the target binding's **schema view** with `complete=false` before inspection. Exact original whole values were not found in the visible binding, history or prompt goal by recursive equality/text search. This does not prove that individual facts were absent from the customer conversation or earlier assistant messages. All ten original values were at most 3,151 bytes, below the runtime's ordinary 4,096-byte inline threshold: the experimental `compact_optional` client deliberately converted them to schemas, including an 18-byte identifier and a five-byte number. The table's “later use” is an observable sequence or matching argument, not proof of the model's internal reasoning.

| # | Agent call (`calls[]`) | Binding ID, version 1 | Source action; message index | Original / returned bytes | Request and prior inspection | Immediate/later use and classification |
|---:|---|---|---|---:|---|---|
| 1 | 3 (`calls[2]`) | `tau_turn_2:tool_result_workplace_56b464dd3fcd4d0c83e2cc77f47928ae` | `find_user_id_by_name_zip`; 4 | 18 / 47 | Full; first value. Schema said string length 16. | Next call reads an order. Restores a small identifier withheld by this policy; no direct next-action argument match proves it was used. |
| 2 | 5 (`calls[4]`) | `tau_turn_2:tool_result_workplace_7beacb98604940af9acd8a23d4f7aa14` | `get_order_details`; 6 | 1,557 / 1,586 | Full; first order value. Schema named fields and types, without the records. | Next decision replies to the user; next delegated action is another order read at call 7. Full recovery could help identify items and status; necessity unproven. |
| 3 | 8 (`calls[7]`) | `tau_turn_3:tool_result_workplace_4bd476a2e0a742eea30ebcf59f104f95` | `get_order_details`; 10 | 1,557 / 926 | Field path `['items']`; new binding, but identical source action, arguments and complete value to #2. | Next action requests a product ID appearing in the inspected items. Selective retrieval is consistent with use; it reacquires data after a new root. |
| 4 | 10 (`calls[9]`) | `tau_turn_3:tool_result_workplace_bde96d508ab34a02acd61dfba0748c7c` | `get_product_details`; 12 | 3,151 / 3,180 | Full product; first product value. Schema exposed variant keys but omitted variant attributes. | Followed by reading the other product; the product's variants are later relevant to selection. Full retrieval may be reasonable given the schema. |
| 5 | 12 (`calls[11]`) | `tau_turn_3:tool_result_workplace_50214529c4b24a3d9b1490aaaf1c027c` | `get_product_details`; 14 | 1,385 / 1,414 | Full product; first such value. | Next action calculates a price difference. Inspecting available variant attributes is plausibly useful; exact reliance is not proven. |
| 6 | 14 (`calls[13]`) | `tau_turn_3:tool_result_workplace_ca8f1cc2b88e4be69bb00d6dc411e601` | `calculate`; 16 | 5 / 34 | Full; first scalar. Schema gave only type `float`. | Next reply contains the calculation value; the next delegated action is an order read at call 16. An extra inference recovers a tiny concealed result. |
| 7 | 17 (`calls[16]`) | `tau_turn_4:tool_result_workplace_b7b2d3ebe56d486384e78ab2453b2948` | `get_order_details`; 20 | 1,557 / 1,586 | Full; new binding, identical source action, arguments and value to #2 and #3. | Next product lookup uses an identifier in this result. Reacquisition after confirmation may reflect a freshness check; necessity is unproven. |
| 8 | 19 (`calls[18]`) | `tau_turn_4:tool_result_workplace_5de2739aaf1f4a3b88b4d139a3b0fd8e` | `get_product_details`; 22 | 3,151 / 3,180 | Full; new binding, identical source action, arguments and value to #4. | Followed by lookup of the other product; later exchange uses product options. It repeats an earlier retrieval after a new root. |
| 9 | 21 (`calls[20]`) | `tau_turn_4:tool_result_workplace_522fd643ced245cb8da94037377f261c` | `get_product_details`; 24 | 1,385 / 1,414 | Full; new binding, identical source action, arguments and value to #5. | Next exchange arguments include identifiers present in this result; this is consistent with use, though the identifiers could also appear elsewhere. |
| 10 | 23 (`calls[22]`) | `tau_turn_4:tool_result_workplace_bdff9c84e6354628bb5b7b85d6e4f578` | `exchange_delivered_order_items`; 26 | 1,633 / 1,662 | Full updated-order result; first post-mutation value. | Next reply reports the exchange; there is no later delegated action. Post-mutation verification can be justified, but the trace does not prove every field was needed. |

All ten inspection receipts are `completed`. No binding ID was inspected twice. The three previously seen **source values** were reacquired under new binding IDs: order #2 → #3 → #7; first product #4 → #8; second product #5 → #9. Matching is exact equality of action name, normalized saved argument object and result value, not semantic similarity. Identical past values do **not** prove a fresh external observation was unnecessary: availability and mutable order state may legitimately change.

## What happened to retrieved values?

Each inspection creates a separate `Result of inspect_binding` output binding. In the immediately following prompt, every one of the ten inspection payloads appeared twice: as the output binding's value and in the corresponding action-history result. Across later prompts in the same active root, there were **36 prompt/inspection-result pairs** in which both representations were visible. The per-inspection subsequent call numbers are:

| Inspection | Subsequent calls containing both binding and history result |
|---:|---|
| 1 | 4–6 |
| 2 | 6 |
| 3 | 9–15 |
| 4 | 11–15 |
| 5 | 13–15 |
| 6 | 15 |
| 7 | 18–24 |
| 8 | 20–24 |
| 9 | 22–24 |
| 10 | 24 |

The current root's inspected result remained visible across these decisions; this is not a same-root repeated inspection of an already inspected ID. The renderer uses bounded views and retains only the most recent 12 local history entries; longer tasks may behave differently. In this run the adapter creates a **new root for each user turn**. When the previous root completes, its non-output local bindings are archived. Its prior inspection output and original data binding disappear from the next root's `bindings` and `history`; selected conversation text survives in `goal`, but compact mode replaces prior tool-message contents with a partial-data notice. The order and two product results were then acquired again in the new root. This is observed lifecycle and presentation behavior, not proof that every repeated read was unnecessary.

The raw values remain in `runtime_snapshot.archived_bindings` and saved observations. However, `ScopedStore` reference resolution delegates to `TaskRuntime.retrieve_binding`, whose `BindingStore.get_binding` accesses active bindings; it does not automatically resolve these archived, task-local bindings in a later unrelated root. The existing scoped inspector likewise uses `retrieve_binding`. No cross-root reference to these old values was attempted, so there is no live reference-resolution success or failure here. Whether previously inspected facts can be reintroduced under an authorized shared scope is an implementation question for a later, explicitly designed comparison—not evidence of unrestricted cross-task access.

## Prompt growth and duplicate content

The provider recorded 97,855 input tokens over 11 full-history decisions (8,896/call) and 247,753 over 25 compact decisions (9,910/call). Each call repeatedly includes the same action catalog and policy. Local `o200k_base` estimates of the sanitized JSON requests differ from provider usage by six tokens per call in this pair. The following components are tokenized separately and their averages are approximate and non-additive; policy is in `constraints`, while `goal` contains the user-facing conversation. `bindings` and `history` each include metadata, other values and duplicate inspection results, not just one data category.

| Average local component tokens/call | Full | Compact | Compact minus full |
|---|---:|---:|---:|
| Instruction | 102 | 102 | 0 |
| Conversation/goal | 1,964.5 | 1,139.0 | −825.5 |
| Policy/constraints | 1,519 | 1,519 | 0 |
| Action definitions | 4,073 | 4,073 | 0 |
| Binding views | 623.1 | 1,696.7 | +1,073.6 |
| Local action/event history | 590.9 | 1,357.8 | +766.9 |

The reductions to `goal` were outweighed by inspection-result and metadata growth in bindings and history. This component accounting directly explains the observed average in this run; it is not a matched-prefix or causal decomposition of behavior. Calls follow different trajectories and user replies. Some visible observations may be essential; duplication is identifiable when the *same* inspection payload appears under both an output binding and its action-history result. No local token estimate should be treated as a provider-billed component amount.

| Agent decision | Full provider input | Compact provider input |
|---:|---:|---:|
| 1 | 5,842 | 5,842 |
| 2 | 5,980 | 5,971 |
| 3 | 6,556 | 6,329 |
| 4 | 8,139 | 6,598 |
| 5 | 7,301 | 7,254 |
| 6 | 9,100 | 8,516 |
| 7 | 10,561 | 6,562 |
| 8 | 11,118 | 7,216 |
| 9 | 10,393 | 8,089 |
| 10 | 10,581 | 8,672 |
| 11 | 12,284 | 11,120 |
| 12–15 | — | 11,616; 12,751; 13,098; 13,354 |
| 16–20 | — | 7,583; 8,233; 9,492; 10,103; 12,556 |
| 21–25 | — | 13,028; 14,163; 14,890; 16,219; 8,498 |

The falls at compact calls 7, 16 and 25 coincide with new roots and a reset of visible local bindings/history; the larger accumulated public conversation remains in `goal`. The catalog alone is roughly 4,073 local tokens **per call**, or about 44,803 versus 101,825 estimated tokens across the two runs. Ten inspections and three repeated external reads account for concrete additional steps; they do not establish that every extra call or token was avoidable.

## Post-exchange termination

Both actual exchange calls match all expected argument fields and returned non-error tool results. Full: `0_full_history.json#/simulation/messages/20–23` records the exchange, confirmation and user stop. Compact: `0_compact_optional.json#/simulation/messages/26–30` records the exchange, a local full-value inspection (agent call 23, not an official delegated tool call), assistant confirmation, a further user question and an assistant response. The simulator then hit `MAX_STEPS`; its `reward_info` has no `db_check` or reward breakdown. The prior repeated external reads and inspections increased activity; the extra user follow-up was also different. The official 0 remains unchanged, and the saved evidence does not independently certify final DB state or full semantic completion.

## Proposed A/B, then C

See the [frozen comparison protocol](../benchmarks/manifests/compact_context_ab_protocol_20261205.json). It is a **protocol, not a runnable implementation**: the current compact adapter hides values and does not implement condition B. No paid calls are authorized by its creation. A and B must use the same reactive controller, model and simulator, authorized registry (including identical optional inspection/reference access), task data, stopping limits and evaluator.

- **A — full:** retain the current public conversation and ordinary automatic full/preview views. Small values remain fully available.
- **B — deduplicated:** retain every complete observation, decision-critical information, user message and constraint in at least one model-visible representation. Replace a duplicate only after exact value and authorized scope equality are verified; if equivalence, completeness or visibility is uncertain, retain both. Keep provenance, original raw records and retrieval operations. Do not use a semantic summary as proof of equivalence.
- **C — size-adaptive, deferred:** start from B; bound only values above a preregistered size threshold, explicitly mark incompleteness and offer scoped field/row/query retrieval. Measure a separate retrieval cost and context misses.

A and B require new adapter-level presentation code and deterministic equivalence/scope tests before a genuinely matched experiment; changing prompt representations may still alter decisions, so even this is a policy comparison, not a proof of invariant reasoning. Run B only if its saved prompts and action contracts demonstrate the specified availability. Evaluate A/B before C. A first small diagnostic could repeat tasks 0 and 1 once per condition, then stop for review. Historic task-0 cost estimates were approximately $0.24 full and $0.62 compact for one run, including simulator; B has no measured cost. A planning range of **$1–$4 for four completed runs** is illustrative only, excludes unknown charges, and is not a spending cap or guarantee. Inspect official outcomes, goal evidence, agent/simulator tokens, cached/write/reasoning tokens, references, hydration, retrieval and causal gaps separately.

## Budget-rejection safeguard

The initial failed run showed that `BudgetExceeded` was caught by the ordinary reactive error handler, resulting in nine rejected decisions after the first refusal before an exception escaped through the simulator. The experimental driver has now been changed to stop at the **first** denied reservation, write a sanitized partial runtime snapshot and conversation history to a new result file, leave official reward unset, and exit with a nonzero CLI status. It does not change the runtime or evaluator. `tests/test_controlled_smoke.py` exercises the rejection with a fake simulator and fake model: one permitted simulator reservation, no model invocation, no retries, a saved partial snapshot and no evaluator result. This verifies the controlled path deterministically; it is not a live benchmark recovery result. The prior experiment manifests refer to their original source hashes and do not describe this later safeguard change.

The offline metadata checks can be repeated from the repository root using `research/tools/compact_inspection_audit.py`, `compact_lifetime_audit.py`, and `compact_prompt_audit.py`; the last requires `tiktoken` with `o200k_base`. The scripts require the ignored local result files and emit binding IDs and aggregate metadata, not customer content. A fresh clone without the private archive cannot reproduce these calculations from Git alone.
