import asyncio
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, Mock

import pytest

from raye_site import discord_ai as ai, discord_gateway as gateway
from raye_site.config import DiscordAIConfig


def test_settings_match_production_and_reject_public_ollama():
    config = DiscordAIConfig.from_env({})
    assert config.ollama_url == "http://127.0.0.1:11434"
    assert config.model == "TechorayeAI:latest"
    assert config.help_channels == {1570839286687727711, 1570841908136120407, 1570839287728050206}
    assert config.owner_id == 1404671427960897609
    with pytest.raises(ValueError, match="local network"):
        DiscordAIConfig.from_env({"RAYE_AI_OLLAMA_URL": "http://8.8.8.8:11434"})


@pytest.fixture
def discord_runtime(tmp_path, monkeypatch):
    credential_dir = tmp_path / "credentials"
    credential_dir.mkdir()
    (credential_dir / "discord-bot-token").write_text("test-discord-token\n")
    monkeypatch.setenv("CREDENTIALS_DIRECTORY", str(credential_dir))
    for name in ("OLLAMA_URL", "OLLAMA_MODEL", "HELP_CHANNELS", "OWNER_ID"):
        monkeypatch.delenv("RAYE_AI_" + name, raising=False)

    class Thread(SimpleNamespace):
        pass

    class Embed(SimpleNamespace):
        def set_footer(self, **kwargs):
            self.footer = kwargs

    class ClientError(Exception):
        pass

    client = MagicMock(user=SimpleNamespace(id=99))
    client.event.side_effect = lambda fn: setattr(client, fn.__name__, fn)
    client.fetch_user = AsyncMock(return_value=SimpleNamespace(send=AsyncMock()))
    session_factory = MagicMock()
    session = session_factory.return_value.__aenter__.return_value
    session.get = MagicMock()
    session.get.return_value.__aenter__.return_value.status = 503
    session.post = MagicMock()
    response = session.post.return_value.__aenter__.return_value
    response.status = 200
    response.json = AsyncMock(return_value={"done": True, "message": {"content": "Ouvre Raye Update."}})

    monkeypatch.setitem(sys.modules, "discord", SimpleNamespace(
        Intents=SimpleNamespace(none=SimpleNamespace),
        AllowedMentions=SimpleNamespace(none=lambda: "none"),
        Client=lambda **kwargs: client, Thread=Thread, HTTPException=ClientError,
        Embed=Embed,
        MessageType=SimpleNamespace(reply="reply"),
    ))
    monkeypatch.setitem(sys.modules, "aiohttp", SimpleNamespace(
        ClientSession=session_factory, ClientTimeout=SimpleNamespace, ClientError=ClientError,
    ))
    return SimpleNamespace(client=client, session=session, response=response, thread=Thread)


def message(member=42, *, channel=None, content="Pilote AMD ?", guild_id=ai.GUILD_ID):
    now = datetime.now(timezone.utc)
    if channel is None:
        channel = SimpleNamespace(id=1570839286687727711, permissions_for=lambda _: SimpleNamespace(
            view_channel=True
        ), typing=MagicMock())
    if not hasattr(channel, "typing"):
        channel.typing = MagicMock()
    return SimpleNamespace(
        author=SimpleNamespace(id=member, bot=False, created_at=now - timedelta(days=30)),
        channel=channel, guild=SimpleNamespace(id=guild_id, default_role=object()),
        webhook_id=None, content=content, created_at=now, reply=AsyncMock(),
        mention_everyone=False, type="default", reference=None,
    )


def test_gateway_starts_without_claude_credentials_and_posts_only_to_ollama(discord_runtime):
    runtime = discord_runtime
    question = message(content="escalade: Pilote AMD ?")

    async def start(token):
        assert token == "test-discord-token"
        await runtime.client.on_message(question)

    runtime.client.start = start
    asyncio.run(gateway.run())
    question.reply.assert_awaited_once_with(
        embed=SimpleNamespace(description="Ouvre Raye Update.",
                              footer={"text": "AI-generated. AI can make mistakes."}),
        allowed_mentions="none", mention_author=False,
    )
    runtime.session.post.assert_called_once()
    args, kwargs = runtime.session.post.call_args
    assert args == ("http://127.0.0.1:11434/api/chat",)
    assert kwargs["allow_redirects"] is False
    assert kwargs["json"]["model"] == "TechorayeAI:latest"


def test_outage_alerts_owner_once_until_ollama_recovers(discord_runtime):
    runtime = discord_runtime
    runtime.response.json.side_effect = [
        TimeoutError, TimeoutError, {"done": True, "message": {"content": "Utilise Raye Update."}}, TimeoutError,
    ]

    async def start(token):
        for member in range(4):
            question = message(member)
            await runtime.client.on_message(question)
            expected = "Utilise Raye Update." if member == 2 else ai.UNAVAILABLE
            question.reply.assert_awaited_once_with(
                embed=SimpleNamespace(description=expected,
                                  footer={"text": "AI-generated. AI can make mistakes."}),
                allowed_mentions="none", mention_author=False,
            )

    runtime.client.start = start
    asyncio.run(gateway.run())
    assert runtime.session.post.call_count == 4
    assert [call.args for call in runtime.client.fetch_user.await_args_list] == [
        (1404671427960897609,), (1404671427960897609,),
    ]
    assert runtime.client.fetch_user.return_value.send.await_count == 2


