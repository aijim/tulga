"""Translate official ToolSandbox chat tool messages to Responses API calls."""

import json, os, sys
from openai import OpenAI


def translate(messages, tools):
    result = []
    for m in messages:
        role = m["role"]
        if role == "tool":
            result.append(
                {
                    "type": "function_call_output",
                    "call_id": m["tool_call_id"],
                    "output": m.get("content") or "",
                }
            )
            continue
        content = m.get("content")
        if content is not None:
            result.append({"role": role, "content": content})
        for call in m.get("tool_calls") or []:
            function = call["function"]
            result.append(
                {
                    "type": "function_call",
                    "call_id": call["id"],
                    "name": function["name"],
                    "arguments": function["arguments"],
                }
            )
    return result, [{"type": "function", **x["function"]} for x in tools]


def main():
    req = json.load(sys.stdin)
    messages, tools = translate(req["messages"], req["tools"])
    client = OpenAI(
        base_url=os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1"),
        api_key=os.environ["OPENAI_API_KEY"],
        max_retries=0,
    )
    response = client.responses.create(
        model="gpt-6.2-sol",
        input=messages,
        tools=tools,
        reasoning={"effort": "medium"},
        parallel_tool_calls=True,
    ).model_dump(mode="json")
    calls = []
    texts = []
    for x in response["output"]:
        if x["type"] == "function_call":
            calls.append(
                {
                    "id": x["call_id"],
                    "type": "function",
                    "function": {"name": x["name"], "arguments": x["arguments"]},
                }
            )
        elif x["type"] == "message":
            texts.extend(
                y["text"]
                for y in x.get("content", [])
                if y.get("type") == "output_text"
            )
    print(
        json.dumps(
            {"calls": calls, "text": "\n".join(texts), "usage": response.get("usage")}
        )
    )


if __name__ == "__main__":
    main()
