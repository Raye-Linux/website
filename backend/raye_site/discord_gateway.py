"""Gateway of the Raye Linux application. Role grants use their own worker."""
import asyncio
import logging
import os
import re
from collections import OrderedDict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

from . import discord_ai as ai
from . import discord_media as media
from . import discord_talk as talk
from . import link_scan
from . import trust_board as tb
from .config import DiscordAIConfig

LOG = logging.getLogger(__name__)
CONTEXT_TTL = timedelta(minutes=15)
MAX_CONVERSATIONS = 512
CLAUDE_TIMEOUT = 12         # then our own model answers
CLAUDE_AT_ONCE = 4


# Claude thinks before it writes, and the thinking counts in max_tokens: with 768
# it sometimes used them all and no text was left.
CLAUDE_TOKENS = 4096
CLAUDE_MODEL = os.environ.get("RAYE_AI_CLAUDE_MODEL", "claude-haiku-5-5")

RAYE_GUILD = 1570836408745074770

MEMBER_URL = "http://127.0.0.1:8081/api/team/internal/discord"
STORE_REQ_URL = "http://127.0.0.1:8081/api/team/internal/store-request"
STORE_NOTIFY_URL = "http://127.0.0.1:8081/api/team/internal/store-requests-notify"
STORE_ACK_URL = "http://127.0.0.1:8081/api/team/internal/store-requests-ack"
WINE_REQUESTS_CHANNEL = int(os.environ.get("RAYE_WINE_REQUESTS_CHANNEL", "1587569693563031704") or "0")
STORE_REQUESTS_CHANNEL = int(os.environ.get("RAYE_STORE_REQUESTS_CHANNEL", "1587569694356013180") or "0")
MEMBER_COLOR = 0x7B3CFF
MEMBER_DOWN = "Your tasks and Trust Score are not available right now. Please try again in a minute."

MARK = "\n\nOfficial Raye Linux website excerpts:\n"


def member_styles(discord):
    return {"success": discord.ButtonStyle.success, "danger": discord.ButtonStyle.danger,
            "primary": discord.ButtonStyle.primary, "secondary": discord.ButtonStyle.secondary}


def system_blocks(system):
    """Fixed rules and facts are cached; the per-question website excerpts are not."""
    fixed, _, excerpts = system.partition(MARK)
    blocks = [{"type": "text", "text": fixed, "cache_control": {"type": "ephemeral"}}]
    if excerpts:
        blocks.append({"type": "text", "text": MARK.strip() + "\n" + excerpts})
    return blocks


def read_credential(name):
    value = (Path(os.environ["CREDENTIALS_DIRECTORY"]) / name).read_text(encoding="utf-8").strip()
    if not value or any(character.isspace() for character in value):
        raise ValueError("Missing or invalid Discord AI credential")
    return value


def reply_context(message, bot_id):
    if message.author.id == bot_id and message.embeds and not ai.MENTION.sub("", message.content).strip():   # a ping at most
        embed = message.embeds[0]
        footer = getattr(getattr(embed, "footer", None), "text", None) or ""
        return (embed.description or "") + ("\n" + ai.HANDED if ai.HANDED in footer else "")
    return message.content


def is_handover(text):
    return ai.HANDED in text


async def reply_with_embed(message, embed_factory, no_mentions, text, handed=False, ping=None):
    words = re.finditer(r"\S+", text)
    for index, word in enumerate(words):
        if index == 500:
            text = text[:word.start()].rstrip()
            break
    # Count UTF-16 units conservatively for Discord's embed description limit.
    description = text.encode("utf-16-le")[:8192].decode("utf-16-le", errors="ignore").rstrip()
    embed = embed_factory(description=description)
    embed.set_footer(text="AI-generated. AI can make mistakes." + (" " + ai.HANDED if handed else ""))
    role, mentions = ping or (0, no_mentions)
    extra = {"content": f"<@&{role}>"} if role else {}
    await message.reply(embed=embed, allowed_mentions=mentions, mention_author=False, **extra)


