# State sufficiency: preliminary diagnostic

Cases with saved records: 20. The per-condition attempted counts may be smaller while the runner is active.

| Condition | Judged actions: correct / incorrect / uncertain | Judged arguments: correct / incorrect / uncertain | Judged sufficiency: correct / incorrect / uncertain | Decision input / output tokens | State input / output tokens | Local tool errors / calls |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| history | 20 / 0 / 0 | 20 / 0 / 0 | 20 / 0 / 0 | 6886 / 111 | 0 / 0 | 0 / 10 |
| auto_ordinary | 20 / 0 / 0 | 18 / 2 / 0 | 20 / 0 / 0 | 5733 / 96 | 2733 / 1264 | 1 / 8 |
| auto_semantic | 20 / 0 / 0 | 18 / 2 / 0 | 20 / 0 / 0 | 6093 / 92 | 2748 / 1648 | 0 / 8 |
| corrected_ordinary | 19 / 1 / 0 | 19 / 1 / 0 | 20 / 0 / 0 | 7845 / 109 | 0 / 0 | 0 / 10 |
| corrected_semantic | 20 / 0 / 0 | 19 / 1 / 0 | 20 / 0 / 0 | 8642 / 105 | 0 / 0 | 0 / 10 |

Recorded logical calls, including state construction and judging: 240; input tokens: 1863247; output tokens: 81664; benchmark-estimated model cost (USD): 0.6578491999999999.

The same model provides decisions and non-independent provisional judgements; tool execution checks do not establish policy correctness. Corrected states are lossless transcriptions pending human review; no results are official benchmark scores. State-construction tokens are reported separately in summary.json; judge tokens and any human review effort are not included in decision-token means.

Each saved case record contains state-construction calls, decision prompts and responses, local transition results, judge prompts, assessments, usage and cost estimates. Independent review and a purpose-built curated-state annotation are still required.

## Interpretation and spot-check

These are **model-judged, preliminary labels**, not manually verified accuracy measurements. The judge marked information sufficient in all 100 condition decisions, which is too coarse to demonstrate state sufficiency. For example, in [task 1 summary-source case](../../results/state_sufficiency/t1_summary_m21.json), the earlier visible history contained `credit_card_9513926`, but the regenerated ordinary state and recent context omit that exact identifier. The proposed ordinary-state action supplied `original`; local replay returned `Payment method not found`. The judge marked the action type correct, its arguments incorrect, and information sufficiency correct, claiming that the context retained all necessary payment information. This discrepancy needs human review; the judge should not be taken as ground truth merely because its JSON is structurally valid.

The two automatic-state conditions used approximately 2,733/1,264 and 2,748/1,648 extra input/output tokens per state-construction call, respectively, in addition to their decision calls. Decision-token means alone omit this overhead. The corrected conditions are mechanically verified **lossless structured transcripts** with generic metadata, not compact task-state annotations; they were not independently human-reviewed. Their longer prompts do not answer whether a concise, human-curated semantic state can replace history. Case selection covers four successful and sixteen unsuccessful source runs, with one selected middle decision per source, not a representative benchmark sample.

No archive-retrieval condition, human adjudication, confidence interval, or official end-to-end score is included in this diagnostic. The raw records preserve alternative actions, policy-aware model judgments, local tool outcomes and token usage for independent inspection. The results support prioritizing state construction and identifier preservation, but do not establish a semantic-binding advantage or that state alone is sufficient.
