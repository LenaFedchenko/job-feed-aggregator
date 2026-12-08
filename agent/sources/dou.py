"""DOU: category RSS feeds. Titles look like "Position в Company, $1000–2000, Київ, віддалено"."""

import re
from urllib.parse import urlencode

from ..http import get
from ..models import Job
from . import parse_rss, strip_html

RSS = "https://jobs.dou.ua/vacancies/feeds/"
TITLE_RE = re.compile(r"^(?P<title>.+) в (?P<company>[^,]+)(?:, (?P<rest>.*))?$")


def parse_title(full: str) -> tuple[str, str, str, str]:
    """-> (position, company, salary, location)"""
    m = TITLE_RE.match(full)
    if not m:
        return full, "", "", ""
    salary, places = "", []
    for part in (m.group("rest") or "").split(", "):
        part = part.strip()
        if not part:
            continue
        if "$" in part or "€" in part or "грн" in part or re.match(r"^(від|до)\s", part):
            salary = part
        else:
            places.append(part)
    return m.group("title").strip(), m.group("company").strip(), salary, ", ".join(places)


def fetch(cfg: dict) -> list[Job]:
    jobs: dict[str, Job] = {}
    for cat in cfg["categories"]:
        for exp in cfg["exp"]:
            url = f"{RSS}?{urlencode({'category': cat, 'exp': exp})}"
            for item in parse_rss(get(url).text):
                m = re.search(r"/vacancies/(\d+)", item["link"])
                if not m:
                    continue
                jid = f"dou:{m.group(1)}"
                title, company, salary, location = parse_title(item["title"])
                remote = None
                if location:
                    remote = "віддалено" in location.lower()
                jobs[jid] = Job(
                    id=jid,
                    kind="dou",
                    source="DOU",
                    title=title,
                    url=item["link"].split("?")[0],
                    text=strip_html(item["description"]),
                    company=company,
                    salary=salary,
                    location=location,
                    remote=remote,
                    published=item["published"],
                )
    return list(jobs.values())
