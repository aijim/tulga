# TULGA: hybrid agent execution framework

TULGA is an experimental framework for combining model reasoning with deterministic capabilities and persistent, event-driven execution. It is designed to let an application choose the execution structure a task needs, while retaining task state, evidence and artifact references. The existing evaluations do not establish a general advantage over conventional agents.

Version 0.1 supports a flat reactive action loop, autonomous composition of registered skills and actions, and caller-configured procedures. These use the existing task runtime, action validation, scoped bindings, artifact store, event manager and snapshot persistence. The host supplies the model, authorized tools, event polling and secure storage. See the [architecture and system design](SYSTEM_DESIGN.md), [public API](../../docs/public-api.md), [version 0.1 guide](../../docs/releases/VERSION_0_1.md) and [project-reporting application](../../docs/examples/PROJECT_MANAGEMENT_EXAMPLE.md).

## Install and try

```sh
python -m pip install .
python -m pip install '.[workplace]'  # optional table, PDF and browser adapters
```

The following runs a configured deterministic skill without a model API call or external service:

```python
from tulga import TulgaAgent

class NoTools:
    def list_capabilities(self):
        return []

agent = TulgaAgent(model=None, tools=NoTools())
workflow = {'steps': [{
    'id': 'sum', 'skill': 'calculate', 'goal': 'Calculate a total',
    'inputs': {'values': [125, 250], 'unit': 'minor_currency'},
    'output': 'total',
}]}
task = agent.execute('Calculate the total in minor units', workflow)
agent.advance()
print(agent.outputs(task)[0]['value'])  # 375
```

Use `submit(..., execution_mode="reactive")` for single-action decisions, `submit(..., execution_mode="autonomous")` for model-selected skills and native actions, and `execute(...)` for a configured skill plan. `observe`, `advance`, `save`, `resume`, `inspect`, `outputs` and `cancel` support host-managed execution. The [actions and skills guide](../../docs/actions-and-skills.md) explains capability contracts and the current fixed skill registry. [Version 0.1](../../docs/releases/VERSION_0_1.md) lists optional dependencies, tested behavior, unsupported operations and deployment requirements.

TULGA is a prototype, not a security sandbox or a production-ready service. Snapshots and artifacts may contain private data and credentials; the host must enforce authorization, protect storage and reconcile uncertain external side effects. It does not guarantee exactly-once delivery, semantic task correctness or live multi-day reliability.

## Historical runtime and benchmark documentation

The project now includes an integrated task runtime with scoped bindings, task lifecycles, event-driven suspension, action execution and snapshot persistence. Its simulated meeting-feedback workflow creates an Excel report and can resume from a saved state. See [SYSTEM_DESIGN.md](SYSTEM_DESIGN.md) for interfaces, design choices and reliability limits. Prior τ²-bench experiments remain available as regression and research artifacts.

For a current component-by-component guide, start with the [system documentation index](../../docs/README.md), including architecture, workflow control, state, context, events, actions, persistence and integrations.

The frozen autonomous benchmark and the SDK and optional Temporal experiments are described in [FRAMEWORK_MIGRATION_ASSESSMENT.md](../framework-integration/FRAMEWORK_MIGRATION_ASSESSMENT.md). The Temporal experiment requires `pip install -r requirements-temporal.txt` and a compatible test server; it is not the workplace runtime.

```sh
.venv/bin/pip install -r requirements-runtime.txt
.venv/bin/python -m workflows.demo_feedback
.venv/bin/python -m unittest discover -s tests -v
```

The demo uses a simulated messenger and writes `results/meeting_feedback_demo.xlsx` and a JSON snapshot; it does not send external messages. The host supplies a clock, observations and registered actions. The benchmark setup below is optional for the integrated runtime.

## Setup

Python 3.12 is required by the pinned benchmark. Clone and install the benchmark at the tested commit:

