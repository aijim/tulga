# Five-note experience diagnostic

This is a small paired diagnostic, not an official AppWorld evaluation. The host selected the first five notes returned by the public search API in task `6c2c621_1`, in two fresh worlds. It authenticated, independently read each source note, and later independently read the expected output file and compared exact content. The model selected the actions in each local iteration. Both conditions used GPT-5.6 Luna and the same current-item input, goal, available API schemas, decision limit, and pre-effect injected failure on the first create attempt in iteration 3. In the experience condition, the next local prompt received the preceding completed local trace. In the comparison condition, experience was absent. The same five note IDs appeared in the same order in both conditions. The conditions ran sequentially, without randomization or repetition.

The first attempted diagnostic was interrupted after discovering that its local prompt lacked the user's naming instruction and its bridge hid API error details. Its records remain under `results/appworld_five_note_experience_20261206/`; its observations are not combined with the corrected comparison. The corrected diagnostic explicitly supplied the visible task instruction to each local scope. This is host fixture design, not a model-generated procedure.

## Results

| Item | No experience: calls / input tokens | Previous trace: calls / input tokens | Operations in each condition | Exact output |
| --- | ---: | ---: | --- | --- |
| 1 | 3 / 3,423 | 3 / 3,328 | read, create | both correct |
| 2 | 3 / 3,423 | 3 / 4,639 | read, create | both correct |
| 3 | 4 / 5,171 | 4 / 6,646 | read, create (injected pre-effect failure), create | both correct |
| 4 | 3 / 3,423 | 3 / 4,954 | read, create | both correct |
| 5 | 3 / 3,423 | 3 / 4,743 | read, create | both correct |
| Total | 16 / 18,863 | 16 / 24,310 | 10 successful task API operations plus 1 injected failure per condition | 5/5 in each |

Output tokens were 3,282 without experience and 2,712 with the previous trace. Each condition used 25 AppWorld interactions: five setup actions, five independent source reads, ten successful per-item API actions, and five independent output reads. The injected failure happened in the host before the AppWorld call and therefore did not consume an AppWorld interaction. No task completion was submitted and no official evaluator was invoked.

The saved model-facing request snapshots confirm that the previous trace was present in items 2–5 of the experience condition, and absent from the comparison condition. Each scope's successful note-read result corresponded to that scope's current note ID. Each expected path was independently read back with content exactly equal to the independently retrieved source. These checks do not prove there were no other extraneous effects beyond the recorded action traces. Both conditions recovered from the same injected pre-effect failure and completed the third item; this is one artificial exception, not evidence of general recovery behavior.

The model performed the same recorded read/create sequence and used the same number of decisions in both conditions. The trace-guided prompts consumed 5,447 more input tokens in this single paired run. The observation does not show that the model actually relied on the trace, nor does it establish a general lack of benefit: five similar items and one unrandomized pair are insufficient for an effectiveness claim. The available capability schemas were restricted by the host to note read and file creation; the diagnostic measures local execution under that setup, not autonomous discovery of a workflow.

The saved elapsed and per-request latency fields are zero because the AppWorld world freezes the process clock during this harness; they are not valid duration measurements. Provider usage records and per-item input/output token totals are preserved. The two corrected arms' ledgers total $0.262602 under conservative reservation rates, not a provider billing statement. The interrupted, misconfigured first attempt retained approximately $0.406544 in reservations, including an in-flight request whose final charge is unknown. API keys and synthetic AppWorld credentials require careful handling; saved prompts and snapshots use best-effort redaction, not a complete privacy guarantee.

Artifacts: [comparison summary](../results/appworld_five_note_experience_corrected_20261206/summary.json), [no-experience result](../results/appworld_five_note_experience_corrected_20261206/no_experience/result.json), [experience result](../results/appworld_five_note_experience_corrected_20261206/experience/result.json), and each arm's `inferences.json` and `snapshot.json`. The earlier run remains separate.
