import asyncio
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from test_discord_gateway import BOT_MENTION, attachment, discord_runtime, message, reply_to, typing_sign  # noqa: F401

from raye_site import discord_ai as ai
from raye_site import discord_gateway as gateway
from raye_site import discord_talk as talk
from raye_site.config import DiscordAIConfig

HELP_FORUM = 1570839286687727711
TEAM_CHAT = 1570839269507866664


@pytest.mark.parametrize("text", [
    "Sorted it Ty", "I DID IT", "thanks", "Thank you so much!", "merci beaucoup", "ok thanks bro", "a", "😭✌️",
    "https://klipy.com/gifs/howl-wolf-1", "I fixed it my self", "yay", "c'est réglé merci"])
def test_messages_that_ask_nothing(text):
    assert talk.nothing_to_answer(text)


@pytest.mark.parametrize("text", [
    "it freezes", "thanks, but how do I update?", "no new update", "Quadra or sober", "it works?", "yo",
    "ok but now the sound is gone", "i just installed raye", "L340 - 81LY", "3.0", "4070", "0x80004005",
    "https://pastebin.com/abcd"])
def test_messages_that_need_an_answer(text):
    assert not talk.nothing_to_answer(text)


def test_a_fix_that_did_not_work_is_recognised():
    for text in ("still not working", "it doesn't work", "same error", "I already tried that", "ça marche pas",
                 "toujours le même problème", "that didn't help"):
        assert talk.still_broken(text), text
    for text in ("how do I change the cursor", "it freezes", "my wifi is slow", "Can I still get updates on Beta?",
                 "Is Proton the same thing as Wine?", "Is there no difference between Stable and Beta?",
                 "I didn't change anything and wifi died", "I already tried Fedora, is Raye good?", "my wifi is not working"):
        assert not talk.still_broken(text), text


def test_the_assistant_never_announces_a_sanction():
    for text in ("You have been warned.", "I will ban you if you continue", "This user is now muted",
                 "I'm going to warn them", "Tu es averti", "If you continue you will be banned."):
        assert talk.tells_sanction(text), text
    for text in ("Your microphone is muted in the sound settings.", "I can't ban anyone.",
                 "Setup warns you when the processor is old.",
                 "Check whether you have muted the output in the volume mixer.", "If you are timed out, sign in again.",
                 "If you've been banned by the game's anti-cheat, contact the game's support.",
                 "If it crashes you will be kicked back to the login screen."):
        assert not talk.tells_sanction(text), text


def test_the_same_answer_twice_is_noticed():
    first = "Open Settings, then Raye Update, and check for updates. Restart the computer when it asks."
    assert talk.repeats("Please open Settings and Raye Update, check for updates, then restart the computer.", [first])
    assert not talk.repeats("Which graphics card does your laptop have, and which Raye version?", [first])


def test_only_answers_that_proposed_something_count_as_tries():
    said = talk.Talk().said("it freezes", "Which PC is it?", False)
    assert said.tried == 0
    assert said.said("a Dell", "Install the updates, then restart.", False).tried == 1


def test_service_lines_are_not_tries_and_a_step_with_a_question_is():
    assert talk.proposes("Install the updates, then restart. Which PC is it?")
    assert not talk.proposes("Which PC is it? Tell me the version too.")
    assert ai.is_service(ai.UNAVAILABLE)


def answers(runtime, *texts):
    runtime.response.json.side_effect = [{"done": True, "message": {"content": t}} for t in texts]


def run(runtime, *messages, together=False):
    async def start(token):
        if together:
            await asyncio.gather(*(runtime.client.on_message(m) for m in messages))
            return
        for m in messages:
            await runtime.client.on_message(m)
    runtime.client.start = start
    asyncio.run(gateway.run())


def shown(m):
    return m.reply.await_args.kwargs["embed"].description if m.reply.await_count else None


