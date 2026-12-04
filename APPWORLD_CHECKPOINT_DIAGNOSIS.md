# AppWorld checkpoint diagnosis: `b119b1f_1`

This is a host-side analysis of frozen official results. The task's visible instruction asked the agent to move backward through songs until reaching a song by the named artist. The evaluator and its data were not shown to agents and have not been modified.

The full-catalog run passed all six checks. Each of the four alternative presentations passed the same five checks and failed the same `assert answers match` checkpoint, labeled `no_op_fail`. The five passing checks verify the expected music-player record and cursor change, the resulting song, and its artist according to the official evaluator. The failure compares the supervisor task's still-unsubmitted answer (`<<not_given>>`) with the task's expected null answer. This is an official checkpoint diagnosis, not an independently reproduced audit of every source record.

| Condition | Official checks | Runtime status | Model calls | Official API calls | Completion action |
|---|---:|---|---:|---:|---|
| Full catalog | 6/6 | Completed | 14 | 13 | `supervisor__complete_task`, `status=success`; accepted by service |
| Compact signatures | 5/6 | Completed | 13 | 12 | Not invoked |
| Compact plus contract access | 5/6 | Completed | 13 | 12 | Not invoked |
| Directory | 5/6 | Blocked | 20 | 10 | Not invoked |
| Semantic retrieval plus directory | 5/6 | Completed | 19 | 11 | Not invoked |

The full run's completion action omitted the optional `answer` parameter and the service marked the task complete. The two compact runs had `supervisor__complete_task` visible in every model prompt, with a compact description saying that it marks the active task complete; the contract-access condition could request the full contract but did not do so. The directory and semantic runs had the completion capability in available discovery results by their seventh inference, but neither retrieved its detailed contract nor invoked it. All four thus had a discoverable route to completion; the evidence does not show that the latter two had the full completion contract in their prompts. The agents did not need the hidden expected answer to invoke a generic completion API, and that answer was not supplied to them.

The directory run used ten of twenty decisions on discovery and exhausted its decision budget. The semantic run used seven discovery decisions and then responded after nineteen decisions. The two compact runs responded after thirteen decisions. The full run explicitly invoked the completion API on decision thirteen before responding on decision fourteen. There were no recorded model-decision validation errors in any of the five runs. The other official checks passed in each condition, so the saved evidence does not indicate a failure of the Spotify actions themselves. A caller can finish a TULGA reactive task by responding, while the AppWorld supervisor task remains unsubmitted; this is a completion-interface and/or planning issue at the benchmark boundary. The trajectories do not expose the models' reasons for omitting the completion action, and a single stochastic run per condition cannot establish that compact context caused the omission. The directory's budget use is a confirmed constraint on that run, not a complete explanation of the semantic condition or the compact runs.

The selection of this task for action-presentation comparison followed a successful full-catalog run and is therefore not an unbiased held-out comparison. Scores, original traces, initialization failures, task inputs and the full evaluator outcomes remain in the frozen records described by `INFORMATION_ACCESS_EVALUATION.md`.
