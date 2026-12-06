# TULGA

TULGA is an experimental Python framework for hybrid agent execution. It combines model-driven decisions with registered actions, reusable skills, scoped information, and event-driven tasks that can be saved and resumed. A host application supplies the model, authorized capabilities, storage and event delivery.

Version 0.1 supports reactive, autonomous procedure, and configured workflow modes. This is a research prototype; production security and general reliability are not established.

## Install

Use Python 3.10 or later:

```sh
python -m pip install .
# Optional browser, tabular processing and PDF support:
python -m pip install '.[workplace]'
```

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

A real backend implements the capability and authorization contracts; a real model client supplies inference. The host drives execution, routes external observations and protects snapshots.

For an offline example, run `python -m examples.reactive_csv`. It uses recorded decisions and does not call a model service.

For the architecture and component guides, see the [architecture guide](docs/TULGA_ARCHITECTURE_GUIDE.md).