def help_thread(runtime, *history, name="Freezes when I open an app", owner=42):
    """history: (author id, text) from the oldest; 99 is the assistant."""
    now = datetime.now(timezone.utc)
    items = [SimpleNamespace(
        author=SimpleNamespace(id=who, bot=who == 99), webhook_id=None, content="" if who == 99 else text,
        embeds=[SimpleNamespace(description=text)] if who == 99 else [], attachments=[],
        created_at=now - timedelta(minutes=len(history) - i)) for i, (who, text) in enumerate(history)]

    async def read(**kwargs):
        for item in reversed(items):
            yield item
    return runtime.thread(id=77, parent_id=HELP_FORUM, owner_id=owner, name=name, is_private=lambda: False,
                          permissions_for=lambda _: SimpleNamespace(view_channel=True), history=read,
                          typing=typing_sign())


def channel(number, public=True):
    return SimpleNamespace(id=number, permissions_for=lambda _: SimpleNamespace(view_channel=public))


def test_several_messages_in_a_row_get_one_answer(discord_runtime, monkeypatch):
    monkeypatch.setattr(talk, "QUIET", 0.02)
    monkeypatch.setattr(talk, "TYPING", 0.0)
    burst = [message(content=t) for t in ("it freezes", "i just installed raye", "on a Dell laptop")]
    run(discord_runtime, *burst, together=True)
    assert [m.reply.await_count for m in burst] == [0, 0, 1]
    sent = discord_runtime.session.post.call_args.kwargs["json"]["messages"][1]["content"]
    assert "it freezes" in sent and "i just installed raye" in sent and "on a Dell laptop" in sent


def test_the_answer_waits_while_the_person_is_typing(discord_runtime, monkeypatch):
    monkeypatch.setattr(talk, "QUIET", 0.02)
    monkeypatch.setattr(talk, "TYPING", 0.15)
    first, second = message(content="my screen is black"), message(content="after an update")

    async def start(token):
        one = asyncio.create_task(discord_runtime.client.on_message(first))
        await asyncio.sleep(0.01)
        await discord_runtime.client.on_typing(first.channel, first.author, None)
        await asyncio.sleep(0.08)
        discord_runtime.session.post.assert_not_called()
        await asyncio.gather(one, discord_runtime.client.on_message(second))
    discord_runtime.client.start = start
    asyncio.run(gateway.run())
    assert shown(first) is None and shown(second)


def test_a_mention_is_answered_soon_whatever_the_person_writes_next(discord_runtime, monkeypatch):
    monkeypatch.setattr(talk, "QUIET", 0.2)
    monkeypatch.setattr(talk, "DIRECT", 0.05)
    room = channel(5)
    asked = message(content=BOT_MENTION + " how do I update?", channel=room)
    chat = [message(content=t, channel=room) for t in ("???", "that's the bot bro")]

    async def start(token):
        tasks = [asyncio.create_task(discord_runtime.client.on_message(asked))]
        await asyncio.sleep(0.02)
        await discord_runtime.client.on_typing(room, asked.author, None)
        tasks.append(asyncio.create_task(discord_runtime.client.on_message(chat[0])))
        await asyncio.sleep(0.08)
        assert shown(asked)
        room.typing.assert_called()
        await discord_runtime.client.on_message(chat[1])
        await asyncio.gather(*tasks)
    discord_runtime.client.start = start
    asyncio.run(gateway.run())
    assert [m.reply.await_count for m in chat] == [0, 0]
    assert discord_runtime.session.post.call_count == 1


def test_a_lone_mention_waits_for_the_question_that_follows(discord_runtime, monkeypatch):
    monkeypatch.setattr(talk, "QUIET", 0.02)
    monkeypatch.setattr(talk, "TYPING", 0.0)
    room = channel(5)
    pair = [message(content=t, channel=room) for t in (BOT_MENTION, "how do I update?")]
    run(discord_runtime, *pair, together=True)
    assert shown(pair[0]) is None and shown(pair[1]) not in (None, ai.ASK_WHAT)


def test_a_mention_takes_over_a_question_already_waiting(discord_runtime, monkeypatch):
    monkeypatch.setattr(talk, "QUIET", 0.05)
    monkeypatch.setattr(talk, "TYPING", 0.0)
    pair = [message(content=t) for t in ("my screen is black", BOT_MENTION + " after an update")]
    run(discord_runtime, *pair, together=True)
    assert shown(pair[0]) is None and shown(pair[1])
    sent = discord_runtime.session.post.call_args.kwargs["json"]["messages"][1]["content"]
    assert "my screen is black" in sent and "after an update" in sent


