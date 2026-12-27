"""Talks to one OpenAI-compatible provider. Knows nothing about roles, limits or fallbacks."""

import re
import time
from collections.abc import Callable
from dataclasses import dataclass

import httpx
from openai import APIStatusError, APITimeoutError, OpenAI
from pydantic import BaseModel

from repolens.settings import Model, Settings
from repolens.tokens import estimate_tokens

CONNECT_SECONDS = 10
MAX_REPLY_SECONDS = 300  # even a model that keeps talking must finish by then


@dataclass
class Completion:
    text: str
    problem: str  # why the reply cannot be used, or ""
    input_tokens: int
    output_tokens: int  # includes hidden reasoning when the provider reports it


@dataclass
class Embeddings:
    vectors: list[list[float]]
    problem: str
    input_tokens: int
    output_tokens: int = 0


def make_client(settings: Settings, provider_name: str, http_client: httpx.Client | None = None) -> OpenAI:
    return OpenAI(
        base_url=settings.config.providers[provider_name].base_url,
        api_key=settings.key_for(provider_name) or "not-needed",
        max_retries=0,  # the router decides about retries, so that every request is counted
        http_client=http_client,
    )


def stream_chat(
    client: OpenAI,
    model: Model,
    messages: list[dict[str, str]],
    max_tokens: int,
    clock: Callable[[], float] = time.monotonic,
    schema: type[BaseModel] | None = None,
) -> Completion:
    """Send one request and collect the streamed reply.

    Streaming lets us time out on silence instead of total length: a dead model is
    dropped quickly, while a slow model that is still writing may finish.
    """
    extra = dict(model.params)
    if schema and model.follows_schema:  # otherwise one unescaped quote in a line of code spoils the whole reply
        described = {"name": "answer", "schema": schema.model_json_schema()}
        extra["response_format"] = {"type": "json_schema", "json_schema": described}
    started = clock()
    pieces, finish_reason, usage = [], None, None
    stream = client.chat.completions.create(
        model=model.id,
        messages=messages,
        max_tokens=max_tokens + model.thinking_tokens,
        stream=True,
        stream_options={"include_usage": True},
        extra_body=extra or None,
        timeout=httpx.Timeout(model.silence_seconds, connect=CONNECT_SECONDS),
    )
    with stream:
        for chunk in stream:
            usage = chunk.usage or usage
            if chunk.choices:
                choice = chunk.choices[0]
                pieces.append((choice.delta.content if choice.delta else None) or "")
                finish_reason = choice.finish_reason or finish_reason
            if clock() - started > MAX_REPLY_SECONDS:
                raise httpx.ReadTimeout(f"still writing after {MAX_REPLY_SECONDS} s")

    text = "".join(pieces)
    input_tokens = usage.prompt_tokens if usage else sum(estimate_tokens(m["content"]) for m in messages)
    # Some providers leave reasoning out of completion_tokens but include it in the total.
    output_tokens = max(usage.completion_tokens, usage.total_tokens - input_tokens) if usage else estimate_tokens(text)
    text = text.strip()
    problem = "ran out of output room" if finish_reason == "length" else "" if text else "sent an empty reply"
    return Completion(text, problem, input_tokens, output_tokens)


def embed_texts(client: OpenAI, model: Model, texts: list[str], extra: dict[str, str]) -> Embeddings:
    reply = client.embeddings.create(
        model=model.id,
        input=texts,
        encoding_format="float",
        extra_body=(model.params | extra) or None,
        timeout=httpx.Timeout(model.silence_seconds, connect=CONNECT_SECONDS),
    )
    # Gemini leaves out the index when it is 0, so a missing one means 0.
    by_index = {item.index or 0: item.embedding for item in reply.data}
    # A gap would attach vectors to the wrong code, so treat it as a failure.
    problem = "" if sorted(by_index) == list(range(len(texts))) else "sent vectors that do not match the texts"
    vectors = [by_index[i] for i in sorted(by_index)]
    tokens = reply.usage.prompt_tokens if reply.usage else sum(estimate_tokens(text) for text in texts)
    return Embeddings(vectors, problem, tokens)


def hide_keys(text: str, settings: Settings) -> str:
    """Remove every known key from a message before it is stored or shown."""
    for secret in settings.keys.values():
        text = text.replace(secret.get_secret_value(), "[hidden key]")
    return " ".join(text.split())


def provider_message(response: httpx.Response) -> str:
    """Find the human-readable reason. Each provider puts it in a different place."""
    try:
        body = response.json()
    except ValueError:
        return response.text
    if isinstance(body, list) and body:  # Gemini wraps errors in a list
        body = body[0]
    if isinstance(body, dict) and isinstance(body.get("error"), dict):
        body = body["error"]
    if isinstance(body, dict):
        return str(body.get("message") or body.get("detail") or body)
    return str(body)


def describe_error(error: Exception, settings: Settings) -> str:
    if isinstance(error, APIStatusError):
        return f"HTTP {error.status_code}: " + hide_keys(provider_message(error.response), settings)[:200]
    if is_timeout(error):
        return "timed out"
    return f"{type(error).__name__}: " + hide_keys(str(error), settings)[:200]


def is_timeout(error: Exception) -> bool:
    return isinstance(error, (APITimeoutError, httpx.TimeoutException))


def retry_after(error: APIStatusError) -> float | None:
    """How long the provider asks us to wait, in seconds."""
    header = error.response.headers.get("retry-after", "")
    if re.fullmatch(r"\d+(\.\d+)?", header):
        return float(header)
    # Gemini puts it in the body instead: "retryDelay": "34s"
    match = re.search(r'retryDelay"?\s*:\s*"?(\d+(?:\.\d+)?)s', error.response.text)
    return float(match.group(1)) if match else None


def is_daily_limit(error: APIStatusError) -> bool:
    """Gemini says "PerDay" and Groq says "per day"."""
    return error.status_code == 429 and bool(re.search(r"per\s?day", error.response.text, re.IGNORECASE))
