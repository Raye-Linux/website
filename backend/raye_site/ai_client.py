"""Shared AI client: local Ollama first, Claude Haiku fallback.

Used across all automated reviewers (applications, moderation, website reviews,
task proofs, bug reports, task proposals, link scans) and the website help
bubble (Raye Assistant). Never logs API keys and never follows redirects when
sending credentials."""

import json
import logging
import os
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

log = logging.getLogger(__name__)

CLAUDE_URL = "https://api.anthropic.com/v1/messages"
DEFAULT_CLAUDE_MODEL = "claude-haiku-5-5"
DEFAULT_ANTHROPIC_KEY = "/etc/raye-site/anthropic-api-key"
CLAUDE_TIMEOUT = 25

_FENCE_RE = re.compile(r"```(?:json)?\s*([\s\S]*?)```", re.I)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Never forward an API key header to a redirect target."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def default_claude_model(env=None):
    env = os.environ if env is None else env
    return (env.get("RAYE_AI_CLAUDE_MODEL") or DEFAULT_CLAUDE_MODEL).strip() or DEFAULT_CLAUDE_MODEL


def load_claude_key(paths=None, env=None):
    """Read the Anthropic API key from the first readable path (or env). Never logged."""
    env = os.environ if env is None else env
    if paths is None:
        creds = env.get("CREDENTIALS_DIRECTORY")
        paths = []
        if creds:
            paths += [os.path.join(creds, "anthropic-api-key"),
                      os.path.join(creds, "smtp_anthropic-api-key")]
        if env.get("RAYE_ANTHROPIC_KEY_FILE"):
            paths.append(env["RAYE_ANTHROPIC_KEY_FILE"])
        paths.append(DEFAULT_ANTHROPIC_KEY)
    for raw_path in paths:
        if not raw_path:
            continue
        try:
            value = Path(raw_path).read_text(encoding="utf-8").strip()
        except OSError:
            continue
        if value and not any(c.isspace() for c in value):
            return value
    direct = (env.get("RAYE_ANTHROPIC_API_KEY") or env.get("ANTHROPIC_API_KEY") or "").strip()
    return direct if direct and not any(c.isspace() for c in direct) else None


def extract_json(raw):
    """Parse JSON directly, inside markdown fences, or from the outermost object/array."""
    if not isinstance(raw, str):
        return None
    text = raw.strip()
    if not text:
        return None
    try:
        return json.loads(text)
    except ValueError:
        pass
    for m in _FENCE_RE.finditer(text):
        try:
            return json.loads(m.group(1).strip())
        except ValueError:
            continue
    for open_ch, close_ch in (("{", "}"), ("[", "]")):
        a, b = text.find(open_ch), text.rfind(close_ch)
        if 0 <= a < b:
            try:
                return json.loads(text[a:b + 1])
            except ValueError:
                continue
    return None


def ask_ollama_raw(url, model, messages, *, fmt=None, timeout=40, num_predict=300,
                   temperature=0.1, opener=None, max_bytes=262144):
    """Call Ollama /api/chat with think=False and keep_alive=-1. Returns content string."""
    body = {
        "model": model,
        "stream": False,
        "think": False,
        "keep_alive": -1,
        "options": {"num_predict": num_predict, "temperature": temperature},
        "messages": messages,
    }
    if fmt:
        body["format"] = fmt
    req = urllib.request.Request(
        url.rstrip("/") + "/api/chat",
        data=json.dumps(body).encode("utf-8"),
        method="POST",
        headers={"Content-Type": "application/json"},
    )
    client = opener or urllib.request.build_opener()
    with client.open(req, timeout=timeout) as r:
        data = json.loads(r.read(max_bytes))
    content = (data.get("message") or {}).get("content") if isinstance(data, dict) else None
    if not isinstance(content, str) or not content.strip():
        raise ValueError("empty Ollama answer")
    return content


