import os
import json
import sqlite3
import requests

from pathlib import Path
from datetime import datetime, timezone, timedelta

BASE = Path(__file__).resolve().parent
DB = BASE / "data/shadow_v10.db"

TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")
SEND = os.getenv("SEND_TELEGRAM") == "1"

VN = timezone(timedelta(hours=7))
now = datetime.now(timezone.utc)

sent = 0
seen = set()

with sqlite3.connect(DB) as conn:

    conn.execute("""
        CREATE TABLE IF NOT EXISTS telegram_sent (
            game_id TEXT PRIMARY KEY,
            sent_at TEXT NOT NULL
        )
    """)

    rows = conn.execute("""
        SELECT payload FROM predictions
        ORDER BY predicted_at, captured_at
    """).fetchall()

    for row in rows:
        d = json.loads(row[0])
        game_id = d["game_id"]

        if game_id in seen:
            continue

        if not d.get("shadow_only"):
            continue

        if d["bookmaker"].lower() != "sbobet":
            continue

        if d["best_edge"] <= 0.05:
            continue

        kickoff = datetime.fromisoformat(d["kickoff"])
        predicted = datetime.fromisoformat(d["predicted_at"])

        if not predicted < kickoff:
            continue

        seen.add(game_id)

        if kickoff <= now:
            continue

        kickoff_vn = kickoff.astimezone(VN)
        today = now.astimezone(VN).date()

        if not today <= kickoff_vn.date() <= today + timedelta(days=1):
            continue

        exists = conn.execute("""
            SELECT 1 FROM telegram_sent
            WHERE game_id = ?
        """, (game_id,)).fetchone()

        if exists:
            continue

        side = d["best_side"]

        if side == "HOME":
            team = d["home"]
            line = d["line"]
            odds = d["home_odds"]
            prob = d["v10_home"]
        else:
            team = d["away"]
            line = -d["line"]
            odds = d["away_odds"]
            prob = d["v10_away"]

        captured = datetime.fromisoformat(
            d["captured_at"]
        ).astimezone(VN)

        message = (
            "V10 - TIN HIEU THU NGHIEM\n"
            "========================\n"
            f"Giai: {d['league']}\n"
            f"Tran: {d['home']} vs {d['away']}\n"
            f"Gio da: {kickoff_vn:%H:%M %d/%m/%Y}\n"
            "Nha cai: SBOBET\n"
            f"Doi mo phong: {team}\n"
            f"Handicap: {line:+g}\n"
            f"Odds luc ghi nhan: {odds:.2f}\n"
            f"XS hieu dung: {prob:.2%}\n"
            f"EDGE: {d['best_edge']:+.2%}\n"
            f"Odds ghi nhan: {captured:%H:%M %d/%m/%Y}\n"
            "========================\n"
            "Odds lich su, khong phai gia hien tai.\n"
            "Shadow Mode - Khong cuoc tien that."
        )

        print(message)

        if not SEND:
            print("DRY RUN - KHONG GUI")
            continue

        if not TOKEN or not CHAT_ID:
            raise RuntimeError("THIEU TELEGRAM CONFIG")

        response = requests.post(
            f"https://api.telegram.org/bot{TOKEN}/sendMessage",
            data={
                "chat_id": CHAT_ID,
                "text": message
            },
            timeout=30
        )

        if response.status_code != 200:
            raise RuntimeError(
                f"Telegram HTTP {response.status_code}"
            )

        if not response.json().get("ok"):
            raise RuntimeError("Telegram send failed")

        conn.execute("""
            INSERT INTO telegram_sent
            VALUES (?, ?)
        """, (game_id, now.isoformat()))

        conn.commit()
        sent += 1

print("TELEGRAM DA GUI:", sent)
print("HOAN TAT TELEGRAM V10")
