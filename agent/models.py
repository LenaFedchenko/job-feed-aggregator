from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field


@dataclass
class Job:
    id: str  # stable unique id: "djinni:861116", "tg:channel/123"
    source: str  # "Djinni" | "DOU" | "Telegram: @channel"
    title: str
    url: str
    text: str = ""  # full text used for filtering (not stored)
    company: str = ""
    location: str = ""  # as given by the source
    remote: bool | None = None  # None = unknown
    salary: str = ""
    exp_years: float | None = None  # required experience, if the source provides it
    published: str = ""  # ISO publish date
    tags: list[str] = field(default_factory=list)
    found: str = ""  # ISO time when the agent found it
    summary: str = ""  # 1-2 sentences about the job
    requirements: list[str] = field(default_factory=list)
    apply_url: str = ""  # where to send a CV
    kind: str = ""  # source module: djinni / dou / telegram / companies

    def dedup_key(self) -> str | None:
        """Key for merging the same job posted on several sites: title + company."""
        norm = lambda s: re.sub(r"[^a-zа-яіїєґ0-9]+", "", s.lower())
        if self.company:
            return f"{norm(self.title)}|{norm(self.company)}"
        if self.kind == "telegram":  # the same job is often posted to several channels
            return f"tg|{norm(self.title)}"
        return None

    def to_public(self) -> dict:
        d = asdict(self)
        d.pop("text")
        d.pop("kind")
        return d
