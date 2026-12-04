# Integrations and evaluation

## Workplace environment

[`WorkplaceEventAgent`](../adapters/workplace/event_agent.py) combines the unified task runtime, event manager and workplace backends. Its public methods include `submit_task`, `install_plan`, `submit_skill_plan`, `submit_autonomous_task`, `submit_reactive_task`, `receive_event`, `receive_result`, `run_until_idle`, `inspect`, `save` and `restore`. `submit_skill_plan` accepts a configured plan and contact mapping; `submit_autonomous_task` asks the model for a skill/native composition and uses a registered contact-discovery capability with host-provided authentication.

[`DockerWorkspaceBackend`](../adapters/workplace/docker_backend.py) exposes bounded workspace and service operations inside an initialized benchmark container. [`BrowserBackend`](../adapters/workplace/browser_backend.py) uses Playwright and per-frame browser contexts. [`RocketChatReplies`](../adapters/workplace/replies.py) implements asynchronous direct-message polling. The older [`WorkplaceAgent`](../adapters/workplace/agent.py) and context/artifact variants are separate benchmark implementations, retained for comparison.

The workplace skill integration was exercised on an existing HR feedback task with both configured and model-generated plans; each scored 5/5 in the recorded single-run comparison. The model-generated plan selected collection and extended itself after feedback arrived. A separate interviewer task scored 4/6, although its output named an observed agreeing interviewer. See [WORKPLACE_AUTONOMOUS_EVALUATION.md](../research/benchmarks/WORKPLACE_AUTONOMOUS_EVALUATION.md) for model calls, host intervention, generalization and comparison caveats. The earlier equipment task scored 1/4 despite a total consistent with its observed replies and catalog; [EQUIPMENT_CHECKPOINT_ANALYSIS.md](../research/benchmarks/EQUIPMENT_CHECKPOINT_ANALYSIS.md) documents evaluator assumptions. These small runs do not establish general superiority.

## τ²-bench and other experiments

[`adapters/tau2`](../adapters/tau2) contains several frozen or experimental agents. Some use the unified runtime and delegated native actions; others investigate context, hierarchy, skills or Python interfaces. Their names do not imply that every registered skill was used. The official benchmark environment, simulator and evaluator are external dependencies and should remain separate from runtime state and agent-visible answers. Setup, pinned benchmark version and commands are in the [README](../README.md).

[`workflows/meeting_feedback.py`](../workflows/meeting_feedback.py) is a deterministic reference workflow with a simulated messenger; [`workflows/neural_meeting.py`](../workflows/neural_meeting.py) contains neural experiments. [`datasets`](../datasets) and [`diagnostics`](../diagnostics) hold research cases and scripts. They are not equivalent to the official workplace evaluation.

## Tests and evidence

The standard local test command is `.venv/bin/python -m unittest discover -s tests -q`. Tests use a mixture of deterministic fixtures and optional integrations; skipped or mock-backed tests do not establish live behavior. The workplace event and skill tests cover waiting, correlation, restoration, authorization checks and aggregation; official live scores and host intervention are reported separately.

Benchmark traces, snapshots, output files and source manifests are stored under `results/` in this workspace. That directory is intentionally ignored by Git because it is large and may contain credentials or private observations. A clone of the repository therefore contains code and reports but not the local traces. Paid model calls, simulator and evaluator costs, and external environment setup are not included in all reports; consult the relevant experiment before comparing results.

See [WORKPLACE_BENCHMARK_REPORT.md](../research/benchmarks/WORKPLACE_BENCHMARK_REPORT.md), [WORKPLACE_DECISION_AUDIT.md](../research/procedural-execution/WORKPLACE_DECISION_AUDIT.md), and [FROZEN_BENCHMARK_REPORT.md](../research/benchmarks/FROZEN_BENCHMARK_REPORT.md) for the actual experiments and their limitations.