def test_only_public_eligible_messages_reach_model(discord_runtime):
    runtime = discord_runtime
    channel = SimpleNamespace(id=25, permissions_for=lambda _: SimpleNamespace(view_channel=True))
    private = runtime.thread(id=26, parent_id=1570839286687727711, is_private=lambda: True,
                             permissions_for=channel.permissions_for)

    async def history(**kwargs):
        for item in ():
            yield item

    private.history = history
    denied = [
        message(channel=channel), message(channel=private),
        message(guild_id=10), message(channel=SimpleNamespace(
            id=1570839286687727711, permissions_for=lambda _: SimpleNamespace(view_channel=False)
        )),
    ]

    async def start(token):
        for question in denied:
            await runtime.client.on_message(question)
        await runtime.client.on_message(message(channel=channel, content="<@99> Pilote AMD ?"))

    runtime.client.start = start
    asyncio.run(gateway.run())
    runtime.session.post.assert_called_once()
    for question in denied:
        question.reply.assert_not_awaited()


def test_context_only_recent_messages_from_same_author():
    question = message()
    now = question.created_at

    async def history(*, limit, before):
        assert before is question
        assert limit == 16
        for member, minutes, content in [
            (42, 1, "Même GPU"), (43, 2, "Autre membre"),
            (42, 3, "Quatre écrans"), (42, 16, "Ancien"),
        ]:
            yield SimpleNamespace(author=SimpleNamespace(id=member), webhook_id=None,
                                  content=content, created_at=now - timedelta(minutes=minutes))

    question.channel.history = history
    assert asyncio.run(gateway.previous_messages(question)) == ["Quatre écrans", "Même GPU"]


def test_model_only_handles_one_request_at_a_time(discord_runtime):
    runtime = discord_runtime

    async def start(token):
        first_started, release_first = asyncio.Event(), asyncio.Event()
        posted = Mock()
        counter = 0

        async def respond():
            nonlocal counter
            counter += 1
            posted(counter)
            if counter == 1:
                first_started.set()
                await release_first.wait()
            return {"done": True, "message": {"content": "Ouvre Raye Update."}}

        runtime.response.json.side_effect = respond
        first = asyncio.create_task(runtime.client.on_message(message(1)))
        await asyncio.wait_for(first_started.wait(), 1)
        second = asyncio.create_task(runtime.client.on_message(message(2)))
        try:
            await asyncio.sleep(0)
            posted.assert_called_once_with(1)
        finally:
            release_first.set()
        await asyncio.gather(first, second)
        assert posted.call_count == 2

    runtime.client.start = start
    asyncio.run(gateway.run())


def test_service_uses_only_bot_credential():
    deploy = Path(__file__).resolve().parents[2] / "deploy"
    unit = (deploy / "systemd" / "raye-discord-ai.service").read_text()
    assert [line for line in unit.splitlines() if line.startswith("LoadCredential=")] == [
        "LoadCredential=discord-bot-token:/etc/raye-site/discord-bot-token"
    ]
    assert "LoadCredentialEncrypted=anthropic-api-key" in unit.splitlines()
    env = dict(line.split("=", 1) for line in (deploy / "discord-ai.env.example").read_text().splitlines()
               if line and not line.startswith("#"))
    assert DiscordAIConfig.from_env(env) == DiscordAIConfig.from_env({})


def test_new_member_can_keep_using_assistant(discord_runtime):
    runtime = discord_runtime

    async def start(token):
        for _ in range(10):
            question = message()
            question.author.created_at = datetime.now(timezone.utc) - timedelta(minutes=5)
            await runtime.client.on_message(question)
            assert question.reply.await_args.kwargs["embed"] == SimpleNamespace(
                description="Ouvre Raye Update.",
                footer={"text": "AI-generated. AI can make mistakes."},
            )

    runtime.client.start = start
    asyncio.run(gateway.run())
    assert runtime.session.post.call_count == 10


def test_gateway_supplies_official_website_excerpts(discord_runtime):
    runtime = discord_runtime

    async def start(token):
        await runtime.client.on_message(message(content="What is the difference between the two Raye desktops?"))

    runtime.client.start = start
    asyncio.run(gateway.run())
    messages = runtime.session.post.call_args.kwargs["json"]["messages"]
    assert "https://rayelinux.com/" in messages[0]["content"]
    assert "Official Raye Linux website excerpts" in messages[0]["content"]
    assert "https://rayelinux.comNone" not in messages[0]["content"]