async def run():
    import aiohttp
    import discord

    MEMBER_STYLES = member_styles(discord)
    config = DiscordAIConfig.from_env()
    token = read_credential("discord-bot-token")
    try:
        claude_key = read_credential("anthropic-api-key")
        LOG.info("Ollama %s enabled, Claude %s as fallback", config.model, CLAUDE_MODEL)
    except (KeyError, OSError, ValueError):
        claude_key = None
        LOG.warning("No Claude key, Ollama only")

    try:
        member_token = read_credential("team-internal-token")
    except (KeyError, OSError, ValueError):
        member_token = None
        LOG.warning("No team-internal-token: /tasks and /trust are off")

    intents = discord.Intents.none()
    intents.guilds = intents.guild_messages = intents.message_content = intents.guild_typing = True
    no_mentions = discord.AllowedMentions.none()
    client = discord.Client(intents=intents, allowed_mentions=no_mentions, max_messages=None)
    conversations = OrderedDict()
    drafts, queue, seldom = talk.Drafts(), talk.Queue(), talk.Seldom()
    claude_slot, model_slot = asyncio.Semaphore(CLAUDE_AT_ONCE), asyncio.Semaphore(1)
    outage_notified = False

    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=90)) as session:
        async def ask_claude(body):
            messages = body["messages"]
            payload = {
                "model": CLAUDE_MODEL,
                "max_tokens": CLAUDE_TOKENS,
                "output_config": {"effort": "low"},
                "system": system_blocks(messages[0]["content"]) + (
                    [{"type": "text", "text": body["stats"]}] if body.get("stats") else []),
                "messages": [{"role": m["role"], "content": m["content"]} for m in messages[1:]],
            }
            headers = {"x-api-key": claude_key, "anthropic-version": "2023-06-01"}
            async with session.post(
                "https://api.anthropic.com/v1/messages", json=payload, headers=headers,
                timeout=aiohttp.ClientTimeout(total=CLAUDE_TIMEOUT), allow_redirects=False,
            ) as response:
                if response.status != 200:
                    raise ValueError(f"Claude HTTP {response.status}")
                data = await response.json()
            usage = data.get("usage", {})
            LOG.info("Claude tokens: in=%s cache_read=%s cache_write=%s out=%s", usage.get("input_tokens"),
                     usage.get("cache_read_input_tokens"), usage.get("cache_creation_input_tokens"), usage.get("output_tokens"))
            text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
            stop = data.get("stop_reason")
            if stop == "refusal":       # a refused request is not sent to another model
                LOG.info("Claude declined, left to a person")
                return {"message": {"content": "[human]"}, "done": True}
            if not text.strip():
                raise ValueError("Claude returned no text: stop_reason=%s blocks=%s" % (
                    stop, ",".join(str(b.get("type")) for b in data.get("content", [])) or "none"))
            LOG.info("Answered by Claude %s (stop_reason=%s)", CLAUDE_MODEL, stop)
            return {"message": {"content": text}, "done": True}

        stats_cache = {"at": 0.0, "text": ""}

        async def live_stats():
            now = asyncio.get_running_loop().time()
            if now - stats_cache["at"] < 600:
                return stats_cache["text"]
            stats_cache["at"] = now
            try:
                async with session.get("https://rayelinux.com/stats.json", timeout=aiohttp.ClientTimeout(total=2),
                                       headers={"User-Agent": "RayeLinuxBot/1.0"}, allow_redirects=False) as r:
                    s = await r.json(content_type=None) if r.status == 200 else {}
                stats_cache["text"] = (
                    "Live public Raye Linux statistics (same numbers as the rayelinux.com home page): "
                    f"{s['complete']} completed ISO downloads in total; {s['machines']} different PCs have run Raye Linux "
                    "(seen by Raye Update). Quote these when asked how "
                    "many downloads or users Raye has."
                )
            except (aiohttp.ClientError, asyncio.TimeoutError, KeyError, ValueError, TypeError):
                LOG.warning("Public stats unavailable")
            return stats_cache["text"]

        async def request(body):
            extra = await live_stats()
            if extra:
                body = dict(body, messages=[dict(body["messages"][0])] + body["messages"][1:])
                body["stats"] = extra
            sees_images = any(m.get("images") for m in body["messages"])
            try:
                return await ask_ollama(body)
            except (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError, KeyError) as exc:
                if claude_key and not sees_images:
                    LOG.warning("Ollama unavailable (%s), falling back to Claude %s",
                                exc.__class__.__name__, CLAUDE_MODEL)
                    try:
                        async with claude_slot:
                            return await ask_claude(body)
                    except (aiohttp.ClientError, asyncio.TimeoutError, ValueError, KeyError) as c_exc:
                        LOG.warning("Claude fallback failed (%s)",
                                    c_exc if isinstance(c_exc, ValueError) else c_exc.__class__.__name__)
                        raise
                raise

        async def fetch_attachment(url, limit):
            if not media.is_discord_url(url):
                raise ValueError("Not a Discord attachment URL")
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=20),
                                   allow_redirects=False) as response:
                if response.status != 200:
                    raise ValueError("Attachment not available")
                data = bytearray()
                async for chunk in response.content.iter_chunked(65536):
                    data += chunk
                    if len(data) > limit:
                        raise ValueError("Attachment too large")
            return bytes(data)

        async def ask_ollama(body):
            body = dict(body, keep_alive=-1, think=False)
            if body.get("stats"):
                stats = body.pop("stats")
                body["messages"] = [dict(body["messages"][0], content=body["messages"][0]["content"] + "\n\n" + stats)] + body["messages"][1:]
            try:
                async with model_slot, session.post(
                    config.ollama_url + "/api/chat", json=body,
                    timeout=aiohttp.ClientTimeout(total=30), allow_redirects=False
                ) as response:
                    if response.status != 200:
                        raise ValueError("Ollama request rejected")
                    data = await response.json()
                    content = (data.get("message") or {}).get("content") if isinstance(data, dict) else None
                    if not data.get("done") or not isinstance(content, str) or not content.strip():
                        raise ValueError("Ollama returned empty response")
                    LOG.info("Answered by Ollama %s", config.model)
                    return data
            except aiohttp.ClientError as exc:
                raise OSError("Ollama request failed") from exc

        assistant = ai.Assistant(request, config.model)
        links = link_scan.from_env(os.environ, config)
        link_jobs = set()

        async def staff_channel():
            try:
                return (client.get_channel(links.staff_channel)
                        or await client.fetch_channel(links.staff_channel))
            except discord.HTTPException:
                LOG.warning("Link check staff channel not found")
                return None

        async def scan_links(message, too_many):
            try:
                if too_many:
                    results = [link_scan.throttled(message.content)]
                else:
                    results = await links.scanner.check_message(message.content)
                flagged = [r.url for r in results if r.verdict != "clean"]
                if not flagged or not links.fresh(message.id, flagged):
                    return
                await link_scan.act(message, results, await staff_channel(), no_mentions,
                                    discord.HTTPException)
            except Exception:   # a failed check never stops the assistant
                LOG.exception("Link check failed")
            finally:
                links.throttle.finished()

        def watch_links(message):
            # after the message is shown: chat never waits for the check
            if (links is None or message.guild is None or message.guild.id != ai.GUILD_ID
                    or message.author.bot or message.webhook_id is not None
                    or not link_scan.find_links(message.content)):
                return
            admitted = links.throttle.admit(message.author.id)
            if admitted == "skip":
                LOG.info("Link check skipped: member or checker already flagged as flooding")
                return
            links.throttle.started()
            job = asyncio.create_task(scan_links(message, admitted == "report"))
            link_jobs.add(job)
            job.add_done_callback(link_jobs.discard)

        store_req_seen = OrderedDict()
        store_req_needs_info = set()
        store_notify_task = None

        def store_req_kind(channel):
            if not isinstance(channel, discord.Thread):
                return None
            pid = channel.parent_id
            if pid and pid == WINE_REQUESTS_CHANNEL:
                return "wine"
            if pid and pid == STORE_REQUESTS_CHANNEL:
                return "store"
            return None

        async def apply_forum_tag(thread, tag_name):
            parent = getattr(thread, "parent", None)
            if parent is None:
                try:
                    parent = await client.fetch_channel(thread.parent_id)
                except discord.HTTPException:
                    return
            tags = getattr(parent, "available_tags", None) or []
            chosen = [t for t in tags if t.name.lower() == str(tag_name).lower()]
            if not chosen:
                return
            try:
                await thread.edit(applied_tags=chosen[:1])
            except discord.HTTPException:
                LOG.warning("Could not update forum tag on thread %s", thread.id)

        def make_store_embed(data):
            em = discord.Embed(
                title=data.get("title") or "Raye Store",
                description=(data.get("description") or "")[:4000],
                colour=int(data.get("color") or MEMBER_COLOR),
            )
            if data.get("footer"):
                em.set_footer(text=data["footer"])
            return em

        async def handle_store_request(message, kind):
            if not member_token:
                return
            tid = str(message.channel.id)
            mid = str(message.id)
            if mid in store_req_seen:
                return
            # First post in thread OR follow-up from thread OP when awaiting missing fields
            is_first = (message.id == message.channel.id)
            owner_id = getattr(message.channel, "owner_id", None)
            if not is_first and (tid not in store_req_needs_info or (owner_id and message.author.id != owner_id)):
                return
            store_req_seen[mid] = True
            while len(store_req_seen) > 512:
                store_req_seen.popitem(last=False)
            await apply_forum_tag(message.channel, "Checking")
            payload = {
                "kind": kind,
                "channel_id": str(message.channel.parent_id),
                "thread_id": tid,
                "message_id": mid,
                "author_id": str(message.author.id),
                "author_name": getattr(message.author, "name", "") or str(message.author.id),
                "title": str(getattr(message.channel, "name", "") or ""),
                "content": message.content or "",
            }
            try:
                async with message.channel.typing():
                    async with session.post(
                        STORE_REQ_URL, json=payload, allow_redirects=False,
                        headers={"Authorization": "Bearer " + member_token},
                        timeout=aiohttp.ClientTimeout(total=60),
                    ) as resp:
                        if resp.status != 200:
                            LOG.warning("Store request check HTTP %s", resp.status)
                            return
                        res = await resp.json()
            except (aiohttp.ClientError, asyncio.TimeoutError, ValueError):
                LOG.warning("Store request check failed for thread %s", tid)
                return
            if not isinstance(res, dict) or not res.get("ok"):
                return
            if res.get("status") == "needs_info":
                store_req_needs_info.add(tid)
            else:
                store_req_needs_info.discard(tid)
            if res.get("tag"):
                await apply_forum_tag(message.channel, res["tag"])
            if res.get("embed"):
                try:
                    await message.reply(embed=make_store_embed(res["embed"]),
                                        allowed_mentions=no_mentions, mention_author=False)
                except discord.HTTPException:
                    LOG.warning("Could not post store request reply in thread %s", tid)

        async def poll_store_notifications():
            while True:
                await asyncio.sleep(20)
                if not member_token or client.is_closed():
                    continue
                try:
                    async with session.get(
                        STORE_NOTIFY_URL, allow_redirects=False,
                        headers={"Authorization": "Bearer " + member_token},
                        timeout=aiohttp.ClientTimeout(total=10),
                    ) as resp:
                        if resp.status != 200:
                            continue
                        data = await resp.json()
                    for item in (data.get("items") or []):
                        tid = int(item["thread_id"])
                        thread = client.get_channel(tid)
                        if thread is None:
                            try:
                                thread = await client.fetch_channel(tid)
                            except discord.HTTPException:
                                thread = None
                        if thread is not None:
                            if item.get("tag"):
                                await apply_forum_tag(thread, item["tag"])
                            if item.get("embed"):
                                try:
                                    await thread.send(embed=make_store_embed(item["embed"]),
                                                      allowed_mentions=no_mentions)
                                except discord.HTTPException:
                                    LOG.warning("Could not send worker update to thread %s", tid)
                        async with session.post(
                            STORE_ACK_URL, json={"id": item["id"]}, allow_redirects=False,
                            headers={"Authorization": "Bearer " + member_token},
                            timeout=aiohttp.ClientTimeout(total=10),
                        ):
                            pass
                except Exception:
                    LOG.warning("Store request notification poll failed")

        @client.event
        async def on_ready():
            nonlocal synced, store_notify_task
            LOG.info("Raye Linux Discord assistant ready")
            if store_notify_task is None or store_notify_task.done():
                store_notify_task = asyncio.create_task(poll_store_notifications())
            if member_token and not synced:
                synced = True
                try:
                    await tree.sync()
                except discord.HTTPException:
                    synced = False
                    LOG.warning("Slash commands not registered, will retry on the next reconnect")

        @client.event
        async def on_error(event, *args, **kwargs):
            LOG.warning("Discord event failed")

        async def reply_parent(message):
            reference = message.reference
            if (message.type != discord.MessageType.reply or reference is None
                    or reference.channel_id != message.channel.id or reference.message_id is None):
                return None
            if isinstance(reference.resolved, discord.Message):
                return reference.resolved
            if reference.resolved is not None:  # Discord marks deleted parents explicitly.
                return None
            try:
                return await asyncio.wait_for(
                    message.channel.fetch_message(reference.message_id), timeout=2
                )
            except (discord.HTTPException, TimeoutError):
                return None

        async def skibidi(message):
            if message.author.id != config.owner_id:
                return
            try:
                await message.delete()
            except discord.HTTPException:
                LOG.warning("Could not delete the !skibidi command")
            words = message.content.split()
            arg = words[1].casefold() if len(words) > 1 else "status"
            if arg in ("on", "off"):
                assistant.style = ai.SKIBIDI if arg == "on" else ""
            try:
                owner = await client.fetch_user(config.owner_id)
                await owner.send("Skibidi mode: " + ("on" if assistant.style else "off"),
                                 allowed_mentions=no_mentions)
            except discord.HTTPException:
                LOG.warning("Discord owner DM failed")

        @client.event
        async def on_message(message):
            watch_links(message)
            if (message.guild is None or message.author.bot or message.webhook_id is not None
                    or message.mention_everyone):
                return
            req_kind = store_req_kind(message.channel)
            if req_kind:
                await handle_store_request(message, req_kind)
                return
            if message.content.strip().casefold().startswith("!skibidi"):
                await skibidi(message)
                return
            place = place_of(message)
            key = (message.channel.id, message.author.id)
            if key not in drafts.open and not await spoken_to(message, place):
                return
            direct = is_mentioned(message) and bool(
                ai.clean(message.content) or message.attachments or message.reference)
            waiting = drafts.finished(key, message, direct)
            if direct:
                burst, _ = await asyncio.gather(waiting, show_typing(message.channel))
            else:
                burst = await waiting
            if burst is None:
                return
            member = message.author.id
            if queue.full():
                if any(map(is_mentioned, burst)):
                    await reply_with_embed(message, discord.Embed, no_mentions, ai.BUSY)
                return
            if not queue.admit(member):
                return
            try:
                async with queue.locks[member]:
                    await respond(message, burst, place, key)
            finally:
                queue.leave(member)

        @client.event
        async def on_typing(channel, user, when):
            drafts.typed((channel.id, user.id), asyncio.get_running_loop().time())

        def is_mentioned(message):
            bot_id = client.user.id
            return f"<@{bot_id}>" in message.content or f"<@!{bot_id}>" in message.content

        def place_of(message):
            """help (public help channels), staff (hidden from members) or chat."""
            channel, guild = message.channel, message.guild
            thread = isinstance(channel, discord.Thread)
            ids = {channel.id, channel.parent_id} if thread else {channel.id}
            public = channel.permissions_for(guild.default_role).view_channel
            ours = guild.id == ai.GUILD_ID
            return SimpleNamespace(
                help=ours and public and bool(ids & config.help_channels) and not (thread and channel.is_private()),
                team=ours and not public and bool(ids & config.team_channels),
                thread=thread)

        async def spoken_to(message, place):
            """Mentioned, answered, or asked in a help channel by the person who needs help."""
            if is_mentioned(message):
                return True
            if not ai.clean(message.content) and not message.attachments:
                return False
            parent = await reply_parent(message)
            if parent is not None and parent.author.id == client.user.id:
                return True
            if not place.help or (parent is not None and parent.author.id != message.author.id):
                return False            # people talking to each other
            owner = getattr(message.channel, "owner_id", None) if place.thread else None
            return owner is None or owner == message.author.id

        async def conversation(message, parent, place, key):
            now = datetime.now(timezone.utc)
            while conversations and now - next(iter(conversations.values()))[0] >= CONTEXT_TTL:
                conversations.popitem(last=False)
            if place.help and place.thread:
                try:
                    return await asyncio.wait_for(
                        talk.thread_talk(message, client.user.id, reply_context, is_handover, ai.is_service),
                        timeout=8)
                except (discord.HTTPException, TimeoutError):
                    LOG.warning("Discord thread history unavailable")
            known = conversations.get(key, (None, talk.Talk()))[1]
            if parent is None or parent.author.id != client.user.id or known.lines:
                return known
            chain = []                  # an older answer: read back what led to it
            for _ in range(4):
                if parent is None:
                    break
                chain.append((parent.author.id == client.user.id, reply_context(parent, client.user.id)))
                parent = await reply_parent(parent)
            chain.reverse()
            return talk.Talk([("assistant: " if ours else "member: ") + text for ours, text in chain],
                             [text for ours, text in chain if ours], any(is_handover(t) for ours, t in chain if ours))

        async def report_outage(answer):
            nonlocal outage_notified
            if answer.kind != "error":
                outage_notified = False
            if answer != ai.UNAVAILABLE or outage_notified:
                return
            try:
                async with asyncio.timeout(5):
                    owner = await client.fetch_user(config.owner_id)
                    await owner.send("The local model for the Raye Linux Discord assistant is unavailable.",
                                     allowed_mentions=no_mentions)
            except (discord.HTTPException, TimeoutError):
                LOG.warning("Discord owner DM failed")
            else:
                outage_notified = True

        def worth_posting(answer, message, place, mentioned):
            if answer.kind == "silent":
                return False
            if answer.kind != "offtopic":
                return True
            return (mentioned or place.help) and seldom.allows(
                (message.channel.id, message.author.id), datetime.now(timezone.utc))

        async def show_typing(channel):
            try:
                await channel.typing()
            except discord.HTTPException:
                LOG.warning("Typing sign not shown")

        async def respond(message, burst, place, key):
            mentioned = any(is_mentioned(m) for m in burst)
            question = ai.clean("\n".join(filter(None, (ai.clean(m.content) for m in burst))))
            parent = None
            for m in burst:
                parent = await reply_parent(m) or parent
            to_bot = parent is not None and parent.author.id == client.user.id
            replied = reply_context(parent, client.user.id) if parent is not None else ""
            sources = [a for m in burst for a in m.attachments] + (list(parent.attachments) if parent is not None else [])
            seeable = [a for a in sources if media.kind(a)]
            if not question:
                if not replied.strip() and not seeable and not (place.help and place.thread):
                    await reply_with_embed(message, discord.Embed, no_mentions, ai.ASK_WHAT)
                    return
                question = ai.IMAGE_ONLY if seeable else ai.REPLY_ONLY if replied.strip() else ai.THREAD_ONLY

            said = await conversation(message, parent, place, key)
            if talk.nothing_to_answer(question) and not seeable and not said.asked:
                return
            if place.thread and (said.handed or said.human) and not mentioned and not to_bot:
                return
            if said.tried and talk.still_broken(question):
                answer = ai.handover(question)
            else:
                images = await media.collect(sources, fetch_attachment) if seeable else []
                async with message.channel.typing():
                    answer = await assistant.answer(
                        question, said.lines, images=images, replied="" if to_bot else replied,
                        team=place.team, topic=str(message.channel.name) if place.thread else "",
                        tried=said.tried, mentioned=mentioned)
                await report_outage(answer)
                if mentioned and answer.kind == "silent":
                    answer = ai.Answer(ai.ASK_WHAT, "answer")
                if seeable and not images and answer.kind in ("answer", "human"):
                    answer = ai.Answer(ai.NO_IMAGE + "\n\n" + answer, answer.kind)
                if place.thread and answer.kind == "answer" and said.tried and talk.repeats(answer, said.answers):
                    answer = ai.handover(question)
            if answer.kind == "human" and said.handed:
                answer = ai.Answer(ai.ALREADY, "offtopic")
            if token in answer:
                answer = ai.Answer(ai.REFUSAL, "offtopic")
            if not worth_posting(answer, message, place, mentioned):
                return
            handed = answer.kind == "human"
            ping = None
            if handed and place.help and config.helper_role:
                ping = (config.helper_role, discord.AllowedMentions(
                    everyone=False, users=False, replied_user=False, roles=[discord.Object(config.helper_role)]))
            await reply_with_embed(message, discord.Embed, no_mentions, answer, handed, ping)
            LOG.info("Replied %.1f s after the message", (datetime.now(timezone.utc) - message.created_at).total_seconds())
            if answer.kind in ("answer", "human"):
                conversations[key] = (datetime.now(timezone.utc), said.said(question, ai.clean(answer), handed))
                conversations.move_to_end(key)
                if len(conversations) > MAX_CONVERSATIONS:
                    conversations.popitem(last=False)

        @client.event
        async def on_raw_message_edit(payload):
            data = payload.data or {}
            # a real edit (not a link preview arriving) that adds a link to check
            if (links is None or payload.guild_id != ai.GUILD_ID or not data.get("edited_timestamp")
                    or (data.get("author") or {}).get("bot")
                    or not link_scan.find_links(data.get("content") or "")):
                return
            channel = client.get_channel(payload.channel_id)
            if channel is None:
                return
            try:
                watch_links(await channel.fetch_message(payload.message_id))
            except (discord.HTTPException, AttributeError):
                LOG.warning("Edited message not fetched for the link check")

        # The Trust Score board's buttons: the grants worker posts the board with
        # this application's token, so its clicks come here. Every answer is
        # ephemeral: only the person who clicked sees it.
        def board_reply(data):
            embed = discord.Embed(title=data["title"], description=data["description"],
                                  colour=tb.COLOR)
            embed.set_footer(text=data["footer"])
            view = discord.ui.View(timeout=600)
            for b in data["buttons"]:
                view.add_item(discord.ui.Button(
                    custom_id=b["custom_id"], emoji=b["emoji"], label=b.get("label"),
                    disabled=b["disabled"],
                    style=discord.ButtonStyle.primary if b.get("label") else discord.ButtonStyle.secondary))
            return {"embed": embed, "view": view} if data["buttons"] else {"embed": embed}

        def search_box():
            # built when needed: nothing of discord.ui is touched at start
            class BoardSearch(discord.ui.Modal, title="Search the Trust Score"):
                query = discord.ui.TextInput(label="Name (or part of it)", min_length=1, max_length=40)

                async def on_submit(self, interaction):
                    board = tb.load()
                    if board is None:
                        await interaction.response.send_message(
                            "The Trust Score board is not available right now.", ephemeral=True)
                        return
                    await interaction.response.send_message(
                        ephemeral=True, **board_reply(tb.search(board, self.query.value)))
            return BoardSearch()

        async def member_view(payload, wait=8):
            """The view of /tasks or /trust from the site, or None when it is not reachable."""
            if not member_token:
                return None
            try:
                async with session.post(
                        MEMBER_URL, json=payload, allow_redirects=False,
                        headers={"Authorization": "Bearer " + member_token},
                        timeout=aiohttp.ClientTimeout(total=wait)) as response:
                    if response.status != 200:
                        return None
                    return (await response.json()).get("view")
            except (aiohttp.ClientError, asyncio.TimeoutError, ValueError):
                return None

        def member_reply(view):
            """One ephemeral embed in Raye's purple, with its buttons."""
            if view is None:
                view = {"title": "Raye Team", "description": MEMBER_DOWN, "footer": "Try again in a minute",
                        "buttons": []}
            embed = discord.Embed(title=view["title"], description=view["description"][:4000],
                                  colour=MEMBER_COLOR)
            embed.set_footer(text=view["footer"])
            ui = discord.ui.View(timeout=None)
            if view.get("select"):
                sel = view["select"]
                ui.add_item(discord.ui.Select(
                    custom_id=sel["custom_id"], placeholder=sel["placeholder"],
                    options=[discord.SelectOption(label=o["label"], value=o["value"],
                                                  description=o["description"]) for o in sel["options"]]))
            for b in view["buttons"]:
                if b.get("url"):
                    ui.add_item(discord.ui.Button(label=b["label"], url=b["url"]))
                else:
                    ui.add_item(discord.ui.Button(
                        custom_id=b["custom_id"], label=b["label"], disabled=b["disabled"],
                        style=MEMBER_STYLES[b["style"]]))
            return {"embed": embed, "view": ui} if (view["buttons"] or view.get("select")) else {"embed": embed}

        async def member_command(interaction, payload):
            await interaction.response.defer(ephemeral=True)
            payload["discord_id"] = str(interaction.user.id)
            await interaction.followup.send(ephemeral=True, **member_reply(await member_view(payload)))

        tree = discord.app_commands.CommandTree(client)
        where = discord.app_commands.allowed_contexts(guilds=True, dms=True, private_channels=True)
        install = discord.app_commands.allowed_installs(guilds=True, users=False)

        @tree.command(name="tasks", description="Your tasks: offered, taken and done recently")
        @where
        @install
        async def tasks_command(interaction):
            await member_command(interaction, {"action": "tasks"})

        @tree.command(name="trust", description="Your Trust Score and its history")
        @where
        @install
        async def trust_command(interaction):
            await member_command(interaction, {"action": "trust", "page": 0})

        @tree.command(name="proofs", description="Proofs waiting for a decision (Raye Team staff)")
        @where
        @install
        async def proofs_command(interaction):
            await member_command(interaction, {"action": "proofs"})

        class ProofModal(discord.ui.Modal, title="Send your proof"):
            link = discord.ui.TextInput(label="Link to your work", max_length=300)
            text = discord.ui.TextInput(label="What did you do?", style=discord.TextStyle.paragraph,
                                        min_length=10, max_length=1000)

            def __init__(self, task):
                super().__init__()
                self.task = task

            async def on_submit(self, interaction):
                await interaction.response.defer()
                view = await member_view({"action": "proof", "discord_id": str(interaction.user.id),
                                          "task": self.task, "link": self.link.value,
                                          "text": self.text.value}, wait=100)
                await interaction.edit_original_response(**member_reply(view))

        synced = False

        async def member_button(interaction, custom_id):
            parts = custom_id.split(":")
            payload = {"discord_id": str(interaction.user.id)}
            values = (interaction.data or {}).get("values") or []
            kind, verb = parts[0], parts[1] if len(parts) > 1 else ""
            arg = parts[2] if len(parts) > 2 else ""
            if kind == "mytasks" and verb == "pick" and values:
                payload.update(action="pick", value=values[0])
            elif kind == "mytasks" and verb == "page":
                payload.update(action="tasks", page=arg)
            elif kind == "mytasks" and verb in ("accept", "decline"):
                payload.update(action=verb, offer=arg)
            elif kind == "mytasks" and verb == "proof" and arg.isdigit():
                await interaction.response.send_modal(ProofModal(int(arg)))
                return
            elif kind == "mytrust" and verb == "p":
                payload.update(action="trust", page=arg)
            elif kind == "mystaff" and verb == "pick" and values:
                payload.update(action="proof_pick", value=values[0])
            elif kind == "mystaff" and verb == "page":
                payload.update(action="proofs", page=arg)
            elif kind == "mystaff" and verb in ("approve", "reject"):
                payload.update(action=verb, proof=arg)
            else:
                return
            await interaction.response.defer()
            await interaction.edit_original_response(**member_reply(await member_view(payload)))

        @client.event
        async def on_interaction(interaction):
            if interaction.type != discord.InteractionType.component:
                return
            custom_id = (interaction.data or {}).get("custom_id", "")
            if custom_id.startswith(("mytasks:", "mytrust:", "mystaff:")):
                try:
                    await member_button(interaction, custom_id)
                except discord.HTTPException:
                    LOG.warning("Member button not answered")
                return
            if not custom_id.startswith("trustboard:"):
                return
            try:
                board = tb.load()
                if board is None or interaction.guild_id != RAYE_GUILD:
                    await interaction.response.send_message(
                        "The Trust Score board is not available right now.", ephemeral=True)
                    return
                if custom_id == "trustboard:search":
                    await interaction.response.send_modal(search_box())
                    return
                answer = board_reply(tb.page(board, tb.page_of(custom_id) or 0))
                if interaction.message is not None and interaction.message.flags.ephemeral:
                    await interaction.response.edit_message(**answer)
                else:
                    await interaction.response.send_message(ephemeral=True, **answer)
            except discord.HTTPException:
                LOG.warning("Trust Score board button not answered")

        async with client:
            await client.start(token)


def main():
    logging.basicConfig(level=logging.INFO)
    try:
        asyncio.run(run())
    except KeyboardInterrupt:
        pass
    except Exception:
        LOG.error("Discord assistant stopped. Check its settings, dependencies and credentials.")
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
