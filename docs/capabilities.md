# Capabilities and dependencies

The host registers capabilities by providing a backend to `TulgaAgent`. The backend owns validation, authorization and execution; the runtime records outcomes and coordinates waiting. The workplace event adapter currently registers backend inputs as strings, so structured values often travel in validated JSON strings. Do not give untrusted model code direct execution privileges.

The [workplace adapter](../adapters/workplace) includes browser, service, file, messaging, document and spreadsheet integrations. The [table backend](../adapters/workplace/table_processing.py) offers bounded selection, filtering, sorting, grouping, aggregation and constrained joins over authorized artifact-backed tables. Its implementation uses Pandas from the `workplace` extra. Monetary calculations use decimal strings or integer units where supported.

Workbook modification and PDF page removal create separate outputs. They preserve supported content but cannot guarantee full fidelity for every feature; PDF form filling is not generally supported. Rendering and text extraction can require system programs. A workplace environment and its credentials are separate from the framework.

Base dependencies are Pydantic, OpenAI SDK and OpenPyXL. Optional extras are `workplace`, `analysis`, and `temporal-prototype`. Playwright also needs a browser installation. τ², AppWorld and ToolSandbox adapters and their [requirements files](../requirements-cross-appworld.txt) are research integrations with separate, sometimes incompatible environments. They are not fully matched or general-purpose production integrations. See [integrations and evaluation](integrations-and-evaluation.md).
