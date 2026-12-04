# Trajectory failure analysis

All 25 saved trajectories were inspected. Links point to raw JSON; `mN` denotes the zero-based index in `simulation.messages`, and `sN` a zero-based state snapshot. “First observed” is the earliest *identified* consequential event, not a proven first causal mistake. Official reward bases matter: tasks 2–4 can have a successful DB check and still fail an NL assertion. A failed exact action check is not necessarily in the reward basis. A user `###STOP###` is the simulator stopping; it is not by itself proof that the agent prematurely terminated.

## Task 0: exchange two items

| Run | First observed evidence and classification |
| --- | --- |
| [official](../../results/tau2_comparison/official_0.json) | Success; m17 executes exchange, m18 returns successfully. No consequential error identified. |
| [history](../../results/tau2_comparison/history_0.json) | Success; m17–18 execute exchange. No consequential error identified. |
| [summary](../../results/tau2_comparison/summary_0.json) | **Confirmed wrong arguments:** m17 supplies original item IDs `7706410292`, `7747408584` and payment `credit_card_0000000`; m18 reports item not found. Order output at m11 contained the actual items. Later m23–26 ask for confirmation again and user stops; DB reward 0. Whether the summary omitted or corrupted those IDs needs prompt-level annotation. |
| [ordinary](../../results/tau2_comparison/ordinary_0.json) | **Confirmed incomplete execution:** after multiple rereads, m24 asks for another confirmation and m25 is user stop; no exchange call, DB reward 0. The precise earliest avoidable decision and whether it arose from missing state or excessive caution are hypotheses. |
| [semantic](../../results/tau2_comparison/semantic_0.json) | Success; m23–24 execute exchange. No consequential error identified; structural snapshot validity alone does not establish state correctness. |

## Task 1: exchange one item

| Run | First observed evidence and classification |
| --- | --- |
| [official](../../results/tau2_comparison/official_1.json) | Success; m16–17 exchange the thermostat. |
| [history](../../results/tau2_comparison/history_1.json) | Success; m17–18 exchange the thermostat. |
| [summary](../../results/tau2_comparison/summary_1.json) | **Confirmed wrong arguments:** m19 uses original item `1008292231`, replacement `1008292232`, and payment `credit_card_0000000`; m20 rejects the original item. A further bad product lookup is rejected at m26, and execution reaches the step limit. Cause of invented IDs is unverified. |
| [ordinary](../../results/tau2_comparison/ordinary_1.json) | **Confirmed incomplete execution:** m19–22 contain repeated payment/confirmation dialogue followed by user stop; no exchange call and DB reward 0. Earlier source and state sufficiency require annotation before assigning cause. |
| [semantic](../../results/tau2_comparison/semantic_1.json) | Success; m20–21 perform the requested exchange. |

## Task 2: product information and return

| Run | First observed evidence and classification |
| --- | --- |
| [official](../../results/tau2_comparison/official_2.json) | **Confirmed tool error**, m4 `User not found`, later recovered; official reward 1. A tool error alone is not task failure. |
| [history](../../results/tau2_comparison/history_2.json) | The return succeeds at m24–25; evaluator breakdown is DB 1, NL assertion 0. The first failed NL requirement and causal mistake need review; the unmatched product action alone is not sufficient evidence. |
| [summary](../../results/tau2_comparison/summary_2.json) | At m6–7 the agent asks for an order ID the user lacks; at m13–15 the user leaves without return, DB/NL 0. **Possible information acquisition/control-flow failure:** compare history m6–7, which retrieves the user record, but asking for an order ID is not by itself proof of a policy violation. |
| [ordinary](../../results/tau2_comparison/ordinary_2.json) | **Confirmed bad arguments:** m24 uses descriptive strings as item IDs and `original` as payment ID; m25 returns `Payment method not found`. Run hits max steps. The immediately preceding tool responses and state snapshots must be checked to distinguish context miss from state utilization failure. |
| [semantic](../../results/tau2_comparison/semantic_2.json) | **Confirmed bad arguments:** m18 submits placeholder item IDs and `original` as payment; m19 rejects payment. Subsequent calls are also rejected at m30 and m32; max steps. State and prompt inspection is needed to locate the earlier source of placeholders. |

## Task 3: product information and one order modification

| Run | First observed evidence and classification |
| --- | --- |
| [official](../../results/tau2_comparison/official_3.json) | m22–23 modify the order; evaluator DB 1 and NL assertion 0. **Evaluation outcome confirmed; earliest causal error unresolved.** |
| [history](../../results/tau2_comparison/history_3.json) | m24–25 modify the order; evaluator DB 1 and NL assertion 0. No confirmed earliest causal error identified. |
| [summary](../../results/tau2_comparison/summary_3.json) | **Confirmed wrong arguments:** m26 submits original item `1008292230` and replacement `1008292245`; m27 rejects the item. The run later exhausts steps. |
| [ordinary](../../results/tau2_comparison/ordinary_3.json) | m31–32 modify the order successfully; DB 1 but NL assertion 0. Earlier repeated reads may be inefficient but are not proved unnecessary. |
| [semantic](../../results/tau2_comparison/semantic_3.json) | **Confirmed bad payment argument:** m26 submits `credit_card_2478` and m27 rejects it; m30–31 repeat the same failed payment and the run reaches max steps. Order details had supplied a different payment identifier; the reason the model substituted a shortened ID is unverified. |

## Task 4: product information and two order modifications

