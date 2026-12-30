"""When the Discord assistant speaks, stays silent, or leaves it to a person.

No network and no discord.py here: the gateway asks, these functions decide."""
import asyncio
import re
from collections import OrderedDict
from dataclasses import dataclass, field
from datetime import timedelta

QUIET = 3.0             # seconds without a new message before the answer starts
DIRECT = 1.5            # a question that mentions the assistant is answered after this
TYPING = 9.0            # Discord repeats "is typing" about every 8 seconds
MAX_WAIT = 15.0         # somebody who keeps typing is answered anyway
HUMAN_ACTIVE = timedelta(hours=24)
OFFTOPIC_EVERY = timedelta(minutes=15)
MAX_WAITING = 8
SAME = 0.6              # an answer with this share of words already said brings nothing new

REACTION = re.compile(r"<a?:\w+:\d+>|https?://(?:[\w-]+\.)*(?:klipy|tenor|giphy)\.com/\S*", re.IGNORECASE)
CLOSING = re.compile(
    r"^(?:(?:ok(?:ay)?|oh|yes|yeah|yay|nice|cool|great|perfect|super|parfait|génial|wow|never ?mind|nvm|no worries"
    r"|(?:many )?thanks?|thank you|thx|ty(?:sm)?|merci|(?:i |i've |we )?(?:sorted|solved|fixed|got) (?:it|this)"
    r"|i did it|it works|it('?s| is) (?:fixed|solved|working)|works now|all good|problem solved|résolu|ça marche"
    r"|c'est (?:bon|réglé|résolu)|my ?self|now|so much|a lot|very much|beaucoup|all|bro|man|everyone|guys|again|for (?:the|your) help"
    r"|lol|lmao|haha+)[\s,.!:)]*)+$", re.IGNORECASE)
STILL = re.compile(
    r"\b(?:still (?:not|no|does|doesn|the same|broken|happen|freez|crash|stuck|won)|(?:it|that|this) (?:did|does)(?:n'?t| not) (?:work|help|fix)"
    r"|did(?:n'?t| not) (?:work|help|fix)|(?:it|that|this)(?:'s| is)? not working|no luck|same (?:problem|issue|error|result)"
    r"|tried (?:that|it|this|everything|all)|toujours (?:pas|le même|la même|pareil)"
    r"|(?:ça|cela) (?:ne )?(?:marche|fonctionne|change) (?:toujours )?(?:pas|rien)"
    r"|même (?:problème|erreur)|déjà (?:essayé|fait|testé))", re.IGNORECASE)
ASKS = re.compile(r"\?|\b(?:tell (?:me|us)|post|send|dites|indiquez|envoyez|donnez)\b", re.IGNORECASE)
ME_TOO = re.compile(r"\b(?:me too|same|also|moi aussi|pareil)\b", re.IGNORECASE)
WE_PUNISH = re.compile(
    r"\b(?:i|i'll|i'm|i've|we|we'll)(?: will| have| am| going to| just| now)* "
    r"(?:warn|ban|mut|kick|time (?:you|them|him|her) out|timing)\w*\b", re.IGNORECASE)
PUNISHED = re.compile(
    r"\b(?:you|he|she|they|user|member)(?:'ve been|'re| have been| has been| are| is| will be|'ll be)(?: now| being)* "
    r"(?:warned|banned|muted|kicked|timed out)\b"
    r"|\b(?:tu es|vous êtes|il est|elle est)(?: maintenant)? (?:averti|banni|expulsé|exclu)", re.IGNORECASE)
# "if you are timed out, sign in again" is help; "if you continue you will be banned" is a threat
ABOUT_THE_PC = re.compile(r"\b(?:if|whether|when|unless|si|game|anti-cheat|sound|volume|output|microphone|mic|login)\b", re.IGNORECASE)
THREAT = re.compile(r"\bif you (?:continue|keep|do (?:it|that|this)|don't stop)\b", re.IGNORECASE)


def nothing_to_answer(text):
    """Thanks, "sorted it", a lone GIF, an emoji or a letter: nobody asked anything."""
    text = REACTION.sub(" ", text).strip()
    if "?" in text:
        return False
    return len(re.sub(r"[\W_]", "", text)) < 2 or bool(CLOSING.match(text))


def still_broken(text):
    return bool(STILL.search(text))


def tells_sanction(text):
    return any(WE_PUNISH.search(part) or PUNISHED.search(part) and (THREAT.search(part) or not ABOUT_THE_PC.search(part))
               for part in re.split(r"(?<=[.!?])\s+|\n", text))


