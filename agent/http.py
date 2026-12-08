import requests

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36 personal-job-alerts/1.0"
)

session = requests.Session()
session.headers.update({"User-Agent": USER_AGENT, "Accept-Language": "uk,en;q=0.8"})


def get(url: str, **kw) -> requests.Response:
    r = session.get(url, timeout=kw.pop("timeout", 20), **kw)
    r.raise_for_status()
    return r
