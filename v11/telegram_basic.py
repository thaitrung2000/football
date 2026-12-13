import time
import os
import requests
import sqlite3
import pandas as pd

from pathlib import Path
from dotenv import load_dotenv

BASE = Path(__file__).resolve().parent
load_dotenv(BASE.parent / ".env")

SEND = os.getenv("SEND_TELEGRAM") == "1"
TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")

if SEND:
    assert TOKEN and CHAT_ID, "THIEU TELEGRAM CONFIG"

db = sqlite3.connect(BASE / "basic_alerts.db")

db.execute("""
CREATE TABLE IF NOT EXISTS alerts (
    match_id TEXT PRIMARY KEY,
    kickoff TEXT,
    home TEXT,
    away TEXT,
    side TEXT,
    line REAL,
    odds REAL,
    probability REAL,
    ev REAL,
    sent_at TEXT
)
""")
db.commit()

d = pd.read_csv(BASE / "basic_signals.csv")
now = pd.Timestamp.now(tz="UTC")
sent = 0

for _, m in d.iterrows():

    kickoff = pd.to_datetime(m["kickoff"], utc=True)

    if pd.isna(kickoff) or kickoff <= pd.Timestamp.now(tz="UTC"):
        continue

    if str(m["league"]).strip().lower().replace("_", " ") in (
        "champions league", "europa league", "conference league",
        "uefa champions league", "uefa europa league",
        "uefa conference league", "uefa europa conference league"
    ):
        continue

    if m["win_probability"] < 0.60 or m["ev"] <= 0:
        continue

    mid = str(m["match_id"])

    if db.execute(
        "SELECT 1 FROM alerts WHERE match_id=?",
        (mid,)
    ).fetchone():
        continue

    team = m["home"] if m["side"] == "HOME" else m["away"]

    vn = kickoff.tz_convert("Asia/Ho_Chi_Minh")

    message = (
        "V11 BASIC - THU NGHIEM\n"
        "====================\n"
        f"Giai: {m['league']}\n"
        f"Tran: {m['home']} vs {m['away']}\n"
        f"Gio VN: {vn:%H:%M %d/%m/%Y}\n"
        "Nha cai: SBOBET\n"
        f"Handicap: {team} {m['line']:+g}\n"
        f"Odds: {m['odds']:.2f}\n"
        f"Xac suat model: {m['win_probability']:.2%}\n"
        f"EV model: {m['ev']:+.2%}\n"
        "Che do: PREMATCH / PAPER TEST\n"
        "Chua xac nhan do chinh xac thuc te."
    )

    print(message, flush=True)

    if not SEND:
        continue

    r = None

    for attempt in range(1, 4):
        if kickoff <= pd.Timestamp.now(tz="UTC"):
            break

        try:
            r = requests.post(
                f"https://api.telegram.org/bot{TOKEN}/sendMessage",
                data={"chat_id": CHAT_ID, "text": message},
                timeout=(15, 30)
            )
            break

        except requests.exceptions.ConnectTimeout:
            print("TELEGRAM CONNECT TIMEOUT:", attempt)
            if attempt < 3:
                time.sleep(10 * attempt)

        except requests.exceptions.RequestException as exc:
            print("TELEGRAM CONNECTION ERROR:", type(exc).__name__)
            break

    if r is None:
        print("TELEGRAM DELIVERY UNCONFIRMED:", mid)
        continue

    if r.status_code != 200 or not r.json().get("ok"):
        print("TELEGRAM ERROR:", r.status_code)
        continue

    db.execute("""
        INSERT INTO alerts VALUES (?,?,?,?,?,?,?,?,?,?)
    """, (
        mid, str(kickoff), m["home"], m["away"],
        m["side"], float(m["line"]), float(m["odds"]),
        float(m["win_probability"]), float(m["ev"]),
        str(pd.Timestamp.now(tz="UTC"))
    ))

    db.commit()
    sent += 1

db.close()

print("====================")
print("TELEGRAM:", "ON" if SEND else "DRY RUN")
print("DA GUI:", sent)
