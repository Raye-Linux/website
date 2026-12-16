"""The Discord assistant knows Raye only through the live site knowledge,
the same path as the help bubble. Nothing about versions is baked in."""
import asyncio
import json
import re
from unittest.mock import AsyncMock

from raye_site import discord_ai as ai
from raye_site import support

KB = {
    "release": "Raye Linux 2.0",
    "site": "https://rayelinux.com",
    "sources": {},
    "chunks": [
        {"id": "a", "lang": "en", "title": "Release notes", "url": "/en/whats-new/",
         "text": "Raye Linux 2.0 brings a new installer and updates."},
    ],
}


def done(text="ok"):
    return {"done": True, "message": {"role": "assistant", "content": text}}


def make(monkeypatch, kb=KB):
    monkeypatch.setattr(support, "cached_kb", lambda: json.loads(json.dumps(kb)))
    request = AsyncMock(return_value=done())
    return ai.Assistant(request, "m"), request


def test_prompt_has_no_version_number(monkeypatch):
    assistant, _ = make(monkeypatch)
    assert not re.search(r"\d+\.\d+", assistant.system)


def test_answer_path_uses_the_site_bubble_knowledge_function(monkeypatch):
    assistant, request = make(monkeypatch)
    calls = []

    def fake(kb, question, lang, cap):
        calls.append((question, lang))
        return lang, [{"id": "x", "lang": lang, "title": "T", "url": "/x/", "text": "SENTINEL-FACT"}]

    monkeypatch.setattr(support, "knowledge", fake)
    asyncio.run(assistant.answer("how do I update?", []))
    assert calls and calls[0][0] == "how do I update?"
    assert "SENTINEL-FACT" in request.await_args.args[0]["messages"][0]["content"]


def test_current_version_comes_from_live_data(monkeypatch):
    assistant, request = make(monkeypatch)
    asyncio.run(assistant.answer("what is new in the release?", []))
    system = request.await_args.args[0]["messages"][0]["content"]
    assert "2.0" in system and "1.0" not in system


def test_kb_cache_expires_after_ten_minutes(monkeypatch):
    loads = []
    monkeypatch.setattr(support, "load_kb", lambda *a, **k: loads.append(1) or dict(KB))
    support._KB_CACHE.update(at=None, kb=None)
    now = [1000.0]
    monkeypatch.setattr(support.time, "monotonic", lambda: now[0])
    support.cached_kb(); support.cached_kb()
    assert len(loads) == 1
    now[0] += 601
    support.cached_kb()
    assert len(loads) == 2
