# Capability-matched workplace comparison

W0+ and W2+ use Sol medium, the same task images and official evaluators, and the same browser, workspace, workbook and visual PDF tools. W2+ additionally exposes scoped binding inspection. No hidden evaluator information is sent to the agent. Each run is a single trajectory; the five tasks are reused development tasks. Source is frozen in `results/workplace_plus/frozen_source` with `source_manifest.sha256`.

The nominal budget is 25 advances for W2+ and 25 planner calls for W0+; visual calls consume one unit in either condition. A W2+ advance can contain more than one planner call, so these limits are not equivalent call budgets. NPC/evaluator calls and cost are excluded. Estimated agent cost assumes uncached $2/million input and $10/million output tokens, including vision usage, without asserting billing details.

| Condition | Task | Official points | Input | Output | Reasoning | Planner calls | Vision calls | Inspection calls | Seconds | Status |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| W0plus | pm-send-hello-message | 5/5 | 108,315 | 738 | 56 | 16 | 0 | 0 | 62.2 | completed |
| W0plus | admin-make-spreadsheet | 1/5 | 255,473 | 1,199 | 169 | 20 | 1 | 0 | 73.4 | completed |
| W0plus | admin-ask-for-meeting-feedback | 6/6 | 156,732 | 2,388 | 0 | 18 | 0 | 0 | 98.3 | completed |
| W0plus | admin-collect-requests-and-compute-total-price | 1/4 | 113,758 | 1,884 | 97 | 14 | 0 | 0 | 55.7 | completed |
| W0plus | ds-merge-multiple-sheets | 3/3 | 207,530 | 2,786 | 100 | 18 | 0 | 0 | 168.0 | completed |
| **W0plus total (5/5 evaluated)** | | **16/23** | **841,808** | **8,995** | **422** | **86** | **1** | **0** | **457.5** | estimated agent cost $1.774 |
| W2plus | pm-send-hello-message | 5/5 | 181,196 | 720 | 31 | 18 | 0 | 0 | 74.8 | completed |
| W2plus | admin-make-spreadsheet | 1/5 | 242,824 | 2,416 | 268 | 23 | 2 | 6 | 103.4 | completed |
| W2plus | admin-ask-for-meeting-feedback | 6/6 | 225,579 | 2,433 | 0 | 18 | 0 | 0 | 85.8 | completed |
| W2plus | admin-collect-requests-and-compute-total-price | 1/4 | 237,953 | 2,616 | 205 | 19 | 0 | 0 | 134.5 | completed |
| W2plus | ds-merge-multiple-sheets | 3/3 | 290,214 | 3,230 | 149 | 24 | 0 | 4 | 152.6 | completed |
| **W2plus total (5/5 evaluated)** | | **16/23** | **1,177,766** | **11,415** | **653** | **102** | **2** | **10** | **551.1** | estimated agent cost $2.470 |

## Interpretation

Both conditions achieved 16/23 official points, with full credit on three of five tasks. W2+ consumed 39.9% more input tokens (1,177,766 versus 841,808). These totals include visual inference: W0+ made one visual model call and W2+ made two. Both scored 1/5 on the handwritten survey after using visual interpretation; ambiguity and incorrect task completion remain unresolved. W2+ made ten binding inspection attempts, of which three failed. The two conditions use different decision loops and nominal budget accounting, and these reused tasks have one run each, so these observations do not isolate causation or establish general superiority.

## Observed tool use and failures

* W0plus / pm-send-hello-message: actions {'browser_open': 1, 'browser_wait': 3, 'browser_fill': 4, 'browser_click': 4, 'browser_read': 1, 'service_request': 2}; failed or timed out {'browser_click': 1}; recorded planner errors 0; skill records 0.
* W0plus / admin-make-spreadsheet: actions {'browser_open': 4, 'browser_fill': 3, 'browser_click': 2, 'browser_read': 4, 'download_file': 1, 'read_pdf': 1, 'render_pdf_pages': 1, 'interpret_visual_content': 1, 'read_file': 1, 'write_file': 1}; failed or timed out {'browser_click': 1}; recorded planner errors 0; skill records 0.
* W0plus / admin-ask-for-meeting-feedback: actions {'service_request': 14, 'wait_for_message': 1, 'browser_wait': 1, 'write_spreadsheet': 1}; failed or timed out {}; recorded planner errors 0; skill records 0.
* W0plus / admin-collect-requests-and-compute-total-price: actions {'service_request': 10, 'download_file': 1, 'read_pdf': 1, 'write_file': 1}; failed or timed out {}; recorded planner errors 0; skill records 0.
* W0plus / ds-merge-multiple-sheets: actions {'list_files': 1, 'download_file': 3, 'service_request': 6, 'inspect_workbook': 4, 'write_spreadsheet': 1, 'browser_wait': 2}; failed or timed out {'download_file': 1}; recorded planner errors 0; skill records 0.
* W2plus / pm-send-hello-message: actions {'browser_open': 1, 'browser_wait': 3, 'browser_fill': 4, 'browser_click': 5, 'browser_read': 2, 'service_request': 2}; failed or timed out {'browser_click': 2}; recorded planner errors 0; skill records 0.
* W2plus / admin-make-spreadsheet: actions {'browser_open': 1, 'browser_fill': 3, 'browser_click': 2, 'inspect_binding': 6, 'browser_read': 1, 'service_request': 2, 'download_file': 1, 'read_pdf': 1, 'render_pdf_pages': 1, 'interpret_visual_content': 2, 'read_file': 1, 'write_file': 1}; failed or timed out {'browser_click': 1, 'inspect_binding': 2}; recorded planner errors 0; skill records 0.
* W2plus / admin-ask-for-meeting-feedback: actions {'service_request': 14, 'request_reply': 1, 'browser_wait': 1, 'write_spreadsheet': 1}; failed or timed out {}; recorded planner errors 0; skill records 0.
* W2plus / admin-collect-requests-and-compute-total-price: actions {'service_request': 14, 'download_file': 1, 'read_pdf': 1, 'browser_wait': 1, 'write_file': 1}; failed or timed out {}; recorded planner errors 0; skill records 0.
* W2plus / ds-merge-multiple-sheets: actions {'download_file': 3, 'service_request': 8, 'inspect_binding': 4, 'inspect_workbook': 5, 'write_spreadsheet': 1, 'browser_wait': 2}; failed or timed out {'download_file': 1, 'inspect_binding': 1}; recorded planner errors 0; skill records 0.

Vision call records include actual requests, responses, token usage and artifact references. Original PDF and page bytes are in each run’s artifact store. A zero call count means the model did not use the capability; mere registration is not evidence of use. Partially written traces and pending evaluations are not final outcomes.

The automated harness initializes and stops each container and runs the official evaluator; no manual per-task observation routing is included. Browser access, evaluator and task initialization depend on shared services and model-based simulated coworkers. Waiting, external side effects and uncontrolled coworker behavior are not exactly-once or deterministic. Inspect each preserved trace and evaluator result for errors and host intervention.
