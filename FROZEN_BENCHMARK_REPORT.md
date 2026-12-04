# Frozen τ² retail comparison

A0 is the official τ² LLMAgent; A1 is the frozen unified native-action adapter. Both use the same pinned commit, five original retail tasks, GPT-4.1-mini user simulator, evaluator, policy, tools, seed 42 and 30-step/5-error limits. A1 uses JSON action selection over full visible history and directly captured bindings; A0 uses the official native tool-calling protocol. Prompt structure, tool interface, API client and user interaction can differ between architectures. One stochastic run per task/model is a small regression pilot, not causal evidence.

| Agent | Model | Completed runs | Reward 1 | DB match | Mean calls | Mean input tokens/task | Mean prompt tokens/call | Mean output tokens/task | Reasoning tokens reported | Tool errors | Checked exact bindings | Estimated agent cost |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: |
| A0 | mini | 5/5 | 1/5 | 4/5 | 10.4 | 55677.2 | 5353.6 | 695.8 | 0 | 0 | — | $0.116921 |
| A0 | sol | 5/5 | 4/5 | 4/5 | 11.6 | 63245.6 | 5452.2 | 633.2 | 78 | 0 | — | $0.664116 |
| A0 | astra | 5/5 | 5/5 | 5/5 | 11 | 57024.8 | 5184.1 | 599.6 | 85 | 0 | — | $2.400912 |
| A1 | mini | 5/5 | 1/5 | 2/5 | 13.4 | 166966.4 | 12460.2 | 908.2 | 0 | 0 | 36/36 | $0.341198 |
| A1 | sol | 5/5 | 5/5 | 5/5 | 11.4 | 139791.2 | 12262.4 | 636.8 | 76 | 0 | 39/39 | $1.429752 |
| A1 | astra | 5/5 | 5/5 | 5/5 | 11.6 | 141629.6 | 12209.4 | 674.2 | 188 | 0 | 39/39 | $5.800024 |

| Agent | Model | Mean simulation seconds | Invalid decisions | Estimated cost per successful task |
| --- | --- | ---: | ---: | ---: |
| A0 | mini | 23.5 | not measured | 0.116921 |
| A0 | sol | 36.0 | not measured | 0.166029 |
| A0 | astra | 40.4 | not measured | 0.480182 |
| A1 | mini | 51.6 | 6 | 0.341198 |
| A1 | sol | 39.3 | 0 | 0.28595 |
| A1 | astra | 50.5 | 0 | 1.160005 |

The binding check compares captured successful tool results against their decoded runtime binding values. Repeated values are counted repeatedly; this does not assess whether a selected value or action was semantically correct. NL reward components and per-task rewards are in `results/frozen_matrix_matched/summary.json`; null NL components are not passes. Prompt-token means divide aggregate reported input tokens by calls. Reasoning-token reporting depends on client-provided usage and may be incomplete. Output tokens already include reasoning tokens. Cost is an estimate for the agent using uncached standard rates; cache discounts and writes, retries without reported usage, simulator and evaluator costs are not included. Official agent costs where reported and simulated-user costs are retained per run; evaluator costs are not available.

The official Sol/Astra client was routed through τ²’s Responses bridge without changing the official decision logic. A request-body probe showed that the portable reasoning-effort option was dropped; the evaluated runner instead passes reasoning in the Responses request body. The earlier affected records and failed Chat Completions compatibility attempt remain in `results/frozen_matrix/` and are excluded. The probe is `results/frozen_matrix/effort_probe.json`. A0 mini used the official Chat Completions path, while A1 uses Responses; provider transport and temperature defaults are not strictly matched.

A1 uses task frame, runtime context, direct bindings and delegated action continuation. It does not use the event manager for native results, does not execute composite skills, and does not perform task decomposition in these runs. A0 has no corresponding unified runtime snapshots. Full records, evaluator outcomes, model responses, tool calls and A1 final snapshots are under `results/frozen_matrix_matched/`. Failed provider or runner attempts, if any, are retained separately and are not treated as task failures in the table.

Frozen source manifest SHA-256: `27103ea1224ca9220d6ab1274b863f2f588ebc8d583d6105ee2ddd48d9658afc`; pinned τ² commit: `eb922f20204e3ed2e639699c87c6844f294d48e2`. The manifest is `results/frozen_a1/manifest.sha256`. The separate `runtime/unified/composite.py` state machine was implemented after freezing and is not part of A1. It is tested for local expressions, two externally delegated actions, restoration, duplicate delivery, failure and output export, but has not been integrated into an A2 τ² adapter or evaluated live.
