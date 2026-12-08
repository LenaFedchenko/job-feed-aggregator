"""Djinni: keyword RSS feeds + JSON-LD from the job page (company, remote, experience)."""

import json
import re
from urllib.parse import urlencode

from ..http import get
from ..models import Job
from . import parse_rss, strip_html

RSS = "https://djinni.co/jobs/rss/"


def fetch(cfg: dict) -> list[Job]:
    jobs: dict[str, Job] = {}
    for kw in cfg["keywords"]:
        params = [("primary_keyword", kw)] + [("exp_level", e) for e in cfg["exp_levels"]]
        for item in parse_rss(get(f"{RSS}?{urlencode(params)}").text):
            m = re.search(r"/jobs/(\d+)", item["link"])
            if not m:
                continue
            jid = f"djinni:{m.group(1)}"
            jobs[jid] = Job(
                id=jid,
                kind="djinni",
                source="Djinni",
                title=item["title"],
                url=item["link"].split("?")[0],
                text=strip_html(item["description"]),
                published=item["published"],
            )
    return list(jobs.values())


def enrich(job: Job) -> None:
    """Fetch company, location, salary and experience from the job page."""
    page = get(job.url).text
    for raw in re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.S):
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if not isinstance(data, dict) or data.get("@type") != "JobPosting":
            continue

        org = data.get("hiringOrganization") or {}
        job.company = org.get("name") or job.company

        if data.get("jobLocationType") == "TELECOMMUTE":
            job.remote = True
        places = data.get("jobLocation") or []
        if isinstance(places, dict):
            places = [places]
        cities: list[str] = []
        for p in places:
            loc = (p.get("address") or {}).get("addressLocality") if isinstance(p, dict) else None
            cities += loc if isinstance(loc, list) else [loc] if loc else []
        cities = list(dict.fromkeys(str(c) for c in cities if c))
        if cities:
            job.location = ", ".join(cities)
        if job.remote:
            job.location = "Удалённо" + (f" / {job.location}" if job.location else "")
        elif cities and job.remote is None:
            job.remote = False

        months = (data.get("experienceRequirements") or {}).get("monthsOfExperience")
        if isinstance(months, (int, float)):
            job.exp_years = round(months / 12, 1)

        sal = data.get("baseSalary") or {}
        val = sal.get("value") or {}
        lo, hi = val.get("minValue"), val.get("maxValue")
        cur = sal.get("currency") or "USD"
        sign = "$" if cur == "USD" else f"{cur} "
        if lo and hi and lo != hi:
            job.salary = f"{sign}{int(lo)}–{int(hi)}"
        elif lo or hi:
            job.salary = f"{sign}{int(lo or hi)}"
        return