def test_claude_fallback_answers_several_people_at_once(discord_runtime, tmp_path):
    (tmp_path / "credentials" / "anthropic-api-key").write_text("sk-test")
    busy = most = 0

    async def fake_post(url, **kwargs):
        nonlocal busy, most
        if "api.anthropic.com" not in url:
            raise TimeoutError("ollama down")
        busy += 1
        most = max(most, busy)
        await asyncio.sleep(0.02)
        busy -= 1
        return {"stop_reason": "end_turn", "content": [{"type": "text", "text": "[answer] Yes."}]}

    def post(url, **kwargs):
        ctx = MagicMock()
        resp = ctx.__aenter__.return_value
        resp.status = 200
        async def _json():
            return await fake_post(url, **kwargs)
        resp.json = _json
        return ctx

    discord_runtime.session.post.side_effect = post
    run(discord_runtime, *[message(n) for n in range(1, 4)], together=True)
    assert most == 3


def test_direct_mention_is_never_dropped_silently(discord_runtime):
    answers(discord_runtime, "[silent]")
    ping = message(content=BOT_MENTION + " test")
    run(discord_runtime, ping)
    sent = discord_runtime.session.post.call_args.kwargs["json"]["messages"][1]["content"]
    assert '"mentioned": true' in sent
    assert shown(ping) == ai.ASK_WHAT


def test_silent_for_thanks_and_when_the_model_says_so(discord_runtime):
    answers(discord_runtime, "[silent]")
    thanks, remark = message(content="Sorted it Ty"), message(content="this one is just a remark")
    run(discord_runtime, thanks, remark)
    assert discord_runtime.session.post.call_count == 1
    assert shown(thanks) is None and shown(remark) is None


def test_people_talking_to_each_other_are_left_alone(discord_runtime):
    between = reply_to(discord_runtime, "after effects?", content="Have you tried artcraft?")
    in_thread = message(43, channel=help_thread(discord_runtime, (42, "it freezes")), content="same here")
    run(discord_runtime, between, in_thread)
    discord_runtime.session.post.assert_not_called()


def test_staff_channel_gets_no_joke_answers(discord_runtime):
    answers(discord_runtime, "[offtopic] Ha, no idea.", "[offtopic] Hello!", "[offtopic] Hello again!")
    staff = channel(TEAM_CHAT, public=False)

    def joke(content):
        m = reply_to(discord_runtime, "Hello", content=content)
        m.channel, m.reference.channel_id, m.reference.resolved.author.id = staff, TEAM_CHAT, 99
        m.reference.resolved.reference, m.reference.resolved.type = None, "default"
        staff.typing = typing_sign()
        return m
    plain, joking = message(channel=staff, content="time to vote"), joke("lemme crack")
    hello, again = message(channel=staff, content=BOT_MENTION + " yo"), message(channel=staff, content=BOT_MENTION + " yo yo")
    run(discord_runtime, plain, joking, hello, again)
    assert [shown(m) for m in (plain, joking, hello, again)] == [None, None, "Hello!", None]


def test_the_thread_title_and_everything_said_reach_the_model(discord_runtime):
    thread = help_thread(discord_runtime, (42, "it freezes"), (99, "Which PC is it?"), name="Freezes with apps")
    run(discord_runtime, message(channel=thread, content="a Dell 5490"))
    sent = discord_runtime.session.post.call_args.kwargs["json"]["messages"][1]["content"]
    for part in ("Freezes with apps", "member: it freezes", "assistant: Which PC is it?", "a Dell 5490"):
        assert part in sent


def test_one_failed_try_goes_to_a_person_without_asking_the_model(discord_runtime):
    thread = help_thread(discord_runtime, (42, "it freezes"), (99, "Install the updates and restart."))
    question = message(channel=thread, content="still not working")
    run(discord_runtime, question)
    discord_runtime.session.post.assert_not_called()
    assert shown(question) == ai.HANDOVER
    assert ai.HANDED in question.reply.await_args.kwargs["embed"].footer["text"]
    assert "content" not in question.reply.await_args.kwargs      # no ping unless the settings name a role


