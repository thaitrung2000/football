
import os
import requests
from dotenv import load_dotenv

load_dotenv()

TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")

if not TOKEN:
    print("Khong tim thay TELEGRAM_BOT_TOKEN trong file .env")
    raise SystemExit

url = f"https://api.telegram.org/bot{TOKEN}/getUpdates"

response = requests.get(url, timeout=20)
data = response.json()

if not data.get("ok"):
    print("Khong lay duoc thong tin. Hay kiem tra lai bot.")
    raise SystemExit

updates = data.get("result", [])

if not updates:
    print("Chua tim thay tin nhan. Hay gui /start cho bot roi chay lai.")
else:
    for update in updates:
        message = update.get("message", {})
        chat = message.get("chat", {})

        if chat.get("id"):
            print("Chat ID:", chat["id"])
