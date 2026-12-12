# Tulga

**An experimental agent runtime for combining neural decisions with deterministic execution.**

Tulga explores a different way to build LLM agents: maintain information independently of the model's context, translate model responses into grounded operations, and execute those operations through a shared runtime.

Instead of treating the conversation history as the agent's entire working memory, Tulga maintains explicit values, bindings and execution state. The model decides what to do when interpretation or judgment is needed; the runtime handles exact computation, control flow and registered operations.

Tulga is a completed research prototype, shared to make its architectural ideas and experimental results available for study. It is not intended to compete with production agent frameworks.

## Understanding Tulga

New to Tulga? Start with Understanding Tulga — A Programmer's Guide.

This guide explains Tulga's execution model through practical examples and analogies to programming languages, runtime systems, and operating systems. It covers Programs, WorkFrames, scheduling, information management, model decisions, and the composition of neural and deterministic computation.

For detailed component specifications, see the Architecture Reference.

## Design principles

- **Language carries intent; values carry data.** Keep structured information in the runtime rather than repeatedly reconstructing it from text.
- **Separate information from context.** The information maintained by an agent and the information presented to a model are different concerns.
- **Exact when possible, neural when necessary.** Use deterministic operations for computation and model inference for decisions that require interpretation.
- **Ground decisions before execution.** Resolve references, validate arguments and check capability contracts before carrying out proposed operations.
- **One execution architecture.** Reactive decisions, deterministic programs and waiting for external events share the same execution hierarchy.
- **Preserve evidence.** Retain provenance, execution outcomes and failure information so that subsequent decisions can use them.

## Main features

| Feature | Description |
| --- | --- |
| Scoped information management | Immutable stored values, local bindings, explicit transfers, provenance and optional coverage metadata. |
| Replaceable context construction | Construct bounded model views from maintained information, capabilities and execution evidence without treating the prompt as the authoritative store. |
| Response grounding | Translate model decisions into runtime programs and resolve references against the information available to the invocation. |
| Capability contracts | Describe registered operations and their inputs, outputs and execution requirements; the host supplies authorized implementations. |
| Unified execution | Compose model-driven Goals, registered Calls and bounded Plans in one Program/WorkFrame hierarchy. |
| Hybrid computation | Optionally delegate supported pure Python regions to a filtered worker while keeping external operations and persistent publication under runtime control. |
| Event-driven lifecycle | Suspend work for correlated external observations, resume execution and persist runtime snapshots. |

## Architecture

![Tulga architecture: the agent boundary, model interface, information management and execution](docs/assets/architecture.svg)

Tulga has four functional components operating on a shared, Controller-owned **Information** foundation. The **Controller** coordinates execution and applies information updates. The **Context Constructor** prepares model input, and **Response Grounding** interprets and validates model output. The **Executor** carries out registered operations and Plans. The LLM and external services are outside the agent; the host provides their implementations and authorization.

### Core terminology

| Term | Meaning |
| --- | --- |
| Value | Stored data, independent of its presentation to the model. |
| Binding | A scoped name or reference to a stored value. |
| Capability | A registered operation the runtime can invoke under a contract. |
| Program | An executable description of work: a Goal, Call or Plan. |
| Goal | Work requiring model-driven decisions. |
| Call | Invocation of a registered operation. |
| Plan | Bounded composition of executable work and computation. |
| WorkFrame | Runtime record of a Program's execution, including local bindings and lifecycle state. |

### A small conceptual example

Suppose the user asks: “Read the expense records and calculate the total.”

1. The model selects an available operation to retrieve the records.
2. The runtime executes the operation and stores its result as a value with a binding.
3. The next model context presents an appropriate view of the records and their reference.
4. The model proposes a calculation using that reference; grounding resolves it to the stored data.
5. The executor performs the calculation and publishes the result for the next decision or final response.

For records containing `12.50`, `8.00` and `4.25`, the exact total is `24.75`. The model need not reproduce the records or calculate the sum in natural language. This example illustrates the design, not a guarantee that a model will always choose the correct operations.

## Installation

Python 3.10 or later is required. From the source checkout:

```bash
git clone https://github.com/aijim/tulga.git
cd tulga
python -m venv .venv
source .venv/bin/activate
python -m pip install .
```

Optional integrations:

```bash
python -m pip install '.[models,appworld]'
python -m pip install '.[workplace]'
```

