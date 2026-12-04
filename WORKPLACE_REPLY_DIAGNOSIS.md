# Workplace reply timeout diagnosis

The four v6 requests reached RocketChat and all four recipients replied. The original poller compared the supplied `sender` only with the reply's RocketChat username. The planner had supplied the recipient's RocketChat user ID instead. Consequently every real reply was excluded and the four waits eventually timed out. This is a reply-adapter contract defect; the available evidence does not show a scheduler-correlation or delivery failure.

| Recipient | Outgoing message found in server history | Reply found from supplied user ID | Reply delay | Reply before restart |
|---|---|---|---:|---|
| Huang Jie | Yes | Yes | 3.65 s | Yes |
| Sophia Rodriguez | Yes | Yes | 1.83 s | Yes |
| Mike Chen | Yes | Yes | 2.56 s | Yes |
| Sarah Johnson | Yes | Yes | 3.06 s | No |

The content asked each recipient for equipment names and quantities, and was appropriate for the visible task. These checks used the saved server-assigned outgoing IDs, exact room histories and user IDs, not inferred responses. Each reply preceded its configured deadline. Sarah's reply was posted after the agent process restarted, showing the simulator was not dependent on the agent process remaining alive. The original saved runtime records show timeouts rather than delivered replies. The corrected poller was separately tested against the existing four histories and selected the corresponding reply in all four cases; that read-only replay is not a successful execution of the task.

`RocketChatReplies` now accepts either a user ID or a username and its public capability descriptions say so. Regression tests cover both forms, wrong senders and pre-request messages. Matching still uses room, sender and time rather than a guaranteed reply-to identifier; replies in a reused room may remain ambiguous. The previous 1/4 official result and its original evaluation remain unchanged. A later live run must establish successful routing, output correctness and any out-of-order handling independently.
