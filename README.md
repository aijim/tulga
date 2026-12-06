# Tulga

**An experimental architecture for hybrid AI agent execution.**

Tulga explores how model-driven reasoning, deterministic computation, explicit state and execution control can work together in an agent runtime. The model is one component: the host supplies capabilities and a model client, while the runtime manages tasks, information and control. This independent research prototype is intended for exploration and exchange of ideas.

## Why explore this?

An agent often needs to move structured data between tools, perform exact calculations and wait for external events. A conversation history alone is an awkward place to represent all of that. Tulga investigates keeping execution state separate from model context, selecting what the model sees, and passing references to stored values to deterministic operations.

## Before and after: passing data to a calculation

Consider a tool that reads a CSV and a request to sum its amounts. A conventional tool-calling loop **can** ask a model to copy the amounts into a second call; that makes the model responsible for transferring the values. Tulga can instead keep the tool result in a binding and resolve a reference when it calls an exact decimal operation:

```text
Copy through model:  CSV → tool result → model copies values → calculation
Tulga:               CSV → stored binding → reference ────────→ calculation
                                      model selects operation ────────┘
```

Run the offline example:

```sh
python -m pip install .
python -m tulga.examples.reactive_csv
# Total: 3.30
```

The [example](tulga/examples/reactive_csv.py) reads `1.10` and `2.20`, stores a calculation specification from the CSV backend, and passes `{"$ref": {"binding": "example:action_1", "path": ["value", "spec_json"]}}` to `calculate_exact`. It checks the operation's result is `3.30`. The model decisions and final text are recorded, so this demonstrates reference resolution and exact computation—not autonomous model accuracy, a benchmark, or a measured token saving. The comparison is illustrative; other agent systems can also pass references or compute directly.

## Architecture and execution

```mermaid
flowchart LR
    Host[Host: model client, authorized capabilities, events] --> Runtime[Task runtime: state, bindings, control]
    Runtime -->|selected context| Model[Model]
    Model -->|decisions or values| Runtime
    Runtime -->|resolved inputs| Actions[Deterministic operations / external actions]
    Actions -->|results| Runtime
```

Model and deterministic steps can compose: a model selects an operation, the runtime resolves references and validates inputs, and an operation returns a value. Configured procedures can also invoke model-driven interpretation within a larger deterministic workflow. Model output and external actions still require validation and authorization by the host.

```mermaid
flowchart LR
    Start[Start task] --> Work[Execute steps]
    Work --> Wait[Wait for event or deadline]
    Wait -->|save and restore state| Wait
    Wait -->|host delivers matching event| Work
    Work --> Done[Complete]
```

The event runtime supports suspension and resumption in controlled workflows. Persistence depends on the host saving and restoring snapshots and delivering events; it is not a hosted durable service.

## What is implemented and what is open

The repository contains reactive execution, configured workflows, bindings and references, exact arithmetic, event-driven tasks, snapshots and experimental adapters. These demonstrate selected capabilities. The existing benchmark evidence is limited and sometimes confounded; it does not establish general reliability or efficiency gains. Some experiment reports and benchmark setup are in a separate repository and are not included here. See [integration and evaluation](docs/integrations-and-evaluation.md) and [limitations](docs/limitations.md).

Open questions include when selective context reduces overall cost, how to compare execution patterns fairly, and how well these mechanisms transfer to real workloads. Tulga is a research prototype, not a production security boundary.

## Installation and documentation

Requires Python 3.10 or later. The core accepts a model client supplied by the host; to use the included OpenAI-compatible clients, install `pip install '.[openai]'`. Browser, table and PDF integrations are available with `pip install '.[workplace]'`.

- [Architecture guide](docs/TULGA_ARCHITECTURE_GUIDE.md) and [public API](docs/public-api.md)
- [Information management](docs/information-management.md), [execution](docs/execution.md), and [events](docs/events.md)
- [Project reporting example](docs/examples/PROJECT_MANAGEMENT_EXAMPLE.md)
- [Limitations and security](docs/limitations.md)

Licensed under the [MIT License](LICENSE).
