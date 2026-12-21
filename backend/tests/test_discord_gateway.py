import asyncio
import base64
import json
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

    class Message:
        pass

    class Component:
        """Stands for any discord.ui class or SelectOption: keeps what it was given."""
        def __init__(self, *args, **kwargs):
            self.__dict__.update(kwargs)
            self.children = []

        def __init_subclass__(cls, **kwargs):
            pass

        def add_item(self, item):
            self.children.append(item)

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
        Embed=Embed, Message=Message,
        MessageType=SimpleNamespace(reply="reply"),
        ButtonStyle=SimpleNamespace(primary=1, secondary=2, success=3, danger=4),
        TextStyle=SimpleNamespace(paragraph=2), InteractionType=SimpleNamespace(component=3),
        SelectOption=Component, app_commands=MagicMock(), ui=SimpleNamespace(
            Button=Component, Select=Component, Modal=Component, TextInput=Component, View=Component),
    ))
    monkeypatch.setitem(sys.modules, "aiohttp", SimpleNamespace(
        ClientSession=session_factory, ClientTimeout=SimpleNamespace, ClientError=ClientError,
    ))
    return SimpleNamespace(client=client, session=session, response=response, thread=Thread, Message=Message)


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
        mention_everyone=False, type="default", reference=None, attachments=[],
        embeds=[], id=1,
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
        "LoadCredential=discord-bot-token:/etc/raye-site/discord-bot-token",
        "LoadCredential=virustotal-api-key",    # no path: optional, from /etc/credstore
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


def link_watch(monkeypatch, results):
    from raye_site import link_scan
    scanner = SimpleNamespace(check_message=AsyncMock(return_value=results))
    monkeypatch.setattr(link_scan, "from_env",
                        lambda env, config: link_scan.LinkWatch(scanner, 555))
    return scanner


def test_link_check_runs_beside_the_assistant_and_removes_a_dangerous_link(discord_runtime, monkeypatch):
    from raye_site import link_scan
    runtime = discord_runtime
    scanner = link_watch(monkeypatch, [link_scan.Result(
        "https://evil.example/x", "dangerous", ("found", "dangerous", {"malicious": 4}), ("dangerous", "phish"))])
    staff = SimpleNamespace(send=AsyncMock())
    runtime.client.get_channel = Mock(return_value=staff)
    question = message(content="Pilote AMD ? https://evil.example/x")
    question.id = 3
    question.delete = AsyncMock()
    question.jump_url = "https://discord.com/channels/1/2/3"
    question.author.mention = "<@42>"
    question.channel.send = AsyncMock()

    async def start(token):
        await runtime.client.on_message(question)
        for _ in range(5):
            await asyncio.sleep(0)

    runtime.client.start = start
    asyncio.run(gateway.run())
    scanner.check_message.assert_awaited_once_with("Pilote AMD ? https://evil.example/x")
    question.delete.assert_awaited_once()
    runtime.client.get_channel.assert_called_with(555)
    assert "Dangerous link removed" in staff.send.await_args.args[0]
    runtime.session.post.assert_called_once()          # the assistant answered as before


def test_link_check_ignores_allowlisted_links_and_bots(discord_runtime, monkeypatch):
    runtime = discord_runtime
    scanner = link_watch(monkeypatch, [])
    bot = message(content="https://evil.example/x")
    bot.author.bot = True

    async def start(token):
        await runtime.client.on_message(message(content="Voir https://rayelinux.com/download"))
        await runtime.client.on_message(bot)
        await asyncio.sleep(0)

    runtime.client.start = start
    asyncio.run(gateway.run())
    scanner.check_message.assert_not_awaited()