def test_silent_once_the_team_has_it_or_a_person_is_helping(discord_runtime):
    handed = help_thread(discord_runtime, (42, "it freezes"), (99, "Over to them.\n" + ai.HANDED))
    helped = help_thread(discord_runtime, (42, "it freezes"), (43, "which gpu?"))
    run(discord_runtime, message(channel=handed, content="a Dell 5490"), message(channel=helped, content="an RTX 3060"))
    discord_runtime.session.post.assert_not_called()


def test_a_repeated_answer_becomes_a_handover(discord_runtime):
    fix = "Open Settings, then Raye Update, and check for updates. Restart the computer when it asks."
    answers(discord_runtime, "[answer] " + fix)
    question = message(channel=help_thread(discord_runtime, (42, "it freezes"), (99, fix)), content="random crashes too")
    run(discord_runtime, question)
    assert shown(question) == ai.HANDOVER


def test_short_replies_to_a_question_are_answered(discord_runtime):
    for text in ("3.0", "yes"):
        question = message(channel=help_thread(discord_runtime, (42, "it freezes"), (99, "Which version is it?")), content=text)
        run(discord_runtime, question)
        assert shown(question), text


def test_an_outage_line_is_not_a_failed_try(discord_runtime):
    thread = help_thread(discord_runtime, (42, "no sound"), (99, ai.UNAVAILABLE))
    question = message(channel=thread, content="it is still not working")
    run(discord_runtime, question)
    discord_runtime.session.post.assert_called_once()


def test_a_handover_with_a_ping_is_remembered():
    m = SimpleNamespace(author=SimpleNamespace(id=99), content="<@&555>", embeds=[SimpleNamespace(
        description="Over to them.", footer=SimpleNamespace(text="AI-generated. " + ai.HANDED))])
    assert gateway.is_handover(gateway.reply_context(m, 99))


def test_me_too_does_not_silence_the_thread(discord_runtime):
    thread = help_thread(discord_runtime, (42, "it freezes"), (43, "same here bro"))
    question = message(channel=thread, content="it happens in every app")
    run(discord_runtime, question)
    assert shown(question)


def test_a_mention_after_the_handover_gets_a_short_line_without_a_ping(discord_runtime):
    answers(discord_runtime, "[human] The team will look.")
    thread = help_thread(discord_runtime, (42, "it freezes"), (99, "Over to them.\n" + ai.HANDED))
    question = message(channel=thread, content=BOT_MENTION + " any news?")
    run(discord_runtime, question)
    assert shown(question) == ai.ALREADY and "content" not in question.reply.await_args.kwargs


def test_a_photo_alone_in_reply_to_the_assistant_is_looked_at(discord_runtime):
    photo = reply_to(discord_runtime, "Send a photo of it", content="")
    photo.channel = channel(25)
    photo.channel.typing = typing_sign()
    photo.reference.channel_id, photo.reference.resolved.author.id = 25, 99
    photo.reference.resolved.reference, photo.reference.resolved.type = None, "default"
    photo.attachments = [attachment()]
    run(discord_runtime, photo)
    assert shown(photo)


def test_the_helper_role_is_pinged_only_when_configured(discord_runtime, monkeypatch):
    import sys
    discord = sys.modules["discord"]
    monkeypatch.setattr(discord, "AllowedMentions", lambda **kw: kw or "none", raising=False)
    discord.AllowedMentions.none = lambda: "none"
    monkeypatch.setattr(discord, "Object", lambda number: number, raising=False)
    monkeypatch.setenv("RAYE_AI_HELPER_ROLE", "555")
    answers(discord_runtime, "[human] The team will look at it.")
    question = message(content="my account is locked")
    run(discord_runtime, question)
    sent = question.reply.await_args.kwargs
    assert sent["content"] == "<@&555>"
    assert sent["allowed_mentions"] == {"everyone": False, "users": False, "replied_user": False, "roles": [555]}
    assert DiscordAIConfig.from_env({}).helper_role == 0


def claude(runtime, tmp_path, data):
    """Simulate Ollama failing so gateway falls back to Claude Haiku returning `data`."""
    (tmp_path / "credentials" / "anthropic-api-key").write_text("sk-test")
    runtime.response.json.side_effect = [TimeoutError("ollama down"), data]


