# Tulga

**An experimental agent runtime for combining neural decisions with deterministic execution.**

Tulga represents work as Programs: model-driven Goals, registered Calls and executable Plans. The runtime manages their execution through WorkFrames and maintains values, bindings and execution state separately from the context supplied to the model.

Tulga is a completed research prototype, shared to make its architectural ideas and experimental results available for study. It is not intended to compete with production agent frameworks.

## Understanding Tulga

New to Tulga? Start with [Understanding Tulga — A Programmer's Guide](docs/understanding_tulga.md).

This guide explains Tulga's execution model through practical examples and analogies to programming languages, runtime systems, and operating systems. It covers Programs, WorkFrames, scheduling, information management, model decisions, and the composition of neural and deterministic computation.

For detailed component specifications, see the [Architecture Reference](docs/architecture.md).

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

Tulga was evaluated on AppWorld test-normal using GPT-5.6 Luna (`gpt-5.6-luna`), medium reasoning. Each configuration ran twice on the same 168 tasks. The evaluated runtime source was [`ba4929d`](https://github.com/aijim/tulga/commit/ba4929d449dada0746f6b8f6380b51d2217fd826); subsequent changes on this branch through this documentation update are documentation-only.

| Configuration | Run 1 | Run 2 | Successful attempts | Success rate |
| --- | ---: | ---: | ---: | ---: |
| Full Tulga | 116/168 | 114/168 | 230/336 | 68.5% |
| History-oriented context | 101/168 | 104/168 | 205/336 | 61.0% |
| Literal transfer | 114/168 | 105/168 | 219/336 | 65.2% |
| Hidden framework coverage | 115/168 | 109/168 | 224/336 | 66.7% |

Full Tulga achieved 68.5% pooled over two runs (116 and 114 of 168). The history-oriented condition recorded 37 context-limit terminations, compared with zero for full Tulga. Three of the 1,344 attempts had no official score due to host deadlines; all attempts remain in the denominators.

These are descriptive ablations within Tulga, not comparisons with independent frameworks or evidence of statistical significance. The test split had already been used during development. See [experimental results](docs/experimental_results.md) for configuration details, historical results and limitations, and the [December evaluation aggregate tables](https://github.com/aijim/tulga/blob/b124d3a513ff5360f923a7c616f6397293786ac4/docs/december_2026_evaluation_summary.md).

## Documentation

| Guide | Contents |
| --- | --- |
| [Architecture](docs/architecture.md) | System boundary, terminology and component interactions. |
| [Controller](docs/controller.md) | Programs, WorkFrames, scheduling, events and recovery. |
| [Information management](docs/information_management.md) | Values, bindings, scope, provenance and coverage. |
| [Context Constructor](docs/context_constructor.md) | Constructing bounded model views from runtime information. |
| [Response Grounding](docs/response_grounding.md) | Decision admission, reference resolution and program preparation. |
| [Executor](docs/executor.md) | Registered Calls, managed Plans and hybrid computation. |
| [Experimental results](docs/experimental_results.md) | AppWorld evaluation, ablations and limitations. |

## Related work

The following work addresses related problems. Tulga makes no claim of novelty relative to these approaches; the references do not indicate implementation dependencies.

- [CodeAct](https://arxiv.org/abs/2402.01030) and [TaskWeaver](https://arxiv.org/abs/2311.17541): executable code and stateful tool composition.
- [CaMeL](https://arxiv.org/abs/2503.18813): restricted program execution and information-flow security.
- [MemGPT](https://arxiv.org/abs/2310.08560) and [Code Execution with MCP](https://www.anthropic.com/engineering/code-execution-with-mcp): context management and processing data outside model context.
- [DSPy](https://arxiv.org/abs/2310.03714): declarative language-model modules and optimization of composed pipelines.
- [Decomposed Prompting](https://arxiv.org/abs/2210.02406) and [ViperGPT](https://arxiv.org/abs/2303.08128): composition of neural and conventional computation.
- [PAL](https://arxiv.org/abs/2211.10435) and [Program of Thoughts](https://arxiv.org/abs/2211.12588): delegating numerical and symbolic computation to executable programs.
- [LLMCompiler](https://arxiv.org/abs/2312.04511) and [ReWOO](https://arxiv.org/abs/2305.18323): reference-based execution and separation of reasoning from execution.
- [LangGraph](https://github.com/langchain-ai/langgraph) and [Temporal](https://docs.temporal.io/): stateful orchestration, waiting and recovery.
- [AppWorld](https://arxiv.org/abs/2407.18901): the benchmark and execution environment used in Tulga's evaluation.

## Project status and limitations

Tulga is a frozen experimental project. Its purpose is to share an implemented architectural approach and the lessons from evaluating it, rather than to offer a production-ready agent platform.

Capability contracts and grounding do not guarantee that a model's decision is semantically correct. Recovery is explicit, not automatic rollback; external effects are not guaranteed exactly once. Hybrid computation supports a restricted subset of Python, not arbitrary code or unrestricted tool access. Production security and general benchmark superiority have not been established.
