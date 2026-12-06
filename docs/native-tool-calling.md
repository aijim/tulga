# Reactive native tool calling and inference limits

`TulgaAgent` supports the existing JSON decision interface and an experimental native function-calling interface. JSON remains the default so existing applications and research runs continue to use the same protocol. Select native explicitly with `reactive_interface="native"`; use a model client implementing `complete_tools(prompt, tools)`, such as `OpenAIResponsesClient`. The OpenAI-compatible chat-completions client and older custom clients currently implement text completion only. This configuration snippet assumes the host has supplied `base_url`, `model_name`, `api_key` and `backend`; constructing it does not make a native provider call:

```python
from tulga.agent.model_client import OpenAIResponsesClient
from tulga import TulgaAgent

model = OpenAIResponsesClient(base_url, model_name, api_key)
agent = TulgaAgent(model, backend, reactive_interface="native",
                   inference_limits={"reactive": 500_000, "planning": 500_000,
                                     "semantic": 800_000, "other": 500_000},
                   inference_record_dir="/private/tulga-inferences")
```

These are illustrative byte limits, not token counts or recommended model limits. Supply an authorized registered backend. Native tools are built from the existing action registry; a call is passed through the same execution, reference resolution, authorization, receipts and recovery path as a JSON decision. A normal text response remains a completion or conversational response according to the task settings. At most one tool call per decision is accepted. Binding references are optional and must still resolve under existing authorization. The protocol does not make action contracts more expressive: workplace-adapter contracts that currently use JSON strings still require those strings.

The selected interface is stored with each reactive task and survives snapshot restoration. A new task uses the interface specified at construction. Semantic verification is still opt-in. Native calling is not available in procedural planning and has not been validated against a live provider or benchmark here.

## Pre-submission safeguards and records

The public agent wraps model calls with purpose-specific configurable limits, defaulting to 1,000,000 serialized UTF-8 bytes each for reactive, planning, semantic and other requests. The measurement includes the prompt and native tool definitions, encoded as a local JSON envelope. It is neither a token count nor a bound on total provider context including provider-added framing or multimodal inputs. A rejected request reports the measured bytes and limit, is never sent to the provider, and causes the reactive task or procedural operation to stop instead of repeatedly submitting it. No data is silently truncated by this guard; existing planning previews remain independently governed by their inspection rules.

Before submission and immediately after completion, a redacted JSONL record is flushed and fsynced. The record includes request, response or failure, purpose, local size and available usage. A pre-submission rejection records metadata including the purpose, timestamp, measured size, limit and status, but does not record the rejected prompt. Records are best-effort redacted, not safe for publication: they can contain private task information and must be kept in a protected location. New directories created by the guard are private and files are created with mode 0600; the host must secure any existing directory. Set `inference_record_dir` to protected durable storage when preservation beyond temporary-directory retention is required; the default is a newly created private temporary directory. An interruption after submission but before completion can leave only the submitted record; external provider charges and responses cannot be reconstructed locally. Client exceptions that do not expose a provider response cannot report unavailable usage.

The guard is attached at the `TulgaAgent` boundary. Direct use of lower-level controllers, separate model clients, benchmark simulator/evaluator clients, and image-capable backend calls is not automatically covered. They need their own appropriate limits and recording. A byte cap does not guarantee a semantically successful decomposition or an acceptable monetary cost; set model-specific limits and independent spending controls.
