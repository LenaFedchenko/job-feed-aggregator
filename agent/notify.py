import html
import os
import time

import requests

from .models import Job

API = "https://api.telegram.org/bot{token}/{method}"


def _creds() -> tuple[str, str] | None:
    token, chat = os.getenv("TELEGRAM_BOT_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    return (token, chat) if token and chat else None


def send(text: str) -> None:
    creds = _creds()
    if not creds:
        print("  [telegram not configured, message]\n" + text + "\n")
        return
    token, chat = creds
    for attempt in range(3):
        r = requests.post(
            API.format(token=token, method="sendMessage"),
            json={"chat_id": chat, "text": text, "parse_mode": "HTML", "disable_web_page_preview": True},
            timeout=20,
        )
        if r.status_code == 429:  # rate limited, Telegram says how long to wait
            time.sleep(r.json().get("parameters", {}).get("retry_after", 5))
            continue
        r.raise_for_status()
        return


def _link(url: str) -> str:
    return html.escape(url, quote=True)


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

    links = [f'<a href="{_link(job.url)}">Вакансия</a>']
    apply = job.apply_url or job.url
    if apply.startswith("mailto:"):
        links.append(f"📨 Резюме на {e(apply[7:])}")
    elif apply != job.url:
        links.append(f'<a href="{_link(apply)}">📨 Отправить резюме</a>')
    else:
        links[0] = f'<a href="{_link(job.url)}">📨 Открыть и откликнуться</a>'
    lines += ["", " · ".join(links)]
    return "\n".join(lines)


def send_jobs(jobs: list[Job], limit: int, dashboard_url: str = "") -> None:
    for job in jobs[:limit]:
        send(format_job(job))
        time.sleep(1.1)  # Telegram limit: about 1 message per second per chat
    rest = len(jobs) - limit
    if rest > 0:
        link = f' — <a href="{html.escape(dashboard_url)}">дашборд</a>' if dashboard_url else " — смотри дашборд"
        send(f"…и ещё {rest} новых вакансий{link}")