```sh
git clone https://github.com/sierra-research/tau2-bench.git ../tau2-bench
git -C ../tau2-bench checkout eb922f20204e3ed2e639699c87c6844f294d48e2
python3.12 -m venv .venv
.venv/bin/pip install -e ../tau2-bench
.venv/bin/python -m unittest discover -s tests -v
```

Set the appropriate model-provider credentials in your environment (for the defaults, `OPENAI_API_KEY`). The defaults use `openai/gpt-4.1-mini` for both the agent and the user simulator. The official evaluator may use a separate judge model, as configured by τ²-bench. The command uses paid API calls; review expected usage and costs before running.

```sh
# Official benchmark baseline and a four-architecture pilot, same tasks and budgets
.venv/bin/python -m experiments.tau2_pilot --modes official --task-ids 0 1 2 3 4
.venv/bin/python -m experiments.tau2_pilot --modes history summary ordinary semantic --task-ids 0 1 2 3 4
.venv/bin/python -m experiments.tau2_report
```

Change `--agent-model` and `--user-model` for other LiteLLM-compatible providers. `--max-steps`, `--max-errors`, `--seed`, `--task-ids`, and `--output` control the experiment. `configs/tau2_pilot.json` documents defaults; CLI flags are authoritative, and the JSON file is not loaded by the runner.

## Design and evaluation limits

`adapters/tau2/agents.py` implements full history, generated summary, ordinary bindings, and semantic bindings against τ²'s `HalfDuplexAgent` interface. Each receives the same native tools and full policy. State and summary updates use additional calls to the same model; older visible messages are archived, while the latest user turn and its tool-call/result pairs remain in context. State update failures retain unprocessed history. Model-generated state is not guaranteed correct; binding values currently use a generic JSON type, rather than model-inferred specific types. Task-specific schemas, hidden environment state, and expected answers are not provided to the agent.

`experiments/tau2_pilot.py` uses the benchmark's retail tasks, user simulator, orchestrator and evaluator. One JSON file per run contains the official result and trajectory, model-call accounting and state snapshots. Agent call counts include state or summary updates, but count logical calls rather than provider-level retries; failed calls may lack usage data. Provider-reported usage and benchmark-estimated cost can be missing or inaccurate, and evaluator costs are not included in the agent-and-user cost summary. Repeated identical tool calls are an observable diagnostic, not proof of redundancy. Binding correctness and context misses require annotation and are reported as unknown. Raw trajectories may contain sensitive simulated data.

The first task-level integration tests and a five-task pilot are engineering checks, not research conclusions. The experiment does not yet implement agent-triggered archive retrieval, independent annotation of binding correctness or context misses, confidence intervals, repeated trials, or a complete evaluation of cost including evaluator calls. No τ² benchmark success criteria are modified. In-memory binding/frame components remain separate from benchmark-specific code; the earlier deterministic simulations and synthetic benchmark are retained for unit tests only.

The recorded five-task comparison in this workspace is under `results/tau2_comparison/`; `results/tau2_integration/` and `results/tau2_retest/` contain preliminary checks. `results/tau2_pilot/` also contains earlier/interrupted runs and should not be combined with the final comparison. Generate a comparison table and evidence pointers with `python -m experiments.tau2_table results/tau2_comparison` and `python -m experiments.tau2_analysis results/tau2_comparison`.

## Trajectory-derived state diagnostic

`IMPLEMENTATION_AUDIT.md`, `FAILURE_ANALYSIS.md`, and `ARCHITECTURAL_REVISIONS.md` document the pilot diagnosis and proposed changes. The 20 prefix-only decision points and review instructions are in `datasets/state_sufficiency/`. The corrected state candidates are lossless event transcriptions, not independently human-reviewed or compact state annotations.

```sh
# Rebuild the dataset without changing the original benchmark results
.venv/bin/python -m experiments.state_sufficiency --generate
# Optional model-backed diagnostics; this makes paid model calls
.venv/bin/python -m experiments.state_sufficiency --run --workers 3
.venv/bin/python -m experiments.state_sufficiency_report
```

