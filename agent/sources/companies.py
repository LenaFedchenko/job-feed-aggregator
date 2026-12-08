"""Company career pages via public job-board APIs (Lever, Greenhouse, Ashby).

These APIs are meant for embedding job listings on other sites.
To add a company, find its job board:
  jobs.lever.co/<slug>  ·  boards.greenhouse.io/<slug>  ·  jobs.ashbyhq.com/<slug>
and put <slug> into config.toml.
"""

from __future__ import annotations

import html
from datetime import datetime, timezone

from ..http import get
from ..models import Job
from . import remote_flag, strip_html

SOURCE = "Сайты компаний"


def _iso_ms(ms) -> str:
    try:
        return datetime.fromtimestamp(int(ms) / 1000, tz=timezone.utc).isoformat()
    except (TypeError, ValueError):
        return ""


def lever(slug: str, name: str) -> list[Job]:
    out = []
    for p in get(f"https://api.lever.co/v0/postings/{slug}?mode=json").json():
        cats = p.get("categories") or {}
        loc = cats.get("location") or ", ".join(cats.get("allLocations") or [])
        sections = [p.get("descriptionPlain") or ""]
        for lst in p.get("lists") or []:  # Lever already splits text into sections: Requirements, Responsibilities...
            sections.append(f"{lst.get('text', '')}:\n{strip_html(lst.get('content', ''))}")
        sections.append(p.get("additionalPlain") or "")
        out.append(Job(
            id=f"lever:{slug}:{p['id']}", kind="companies", source=SOURCE, company=name,
            title=p.get("text", ""), url=p.get("hostedUrl", ""), apply_url=p.get("applyUrl", ""),
            text="\n".join(s for s in sections if s), location=loc,
            remote=remote_flag(loc, p.get("workplaceType")), published=_iso_ms(p.get("createdAt")),
        ))
    return out


def greenhouse(slug: str, name: str) -> list[Job]:
    data = get(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true").json()
    out = []
    for p in data.get("jobs", []):
        loc = (p.get("location") or {}).get("name", "")
        url = p.get("absolute_url", "")
        out.append(Job(
            id=f"greenhouse:{slug}:{p['id']}", kind="companies", source=SOURCE, company=name,
            title=p.get("title", ""), url=url, apply_url=url + "#app" if url else "",
            text=strip_html(html.unescape(p.get("content") or "")), location=loc,
            remote=remote_flag(loc), published=p.get("first_published") or p.get("updated_at") or "",
        ))
    return out


def ashby(slug: str, name: str) -> list[Job]:
    data = get(f"https://api.ashbyhq.com/posting-api/job-board/{slug}").json()
    out = []
    for p in data.get("jobs", []):
        if p.get("isListed") is False:
            continue
        locs = [p.get("location") or ""] + [
            (x.get("location") if isinstance(x, dict) else str(x)) for x in p.get("secondaryLocations") or []
        ]
        loc = ", ".join(dict.fromkeys(l for l in locs if l))
        remote = True if p.get("isRemote") else remote_flag(loc, p.get("workplaceType"))
        text = strip_html(p.get("descriptionHtml") or "") or p.get("descriptionPlain") or ""
        out.append(Job(
            id=f"ashby:{slug}:{p['id']}", kind="companies", source=SOURCE, company=name,
            title=p.get("title", ""), url=p.get("jobUrl", ""), apply_url=p.get("applyUrl", ""),
            text=text, location=loc, remote=remote, published=p.get("publishedAt") or "",
        ))
    return out


ATS = {"lever": lever, "greenhouse": greenhouse, "ashby": ashby}


def fetch(cfg: dict) -> list[Job]:
    names = cfg.get("names", {})
    out = []
    for ats, fn in ATS.items():
        for slug in cfg.get(ats, []):
            try:
                out += fn(slug, names.get(slug, slug))
            except Exception as e:  # one company switched ATS; the rest keep working
                print(f"  ! {ats}/{slug}: {e}")
    return out