def ask_claude_text(claude_key, messages, *, system=None, model=None, max_tokens=2048,
                    timeout=CLAUDE_TIMEOUT, opener=None, max_bytes=524288):
    """Call Anthropic Messages API (Claude Haiku). Returns text string."""
    if not claude_key:
        raise ValueError("no Claude key")
    payload = {
        "model": model or default_claude_model(),
        "max_tokens": max_tokens,
        "output_config": {"effort": "low"},
        "messages": [{"role": m["role"], "content": m["content"]} for m in messages],
    }
    if system:
        payload["system"] = system
    req = urllib.request.Request(
        CLAUDE_URL,
        data=json.dumps(payload).encode("utf-8"),
        method="POST",
        headers={
            "Content-Type": "application/json",
            "x-api-key": claude_key,
            "anthropic-version": "2023-06-01",
        },
    )
    client = opener or urllib.request.build_opener(_NoRedirect())
    with client.open(req, timeout=timeout) as r:
        data = json.loads(r.read(max_bytes))
    if not isinstance(data, dict):
        raise ValueError("invalid Claude response")
    if data.get("stop_reason") == "refusal":
        raise ValueError("Claude refusal")
    if data.get("stop_reason") == "max_tokens":
        log.warning("Claude response truncated at max_tokens=%d", max_tokens)
    text = "".join(
        b.get("text", "") for b in (data.get("content") or [])
        if isinstance(b, dict) and b.get("type") == "text"
    )
    if not text.strip():
        raise ValueError("empty Claude answer")
    return text


def chat_json(ollama_url, ollama_model, prompt, *, system=None, timeout=40, num_predict=300,
              temperature=0.1, claude_key=None, claude_model=None, opener=None,
              claude_opener=None, label="AI", max_bytes=262144, prefer_claude=False):
    """Ask local Ollama or Claude Haiku for JSON, falling back to the other on failure."""
    messages = ([{"role": "system", "content": system}] if system else []) + [
        {"role": "user", "content": prompt}
    ]

    def try_claude():
        if not claude_key:
            return None
        for attempt in range(2):
            try:
                raw = ask_claude_text(
                    claude_key,
                    [{"role": "user", "content": prompt}],
                    system=system or "Return ONLY a single valid, concise JSON object with no markdown fences and no surrounding prose.",
                    model=claude_model,
                    max_tokens=max(4096, num_predict * 8),
                    timeout=min(max(timeout, CLAUDE_TIMEOUT), 60),
                    opener=claude_opener or opener,
                    max_bytes=max(max_bytes, 524288),
                )
                parsed = extract_json(raw)
                if parsed is not None:
                    log.info("%s answered by Claude %s", label, claude_model or default_claude_model())
                    return parsed
                log.warning("%s Claude returned non-JSON", label)
                return None
            except urllib.error.HTTPError as exc:
                code = getattr(exc, "code", None)
                log.warning("%s Claude %s failed (HTTPError %s)", label,
                            "primary" if prefer_claude else "fallback", code)
                if attempt == 0 and code in (429, 500, 502, 503, 529):
                    time.sleep(2)
                    continue
                return None
            except Exception as exc:
                log.warning("%s Claude %s failed (%s)", label,
                            "primary" if prefer_claude else "fallback", type(exc).__name__)
                if attempt == 0 and isinstance(exc, TimeoutError):
                    time.sleep(1)
                    continue
                return None
        return None

    def try_ollama():
        if not ollama_url:
            return None
        try:
            raw = ask_ollama_raw(
                ollama_url, ollama_model, messages, fmt="json", timeout=timeout,
                num_predict=num_predict, temperature=temperature, opener=opener,
                max_bytes=max_bytes,
            )
            parsed = extract_json(raw)
            if parsed is not None:
                return parsed
            log.warning("%s local Ollama returned non-JSON", label)
        except Exception as exc:
            log.warning("%s local Ollama failed (%s)%s", label, type(exc).__name__,
                        ", falling back to Claude Haiku" if (claude_key and not prefer_claude) else "")
        return None

    if prefer_claude:
        out = try_claude()
        return out if out is not None else try_ollama()
    out = try_ollama()
    return out if out is not None else try_claude()