Optional extras install Tulga-side dependencies only. AppWorld itself and other external environments must be installed and configured separately. The core needs no model SDK or benchmark installation.

## Quick start

The public entry point is `TulgaAgent`. This minimal example uses a stub model and an empty capability backend, so it requires no API key or paid inference.

```python
import json
from tulga import TulgaAgent
from tulga.contracts.models import ModelResponse


class Model:
    def complete(self, prompt):
        return ModelResponse(json.dumps({
            "kind": "respond",
            "text": "Hello from Tulga."
        }))


class Tools:
    def list_capabilities(self):
        return []


agent = TulgaAgent(Model(), Tools())
task = agent.submit("Say hello", execution_mode="reactive", budget=1)
agent.advance()
print(agent.outputs(task)["result"])
```

For an example involving actual structured data and deterministic computation, run the included offline CSV example from the repository root:

```bash
python -m examples.reactive_csv
```

It uses recorded decisions rather than live inference. The documented expected result is `Total: 3.30`.

For live use, inject a model client and an authorized capability backend. The host drives execution, delivers external events and manages credentials and durable storage. Managed execution is the default; hybrid Python computation is opt-in.

`submit()` creates a reactive Goal; `execute()` runs a host-supplied Plan or script.
Hybrid list updates use binding-local copy-on-write rather than Python alias
mutation. Published collection limits, managed loop limits and sandbox limits have
different scopes. Read the [Executor guide](docs/executor.md) before writing hybrid
Plans, and the [Controller guide](docs/controller.md) for recovery and host limits.

## Development

```bash
python -m pip install -e ".[dev]"
python -m pytest
python -m black --check tulga tests examples
python -m build
```

Tests use recorded decisions, mocks and local computation; they do not make paid model calls. Sandboxed computation requires Linux x86_64 with the required kernel facilities. Unsupported hosts fail closed; sandbox-dependent tests may skip. Historical experiments and raw benchmark artifacts remain in the separate research repository.

## Experimental results

Tulga was evaluated on AppWorld, a benchmark for agents interacting with simulated applications.

| Evaluation | Tasks passed | Success rate |
| --- | ---: | ---: |
| Historical frozen v0.4 configuration, test-normal | 109 / 168 | 64.9% |
| Frozen hybrid configuration, test-normal | 108 / 168 | 64.3% |

**Best recorded full test-normal result: 109/168 (64.9%).** The two configurations differ in execution and interface implementation. Later changes were evaluated on selected development cases or offline tests, not on a new full test-normal run documented here. The best historical score should not be interpreted as a fresh measurement of the final source tree.

The experiments demonstrate that the architecture can execute substantial multi-step application tasks, but do not establish superior accuracy, efficiency or reliability relative to other frameworks. Model variability, incorrect decisions and resource limits remain important failure modes.

See the [research summary](https://github.com/aijim/tulga_experiment/blob/70c97fd189fbc5550b25458932170942c30c75f5/research/RESEARCH_SUMMARY.md) and [full hybrid evaluation report](https://github.com/aijim/tulga_experiment/blob/70c97fd189fbc5550b25458932170942c30c75f5/research/benchmarks/APPWORLD_HYBRID_TESTNORMAL168_20261211.md) for experimental context and limitations.

## Documentation

| Guide | Contents |
| --- | --- |
| [Architecture](docs/architecture.md) | System boundary, terminology and component interactions. |
| [Controller](docs/controller.md) | Programs, WorkFrames, scheduling, events and recovery. |
| [Information management](docs/information_management.md) | Values, bindings, scope, provenance and coverage. |
| [Context Constructor](docs/context_constructor.md) | Constructing bounded model views from runtime information. |
| [Response Grounding](docs/response_grounding.md) | Decision admission, reference resolution and program preparation. |
| [Executor](docs/executor.md) | Registered Calls, managed Plans and hybrid computation. |

## Project status and limitations

Tulga is a frozen experimental project. Its purpose is to share an implemented architectural approach and the lessons from evaluating it, rather than to offer a production-ready agent platform.

Capability contracts and grounding do not guarantee that a model's decision is semantically correct. Recovery is explicit, not automatic rollback; external effects are not guaranteed exactly once. Hybrid computation supports a restricted subset of Python, not arbitrary code or unrestricted tool access. Production security and general benchmark superiority have not been established.
