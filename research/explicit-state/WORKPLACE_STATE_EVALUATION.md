# State-context workplace evaluation

One run per task with Sol medium and official evaluators. State-context retains user interactions and action history while omitting only redundant completed lifecycle events. The conventional baseline is frozen W0+; the previous artifact-backed condition is frozen W2+. The W0+ budget counts model calls and the state-context budget counts runtime advances, so they are not strictly equivalent. Input and output usage includes image-model calls. Costs, when estimated, assume uncached $2/$10 per million and exclude evaluator and NPC calls.

| Dataset | Condition | Task | Official | Input | Output | Reasoning | Planner calls | Vision calls | Seconds | Outcome |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| regression | W0plus | pm-send-hello-message | 5/5 | 108,315 | 738 | 56 | 16 | 0 | 62.2 | completed |
| regression | W0plus | admin-make-spreadsheet | 1/5 | 255,473 | 1,199 | 169 | 20 | 1 | 73.4 | completed |
| regression | W0plus | admin-ask-for-meeting-feedback | 6/6 | 156,732 | 2,388 | 0 | 18 | 0 | 98.3 | completed |
| regression | W0plus | admin-collect-requests-and-compute-total-price | 1/4 | 113,758 | 1,884 | 97 | 14 | 0 | 55.7 | completed |
| regression | W0plus | ds-merge-multiple-sheets | 3/3 | 207,530 | 2,786 | 100 | 18 | 0 | 168.0 | completed |
| regression | **W0plus total (5/5)** | | **16/23**, 3 full | **841,808** | **8,995** | **422** | **86** | **1** | **457.5** | agent cost $1.774 |
| regression | W2plus | pm-send-hello-message | 5/5 | 181,196 | 720 | 31 | 18 | 0 | 74.8 | completed |
| regression | W2plus | admin-make-spreadsheet | 1/5 | 242,824 | 2,416 | 268 | 23 | 2 | 103.4 | completed |
| regression | W2plus | admin-ask-for-meeting-feedback | 6/6 | 225,579 | 2,433 | 0 | 18 | 0 | 85.8 | completed |
| regression | W2plus | admin-collect-requests-and-compute-total-price | 1/4 | 237,953 | 2,616 | 205 | 19 | 0 | 134.5 | completed |
| regression | W2plus | ds-merge-multiple-sheets | 3/3 | 290,214 | 3,230 | 149 | 24 | 0 | 152.6 | completed |
| regression | **W2plus total (5/5)** | | **16/23**, 3 full | **1,177,766** | **11,415** | **653** | **102** | **2** | **551.1** | agent cost $2.470 |
| regression | state_context | pm-send-hello-message | 5/5 | 129,395 | 712 | 29 | 17 | 0 | 69.2 | completed |
| regression | state_context | admin-make-spreadsheet | 0/5 | 206,587 | 2,052 | 121 | 23 | 2 | 109.1 | blocked |
| regression | state_context | admin-ask-for-meeting-feedback | 6/6 | 241,219 | 2,814 | 0 | 21 | 0 | 121.4 | completed |
| regression | state_context | admin-collect-requests-and-compute-total-price | 1/4 | 181,687 | 2,310 | 101 | 19 | 0 | 79.2 | completed |
| regression | state_context | ds-merge-multiple-sheets | 1/3 | 151,842 | 2,588 | 92 | 18 | 0 | 104.8 | completed |
| regression | **state_context total (5/5)** | | **13/23**, 2 full | **910,730** | **10,476** | **343** | **98** | **2** | **483.8** | agent cost $1.926 |
| unused | W0plus | ds-find-meeting-spreadsheet | 1/2 | 30,160 | 592 | 149 | 5 | 0 | 19.4 | completed |
| unused | W0plus | pm-create-channel-message | 3/3 | 23,166 | 630 | 0 | 6 | 0 | 18.9 | completed |
| unused | **W0plus total (2/2)** | | **4/5**, 1 full | **53,326** | **1,222** | **149** | **11** | **0** | **38.2** | agent cost $0.119 |
| unused | state_context | ds-find-meeting-spreadsheet | 1/2 | 55,639 | 730 | 35 | 9 | 0 | 29.3 | completed |
| unused | state_context | pm-create-channel-message | 3/3 | 22,559 | 548 | 0 | 5 | 0 | 17.1 | completed |
| unused | **state_context total (2/2)** | | **4/5**, 1 full | **78,198** | **1,278** | **35** | **14** | **0** | **46.4** | agent cost $0.169 |

## Runtime inspection and context use

* regression / pm-send-hello-message: 1 inspections, 0 failed; planner purposes {'action_planning': 17}; 6 retained lifecycle-event occurrences; 0 recorded planner errors.
* regression / admin-make-spreadsheet: 5 inspections, 0 failed; planner purposes {'action_planning': 23}; 64 retained lifecycle-event occurrences; 0 recorded planner errors.
* regression / admin-ask-for-meeting-feedback: 0 inspections, 0 failed; planner purposes {'action_planning': 21}; 0 retained lifecycle-event occurrences; 0 recorded planner errors.
* regression / admin-collect-requests-and-compute-total-price: 5 inspections, 0 failed; planner purposes {'action_planning': 19}; 0 retained lifecycle-event occurrences; 0 recorded planner errors.
* regression / ds-merge-multiple-sheets: 1 inspections, 0 failed; planner purposes {'action_planning': 18}; 34 retained lifecycle-event occurrences; 0 recorded planner errors.
* unused / ds-find-meeting-spreadsheet: 3 inspections, 0 failed; planner purposes {'action_planning': 9}; 0 retained lifecycle-event occurrences; 0 recorded planner errors.
* unused / pm-create-channel-message: 0 inspections, 0 failed; planner purposes {'action_planning': 5}; 0 retained lifecycle-event occurrences; 0 recorded planner errors.

Complete prompts, observations, snapshots, usage and errors are stored under `results/workplace_state_eval`. Pending or setup-failed cases are not official failures. See `WORKPLACE_STATE_AUDIT.md` for offline estimates, inspection replays, timeout limitations and the survey evidence. The held-out task selection was recorded before execution in `results/workplace_state_eval/heldout_selection.md`.