def test_edited_message_with_a_new_link_is_checked(discord_runtime, monkeypatch):
    runtime = discord_runtime
    scanner = link_watch(monkeypatch, [])
    edited = message(content="now https://evil.example/x")
    channel = SimpleNamespace(fetch_message=AsyncMock(return_value=edited))
    runtime.client.get_channel = Mock(return_value=channel)
    payload = SimpleNamespace(guild_id=ai.GUILD_ID, channel_id=5, message_id=7, data={
        "content": "now https://evil.example/x", "edited_timestamp": "2026-12-11T10:00:00",
        "author": {"id": "42"}})
    preview = SimpleNamespace(guild_id=ai.GUILD_ID, channel_id=5, message_id=8, data={
        "content": "https://evil.example/x", "edited_timestamp": None, "author": {"id": "42"}})

    async def start(token):
        await runtime.client.on_raw_message_edit(preview)
        await runtime.client.on_raw_message_edit(payload)
        await asyncio.sleep(0)

    runtime.client.start = start
    asyncio.run(gateway.run())
    channel.fetch_message.assert_awaited_once_with(7)
    scanner.check_message.assert_awaited_once_with("now https://evil.example/x")


def test_link_check_is_off_without_a_staff_channel(discord_runtime, monkeypatch):
    runtime = discord_runtime
    monkeypatch.delenv("RAYE_LINKSCAN_STAFF_CHANNEL", raising=False)
    question = message(content="Pilote AMD ? https://evil.example/x")
    question.delete = AsyncMock()

    async def start(token):
        await runtime.client.on_message(question)
        await asyncio.sleep(0)

    runtime.client.start = start
    asyncio.run(gateway.run())
    question.delete.assert_not_awaited()
    runtime.session.post.assert_called_once()


def test_a_member_flooding_links_is_reported_once_not_scanned(discord_runtime, monkeypatch):
    from raye_site import link_scan
    runtime = discord_runtime
    scanner = link_watch(monkeypatch, [link_scan.Result("https://a.example/", "clean")])
    staff = SimpleNamespace(send=AsyncMock())
    runtime.client.get_channel = Mock(return_value=staff)
    posts = []
    for i in range(link_scan.PER_MEMBER + 3):
        m = message(content="spam https://h%d.example/" % i, channel=SimpleNamespace(
            id=25, permissions_for=lambda _: SimpleNamespace(view_channel=True)))
        m.id, m.jump_url, m.author.mention = i, "https://discord.com/channels/1/25/%d" % i, "<@42>"
        posts.append(m)

    async def start(token):
        for m in posts:
            await runtime.client.on_message(m)
        for _ in range(10):
            await asyncio.sleep(0)

    runtime.client.start = start
    asyncio.run(gateway.run())
    assert scanner.check_message.await_count == link_scan.PER_MEMBER
    staff.send.assert_awaited_once()
    assert "too many links" in staff.send.await_args.args[0]


PNG = b"\x89PNG\r\n\x1a\n" + b"fake-image-bytes"
BOT_MENTION = "<@99>"


def attachment(url="https://cdn.discordapp.com/attachments/1/2/shot.png", name="shot.png",
               content_type="image/png", size=len(PNG)):
    return SimpleNamespace(url=url, filename=name, content_type=content_type, size=size)


def reply_to(runtime, text, attachments=(), content=BOT_MENTION, member=42):
    parent = runtime.Message()
    parent.author = SimpleNamespace(id=7, bot=False)
    parent.content = text
    parent.attachments = list(attachments)
    parent.embeds = []
    parent.id = 5
    question = message(member, content=content)
    question.type = "reply"
    question.reference = SimpleNamespace(channel_id=question.channel.id, message_id=5, resolved=parent)
    return question


def serve_files(runtime, files):
    """session.get answers the stats call with 503 and attachment URLs from files."""
    requested = []

    def get(url, **kwargs):
        requested.append(url)
        context = MagicMock()
        body = files.get(url)
        response = context.__aenter__.return_value
        response.status = 200 if body is not None else 503
        chunks = [body] if body is not None else []

        async def iterate(size):
            for chunk in chunks:
                yield chunk
        response.content.iter_chunked = iterate
        return context

    runtime.session.get.side_effect = get
    return requested


def sent_to_model(runtime):
    return runtime.session.post.call_args.kwargs["json"]["messages"]


