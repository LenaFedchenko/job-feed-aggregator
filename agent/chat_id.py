"""Find your Telegram chat_id: send /start to your bot, then run

    TELEGRAM_BOT_TOKEN=123:abc python -m agent.chat_id
"""

import os
import sys

import requests

token = os.getenv("TELEGRAM_BOT_TOKEN") or (sys.argv[1] if len(sys.argv) > 1 else "")
if not token:
    sys.exit("Usage: TELEGRAM_BOT_TOKEN=... python -m agent.chat_id")

r = requests.get(f"https://api.telegram.org/bot{token}/getUpdates", timeout=20).json()
if not r.get("ok"):
    sys.exit(f"Telegram error: {r}")
chats = {u["message"]["chat"]["id"]: u["message"]["chat"] for u in r["result"] if "message" in u}
if not chats:
    sys.exit("No messages yet. Open your bot in Telegram, press Start, then run this again.")
for cid, chat in chats.items():
    print(f"chat_id = {cid}")
