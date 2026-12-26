"""Runs the provider check against a fake HTTP server."""

import json

import httpx

from repolens.llm.provider_check import check_provider, roles_without_model


def fake_http(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def models_reply(*ids):
    return httpx.Response(200, json={"object": "list", "data": [{"id": i, "object": "model"} for i in ids]})


def chat_reply(text):
    choice = {"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": text}}
    body = {"id": "x", "object": "chat.completion", "created": 0, "model": "m", "choices": [choice]}
    return httpx.Response(200, json=body, headers={"x-ratelimit-limit-requests": "100"})


def by_name(results):
    return {r.name: r for r in results}


def test_working_model_reports_latency_and_limits(settings):
    def handler(request):
        if request.url.path.endswith("/models"):
            return models_reply("openai/gpt-oss-120b")
        return chat_reply("OK")

    results, note = check_provider(settings, "groq", fake_http(handler))
    result = by_name(results)["gpt_oss"]
    assert (result.status, result.listed, note) == ("ok", True, "1 models listed")
    assert result.latency >= 0
    assert result.limit_headers == {"x-ratelimit-limit-requests": "100"}


def test_gemini_prefix_is_ignored_and_missing_model_is_reported(settings):
    def handler(request):
        if request.url.path.endswith("/models"):
            return models_reply("models/gemini-3.5-flash-lite")
        if request.url.path.endswith("/embeddings"):
            return httpx.Response(404, json={"error": {"message": "no such model"}})
        return chat_reply("OK")

    results = by_name(check_provider(settings, "gemini", fake_http(handler))[0])
    assert results["flash_lite"].listed is True
    assert results["hydrogen"].listed is False
    assert results["gemini_embed"].status == "failed"
    assert "HTTP 404" in results["gemini_embed"].detail


def test_each_model_gets_one_request_and_embeddings_send_input_type(settings):
    sent = []

    def handler(request):
        if request.url.path.endswith("/models"):
            return models_reply()
        body = json.loads(request.content)
        sent.append(body)
        if request.url.path.endswith("/embeddings"):
            data = [{"object": "embedding", "index": 0, "embedding": [0.1, 0.2, 0.3]}]
            return httpx.Response(200, json={"object": "list", "model": "m", "data": data})
        return httpx.Response(429, json={"error": {"message": "slow down"}})

    results = by_name(check_provider(settings, "nvidia", fake_http(handler))[0])
    assert len(sent) == 5  # kimi, glm, nemotron, nemotron_fast, embedding: no hidden retries after the 429s
    assert [b["input_type"] for b in sent if "input" in b] == ["query"]
    assert results["nemotron_embed"].detail == "3 dimensions"
    assert "HTTP 429" in results["kimi"].detail


def test_keys_never_appear_in_errors(settings):
    def handler(request):
        return httpx.Response(401, json={"error": {"message": "bad key fake-groq-key"}})

    results, note = check_provider(settings, "groq", fake_http(handler))
    assert "fake-groq-key" not in note + results[0].detail
    assert "[hidden key]" in results[0].detail
    assert results[0].listed is None


def test_the_providers_own_reason_is_shown(settings):
    def handler(request):
        if request.url.path.endswith("/embeddings"):
            return httpx.Response(400, json={"status": 400, "title": "Bad Request", "detail": "DEGRADED function"})
        return httpx.Response(400, json=[{"error": {"code": 400, "message": "API key not valid"}}])

    results = by_name(check_provider(settings, "nvidia", fake_http(handler))[0])
    assert results["nemotron_embed"].detail == "HTTP 400: DEGRADED function"
    assert results["kimi"].detail == "HTTP 400: API key not valid"


def test_timeout_and_empty_reply_are_failures(settings):
    def slow(request):
        raise httpx.ReadTimeout("too slow", request=request)

    def silent(request):
        return models_reply() if request.url.path.endswith("/models") else chat_reply("")

    assert "timed out" in check_provider(settings, "groq", fake_http(slow))[0][0].detail
    result = check_provider(settings, "groq", fake_http(silent))[0][0]
    assert (result.status, result.detail) == ("failed", "answered with no text")


def test_without_keys_nothing_is_sent_and_every_role_is_reported(make_settings):
    def handler(request):
        raise AssertionError("no request should be sent")

    settings = make_settings()
    results = {}
    for provider in settings.config.providers:
        results |= by_name(check_provider(settings, provider, fake_http(handler))[0])
    assert {r.status for r in results.values()} == {"skipped"}
    assert roles_without_model(settings, results) == list(settings.config.roles)