Diagnostic decisions use native τ² tools on isolated replays and are judged against visible history and policy by an LLM. A successful tool call is not proof of policy compliance, and the same model is used as decision maker and judge. Raw outputs and uncertainty are saved in `results/state_sufficiency/`; `STATE_SUFFICIENCY_RESULTS.md` summarizes the completed records. These are trajectory-derived diagnostics, not official benchmark scores.

## Execution-centric binding ablations

The separate execution-time store, argument references and generic internal operations are described in [EXECUTION_BINDINGS.md](../bindings/EXECUTION_BINDINGS.md). The original agents and their results remain unchanged. The deterministic check on saved tool outputs is `python -m experiments.execution_binding_offline`; the model-backed B1–B4 runner is `python -m experiments.execution_binding_pilot`, and `python -m experiments.execution_binding_report` produces a table from saved runs. Model-backed runs require the pinned τ² checkout and paid model access. The report explicitly records when the model never selects references or internal operations, and explains comparison confounds and unknown semantic annotations.

## Symbolic action-selection diagnostics

The next-stage source is under `diagnostics/symbolic/` and does not alter the existing agents. [SYMBOLIC_SELECTION_RESULTS.md](../bindings/SYMBOLIC_SELECTION_RESULTS.md) and [SYMBOLIC_SELECTION_ANALYSIS.md](../bindings/SYMBOLIC_SELECTION_ANALYSIS.md) document the ten trajectory-derived reference cases, four metadata variants, two natural computation questions, and context serializer measurements. The dataset review guide is in `datasets/symbolic_selection/README.md`; all cases await independent review.

```sh
.venv/bin/python -m diagnostics.symbolic.dataset
.venv/bin/python -m diagnostics.symbolic.reference_experiment --group all --workers 5
.venv/bin/python -m diagnostics.symbolic.computation_experiment --trials 3 --workers 4
.venv/bin/python -m diagnostics.symbolic.refund_experiment --trials 3 --workers 4
.venv/bin/python -m diagnostics.symbolic.context_study
.venv/bin/python -m diagnostics.symbolic.report
```

The reference and computation commands call the configured model and incur cost. They are decision-level diagnostics, not official benchmark scores; exact agreement with a recorded action is not a unique correctness criterion. Directory/projection token figures are local estimates and do not establish decision quality. Raw observations remain in the source records and can be fetched through an explicit local lookup; the experiment does not implement an agent-facing archive retrieval condition.

Candidate grounding and controlled history pilot:

```bash
.venv/bin/python -m diagnostics.symbolic.candidate_grounding --workers 6
.venv/bin/python -m experiments.history_bindings --task-ids 0 1 2 3 4 --workers 3
```

See `CANDIDATE_GROUNDING_RESULTS.md` for scope and review limitations and `EXPRESSION_INTERFACE.md` for the separately implemented expression grammar.

The hybrid planner and natural-language meeting adapter are documented in `SYSTEM_DESIGN.md`. Mock-backed integration tests: `.venv/bin/python -m unittest tests.test_hybrid_agent -v`. An optional model-backed smoke test is `.venv/bin/python -m experiments.hybrid_model_smoke`; it requires `OPENAI_API_KEY` and makes paid API calls.

To run the opt-in paid model test, use `RUN_MODEL_TESTS=1 .venv/bin/python -m unittest tests.test_live_hybrid -v`. The live model completed the small meeting-interpretation check; its separate expense workflow did not complete in the recorded run. See `results/hybrid_model_final/` and `SYSTEM_DESIGN.md` for the trace and limitations.

A later live run completed the expense task with a host-delivered reply after one rejected reference; its trace is in `results/hybrid_model_transition/`. Earlier failed traces are retained for comparison.

The initial event inbox and in-process scheduler are in `runtime/unified/events.py`; inspect a snapshot with `.venv/bin/python -m runtime.unified.inspect SNAPSHOT`. See `SYSTEM_DESIGN.md` for the current integration and durability limits.

