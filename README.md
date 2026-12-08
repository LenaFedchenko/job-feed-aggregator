# job-feed-aggregator

A learning project: a small Python pipeline that collects IT job postings from public sources,
filters them with configurable rules and sends matches to a Telegram bot.
It runs on a GitHub Actions schedule and publishes a static, client-side encrypted dashboard to GitHub Pages.

**Topics practiced:** RSS / HTML / JSON-LD parsing, public ATS APIs (Lever, Greenhouse, Ashby),
regex-based text extraction, AES-GCM + PBKDF2 shared between Python and WebCrypto, GitHub Actions, pytest.

## Run locally

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
DASHBOARD_PASSWORD=demo python -m agent --dry-run -v   # print matches and rejection reasons
pytest -q
```

## Deploy

1. Add repository secrets: `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `DASHBOARD_PASSWORD`.
2. Push. The `scan` workflow runs on push and every ~10 minutes.
3. Enable Pages: Settings → Pages → branch `gh-pages`, folder `/`.

## Notes

- `config.toml` is an example profile. Change it to experiment with the filters.
- Only public pages and APIs are used; sites with bot protection are skipped.
- CI logs print counts only. The dashboard data is encrypted.
