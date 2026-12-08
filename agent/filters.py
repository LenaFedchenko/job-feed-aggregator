"""Rule-based job filters. Every check returns a rejection reason or None."""

from __future__ import annotations

import re
from functools import lru_cache

from .models import Job


@lru_cache(maxsize=None)
def _word_re(words: tuple[str, ...]) -> re.Pattern:
    """Whole words: "java" won't match "javascript", "go" won't match "google"."""
    alts = "|".join(re.escape(w.lower()) for w in sorted(words, key=len, reverse=True))
    return re.compile(rf"(?<!\w)(?:{alts})(?!\w)", re.I)


@lru_cache(maxsize=None)
def _stem_re(stems: tuple[str, ...]) -> re.Pattern:
    """Word prefix: "дніпр" matches both "Дніпро" and "Дніпрі" (Ukrainian cases)."""
    alts = "|".join(re.escape(w.lower()) for w in sorted(stems, key=len, reverse=True))
    return re.compile(rf"(?<!\w)(?:{alts})", re.I)


def has_word(text: str, words) -> bool:
    return bool(words) and bool(_word_re(tuple(words)).search(text))


def has_stem(text: str, stems) -> bool:
    return bool(stems) and bool(_stem_re(tuple(stems)).search(text))


# ---------- stack ----------

GENERIC = "frontend"  # generic words group; not enough on its own if the stack is only in the body


def title_tags(job: Job, cfg: dict) -> list[str]:
    return [name for name, words in cfg["stacks"].items() if has_word(job.title, words)]


def stack_tags(job: Job, cfg: dict) -> list[str]:
    tags = title_tags(job, cfg)
    if not tags:  # no stack in the title ("Software Engineer"), look at the body
        # ...but only for developer roles: "python" in an analyst posting means nothing
        head = job.title + ("\n" + job.text[:200] if job.kind == "telegram" else "")
        if not has_stem(head, cfg["filters"]["dev_roles"]):
            return []
        tags = [name for name, words in cfg["stacks"].items() if has_word(job.text, words)]
        if tags == [GENERIC]:
            return []  # "javascript" somewhere in a support role is not a frontend job
    return tags


def check_text_stopwords(job: Job, cfg: dict) -> str | None:
    if job.kind != "telegram":
        return None
    head = job.text[:600].lower()
    for phrase in cfg["filters"].get("exclude_text_telegram", []):
        if phrase.lower() in head:
            return f"not a job post ({phrase.strip()!r})"
    return None


def check_title(job: Job, cfg: dict) -> str | None:
    f = cfg["filters"]
    hay = f"{job.title}\n{job.company}"
    if m := _word_re(tuple(f.get("exclude_anywhere", []) or ["\0"])).search(hay):
        return f"stop word {m.group(0)!r}"
    if m := _word_re(tuple(f["exclude_title"])).search(job.title):
        return f"title has {m.group(0)!r}"
    # Another language in the title rejects only if none of our stacks is there:
    # "Junior+ (PHP or React)" stays, "PHP Developer" goes.
    if m := _word_re(tuple(f["exclude_title_tech"])).search(job.title):
        if not [t for t in title_tags(job, cfg) if t != GENERIC]:
            return f"title has {m.group(0)!r}"
    return None


def check_stack(job: Job, cfg: dict) -> str | None:
    tags = stack_tags(job, cfg)
    if not tags:
        return "stack mismatch"
    other = cfg["filters"]["other_frontend"]
    react = cfg["stacks"].get("react", [])
    if tags == ["frontend"]:
        # Generic frontend without React: reject if it is clearly Vue/Angular.
        if has_word(job.title, other) or (has_word(job.text, other) and not has_word(job.text, react)):
            return "frontend, but not React"
    job.tags = tags
    return None


# ---------- experience ----------

_YEARS = r"(?:years?|yrs|рок(?:ів|и|у)?|лет|года?)"
EXP_RE = re.compile(
    rf"(?<![\d.])(\d+(?:[.,]5)?)\s*\+?\s*(?:(?:-|–|—|to|до)\s*\d+(?:[.,]5)?\s*)?\+?\s*{_YEARS}(?!\w)",
    re.I,
)
EXP_CONTEXT = re.compile(r"experience|досвід|опыт|commercial|комерц|production", re.I)


# "15 years on the market", "over 10 years of experience building..." describe the company.
ABOUT_COMPANY = re.compile(
    r"\b(we|we're|our|company|компанія|компания|ми|мы|наш\w*|founded|market|ринку|рынке|history)\b", re.I
)


def required_years(job: Job) -> float | None:
    if job.exp_years is not None:
        return job.exp_years
    for m in EXP_RE.finditer(job.text):
        years = float(m.group(1).replace(",", "."))
        before = job.text[max(0, m.start() - 60) : m.start()]
        window = job.text[max(0, m.start() - 80) : m.end() + 80]
        if years > 10 or ABOUT_COMPANY.search(before) or not EXP_CONTEXT.search(window):
            continue
        return years
    return None


def check_experience(job: Job, cfg: dict) -> str | None:
    years = required_years(job)
    if years is not None:
        job.exp_years = years
        if years > cfg["filters"]["max_years"]:
            return f"requires {years:g}+ years"
    return None


# ---------- english ----------

EN_HIGH = re.compile(
    r"(?:english|англійськ\w*|английск\w*)[^.\n]{0,25}?(?<!\w)(c1|c2|advanced|fluent|native|вільн\w*|свободн\w*)"
    r"|(?<!\w)(c1|c2|advanced|fluent|native)(?!\w)[^.\n]{0,20}?(?:english|англ)",
    re.I,
)


def check_english(job: Job, cfg: dict) -> str | None:
    if not cfg["filters"].get("reject_english_above_b2"):
        return None
    m = EN_HIGH.search(job.text)
    return f"english above B2 ({m.group(0)[:40]!r})" if m else None


# ---------- location ----------

def check_location(job: Job, cfg: dict) -> str | None:
    loc = cfg["location"]
    if job.remote is True:
        return None
    # If the source gives location as a field, trust it over the body text.
    hay = job.location or f"{job.title}\n{job.text}"
    if has_stem(hay, loc["remote_words"]):
        job.remote = True
        return None
    if has_stem(hay, loc["allowed_cities"]):
        return None
    if job.remote is False:
        return f"office: {job.location or 'not remote'}"
    m = _stem_re(tuple(loc["other_cities"])).search(hay)
    if m:
        return f"office in another city ({m.group(0)})"
    return None  # location unknown: better to show it


# ---------- pipeline ----------

def prefilter(job: Job, cfg: dict) -> str | None:
    """Cheap checks, run before fetching the detail page."""
    return check_title(job, cfg) or check_text_stopwords(job, cfg) or check_stack(job, cfg)


def full_filter(job: Job, cfg: dict) -> str | None:
    return (
        prefilter(job, cfg)
        or check_experience(job, cfg)
        or check_english(job, cfg)
        or check_location(job, cfg)
    )
