from tulga.contracts.models import ModelResponse, IncompleteModelResponse
import time
from openai import OpenAI, omit


class OpenAICompatibleClient:
    """Use the OpenAI SDK with compatible APIs and local servers."""

    def __init__(self, base_url, model, api_key="", timeout=120, temperature=0):
        self.base_url, self.model, self.api_key = base_url.rstrip("/"), model, api_key
        self.timeout, self.temperature = timeout, temperature
        self._client = OpenAI(
            base_url=self.base_url,
            api_key=api_key or "no-auth-placeholder",
            timeout=timeout,
            max_retries=0,
        )

    def complete(self, prompt):
        body = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": self.temperature,
        }
        if not self.api_key:
            body["extra_headers"] = {"Authorization": omit}
        start = time.perf_counter()
        result = self._client.chat.completions.create(**body).model_dump(mode="json")
        usage = result.get("usage") or {}
        return ModelResponse(
            result["choices"][0]["message"]["content"],
            usage.get("prompt_tokens"),
            usage.get("completion_tokens"),
            time.perf_counter() - start,
            result,
        )


class OpenAIResponsesClient:
    """Responses API text client; retains usage including billed reasoning tokens."""

    def __init__(self, base_url, model, api_key="", reasoning_effort=None, timeout=180):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key
        self.reasoning_effort = reasoning_effort
        self.timeout = timeout
        self._client = OpenAI(
            base_url=self.base_url,
            api_key=api_key or "no-auth-placeholder",
            timeout=timeout,
            max_retries=0,
        )

    def complete(self, prompt):
        return self._complete_input(prompt)

    def complete_tools(self, prompt, tools):
        """Send registered functions via the Responses API native tool interface."""
        return self._complete_input(prompt, tools=tools)

    def complete_with_images(self, prompt, images):
        """Send controlled PNG bytes as image inputs; callers retain image provenance."""
        import base64

        if not 1 <= len(images) <= 4 or any(
            not isinstance(x, bytes)
            or len(x) > 4_000_000
            or not x.startswith(b"\x89PNG\r\n\x1a\n")
            for x in images
        ):
            raise ValueError("one to four bounded PNG images required")
        content = [{"type": "input_text", "text": prompt}]
        content.extend(
            {
                "type": "input_image",
                "image_url": "data:image/png;base64,"
                + base64.b64encode(x).decode("ascii"),
                "detail": "auto",
            }
            for x in images
        )
        return self._complete_input([{"role": "user", "content": content}])

    def _complete_input(self, model_input, tools=None):
        body = {"model": self.model, "input": model_input}
        if self.reasoning_effort:
            body["reasoning"] = {"effort": self.reasoning_effort}
        if tools is not None:
            body["tools"] = tools
            body["parallel_tool_calls"] = False
        if not self.api_key:
            body["extra_headers"] = {"Authorization": omit}
        start = time.perf_counter()
        result = self._client.responses.create(**body).model_dump(mode="json")
        if result.get("status") != "completed":
            raise IncompleteModelResponse(
                "incomplete response: " + str(result.get("status")), result
            )
        # Commentary is an intermediate update, not an executable decision.
        # Older providers omit phase, so retain their unphased message behavior.
        messages = [
            item for item in result.get("output", []) if item.get("type") == "message"
        ]
        final = [item for item in messages if item.get("phase") == "final_answer"]
        selected = (
            final if final else [item for item in messages if item.get("phase") is None]
        )
        content = "".join(
            part.get("text", "")
            for item in selected
            for part in item.get("content", [])
            if part.get("type") == "output_text"
        )
        calls = [
            {
                "id": item.get("call_id"),
                "name": item.get("name"),
                "arguments": item.get("arguments"),
            }
            for item in result.get("output", [])
            if item.get("type") == "function_call"
        ]
        if not content and not calls:
            raise IncompleteModelResponse(
                "response contains no output text or function call", result
            )
        usage = result.get("usage") or {}
        return ModelResponse(
            content,
            usage.get("input_tokens"),
            usage.get("output_tokens"),
            time.perf_counter() - start,
            result,
            calls,
        )