`runtime.unified.StatefulAgent` exposes the integrated task/event interface. The initial live two-task smoke run failed; a later, separately implemented skill-composition slice completed a simulated meeting-and-expense run. See `SYSTEM_DESIGN.md` for their different scope and limitations.

The skill-composition vertical slice is in `runtime/unified/skills.py`; its simulated live run can be reproduced with `.venv/bin/python -m experiments.skill_live` (requires `OPENAI_API_KEY` and incurs model charges). See `SYSTEM_DESIGN.md` and the preserved `results/skill_live/` and `results/skill_live_retest/` traces for the failure and retest.

The frozen A0/A1 retail regression pilot and its compatibility caveats are in `FROZEN_BENCHMARK_REPORT.md`. A later A2 experiment registered composite skills, but they were not selected in its recorded benchmark runs.

For the frozen prompt-token audit, install `requirements-analysis.txt` and run `.venv/bin/python -m experiments.context_overhead`. See `CONTEXT_OVERHEAD_ANALYSIS.md`; A1.1 and A2 are separate from the frozen A1 baseline.

The experimental A3 task-scoped adapter and regression are described in `A3_EXECUTION_REPORT.md`; TheAgentCompany candidate tasks and integration requirements are in `THEAGENTCOMPANY_PLAN.md`.

The A3 frame-granularity audit and experimental A3.1 path are documented in `A3_OVERHEAD_ANALYSIS.md`. A3 and earlier frozen benchmark artifacts remain separate.

The optional Python-interface diagnostic is documented in `PYTHON_INTERFACE_REPORT.md`. Its restricted AST interpreter is experimental and must not be treated as a security boundary.

Shared information reuse is an opt-in runtime prototype. See [SHARED_INFORMATION_DESIGN.md](../shared-information/SHARED_INFORMATION_DESIGN.md) and [ACQUISITION_REUSE_AUDIT.md](../shared-information/ACQUISITION_REUSE_AUDIT.md) for contracts, freshness policies and evaluation. Those reports record the scheduling status at the time; the newer workplace event bridge is described below.

The workplace event bridge is available as `adapters.workplace.event_agent.WorkplaceEventAgent`. It uses the existing hybrid planner and event scheduler to run task frames, correlates asynchronous workplace results, and persists per-frame queues and browser state. `submit_task`, `run_until_idle`, `receive_event`, `inspect`, `save`, and `restore` provide its basic interface. Read observations may be explicitly published and bound as shared information under a caller-provided authorization boundary; a fresh requirement never uses `bind_existing_information`. See [WORKPLACE_EVENT_SCHEDULING.md](../procedural-execution/WORKPLACE_EVENT_SCHEDULING.md) for tests, live attempts and limitations.

`submit_skill_plan` can explicitly install a parameterized collection plan with authorized workplace contacts. `submit_autonomous_task` also lets the model compose skills with synchronous native actions and discover contacts from a host-authenticated workplace session. The executor fans out requests, resumes on correlated replies, interprets and aggregates results, and supports exact integer minor-unit calculations. The recorded HR comparison and interviewer generalization are in [WORKPLACE_AUTONOMOUS_EVALUATION.md](../benchmarks/WORKPLACE_AUTONOMOUS_EVALUATION.md); they are small single-run evaluations with the limitations described there.

## Public execution facade

`from tulga import TulgaAgent` provides an explicit-mode facade over the existing workplace execution runtime. See [the public API guide](../../docs/public-api.md), [the project-report example](../../docs/examples/PROJECT_MANAGEMENT_EXAMPLE.md), and [the consolidation and acceptance report](../framework-integration/FRAMEWORK_CONSOLIDATION_REPORT.md). Version 0.1 uses a single-frame reactive controller alongside procedural execution. Persisted snapshots require protection because they may contain service credentials and task data. See [Version 0.1 status and installation](../../docs/releases/VERSION_0_1.md).
