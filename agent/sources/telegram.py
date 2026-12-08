"""Telegram: the public web preview of a channel, t.me/s/<channel>. No login or API keys needed."""

import re

from bs4 import BeautifulSoup

from ..extract import contact
from ..http import get
from ..models import Job


def parse_first_line(line: str) -> tuple[str, str, str]:
    """First line of a post -> (position, location, company).

    "👤Junior Python Developer" -> position without the emoji.
    "FRONTEND ENGINEER | REMOTE GLOBAL | PAYPAL #remote https://..." -> three fields.
    """
    clean = re.sub(r"https?://\S+|#\w+", "", line)
    clean = re.sub(r"^[^\w(«\"]+", "", clean).strip(" |·-")
    parts = [p.strip() for p in clean.split("|") if p.strip()]
    if len(parts) >= 3:
        return parts[0][:140], " | ".join(parts[1:-1]), parts[-1][:60]
    return (clean or line)[:140], "", ""


def fetch_channel(channel: str) -> list[Job]:
    channel = channel.lstrip("@").strip()
    soup = BeautifulSoup(get(f"https://t.me/s/{channel}").text, "html.parser")
    jobs = []
    for msg in soup.select("div.tgme_widget_message[data-post]"):
        body = msg.select_one(".tgme_widget_message_text")
        if not body:
            continue
        for br in body.find_all("br"):
            br.replace_with("\n")
        text = body.get_text().strip()
        lines = [l.strip() for l in text.splitlines() if l.strip()]
        if not lines:
            continue
        post = msg["data-post"]  # "channel/123"
        t = msg.select_one(".tgme_widget_message_date time")
        title, location, company = parse_first_line(lines[0])
        jobs.append(
            Job(
                id=f"tg:{post}",
                kind="telegram",
                source=f"Telegram @{channel}",
                apply_url=contact(text, own_channel=channel),
                title=title,
                location=location,
                company=company,
                url=f"https://t.me/{post}",
                text=text,
                published=t["datetime"] if t and t.has_attr("datetime") else "",
            )
        )
    return jobs


def fetch(cfg: dict) -> list[Job]:
    out = []
    for ch in cfg.get("channels", []):
        try:
            out += fetch_channel(ch)
        except Exception as e:  # one broken channel must not break the others
            print(f"  ! telegram @{ch}: {e}")
    return out
