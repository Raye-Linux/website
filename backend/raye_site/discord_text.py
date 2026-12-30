"""Long texts for Discord: cut between lines, sentences or words, never inside one."""

import re

LIMIT = 2000


def _cut(text, limit):
    """Where to end the first part of `text`: the end of a line, else of a sentence, else of a word."""
    head = text[:limit + 1]
    line = head.rfind("\n")
    if line > limit // 2:
        return line
    ends = [m.end() for m in re.finditer(r"[.!?…]+[)\"'`»]*(?=\s)", head)]
    if ends and ends[-1] > limit // 3 and ends[-1] <= limit:
        return ends[-1]
    word = max(head.rfind(" "), line)
    return word if word > 0 else limit


def whole(text, limit):
    """`text`, or as many whole sentences (else words, with …) of it as fit in `limit`."""
    text = str(text or "").strip()
    if len(text) <= limit:
        return text
    part = text[:_cut(text, limit - 2)].rstrip()
    return part if part[-1:] in ".!?…" else part + " …"


def split(text, limit=LIMIT):
    """`text` as messages of at most `limit` characters, nothing left out."""
    text = str(text or "").strip()
    parts = []
    while len(text) > limit:
        at = _cut(text, limit)
        parts.append(text[:at].rstrip())
        text = text[at:].lstrip()
    return parts + [text] if text else parts
