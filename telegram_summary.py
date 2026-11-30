import os
import re
import requests
from pathlib import Path
from datetime import datetime, timezone, timedelta
from dotenv import load_dotenv

load_dotenv()

TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "").strip()


def read_log(filename):
    p = Path(filename)
    return p.read_text(encoding="utf-8") if p.exists() else ""


def number(log, label):
    m = re.search(
        re.escape(label) + r"\s*(\d+)",
        log
    )
    return int(m.group(1)) if m else None


fetch = read_log("fetch_odds.log")
ah = read_log("handicap.log")
total = read_log("totals.log")

ah_matches = number(ah, "SO TRAN MAIN LINE SBOBET:")
total_matches = number(total, "SO TRAN MAIN LINE SBOBET:")

ah_signals = number(ah, "SO KEO DAT DIEU KIEN:")
total_signals = number(total, "SO KEO DAT DIEU KIEN:")

errors = number(fetch, "So loi API:")
odds = number(fetch, "So dong odds da luu:")

now = datetime.now(
    timezone(timedelta(hours=7))
)

lines = [
    "⚽ FOOTBALL BOT - BAO CAO",
    now.strftime("%d/%m/%Y %H:%M") + " (VN)",
    "",
    "Nha cai: SBOBET",
    "Xac suat >= 60% | EV > 0",
    "",
    f"Odds moi: {odds if odds is not None else 'N/A'}",
    f"Handicap: {ah_matches or 0} tran",
    f"Tin hieu: {ah_signals or 0}",
    "",
    f"Tai xiu: {total_matches or 0} tran",
    f"Tin hieu: {total_signals or 0}",
    "",
]

if errors is None or errors > 0:
    lines.append("⚠️ Canh bao: Kiem tra API")
elif not odds:
    lines.append("⚠️ Khong co odds moi")
elif not (ah_matches or total_matches):
    lines.append("⚠️ Khong co tran hop le de quet")
elif (
    (ah_matches and ah_signals is None)
    or (total_matches and total_signals is None)
):
    lines.append("⚠️ Ket qua quet chua day du")
elif not (ah_signals or total_signals):
    lines.append("❌ Khong co tin hieu dat dieu kien")
else:
    lines.append("📊 Co tin hieu dat dieu kien")

lines.append("")
lines.append("Chu ky quet: 3 gio")

message = "\n".join(lines)

print(message)

if os.getenv("SEND_TELEGRAM") == "1":

    if not TOKEN or not CHAT_ID:
        raise SystemExit("THIEU CAU HINH TELEGRAM")

    print("TOKEN LENGTH:", len(TOKEN))
    print("TOKEN FORMAT:", bool(re.fullmatch(
        r"[0-9]+:[A-Za-z0-9_-]+", TOKEN
    )))

    print("TOKEN LENGTH:", len(TOKEN))
    print("TOKEN FORMAT:", bool(re.fullmatch(
        r"[0-9]+:[A-Za-z0-9_-]+", TOKEN
    )))

    test = requests.get(
        f"https://api.telegram.org/bot{TOKEN}/getMe",
        timeout=20
    )

    print("TOKEN CHECK HTTP:", test.status_code)

    if not test.ok:
        raise SystemExit("TOKEN KHONG HOP LE")

    print("TOKEN HOP LE")

    response = requests.post(
        f"https://api.telegram.org/bot{TOKEN}/sendMessage",
        data={
            "chat_id": CHAT_ID,
            "text": message
        },
        timeout=20
    )

    if not response.ok:
        print("HTTP STATUS:", response.status_code)
        print("TELEGRAM RESPONSE:", response.text)
        raise SystemExit("LOI GUI TELEGRAM")

    print("DA GUI BAO CAO TELEGRAM")

else:
    print("DRY RUN - CHUA GUI TELEGRAM")