def test_local_ollama_runs_first_and_claude_haiku_is_fallback(discord_runtime, tmp_path):
    (tmp_path / "credentials" / "anthropic-api-key").write_text("sk-test")
    discord_runtime.response.json.side_effect = [{"done": True, "message": {"content": "[answer] Local OK."}}]
    question = message()
    run(discord_runtime, question)
    assert [c.args[0] for c in discord_runtime.session.post.call_args_list] == ["http://127.0.0.1:11434/api/chat"]
    assert shown(question) == "Local OK."


def test_claude_has_room_to_think_and_a_failure_says_why(discord_runtime, tmp_path, caplog):
    claude(discord_runtime, tmp_path, {"stop_reason": "max_tokens", "content": [{"type": "thinking", "thinking": ""}]})
    question = message()
    run(discord_runtime, question)
    urls = [c.args[0] for c in discord_runtime.session.post.call_args_list]
    assert urls == ["http://127.0.0.1:11434/api/chat", "https://api.anthropic.com/v1/messages"]
    payload = discord_runtime.session.post.call_args_list[1].kwargs["json"]
    assert payload["max_tokens"] >= 4096 and payload["output_config"] == {"effort": "low"}
    assert "stop_reason=max_tokens blocks=thinking" in caplog.text
    assert shown(question) == ai.UNAVAILABLE


def test_a_request_claude_declines_goes_to_a_person_not_to_the_local_model(discord_runtime, tmp_path):
    claude(discord_runtime, tmp_path, {"stop_reason": "refusal", "content": []})
    question = message()
    run(discord_runtime, question)
    assert discord_runtime.session.post.call_count == 2
    assert shown(question) == ai.HANDOVER


def test_spam_gets_no_busy_messages(discord_runtime):
    async def slow():
        await asyncio.sleep(0.02)
        return {"done": True, "message": {"content": "[answer] Yes."}}
    discord_runtime.response.json.side_effect = slow
    spam = [message(content=BOT_MENTION + f" question {i}?") for i in range(6)]
    run(discord_runtime, *spam, together=True)
    assert all(shown(m) != ai.BUSY for m in spam)
    assert sum(m.reply.await_count for m in spam) <= 2


def said(text):
    request = AsyncMock(return_value={"done": True, "message": {"content": text}})
    assistant = ai.Assistant(request, "m")
    return asyncio.run(assistant.answer("What can you do?", [])), request


def test_tags_become_the_kind_and_are_never_shown():
    for raw, kind, text in (("[answer] Yes.", "answer", "Yes."), ("[OFFTOPIC] Hi!", "offtopic", "Hi!"),
                            ("No tag.", "answer", "No tag."), ("[silent] nothing", "silent", ""),
                            ("[human]", "human", ai.HANDOVER), ("[answer] A [silent] b", "answer", "A b")):
        answer, _ = said(raw)
        assert (answer.kind, answer) == (kind, text)


def test_a_list_of_topics_is_no_longer_taken_for_a_leak():
    answer, _ = said("I can help with Raye installation, hardware and drivers, troubleshooting, games and Windows "
                     "program support, Proton, Raye Update, Store and the public roadmap.")
    assert answer != ai.REFUSAL


def test_the_support_channel_link_survives_other_mentions_do_not():
    answer, _ = said(f"Ask in <#{ai.SUPPORT}>, not <#123> or <@456>.")
    assert f"<#{ai.SUPPORT}>" in answer and "123" not in answer and "456" not in answer


def test_the_answer_does_not_talk_about_its_prompt():
    assert said("The facts I have only cover Steam.")[0] == "The guides I know only cover Steam."
    assert said("It is not in the Raye facts I have.")[0] == "It is not in the guides I know."


def test_a_sanction_in_the_answer_is_replaced():
    assert said("[answer] You have been warned for that.")[0] == ai.NO_MODERATION


def test_the_current_release_and_its_notes_are_always_there():
    from raye_site import support
    system = said("ok")[1].await_args.args[0]["messages"][0]["content"]
    assert support.cached_kb()["release"] in system and "What changed in" in system
    assert "Raye Community is an app" in system
    assert "ON DEV AND BETA NOW" not in system


def test_discord_facts_name_no_version_and_only_real_pages():
    import re
    facts = ai.discord_facts()
    assert not re.search(r"\b\d+\.\d+\b", facts)
    assert not re.search(r"\bwine\b", facts, re.IGNORECASE)