def test_mention_alone_on_a_reply_answers_about_the_replied_message(discord_runtime):
    runtime = discord_runtime
    question = reply_to(runtime, "My ISO will not boot on my laptop")

    async def start(token):
        await runtime.client.on_message(question)

    runtime.client.start = start
    asyncio.run(gateway.run())
    runtime.session.post.assert_called_once()
    user = json.loads(sent_to_model(runtime)[1]["content"])
    assert user["replied_message"] == "My ISO will not boot on my laptop"
    assert user["question"]
    assert question.reply.await_args.kwargs["embed"].description == "Ouvre Raye Update."


def test_text_with_the_reply_keeps_the_replied_message_as_context(discord_runtime):
    runtime = discord_runtime
    question = reply_to(runtime, "Black screen after install", content=BOT_MENTION + " how do I fix this?")

    async def start(token):
        await runtime.client.on_message(question)

    runtime.client.start = start
    asyncio.run(gateway.run())
    user = json.loads(sent_to_model(runtime)[1]["content"])
    assert user["question"] == "how do I fix this?"
    assert user["replied_message"] == "Black screen after install"


def test_bare_mention_without_reply_asks_what_is_needed(discord_runtime):
    runtime = discord_runtime
    question = message(content=BOT_MENTION)

    async def start(token):
        await runtime.client.on_message(question)

    runtime.client.start = start
    asyncio.run(gateway.run())
    runtime.session.post.assert_not_called()
    assert question.reply.await_args.kwargs["embed"].description == ai.ASK_WHAT


def test_screenshot_on_the_replied_message_reaches_the_model(discord_runtime):
    runtime = discord_runtime
    shot = attachment()
    requested = serve_files(runtime, {shot.url: PNG})
    question = reply_to(runtime, "", attachments=[shot])

    async def start(token):
        await runtime.client.on_message(question)

    runtime.client.start = start
    asyncio.run(gateway.run())
    assert shot.url in requested
    assert sent_to_model(runtime)[1]["images"] == [base64.b64encode(PNG).decode()]


def test_non_discord_url_is_never_downloaded(discord_runtime):
    runtime = discord_runtime
    evil = attachment(url="https://evil.example/cdn.discordapp.com/shot.png")
    lookalike = attachment(url="https://cdn.discordapp.com.evil.example/shot.png")
    requested = serve_files(runtime, {evil.url: PNG, lookalike.url: PNG})
    question = reply_to(runtime, "look", attachments=[evil, lookalike])

    async def start(token):
        await runtime.client.on_message(question)

    runtime.client.start = start
    asyncio.run(gateway.run())
    assert evil.url not in requested and lookalike.url not in requested
    assert "images" not in sent_to_model(runtime)[1]
    assert ai.NO_IMAGE in question.reply.await_args.kwargs["embed"].description


def test_images_never_go_to_claude(discord_runtime, tmp_path, monkeypatch):
    runtime = discord_runtime
    (tmp_path / "credentials" / "anthropic-api-key").write_text("sk-test")
    shot = attachment()
    serve_files(runtime, {shot.url: PNG})
    question = reply_to(runtime, "", attachments=[shot])

    async def start(token):
        await runtime.client.on_message(question)

    runtime.client.start = start
    asyncio.run(gateway.run())
    urls = [call.args[0] for call in runtime.session.post.call_args_list]
    assert urls == ["http://127.0.0.1:11434/api/chat"]


def test_team_channel_defaults_to_the_team_chat_and_is_parsed_from_env():
    assert DiscordAIConfig.from_env({}).team_channels == {1570839269507866664}
    assert DiscordAIConfig.from_env({"RAYE_AI_TEAM_CHANNELS": ""}).team_channels == frozenset()
    config = DiscordAIConfig.from_env({"RAYE_AI_TEAM_CHANNELS": "11, 22"})
    assert config.team_channels == {11, 22}
    with pytest.raises(ValueError):
        DiscordAIConfig.from_env({"RAYE_AI_TEAM_CHANNELS": "0"})
