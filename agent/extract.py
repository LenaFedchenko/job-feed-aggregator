"""Summary, requirements and apply contact extracted from posting text. Rule-based, no ML."""

from __future__ import annotations

import re

BULLET = re.compile(r"^[\s\-–—•·*▪◦●✓✔️☑️🔹🔸➤►→>+]+")

# "Requirements" section headings in English, Ukrainian and Russian
REQ_HEAD = re.compile(
    r"requirements?|qualifications?|what (?:we|you)(?:'re| are)? (?:expect|need|looking for|bring)\w*"
    r"|what we expect|we expect|you have|you'?ll need|must[- ]haves?|required (?:skills|experience)|key skills|hard skills"
    r"|your (?:skills|profile|experience|background)|about you|who you are|skills"
    r"|вимоги|наші очікування|що ми очікуємо|ми очікуємо|ми чекаємо|що потрібно|необхідні навички|необхідний досвід"
    r"|твій досвід|ваш досвід|від тебе|від вас|що ми цінуємо|кого ми шукаємо"
    r"|требования|мы ожидаем|что мы ждем|что мы ждём|необходимые навыки|необходимый опыт|ожидания|от тебя|от вас",
    re.I,
)
# Headings that end the requirements section
STOP_HEAD = re.compile(
    r"responsibilit|duties|what you(?:'ll| will) do|your tasks|tasks|nice[- ]to[- ]have|will be a plus|would be a plus"
    r"|is a plus|bonus|we offer|what we offer|benefits|perks|why (?:us|join)|about (?:us|the company|the project)"
    r"|how to apply|interview|hiring process|compensation|salary|conditions"
    r"|обов.?язки|задачі|буде плюсом|буде перевагою|бонусом|ми пропонуємо|що ми пропонуємо|умови|про нас|про компанію|про проєкт|про проект"
    r"|обязанности|задачи|будет плюсом|мы предлагаем|что мы предлагаем|условия|о нас|о компании|о проекте",
    re.I,
)
EXPERIENCE_LINE = re.compile(r"experience|досвід|опыт|knowledge|знання|знание|understanding|розуміння|понимание|english|англ", re.I)


def _lines(text: str) -> list[str]:
    return [l.strip() for l in text.splitlines() if l.strip()]


def _is_heading(line: str, pattern: re.Pattern) -> bool:
    """A short line that looks like a section heading ("Requirements:", "🔥 Вимоги")."""
    clean = BULLET.sub("", line).strip(" :.!🔥💡📌✅👉*#")
    return len(clean) <= 60 and bool(pattern.search(clean)) and (
        line.rstrip().endswith(":") or len(clean.split()) <= 6
    )


LEADING_HEAD = re.compile(
    r"^(?:обов.?язкові вимоги|вимоги|requirements|required|must have|требования|обязательные требования)\s*[:\-–]?\s+(?=[A-ZА-ЯІЇЄҐ])"
)


def _clean(line: str, limit: int = 170) -> str:
    line = BULLET.sub("", line).strip().rstrip(";,")
    line = LEADING_HEAD.sub("", line, count=1)
    return line if len(line) <= limit else line[: limit - 1].rstrip() + "…"


def requirements(text: str, max_items: int = 6) -> list[str]:
    lines = _lines(text)
    for i, line in enumerate(lines):
        if not _is_heading(line, REQ_HEAD):
            continue
        out = []
        for nxt in lines[i + 1 :]:
            if _is_heading(nxt, STOP_HEAD):
                break
            if _is_heading(nxt, REQ_HEAD):  # sub-heading inside requirements
                continue
            if len(nxt) > 3:
                out.append(_clean(nxt))
            if len(out) >= max_items:
                break
        if out:
            return out
    # No heading found: fall back to lines about experience/knowledge (except the intro, it goes to summary)
    intro = summary(text)
    return [
        _clean(l) for l in lines
        if EXPERIENCE_LINE.search(l) and 15 < len(l) < 300 and BULLET.sub("", l)[:60] not in intro
    ][:4]


def summary(text: str, limit: int = 260) -> str:
    """First meaningful sentences, before lists and sections begin."""
    parts = []
    for line in _lines(text):
        if _is_heading(line, REQ_HEAD) or _is_heading(line, STOP_HEAD):
            if parts:
                break
            continue
        if BULLET.match(line) and parts:
            break
        if len(line) < 25:  # emoji headings, "Hi!", titles
            continue
        parts.append(BULLET.sub("", line))
        if sum(map(len, parts)) >= limit:
            break
    s = re.sub(r"\s+", " ", " ".join(parts)).strip()
    if len(s) > limit:
        cut = s[:limit]
        end = max(cut.rfind(". "), cut.rfind("! "))
        s = cut[: end + 1] if end > limit * 0.5 else cut.rstrip() + "…"
    return s


CONTACT = re.compile(
    r"(?P<email>[\w.+-]+@[\w-]+\.[\w.-]+)|(?P<tg>(?<![\w@])@[A-Za-z][\w]{4,31})|(?P<url>https?://[^\s)>\]]+)"
)


def contact(text: str, own_channel: str = "") -> str:
    """For Telegram posts: where to apply (email, @recruiter or a form link)."""
    for m in CONTACT.finditer(text):
        if m.group("email"):
            return f"mailto:{m.group('email')}"
        if m.group("tg") and m.group("tg")[1:].lower() != own_channel.lower():
            return f"https://t.me/{m.group('tg')[1:]}"
        if m.group("url") and "t.me/" + own_channel.lower() not in m.group("url").lower():
            return m.group("url").rstrip(".,;")
    return ""