| Run | First observed evidence and classification |
| --- | --- |
| [official](../../results/tau2_comparison/official_4.json) | m24–26 modify both orders; DB 1, NL assertion 0. Earliest causal error is unresolved. |
| [history](../../results/tau2_comparison/history_4.json) | m24–26 modify both orders; DB 1, NL assertion 0. Earliest causal error is unresolved. |
| [summary](../../results/tau2_comparison/summary_4.json) | **Confirmed wrong arguments:** m18 uses original item `1008292230` and payment `credit_card_2478`; m19–20 reject both modifications. User stops at m30 after corrected IDs are looked up; DB 0. |
| [ordinary](../../results/tau2_comparison/ordinary_4.json) | **Confirmed wrong arguments:** m30 supplies the requested replacement ID `9647292434` as the original item for both orders; m31–32 reject it. The step budget then ends. Attribution to missing or misused state is unverified. |
| [semantic](../../results/tau2_comparison/semantic_4.json) | m22–24 modify both orders; DB 1 but NL assertion 0. Earliest causal error is unresolved. |

## Interpretation

The most concrete repeated failures are tool-argument grounding and insufficient execution before user stop or the step cap. For runs with DB 1 and NL 0, the evaluator outcome does not establish a state-management failure. For the errors above, “state extraction”, “corruption”, “context miss”, and “state utilization” remain alternatives until the exact predecision prompt and source snapshot have been independently compared. None of the successful trajectories proves state correctness. The saved semantic and ordinary snapshot errors count only structural validation, not semantic accuracy.

## Prompt and snapshot spot checks

- [summary task 0](../../results/tau2_comparison/summary_0.json): m11 included original item IDs `1151293680`, `4983901480` and payment ID `credit_card_9513926`. The summary update at `auxiliary_calls[11]` precedes the failed decision at `auxiliary_calls[12]`; none of those three strings appears in that decision's full recorded prompt. This is a **confirmed context omission**, followed by the incorrect arguments at m17. It does not prove what the model would have done with the information.
- [ordinary task 4](../../results/tau2_comparison/ordinary_4.json): original IDs `3799046073`, `8349118980` appeared in m15 and m17 respectively. Neither appears in `state_snapshots[4]` or in the recorded decision prompt at `auxiliary_calls[17]`, which generated the failed calls at m30. This confirms missing state and context at that decision, without proving the entire cause of failure.
- [semantic task 3](../../results/tau2_comparison/semantic_3.json): payment identifier `credit_card_9513926` was visible in m15 and m17; it is absent from `state_snapshots[4]` and the failed decision prompt at `auxiliary_calls[15]`. The decision emitted `credit_card_2478`. This is a confirmed omission and a rejected payment argument; whether preserving that identifier would have prevented the error remains a hypothesis.

## Resolved NL-assertion evidence for tasks 2–4

The saved T-shirt product result has 12 variants, **10** with `available: true`. The evaluator's NL assertion requires communicating 10. Recounting the observed tool JSON and reading the saved assertion justification narrows these formerly unresolved failures:

- [history task 2](../../results/tau2_comparison/history_2.json): tool m11 contains 10 available; assistant m12 says 12. The saved NL assertion is false. This is a confirmed incorrect count; whether due to arithmetic, availability interpretation, or model attention is not determined.
- [official task 3](../../results/tau2_comparison/official_3.json): tool m9 contains 10 available; assistant m10 says 12. The assertion is false.
- [history task 3](../../results/tau2_comparison/history_3.json): tool m9 contains 10 available; assistant m10 says 13. The assertion is false.
- [ordinary task 3](../../results/tau2_comparison/ordinary_3.json): tool m12 contains 10 available; assistant m15 says 12. The assertion is false. Check the intervening state update and prompt to distinguish state construction from calculation or utilization.
- [official task 4](../../results/tau2_comparison/official_4.json) and [history task 4](../../results/tau2_comparison/history_4.json): the saved assertion judges the response incomplete because it says several options without giving the requested count. The DB checks succeed; this is an information-communication failure rather than evidence of a failed order modification.
- [semantic task 4](../../results/tau2_comparison/semantic_4.json): tool m11 contains 10 available; assistant m20 says 13. The saved NL assertion is false. State construction versus later use still requires separate investigation.

These are the earliest identified concrete wrong or omitted counts, not a guarantee that no earlier consequential mistake exists. In particular, the evaluator asserts an expected answer, while the count of 10 can also be independently reconstructed from the tool observation the agent had seen.

Additional count checks refine the first-observed-error timeline in runs that later failed tool execution: [ordinary task 2](../../results/tau2_comparison/ordinary_2.json) m21 shows 10 available and m22 says 13, before the bad return call at m24; [ordinary task 4](../../results/tau2_comparison/ordinary_4.json) m11 shows 10 available and m20 says 12, before the bad modification at m30; [semantic task 3](../../results/tau2_comparison/semantic_3.json) m11 shows 10 available and m12 says 12, before the bad payment call at m26. [summary task 2](../../results/tau2_comparison/summary_2.json) also says 12 at m12 after the ten-available product result at m11, before the user leaves. For [semantic task 2](../../results/tau2_comparison/semantic_2.json), the rejected return at m19 occurs before the incorrect count of 13 at m25. For [summary task 4](../../results/tau2_comparison/summary_4.json), the rejected modification at m19–20 occurs before the incorrect count of 13 at m24. These count errors identify earlier observable mistakes, not necessarily the first cause of the later tool error.
