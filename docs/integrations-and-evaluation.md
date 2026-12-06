# Integrations and evaluation

## Workplace environment

[`WorkplaceEventAgent`](../tulga/adapters/workplace/event_agent.py) combines the unified task runtime, event manager and workplace backends. Its public methods include `submit_task`, `install_plan`, `submit_skill_plan`, `submit_autonomous_task`, `submit_reactive_task`, `receive_event`, `receive_result`, `run_until_idle`, `inspect`, `save` and `restore`. `submit_skill_plan` accepts a configured plan and contact mapping; `submit_autonomous_task` asks the model for a skill/native composition and uses a registered contact-discovery capability with host-provided authentication.

[`DockerWorkspaceBackend`](../tulga/adapters/workplace/docker_backend.py) exposes bounded workspace and service operations inside an initialized benchmark container. [`BrowserBackend`](../tulga/adapters/workplace/browser_backend.py) uses Playwright and per-frame browser contexts. [`RocketChatReplies`](../tulga/adapters/workplace/replies.py) implements asynchronous direct-message polling. The older [`WorkplaceAgent`](../tulga/adapters/workplace/agent.py) and context/artifact variants are separate benchmark implementations, retained for comparison.

The workplace skill integration was exercised on an existing HR feedback task with both configured and model-generated plans; each scored 5/5 in the recorded single-run comparison. The model-generated plan selected collection and extended itself after feedback arrived. A separate interviewer task scored 4/6, although its output named an observed agreeing interviewer. The separate experiment repository contains model-call, host-intervention, generalization and comparison details. The earlier equipment task scored 1/4 despite a total consistent with its observed replies and catalog; its evaluator assumptions are documented in that repository. These small runs do not establish general superiority.

## τ²-bench and other experiments

[`adapters/tau2`](../tulga/adapters/tau2) contains several frozen or experimental agents. Some use the unified runtime and delegated native actions; others investigate context, hierarchy, skills or Python interfaces. Their names do not imply that every registered skill was used. The official benchmark environment, simulator and evaluator are external dependencies and should remain separate from runtime state and agent-visible answers. The benchmark setup, pinned versions and experiment commands are maintained in the separate experiment repository and are not supplied here.

[`workflows/meeting_feedback.py`](../tulga/workflows/meeting_feedback.py) is a deterministic reference workflow with a simulated messenger; [`workflows/neural_meeting.py`](../tulga/workflows/neural_meeting.py) contains neural experiments. Research datasets and diagnostics are maintained in the separate experiment repository and are not included here. The simulated workflow is not an official workplace evaluation.

## Tests and evidence

For a small core regression check, install the package and pytest in an isolated environment, then run:

```sh
python -m pip install . pytest
RUN_MODEL_TESTS=0 python -m pytest -q tests/test_control_capabilities.py
```

The full copied test suite also contains pytest-style tests and tests for external benchmark integrations. It needs additional dependencies and benchmark environments that are not installed by the base package; `unittest discover` alone does not execute all pytest-style tests. Tests using fixtures or mocks do not establish live behavior.

Benchmark traces, snapshots, output files and experiment manifests are not distributed in this repository. The `results/` path is ignored if generated locally. Historical results above come from the separate experiment repository and should be interpreted with their original setup and limitations.
