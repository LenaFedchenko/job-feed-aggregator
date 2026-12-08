import html
import re
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime


def strip_html(s: str) -> str:
    s = re.sub(r"(?i)<br\s*/?>|</p>|</li>|</div>", "\n", s or "")
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s).replace("\xa0", " ")
    return re.sub(r"[ \t]+", " ", re.sub(r"\n\s*\n+", "\n", s)).strip()


def parse_rss(xml_text: str) -> list[dict]:
    root = ET.fromstring(xml_text)
    items = []
    for it in root.iter("item"):
        pub = it.findtext("pubDate") or ""
        try:
            pub = parsedate_to_datetime(pub).isoformat()
        except (TypeError, ValueError):
            pub = ""
        items.append(
            {
                "title": html.unescape(it.findtext("title") or "").replace("\xa0", " ").strip(),
                "link": (it.findtext("link") or "").strip(),
                "description": it.findtext("description") or "",
                "published": pub,
            }
        )
    return items


REMOTE_RE = re.compile(r"remote|віддален|дистанц|удален|удалён|anywhere|work from home", re.I)
REGION_ONLY = re.compile(
    r"^(?:[\s,;/()|&.+-]|and|or|ukraine|україна|украина|europe|eu|emea|cee|eastern europe|latam|all|global|worldwide)*$",
    re.I,
)


def remote_flag(location: str, workplace: str | None = None) -> bool | None:
    """True = remote, None = only a country/region given (unclear), False = a specific office."""
    if workplace and "remote" in workplace.lower():
        return True
    if REMOTE_RE.search(location or ""):
        return True
    if not location or REGION_ONLY.match(location):
        return None
    return False
