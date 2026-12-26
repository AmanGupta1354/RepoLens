"""Checks that the configured models exist and answer.

Each distinct model gets one tiny request. Roles that share a model share the
result, which saves quota. Used by scripts/check_providers.py.
"""

import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

import httpx
from openai import APIStatusError, OpenAI, OpenAIError

from repolens.settings import Settings

TIMEOUT_SECONDS = 90  # some free models need over a minute even for one word
# Reasoning models spend hidden tokens before they answer, so allow some room.
MAX_OUTPUT_TOKENS = 512


@dataclass
class ModelResult:
    name: str
    provider: str
    model_id: str
    status: str  # "ok", "failed" or "skipped"
    detail: str = ""
    latency: float | None = None
    listed: bool | None = None  # None means the provider's list was not available
    limit_headers: dict[str, str] = field(default_factory=dict)


def hide_keys(text: str, settings: Settings) -> str:
    """Remove every known key from a message before it is shown."""
    for secret in settings.keys.values():
        text = text.replace(secret.get_secret_value(), "[hidden key]")
    return " ".join(text.split())


def make_client(settings: Settings, provider_name: str, http_client: httpx.Client | None = None) -> OpenAI:
    return OpenAI(
        base_url=settings.config.providers[provider_name].base_url,
        api_key=settings.key_for(provider_name) or "not-needed",
        timeout=TIMEOUT_SECONDS,
        max_retries=0,  # one request means one request
        http_client=http_client,
    )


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


def describe_error(error: OpenAIError, settings: Settings) -> str:
    if isinstance(error, APIStatusError):
        return f"HTTP {error.status_code}: " + hide_keys(provider_message(error.response), settings)[:200]
    return f"{type(error).__name__}: " + hide_keys(str(error), settings)[:200]


def list_models(client: OpenAI) -> set[str]:
    # Gemini returns "models/gemini-x" where the request uses "gemini-x".
    return {model.id.removeprefix("models/") for model in client.models.list()}


def try_model(client: OpenAI, settings: Settings, name: str) -> ModelResult:
    """Send one tiny request and record what happened."""
    model = settings.config.models[name]
    result = ModelResult(name, model.provider, model.id, status="failed")
    start = time.perf_counter()
    try:
        if model.kind == "embedding":
            raw = client.embeddings.with_raw_response.create(
                model=model.id, input="hello", encoding_format="float", extra_body=model.query_params or None
            )
            result.detail = f"{len(raw.parse().data[0].embedding)} dimensions"
        else:
            raw = client.chat.completions.with_raw_response.create(
                model=model.id,
                messages=[{"role": "user", "content": "Reply with the single word OK."}],
                max_tokens=MAX_OUTPUT_TOKENS,
            )
            reply = (raw.parse().choices[0].message.content or "").strip()
            if not reply:
                result.detail = "answered with no text"
                return result
            result.detail = f"replied {reply[:20]!r}"
        result.limit_headers = {k: v for k, v in raw.headers.items() if "ratelimit" in k.lower()}
        result.status = "ok"
    except OpenAIError as error:
        result.detail = describe_error(error, settings)
    except (IndexError, TypeError, AttributeError) as error:
        result.detail = f"unexpected response shape ({type(error).__name__})"
    finally:
        result.latency = time.perf_counter() - start
    return result


def check_provider(
    settings: Settings, provider_name: str, http_client: httpx.Client | None = None
) -> tuple[list[ModelResult], str]:
    """Check one provider. Returns its model results and a note about its model list."""
    used = {name for names in settings.config.roles.values() for name in names}
    names = [n for n, m in settings.config.models.items() if m.provider == provider_name and n in used]

    reason = settings.why_unusable(provider_name)
    if reason:
        models = settings.config.models
        return [ModelResult(n, provider_name, models[n].id, "skipped", reason) for n in names], reason

    client = make_client(settings, provider_name, http_client)
    try:
        available = list_models(client)
        note = f"{len(available)} models listed"
    except OpenAIError as error:
        available, note = None, "could not list models. " + describe_error(error, settings)

    with ThreadPoolExecutor(max_workers=max(len(names), 1)) as pool:
        results = list(pool.map(lambda name: try_model(client, settings, name), names))
    for result in results:
        result.listed = None if available is None else result.model_id in available
    return results, note


def roles_without_model(settings: Settings, results: dict[str, ModelResult]) -> list[str]:
    return [role for role, names in settings.config.roles.items() if all(results[n].status != "ok" for n in names)]
