# Integrations and evaluation

## Workplace environment

[`WorkplaceEventAgent`](../adapters/workplace/event_agent.py) combines the unified task runtime, event manager and workplace backends. Its public methods include `submit_task`, `install_plan`, `submit_skill_plan`, `receive_event`, `receive_result`, `run_until_idle`, `inspect`, `save` and `restore`. `submit_skill_plan` accepts an explicitly configured plan and authorized contact mapping; it is not currently automatic selection of skills by the hybrid planner.

[`DockerWorkspaceBackend`](../adapters/workplace/docker_backend.py) exposes bounded workspace and service operations inside an initialized benchmark container. [`BrowserBackend`](../adapters/workplace/browser_backend.py) uses Playwright and per-frame browser contexts. [`RocketChatReplies`](../adapters/workplace/replies.py) implements asynchronous direct-message polling. The older [`WorkplaceAgent`](../adapters/workplace/agent.py) and context/artifact variants are separate benchmark implementations, retained for comparison.

The workplace skill integration was exercised on an existing HR feedback task: an explicitly installed plan collected three replies, resumed after a separate process restored the snapshot, and sent a review. The official evaluator scored that run 5/5. The host still prepared contacts and installed the plan. See [WORKPLACE_SKILL_EXECUTION_REPORT.md](../WORKPLACE_SKILL_EXECUTION_REPORT.md). The earlier equipment task scored 1/4 despite a total consistent with its observed replies and catalog; [EQUIPMENT_CHECKPOINT_ANALYSIS.md](../EQUIPMENT_CHECKPOINT_ANALYSIS.md) documents evaluator assumptions. These are small, unmatched runs, not evidence of a general performance or efficiency advantage.

## τ²-bench and other experiments

[`adapters/tau2`](../adapters/tau2/) contains several frozen or experimental agents. Some use the unified runtime and delegated native actions; others investigate context, hierarchy, skills or Python interfaces. Their names do not imply that every registered skill was used. The official benchmark environment, simulator and evaluator are external dependencies and should remain separate from runtime state and agent-visible answers. Setup, pinned benchmark version and commands are in the [README](../README.md).

[`workflows/meeting_feedback.py`](../workflows/meeting_feedback.py) is a deterministic reference workflow with a simulated messenger; [`workflows/neural_meeting.py`](../workflows/neural_meeting.py) contains neural experiments. [`datasets`](../datasets/) and [`diagnostics`](../diagnostics/) hold research cases and scripts. They are not equivalent to the official workplace evaluation.

## Tests and evidence

The standard local test command is `.venv/bin/python -m unittest discover -s tests -q`. Tests use a mixture of deterministic fixtures and optional integrations; skipped or mock-backed tests do not establish live behavior. The workplace event and skill tests cover waiting, correlation, restoration, authorization checks and aggregation; official live scores and host intervention are reported separately.

Benchmark traces, snapshots, output files and source manifests are stored under `results/` in this workspace. That directory is intentionally ignored by Git because it is large and may contain credentials or private observations. A clone of the repository therefore contains code and reports but not the local traces. Paid model calls, simulator and evaluator costs, and external environment setup are not included in all reports; consult the relevant experiment before comparing results.

See [WORKPLACE_BENCHMARK_REPORT.md](../WORKPLACE_BENCHMARK_REPORT.md), [WORKPLACE_DECISION_AUDIT.md](../WORKPLACE_DECISION_AUDIT.md), and [FROZEN_BENCHMARK_REPORT.md](../FROZEN_BENCHMARK_REPORT.md) for the actual experiments and their limitations.
