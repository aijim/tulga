# AppWorld submission lifecycle rerun

Six previously selected AppWorld **development** scenarios were rerun after adding a host-side submission bridge. One successful `supervisor__complete_task` action plus AppWorld's terminal flag ends the local reactive task and preserves its action result. This signifies submission, not that the instruction was satisfied: both model-reported success and failure are terminal, and the official evaluator is independent. Failed or unconfirmed calls do not cause finalization. Tasks using conversational mode, semantic verification, or a custom completion contract are not eligible for this bridge.

| Task | Official checks | Pass | Model decisions | AppWorld interactions | Completion calls |
| --- | ---: | --- | ---: | ---: | ---: |
| `50e1ac9_1` | 1/2 | No | 13 | 12 | 1 |
| `fac291d_1` | 1/2 | No | 7 | 7 | 1 |
| `530b157_1` | 10/10 | Yes | 9 | 9 | 1 |
| `4ec8de5_1` | 1/2 | No | 9 | 9 | 1 |
| `b119b1f_1` | 6/6 | Yes | 11 | 11 | 1 |
| `d4e9306_1` | 6/6 | Yes | 25 | 25 | 1 |

All six runs had one confirmed submission and local completed status. Three of six passed the official evaluator. All three failures were answer mismatches; a completed local task or model-claimed success is not evidence that the submitted answer was correct. For the last task, an earlier single run passed with 12 completion calls and 38 decisions; the new run passed with one completion call and 25 decisions. Since these are separate stochastic runs, this illustrates that the bridge stopped repeats but does not measure a general accuracy effect.

Setup: pinned AppWorld commit `42b5bcf3cd334fee33f0c37c02070a9f5807add5`, data `0.2.0`, `gpt-5.6-luna`, medium reasoning, native function calls, compact references, a 60-decision limit, 60 world interactions, and a 4,096-output-token per-request cap. One trial per task was run sequentially. This differs from the previous matched comparison's JSON interface and 15/30-decision budgets, so the scores are not an isolated comparison of the completion change. It is a small development sample, not a benchmark-wide estimate.

Provider records show 7,218,173 input tokens, including 6,254,657 cache-read tokens, and 10,783 output tokens across 74 recorded calls. Estimated model token charges are approximately $0.38 under applicable published rates; actual provider billing is authoritative. Raw artifacts may contain simulated credentials and remain private. Manifest and aggregate evidence are in `results/appworld_completion_rerun_20261207/`.
