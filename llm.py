"""Minimal client for Google Gemini API (with Google Search grounding) and any OpenAI-compatible API (stdlib only)."""
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request

import config

GEMINI_NATIVE_URL = "https://generativelanguage.googleapis.com/v1beta/models"


RETRY_STATUS = {429, 500, 502, 503, 504}


def _open_with_retry(req: urllib.request.Request, timeout: int, attempts: int = 5) -> dict:
    """POST and parse JSON, retrying rate limits (429) and temporary server errors with backoff.

    The free Gemini tier allows only a few requests per minute; without this, a burst of questions
    (or the eval scripts) fails with "too many requests".
    """
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code not in RETRY_STATUS or attempt == attempts - 1:
                raise
            wait = exc.headers.get("Retry-After") if exc.headers else None
            delay = float(wait) if wait and wait.replace(".", "", 1).isdigit() else min(2 ** attempt * 2, 30)
            time.sleep(delay)
    raise RuntimeError("unreachable")


def offline() -> bool:
    """MIA_OFFLINE=1 forces the grounded-rules mode (unit tests use it so they never call the real API)."""
    return os.environ.get("MIA_OFFLINE") == "1"


def available() -> bool:
    return not offline() and bool(config.LLM_BASE_URL and config.LLM_API_KEY and config.LLM_MODEL)


def google_key() -> str:
    """Return active Google Gemini API key if configured."""
    if config.GEMINI_API_KEY:
        return config.GEMINI_API_KEY
    if "generativelanguage.googleapis.com" in (config.LLM_BASE_URL or ""):
        return config.LLM_API_KEY
    return ""


def google_search_available() -> bool:
    return not offline() and bool(google_key() and config.GOOGLE_SEARCH_ENABLED)


def google_web_search(query: str, count: int = 5, api_key: str | None = None) -> dict:
    """Run a live Google Search via the Gemini API `google_search` grounding tool.

    Returns {"summary": str, "results": [{"title": str, "url": str, "description": str}]}.
    """
    key = api_key if api_key is not None else google_key()
    if not key:
        raise RuntimeError("GEMINI_API_KEY not configured in .env or Settings")
    model = config.LLM_MODEL if "gemini" in (config.LLM_MODEL or "").lower() else config.DEFAULT_GEMINI_MODEL
    # Key goes in the x-goog-api-key header, not the URL (URLs end up in proxy/server logs and tracebacks).
    url = f"{GEMINI_NATIVE_URL}/{urllib.parse.quote(model)}:generateContent"
    body = {
        "contents": [
            {
                "role": "user",
                "parts": [{"text": f"Find authoritative Florida / Miami-Dade real estate information for: {query}"}],
            }
        ],
        "tools": [{"google_search": {}}],
        # thinkingBudget 0: otherwise hidden "thinking" eats the token budget and the search never runs
        # (finishReason MAX_TOKENS, 0 results). 1200 leaves room for the summary.
        "generationConfig": {"maxOutputTokens": 1200, "thinkingConfig": {"thinkingBudget": 0}},
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", "x-goog-api-key": key},
    )
    payload = _open_with_retry(req, timeout=45)

    cand = (payload.get("candidates") or [{}])[0]
    parts = (cand.get("content") or {}).get("parts") or []
    summary = "\n".join(p.get("text", "") for p in parts if p.get("text")).strip()
    meta = cand.get("groundingMetadata") or {}
    results = []
    seen = set()
    for ch in meta.get("groundingChunks") or []:
        web = ch.get("web") or {}
        uri = str(web.get("uri") or "").strip()
        title = str(web.get("title") or uri).strip()
        if uri and uri not in seen:
            seen.add(uri)
            results.append({"title": title, "url": uri, "description": summary[:240]})
            if len(results) >= count:
                break
    return {"summary": summary, "results": results, "model": model}


def _post(path: str, body: dict) -> dict:
    if not (config.LLM_BASE_URL and config.LLM_API_KEY):
        raise RuntimeError("LLM not configured: set LLM_BASE_URL, LLM_API_KEY and LLM_MODEL in .env")
    req = urllib.request.Request(
        f"{config.LLM_BASE_URL}{path}",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {config.LLM_API_KEY}"},
    )
    return _open_with_retry(req, timeout=90)


def chat(messages: list[dict], tools: list[dict] | None = None, max_tokens: int = 800) -> dict:
    """Return the first choice's message: {"role", "content", "tool_calls"?}."""
    body = {"model": config.LLM_MODEL, "messages": messages, "max_completion_tokens": max_tokens}
    if tools:
        body["tools"] = tools
    if "generativelanguage.googleapis.com" in (config.LLM_BASE_URL or ""):
        # Gemini otherwise spends hidden "thinking" tokens out of max_completion_tokens, which leaves short
        # calls (intent router, JSON helpers) with an empty reply. "low" keeps answers and tool calls working.
        body["reasoning_effort"] = config.GEMINI_REASONING_EFFORT
    choice = _post("/chat/completions", body)["choices"][0]
    msg = dict(choice["message"])
    if choice.get("finish_reason"):
        msg["finish_reason"] = choice["finish_reason"]  # "length" = the reply was cut off at max_tokens
    return msg


def chat_json(system: str, user: str, max_tokens: int = 800):
    reply = chat([{"role": "system", "content": system}, {"role": "user", "content": user}], max_tokens=max_tokens)
    return parse_json(reply.get("content") or "")


def vision_json(system: str, prompt: str, image_data_url: str, max_tokens: int = 500):
    """Ask the chat model about one image (OpenAI-compatible image_url content; Gemini supports it).

    Used only by advisor/photo.py. The reply is parsed as JSON and cleaned up by the caller.
    """
    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": [
            {"type": "text", "text": prompt},
            {"type": "image_url", "image_url": {"url": image_data_url}},
        ]},
    ]
    reply = chat(messages, max_tokens=max_tokens)
    return parse_json(reply.get("content") or "")


def parse_json(text: str):
    """Parse the first JSON object or array in a model reply."""
    match = re.search(r"\{.*\}|\[.*\]", text, re.S)
    if not match:
        raise ValueError(f"no JSON in reply: {text[:200]!r}")
    return json.loads(match.group(0))


def embeddings(texts: list[str], model: str) -> list[list[float]]:
    data = _post("/embeddings", {"model": model, "input": texts})["data"]
    return [row["embedding"] for row in sorted(data, key=lambda r: r["index"])]
