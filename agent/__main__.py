"""One pass of the pipeline: collect -> filter -> notify -> save.

    python -m agent                 # normal run (what GitHub Actions does)
    python -m agent --dry-run -v    # no notifications, no saving; show what was rejected and why
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import tomllib
from pathlib import Path

from cryptography.exceptions import InvalidTag

from . import notify
from .extract import requirements, summary
from .filters import full_filter, prefilter
from .models import Job
from .sources import companies, djinni, dou, telegram
from .store import State, now_iso

ROOT = Path(__file__).resolve().parent.parent
SOURCES = {"djinni": djinni, "dou": dou, "telegram": telegram, "companies": companies}

# How many detail pages to fetch per run (normal, first run) and the delay between them.
# Djinni: the job page has company, remote flag and required experience as JSON-LD.
DETAIL_BUDGET = {"djinni": (40, 250, 0.5)}

# In CI the logs of a public repo are public: print counts only, no job titles.
QUIET = bool(os.getenv("GITHUB_ACTIONS"))


def log(msg: str) -> None:
    if not QUIET:
        print(msg)


def collect(cfg: dict) -> tuple[list[Job], int]:
    jobs, failed = [], 0
    for name, mod in SOURCES.items():
        scfg = cfg["sources"].get(name, {})
        if not scfg.get("enabled"):
            continue
        try:
            got = mod.fetch(scfg)
            print(f"  {name}: {len(got)} items")
            jobs += got
        except Exception as e:
            failed += 1
            print(f"  ! {name}: {e}")
    return jobs, failed


def feed_key(job: Job) -> str:
    """A single feed: "djinni", "tg:channel", "lever:eleks". Used to avoid spam when a feed is added."""
    return job.id.split("/")[0] if job.kind == "telegram" else job.id.rsplit(":", 1)[0]


def fill_details(job: Job) -> None:
    # The first line of a Telegram post is already the title
    text = job.text.split("\n", 1)[-1] if job.kind == "telegram" else job.text
    if not job.summary:
        job.summary = summary(text)
    if not job.requirements:
        job.requirements = requirements(text)
    if not job.apply_url:
        job.apply_url = job.url


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--state", default=str(ROOT / "site" / "data.enc"))
    ap.add_argument("--config", default=str(ROOT / "config.toml"))
    ap.add_argument("--dry-run", action="store_true", help="don't notify, don't save")
    ap.add_argument("-v", "--verbose", action="store_true", help="show rejected items")
    args = ap.parse_args()

    password = os.getenv("DASHBOARD_PASSWORD")
    if not password:
        print("DASHBOARD_PASSWORD is not set")
        return 2

    cfg = tomllib.loads(Path(args.config).read_text(encoding="utf-8"))
    state_path = Path(args.state)
    try:
        state = State.load(state_path, password)
    except InvalidTag:
        print(
            "Cannot decrypt data.enc: DASHBOARD_PASSWORD differs from the one it was encrypted with.\n"
            "If you changed the password on purpose, delete the gh-pages branch to start over."
        )
        return 1
    meta_before = json.dumps(state.meta, sort_keys=True)

    # The config may have become stricter: drop stored jobs above the experience limit
    max_years = cfg["filters"]["max_years"]
    kept = [j for j in state.jobs if j.get("exp_years") is None or j["exp_years"] <= max_years]
    pruned = len(state.jobs) - len(kept)
    state.jobs = kept
    if pruned:
        print(f"Removed {pruned} stored jobs above {max_years} years of experience")
    print(f"State: {len(state.jobs)} jobs, {len(state.seen)} seen" + (" (first run)" if state.is_new else ""))

    all_jobs, failed = collect(cfg)
    if not all_jobs and failed:
        print("All sources failed, keeping state as is")
        return 1

    seen_before = len(state.seen)
    budget = {k: (first if state.is_new else normal) for k, (normal, first, _) in DETAIL_BUDGET.items()}
    primed = set(state.meta.get("primed", []))
    known_keys = state.dedup_keys()
    fresh: list[Job] = []
    silent: set[str] = set()  # jobs from newly added feeds: go to the dashboard without a notification
    rejected: dict[str, int] = {}

    for job in all_jobs:
        if job.id in state.seen:
            continue
        reason = prefilter(job, cfg)
        if not reason and job.kind in budget:
            if budget[job.kind] <= 0:
                continue  # not marked as seen, will be picked up next run
            budget[job.kind] -= 1
            try:
                SOURCES[job.kind].enrich(job)
                time.sleep(DETAIL_BUDGET[job.kind][2])
            except Exception as e:
                print(f"  ! {job.kind} detail page: {e}")
        reason = reason or full_filter(job, cfg)
        state.seen[job.id] = now_iso()

        if reason:
            rejected[reason] = rejected.get(reason, 0) + 1
            if args.verbose:
                log(f"  ✗ [{job.source}] {job.title} — {reason}")
            continue

        key = job.dedup_key()
        if key and key in known_keys:
            if args.verbose:
                log(f"  = [{job.source}] {job.title} — duplicate")
            continue
        if key:
            known_keys.add(key)

        fill_details(job)
        job.found = now_iso()
        fresh.append(job)
        if feed_key(job) not in primed:
            silent.add(job.id)
        log(f"  ✓ [{job.source}] {job.title} · {job.company or '—'} · {', '.join(job.tags)}")

    state.meta["primed"] = sorted(primed | {feed_key(j) for j in all_jobs})

    fresh.sort(key=lambda j: j.published or j.found)
    print(f"Matched: {len(fresh)}. Rejected: {sum(rejected.values())}")
    if args.verbose and rejected:
        for r, n in sorted(rejected.items(), key=lambda x: -x[1])[:15]:
            log(f"    {n:4d} × {r}")

    if args.dry_run:
        return 0
    meta_changed = json.dumps(state.meta, sort_keys=True) != meta_before
    if not state.is_new and not fresh and len(state.seen) == seen_before and not meta_changed and not pruned:
        print("Nothing new, state unchanged")
        return 0

    dash = os.getenv("DASHBOARD_URL", "")
    if state.is_new:
        # First run: don't flood the chat with everything that is already posted.
        notify.send(
            f"👋 Агент запущен. Уже сейчас нашёл <b>{len(fresh)}</b> подходящих вакансий, они на дашборде."
            + (f'\n<a href="{dash}">Открыть дашборд</a>' if dash else "")
            + "\nДальше буду присылать новые сразу, как появятся."
        )
    else:
        loud = [j for j in fresh if j.id not in silent]
        if loud:
            notify.send_jobs(loud, cfg["storage"]["max_notifications_per_run"], dash)
        if silent:
            print(f"  {len(silent)} items from new feeds added silently")

    for job in fresh:
        d = job.to_public()
        d["dedup"] = job.dedup_key()
        state.jobs.append(d)
    state.prune(cfg["storage"]["keep_days"])
    state.save(state_path, password)

    # Tell the workflow that the dashboard needs to be republished.
    if out := os.getenv("GITHUB_OUTPUT"):
        with open(out, "a") as f:
            f.write("changed=true\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