def proposes(answer):
    """Something to do, not only a question back."""
    return any(len(part.split()) > 3 and not ASKS.search(part)
               for part in re.split(r"(?<=[.!?])\s+|\n", answer))


def _words(text):
    return {w for w in re.findall(r"\w+", text.casefold()) if len(w) > 3}


def repeats(answer, earlier):
    new = _words(answer)
    return len(new) > 5 and any(len(new & old) >= SAME * len(new) for old in map(_words, earlier))


@dataclass
class Talk:
    """What was said so far with one person (a channel) or about one problem (a thread)."""
    lines: list = field(default_factory=list)       # "member: ...", "assistant: ...", "other person: ..."
    answers: list = field(default_factory=list)     # the assistant's own texts
    handed: bool = False                            # left to a person already
    human: bool = False                             # a person is helping here

    @property
    def tried(self):
        return sum(map(proposes, self.answers))

    @property
    def asked(self):
        """The last answer asked something: even "yes" or "3.0" is a reply to it."""
        return bool(self.answers and ASKS.search(self.answers[-1]))

    def said(self, question, answer, handed):
        return Talk((self.lines + ["member: " + question, "assistant: " + answer])[-8:],
                    (self.answers + [answer])[-4:], self.handed or handed, self.human)


async def thread_talk(message, bot_id, read, is_handover, is_service, limit=30):
    """The whole help thread: its first message, the assistant's answers, the people who joined."""
    owner = getattr(message.channel, "owner_id", None) or message.author.id
    items = [m async for m in message.channel.history(limit=limit, before=message)]
    if len(items) == limit:     # a long thread: its first message says what the problem is
        items += [m async for m in message.channel.history(limit=1, oldest_first=True)]
    talk = Talk()
    for m in reversed(items):
        text = read(m, bot_id).strip()
        if m.author.id == bot_id:
            if text and not is_service(text):
                talk.lines.append("assistant: " + text)
                talk.answers.append(text)
                talk.handed = talk.handed or is_handover(text)
            continue
        person = not getattr(m.author, "bot", False) and not m.webhook_id
        if person and m.author.id not in (owner, message.author.id) \
                and message.created_at - m.created_at < HUMAN_ACTIVE \
                and len(text.split()) > 1 and not ME_TOO.search(text):
            talk.human = True
        if text:
            talk.lines.append(("member: " if m.author.id in (owner, message.author.id) else "other person: ") + text)
    if len(talk.lines) > 10:
        talk.lines = talk.lines[:1] + talk.lines[-9:]
    return talk


class Drafts:
    """Several messages in a row are one question: the last one is answered, for all."""

    def __init__(self):
        self.open, self.typing, self.direct = {}, {}, {}

    def typed(self, key, now):
        if key in self.open:
            self.typing[key] = now

    async def finished(self, key, message, direct=False):
        """Every message of the burst, or None when another one answers for this one.

        A direct question is answered after a short fixed time, whatever the person writes next."""
        clock = asyncio.get_running_loop().time
        draft = self.open.setdefault(key, [])
        draft.append(message)
        if self.direct.get(key) is draft:
            return None
        if direct:
            self.direct[key] = draft
            await asyncio.sleep(DIRECT)
            for waiting in (self.open, self.typing, self.direct):
                waiting.pop(key, None)
            return draft
        self.typing.pop(key, None)      # the message is there: that typing is over
        start = clock()
        while QUIET:
            await asyncio.sleep(QUIET)
            if draft[-1] is not message or self.open.get(key) is not draft:
                return None
            if clock() - self.typing.get(key, -TYPING) >= TYPING or clock() - start >= MAX_WAIT:
                break
        self.open.pop(key, None)
        self.typing.pop(key, None)
        return draft


class Queue:
    """One answer at a time for a person, one more may wait, the rest is dropped."""

    def __init__(self):
        self.waiting, self.locks = {}, {}

    def full(self):
        return sum(self.waiting.values()) >= MAX_WAITING

    def admit(self, member):
        if self.waiting.get(member, 0) >= 2:
            return False
        self.waiting[member] = self.waiting.get(member, 0) + 1
        self.locks.setdefault(member, asyncio.Lock())
        return True

    def leave(self, member):
        self.waiting[member] -= 1
        if not self.waiting[member]:
            del self.waiting[member], self.locks[member]


class Seldom:
    """One off-topic line per person and channel every fifteen minutes."""

    def __init__(self, size=512):
        self.last, self.size = OrderedDict(), size

    def allows(self, key, now):
        if key in self.last and now - self.last[key] < OFFTOPIC_EVERY:
            return False
        self.last[key] = now
        self.last.move_to_end(key)
        if len(self.last) > self.size:
            self.last.popitem(last=False)
        return True
