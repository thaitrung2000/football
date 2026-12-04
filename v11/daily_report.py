import os
import math
import sqlite3
import requests
import pandas as pd

from pathlib import Path
from dotenv import load_dotenv

BASE = Path(__file__).resolve().parent
load_dotenv(BASE.parent / ".env")

SEND = os.getenv("SEND_TELEGRAM") == "1"
TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")

now = pd.Timestamp.now(tz="Asia/Ho_Chi_Minh")
yesterday = (now - pd.Timedelta(days=1)).date()

db = sqlite3.connect(BASE / "basic_alerts.db")
fixtures = sqlite3.connect(BASE / "football_v11.db")

db.execute("""
CREATE TABLE IF NOT EXISTS settlements (
    match_id TEXT PRIMARY KEY,
    score TEXT,
    result TEXT,
    profit REAL,
    settled_at TEXT
)
""")

def settle(diff, line, odds):
    low = math.floor(line * 2) / 2
    high = math.ceil(line * 2) / 2

    def part(h):
        v = diff + h
        return odds - 1 if v > 0 else -1 if v < 0 else 0

    profit = (part(low) + part(high)) / 2

    if math.isclose(profit, odds - 1):
        result = "FULL WIN"
    elif profit > 0:
        result = "HALF WIN"
    elif math.isclose(profit, -1):
        result = "FULL LOSS"
    elif profit < 0:
        result = "HALF LOSS"
    else:
        result = "PUSH"

    return result, profit

alerts = pd.read_sql_query("SELECT * FROM alerts", db)

for _, m in alerts.iterrows():
    mid = str(m["match_id"])

    row = fixtures.execute("""
        SELECT status, home_score, away_score
        FROM fixtures
        WHERE match_id = ?
    """, (mid,)).fetchone()

    if not row:
        continue

    status, h, a = row

    if status != "Finished" or h is None or a is None:
        continue

    diff = h - a if m["side"] == "HOME" else a - h

    result, profit = settle(
        diff, float(m["line"]), float(m["odds"])
    )

    db.execute("""
        INSERT OR REPLACE INTO settlements
        VALUES (?, ?, ?, ?, ?)
    """, (
        mid, f"{h}-{a}", result, profit, str(now)
    ))

db.commit()

d = pd.read_sql_query("""
    SELECT a.*, s.score, s.result, s.profit
    FROM alerts a
    LEFT JOIN settlements s
    ON a.match_id = s.match_id
""", db)

d["date"] = pd.to_datetime(
    d["kickoff"], utc=True
).dt.tz_convert("Asia/Ho_Chi_Minh").dt.date

def summary(x):
    settled = x[x["result"].notna()]
    n = len(settled)

    fw = int((settled["result"] == "FULL WIN").sum())
    hw = int((settled["result"] == "HALF WIN").sum())
    fl = int((settled["result"] == "FULL LOSS").sum())
    hl = int((settled["result"] == "HALF LOSS").sum())
    push = int((settled["result"] == "PUSH").sum())

    profit = settled["profit"].sum()
    roi = profit / n * 100 if n else 0
    winrate = (fw + hw) / n * 100 if n else 0
    lossrate = (fl + hl) / n * 100 if n else 0

    return (
        f"Tong tin hieu: {len(x)}\n"
        f"Da ket toan: {n}\n"
        f"Cho ket qua: {len(x)-n}\n"
        f"Thang du: {fw}\n"
        f"Thang nua: {hw}\n"
        f"Hoa: {push}\n"
        f"Thua nua: {hl}\n"
        f"Thua du: {fl}\n"
        f"Ty le thang: {winrate:.2f}%\n"
        f"Ty le thua: {lossrate:.2f}%\n"
        f"Loi nhuan: {profit:+.2f}u\n"
        f"ROI: {roi:+.2f}%\n"
    )

daily = d[d["date"] == yesterday]
completed = d[d["result"].notna()].sort_values("kickoff")
last10 = completed.tail(10)

message = (
    "V11 BASIC - DAILY REPORT\n"
    "========================\n"
    f"Ngay: {yesterday:%d/%m/%Y}\n\n"
    + summary(daily)
    + "\nCHI TIET TUNG KEO\n"
)

for _, m in daily.iterrows():
    team = m["home"] if m["side"] == "HOME" else m["away"]
    result = m["result"] if pd.notna(m["result"]) else "PENDING"
    score = m["score"] if pd.notna(m["score"]) else "?"

    message += (
        f"\n{m['home']} vs {m['away']}\n"
        f"{team} {m['line']:+g} @ {m['odds']:.2f}\n"
        f"Ty so: {score} | {result}\n"
    )

message += "\n10 KEO GAN NHAT\n" + summary(last10)

if len(last10) == 10:
    losses = int((last10["profit"] < 0).sum())
    message += (
        "Muc tieu toi da 2 keo thua: "
        + ("DAT\n" if losses <= 2 else "KHONG DAT\n")
    )
else:
    message += "Chua du 10 keo da ket toan.\n"

message += "\nTICH LUY TOAN BO V11\n" + summary(d)

d.to_csv(BASE / "basic_results.csv", index=False)

print(message)

if SEND:
    assert TOKEN and CHAT_ID, "THIEU TELEGRAM CONFIG"

    for start in range(0, len(message), 3500):
        r = requests.post(
            f"https://api.telegram.org/bot{TOKEN}/sendMessage",
            data={
                "chat_id": CHAT_ID,
                "text": message[start:start+3500]
            },
            timeout=30
        )
        r.raise_for_status()
        assert r.json().get("ok")

    print("DA GUI BAO CAO TELEGRAM")
else:
    print("TELEGRAM: DRY RUN")

db.close()
fixtures.close()
