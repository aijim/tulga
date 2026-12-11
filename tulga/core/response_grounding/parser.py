import json


def normalize_native_reply(response):
    calls = getattr(response, "tool_calls", None) or []
    if len(calls) > 1:
        raise ValueError("expected at most one native tool call")
    if calls:
        call = calls[0]
        arguments = call.get("arguments", {})
        if isinstance(arguments, str):
            arguments = json.loads(arguments)
        response = {
            "kind": "tool",
            "name": call.get("name"),
            "arguments": arguments,
        }
    else:
        response = {"kind": "respond", "text": response.text}
    return response


def normalize_response(response):
    if hasattr(response, "text"):
        response = response.text
    if isinstance(response, str):
        response = response.strip()
        if response.startswith("```"):
            response = response.split("\n", 1)[1].rsplit("```", 1)[0].strip()
        try:
            response = json.loads(response)
        except json.JSONDecodeError:
            # Text-only providers sometimes ignore the JSON boundary. Keep
            # the decision typed so an adapter can apply its own terminal
            # response policy (for example, AppWorld submission).
            response = {"kind": "respond", "text": response}
    if not isinstance(response, dict):
        raise ValueError("model response must be an object")
    if "kind" not in response:
        if "text" in response:
            response = {"kind": "respond", "text": response["text"]}
        elif "name" in response and "arguments_json" in response:
            # AppWorld's documented APIs expose one JSON-string argument
            # at the native boundary. Normalize that shape before the
            # Controller decision contract is validated.
            response = {
                "kind": "tool",
                "name": response["name"],
                "arguments": {
                    "arguments_json": response["arguments_json"],
                },
            }
        elif "name" in response and "arguments" in response:
            response = {
                "kind": "tool",
                "name": response["name"],
                "arguments": response["arguments"],
            }
    return response
