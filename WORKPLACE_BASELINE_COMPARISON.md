# History-based workplace baseline versus unified runtime

This is a five-task, one-run-per-condition comparison using the official TheAgentCompany 1.0.0 task images, service initialization and evaluator. W1 is the previously frozen unified workplace runtime in `results/workplace_five/`. W0 is a newly implemented conventional, history-based tool agent: it accumulates user messages, model decisions and full native tool results, with no task-frame or binding store. It is **not** the benchmark's official OpenHands agent. W0's frozen source is in `results/workplace_baseline/frozen_source/`, with manifest SHA-256 `2bfdb8161c122386fc3d5bcee31f626458647ab301dadae2ddd32f68a3a6f9cb`; W1's manifest SHA-256 is `b3185452e19214749ec13207b72cdd97b2b308967fbbb9964f0296a5935c0f9d`.

Both used GPT-6.2 Sol with medium reasoning, the same policy, native browser/file/service/reply capabilities, task instructions, completion-action checks, NPC/evaluation model `gpt-4.1-mini`, official task setup and scoring, 25-step limit and 180-second wait deadline measured from start. W0 uses one decision per loop step; a W1 advance can contain more than one planning call at a frame boundary, so the limits are not identical model-call limits. W1 also exposes a composite `retrieve_and_count` option not exposed by W0; W1 did not use it in these five runs. W0 retains full result history; W1 uses runtime bindings, frames and history. Both use the same narrow recorded decision-format normalization. Task resets and evaluator execution were scripted, and no host routed individual replies in either run. Persistence and real restart are assessed separately.

| Task | W0 score | W1 score | W0 calls | W1 calls | W0 input tokens | W1 input tokens |
|---|---:|---:|---:|---:|---:|---:|
| Channel message | 5/5 | 5/5 | 18 | 16 | 116,377 | 132,589 |
| Drink survey | 0/5 | 0/5 | 18 | 24 | 198,963 | 959,041 |
| Meeting feedback | 6/6 | 6/6 | 18 | 19 | 143,074 | 246,956 |
| Equipment requests | 1/4 | 1/4 | 16 | 14 | 115,153 | 131,829 |
| Spreadsheet merge | 1/3 | 1/3 | 18 | 20 | 201,029 | 384,499 |
| **Total** | **13/23** | **13/23** | **88** | **93** | **774,596** | **1,854,914** |

Both conditions achieved full official credit on 2/5 tasks. W1 used about **2.39× the input tokens** of W0 in this sample. W0 and W1 used 8,150 and 10,186 output tokens, respectively. At the previously assumed uncached Sol rates, agent-only estimated costs were $1.631 and $3.812; simulator/evaluator costs and cache effects are excluded. Scores and tokens are actual recorded outcomes, not adjusted for evaluator inconsistencies. In particular, the equipment evaluator's fixed total conflicts with the catalog and one NPC response observed in W1; see `WORKPLACE_FAILURE_ANALYSIS.md`.

This is a small, reused development set with one stochastic run per task and different actual paths and simulated replies. It shows a practical cost premium in these runs; it does not isolate a causal architecture effect or establish a general ranking. The history baseline has no comparable restart or scoped-state lifecycle, and the one real restart result belongs to W1 only. Full prompts, decisions, native action records, evaluator outputs, setup logs and failures are in `results/workplace_baseline/`; W1 records remain in `results/workplace_five/`. `experiments/report_workplace_baseline.py` generates per-task cost, call, latency and error summaries. Raw records can include temporary service credentials and should remain private.

| Task | Output tokens W0 / W1 | Reasoning tokens W0 / W1 | Elapsed seconds W0 / W1 | Failed native actions W0 / W1 |
|---|---:|---:|---:|---:|
| Channel message | 686 / 701 | 0 / 45 | 68.9 / 62.3 | 1 / 1 |
| Drink survey | 961 / 2,762 | 302 / 1,216 | 86.1 / 181.4 | 4 / 2 |
| Meeting feedback | 2,364 / 2,327 | 20 / 0 | 100.8 / 117.7 | 0 / 0 |
| Equipment requests | 2,181 / 1,996 | 103 / 123 | 99.2 / 54.2 | 0 / 0 |
| Spreadsheet merge | 1,958 / 2,400 | 588 / 756 | 180.7 / 183.3 | 3 / 2 |

These elapsed values cover agent execution, not task initialization or official grading; differences include model latency, browser interactions and bounded waiting. W0 blocked on the survey because its final response lacked the required file-producing action; W1 remained waiting. Both were waiting at the merge deadline. Both equipment runs received 1/4 from the fixed evaluator, whose source assumptions diverged from W1's observed inputs. Neither condition used per-step host intervention in the batch. The restorable-process and interruption comparison was not attempted for W0.
