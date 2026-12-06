# TULGA

TULGA is an experimental Python framework for hybrid agent execution. It combines model-driven decisions with registered actions, reusable skills, scoped information, and event-driven tasks that can be saved and resumed. A host application supplies the model, authorized capabilities, storage and event delivery.

Version 0.1 supports explicit **reactive**, **autonomous procedure**, and **configured workflow** modes. It is a research prototype: semantic correctness, production security, exactly-once delivery and general benchmark superiority are not established.

## Install

Use Python 3.10 or later and an isolated environment:

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install .
# Optional: browser, tabular processing and PDF features
python -m pip install '.[workplace]'
```

Browser and document operations can require separately installed system tools, an authorized service and a compatible environment. Historical benchmark adapters have separate dependencies; see [capabilities](docs/capabilities.md).

## Minimal public API example

This model-free example demonstrates the interface; the stub does not perform inference or call external tools.

```python
import json
from agent.model_client import ModelResponse
from tulga import TulgaAgent

class Model:
    def complete(self, prompt):
        return ModelResponse(json.dumps({"kind": "respond", "text": "Hello from TULGA."}))

class Tools:
    def list_capabilities(self):
        return []

agent = TulgaAgent(Model(), Tools())
task = agent.submit("Say hello", execution_mode="reactive", budget=1)
agent.advance()
print(agent.outputs(task)[0]["value"])
```

A real backend implements the capability and authorization contracts; a real model client supplies inference. The host drives execution, routes external observations and protects snapshots. See the [public API](docs/public-api.md), [execution](docs/execution.md) and [project-reporting example](docs/examples/PROJECT_MANAGEMENT_EXAMPLE.md).

## Architecture and research

The public facade uses the existing task runtime through a generic execution host; workplace backends can compose the workplace adapter. The runtime manages actions, task frames, scoped bindings, events, artifacts and receipts; model prompts receive selected views. Read the [architecture](docs/architecture.md), [information management](docs/information-management.md) and [limitations](docs/limitations.md) guides.

The [research summary](research/RESEARCH_SUMMARY.md) links historical studies, negative results, frozen versions and reproduction constraints. Raw benchmark traces, operational snapshots and local credentials are intentionally excluded from Git. No matched evaluation has established general reliability or efficiency superiority.

## Development

```sh
# Exclude the opt-in paid-model test explicitly.
RUN_MODEL_TESTS=0 python -m unittest discover -s tests -q
# Model-free demonstration; writes only to the paths supplied.
python -m workflows.demo_feedback --output /tmp/tulga-demo.xlsx \
  --state /tmp/tulga-demo.json --metrics /tmp/tulga-demo-metrics.json
```

Some historical tests and benchmark scripts require separately provisioned data and environments. See the [repository inventory](docs/repository-inventory.md), [roadmap](docs/roadmap.md) and [release notes](docs/releases/RELEASE_NOTES_v0.1.0.md).

Reactive native function calling and configurable inference safeguards are described in [the native tool and safeguards guide](docs/native-tool-calling.md). The existing JSON reactive interface remains the default.

For an offline non-workplace example, run `python -m examples.reactive_csv`. It uses recorded decisions and does not call a model service.
