"""Talks to a chat model through the OpenAI-style API that both Groq and Gemini offer.

The large model on Groq is used first. If it fails or its free limit is used up, the same request goes to the small
model on Groq, which has a limit of its own, and then to Gemini.
"""
import json
import os
from dataclasses import dataclass

import httpx


@dataclass
class Provider:
    name: str
    url: str
    key: str
    model: str


def providers() -> list[Provider]:
    groq_url, groq_key = "https://api.groq.com/openai/v1", os.environ.get("GROQ_API_KEY", "").strip()
    options = [
        Provider("groq", groq_url, groq_key, os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b")),
        Provider("groq", groq_url, groq_key, os.environ.get("GROQ_FALLBACK_MODEL", "openai/gpt-oss-20b")),
        Provider("gemini", "https://generativelanguage.googleapis.com/v1beta/openai", os.environ.get("GEMINI_API_KEY", "").strip(),
                 os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")),
    ]
    return [p for p in options if p.key]


class ModelUnavailable(Exception):
    pass


async def complete(messages: list[dict], tools: list[dict], on_text) -> tuple[dict, dict]:
    """Stream one reply. Returns (the assistant message, usage). on_text gets each piece of text as it arrives."""
    problems = []
    for provider in providers():
        started = False

        async def pass_on(text):
            nonlocal started
            started = True
            await on_text(text)
        try:
            return await stream(provider, messages, tools, pass_on)
        except (httpx.HTTPError, ModelUnavailable) as error:
            problems.append(f"{provider.model}: {error}")
            if started:  # half a reply is already on screen, so do not start a second one
                break
    print("model unavailable:", "; ".join(problems) or "no API key set", flush=True)
    raise ModelUnavailable


def for_provider(messages: list[dict], provider: Provider) -> list[dict]:
    """Gemini needs a signature on each tool call. Groq refuses the extra field. Calls made by Groq get Gemini's documented placeholder."""
    result = []
    for message in messages:
        if message.get("tool_calls"):
            calls = [{k: v for k, v in call.items() if k != "extra_content"} for call in message["tool_calls"]]
            if provider.name == "gemini":
                placeholder = {"google": {"thought_signature": "skip_thought_signature_validator"}}
                calls = [clean | {"extra_content": call.get("extra_content") or placeholder}
                         for clean, call in zip(calls, message["tool_calls"])]
            message = message | {"tool_calls": calls}
        result.append(message)
    return result


async def stream(provider: Provider, messages, tools, on_text) -> tuple[dict, dict]:
    body = {"model": provider.model, "messages": for_provider(messages, provider), "tools": tools, "stream": True,
            "stream_options": {"include_usage": True}, "temperature": 0.2, "max_tokens": 1500, "reasoning_effort": "low"}
    text, calls, usage = "", {}, {}
    async with httpx.AsyncClient(timeout=httpx.Timeout(45, connect=10)) as http:
        async with http.stream("POST", provider.url + "/chat/completions", json=body,
                               headers={"Authorization": f"Bearer {provider.key}"}) as response:
            if response.status_code != 200:
                raise ModelUnavailable(f"status {response.status_code}")  # not the text: it can repeat what the user or model wrote
            async for line in response.aiter_lines():
                if not line.startswith("data: ") or line == "data: [DONE]":
                    continue
                chunk = json.loads(line[6:])
                if chunk.get("error"):
                    raise ModelUnavailable("error in the stream")
                usage = chunk.get("usage") or (chunk.get("x_groq") or {}).get("usage") or usage
                for choice in chunk.get("choices", []):
                    delta = choice.get("delta") or {}
                    if delta.get("content"):
                        text += delta["content"]
                        await on_text(delta["content"])
                    for part in delta.get("tool_calls") or []:
                        # A call can arrive in pieces. Pieces of one call share an index.
                        call = calls.setdefault(part.get("index", len(calls)),
                                                {"id": "", "type": "function", "function": {"name": "", "arguments": ""}})
                        call["id"] = part.get("id") or call["id"]
                        call["function"]["name"] += (part.get("function") or {}).get("name") or ""
                        call["function"]["arguments"] += (part.get("function") or {}).get("arguments") or ""
                        if part.get("extra_content"):
                            call["extra_content"] = part["extra_content"]
    if not text and not calls:
        raise ModelUnavailable("empty reply")
    message = {"role": "assistant", "content": text or None}
    if calls:
        message["tool_calls"] = list(calls.values())
    return message, {"model": provider.model, "input": usage.get("prompt_tokens", 0), "output": usage.get("completion_tokens", 0)}
