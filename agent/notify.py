import html
import os
import time
from urllib.parse import quote

import requests

from .models import Job

API = "https://api.telegram.org/bot{token}/{method}"


def _creds() -> tuple[str, str] | None:
    token, chat = os.getenv("TELEGRAM_BOT_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    return (token, chat) if token and chat else None


def send(text: str, buttons: list[tuple[str, str]] | None = None) -> None:
    """Send a message; buttons are (label, url) pairs shown under it in one row."""
    creds = _creds()
    if not creds:
        extra = "".join(f"\n  [{label}] {url}" for label, url in buttons or [])
        print("  [telegram not configured, message]\n" + text + extra + "\n")
        return
    token, chat = creds
    payload = {"chat_id": chat, "text": text, "parse_mode": "HTML", "disable_web_page_preview": True}
    if buttons:
        payload["reply_markup"] = {"inline_keyboard": [[{"text": t, "url": u} for t, u in buttons]]}
    for attempt in range(3):
        r = requests.post(API.format(token=token, method="sendMessage"), json=payload, timeout=20)
        if r.status_code == 429:  # rate limited, Telegram says how long to wait
            time.sleep(r.json().get("parameters", {}).get("retry_after", 5))
            continue
        r.raise_for_status()
        return


def _is_web(url: str) -> bool:
    return url.startswith(("https://", "http://"))


def dashboard_link(dashboard_url: str, job_id: str = "") -> str:
    """Dashboard URL; with a job id it opens the dashboard scrolled to that job."""
    if not dashboard_url:
        return ""
    return dashboard_url + (f"#job={quote(job_id, safe='')}" if job_id else "")


def job_buttons(job: Job, dashboard_url: str = "") -> list[tuple[str, str]]:
    buttons = []
    apply = job.apply_url or job.url
    if _is_web(apply):
        buttons.append(("📨 Откликнуться", apply))
    if apply != job.url and _is_web(job.url):
        buttons.append(("Вакансия", job.url))
    if dash := dashboard_link(dashboard_url, job.id):
        buttons.append(("📊 На дашборде", dash))
    return buttons


def format_job(job: Job) -> str:
    e = html.escape
    lines = [f"🆕 <b>{e(job.title)}</b>"]
    lines.append("🏢 " + " · ".join(e(x) for x in [job.company, job.source] if x))
    meta = []
    if job.remote:
        meta.append("📍 Удалённо")
    elif job.location:
        meta.append(f"📍 {e(job.location)}")
    if job.salary:
        meta.append(f"💰 {e(job.salary)}")
    if job.exp_years is not None:
        meta.append(f"🧠 {job.exp_years:g} г. опыта")
    if meta:
        lines.append(" · ".join(meta))
    if job.tags:
        lines.append("🏷 " + " ".join(f"#{t}" for t in job.tags))

    if job.summary:
        lines += ["", f"📝 {e(job.summary)}"]
    if job.requirements:
        lines += ["", "<b>Требования:</b>"] + [f"• {e(r)}" for r in job.requirements[:6]]

    # Links live in the buttons; only an email address (not allowed in a button) stays in the text.
    apply = job.apply_url or job.url
    if apply.startswith("mailto:"):
        lines += ["", f"📨 Резюме на {e(apply[7:])}"]
    return "\n".join(lines)


def send_jobs(jobs: list[Job], limit: int, dashboard_url: str = "") -> None:
    for job in jobs[:limit]:
        send(format_job(job), job_buttons(job, dashboard_url))
        time.sleep(1.1)  # Telegram limit: about 1 message per second per chat
    rest = len(jobs) - limit
    if rest > 0:
        dash = dashboard_link(dashboard_url)
        send(
            f"…и ещё <b>{rest}</b> новых вакансий" + ("" if dash else " — смотри дашборд"),
            [("📊 Открыть дашборд", dash)] if dash else None,
        )
