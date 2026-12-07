import sqlite3
import requests
import math
import time
from pathlib import Path
from datetime import datetime, timezone, timedelta

BASE = "https://api.infersports.dev/v1"
LEAGUE = "lg_CRYP3BPA"

DB = Path("basketball/data/nba_odds.db")
DB.parent.mkdir(parents=True, exist_ok=True)

NOW = datetime.now(timezone.utc)
MAX_AGE = timedelta(hours=4)
LOOK_AHEAD = timedelta(hours=48)

def dt(value):
    return datetime.fromisoformat(
        value.replace("Z", "+00:00")
    )

conn = sqlite3.connect(DB)

conn.execute("""
CREATE TABLE IF NOT EXISTS odds_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_id TEXT NOT NULL,
    match_date TEXT NOT NULL,
    home_id TEXT,
    away_id TEXT,
    home_team TEXT,
    away_team TEXT,
    bookmaker TEXT,
    market_type TEXT,
    line REAL,
    home_or_over REAL,
    away_or_under REAL,
    odds_as_of TEXT,
    captured_at TEXT,
    UNIQUE (
        event_id, market_type, line,
        home_or_over, away_or_under, odds_as_of
    )
)
""")

r = requests.get(
    f"{BASE}/events",
    params={"sport": "basketball"},
    timeout=30
)

r.raise_for_status()

payload = r.json()
events = payload.get("data", [])

print("EVENTS:", len(events))
print("PAGINATION:", payload.get("pagination"))

targets = []

for e in events:
    if e.get("league", {}).get("id") != LEAGUE:
        continue

    if e.get("status") != "scheduled":
        continue

    kickoff = dt(e["scheduled_at"])

    if NOW < kickoff <= NOW + LOOK_AHEAD:
        targets.append(e)

print("NBA UPCOMING:", len(targets))

saved = 0
errors = 0
matched = 0

for e in targets:
    eid = e["id"]

    try:
        r = requests.get(
            f"{BASE}/events/{eid}/odds",
            params={
                "bookmakers": "sbobet",
                "markets": "asian_handicap,totals"
            },
            timeout=30
        )

        if r.status_code == 429:
            print("RATE LIMIT")
            break

        r.raise_for_status()
        data = r.json()

        if data.get("stale") is not False:
            print(eid, "STALE")
            continue

        best = {}

        for o in data.get("odds", []):
            market = o.get("market_type")

            if market not in (
                "asian_handicap", "totals"
            ):
                continue

            if o.get("bookmaker") != "sbobet":
                continue

            if o.get("period") != "full_time":
                continue

            if o.get("status") != "open":
                continue

            if o.get("format") != "decimal":
                continue

            prices = o.get("prices") or {}

            keys = (
                ("home", "away")
                if market == "asian_handicap"
                else ("over", "under")
            )

            try:
                a = float(prices[keys[0]])
                b = float(prices[keys[1]])
                line = float(o["line"])
                stamp = o["as_of"]
                age = NOW - dt(stamp)
            except (KeyError, ValueError, TypeError):
                continue

            if not all(
                math.isfinite(x) for x in (a,b,line)
            ):
                continue

            if a <= 1 or b <= 1:
                continue

            if age < -timedelta(minutes=5):
                continue

            if age > MAX_AGE:
                continue

            balance = abs(a - b)

            if (
                market not in best
                or balance < best[market][0]
            ):
                best[market] = (
                    balance, line, a, b, stamp
                )

        if best:
            matched += 1

        for market, item in best.items():
            _, line, a, b, stamp = item

            captured = datetime.now(timezone.utc)

            if captured >= dt(e["scheduled_at"]):
                continue

            cur = conn.execute("""
                INSERT OR IGNORE INTO odds_history (
                    event_id, match_date,
                    home_id, away_id,
                    home_team, away_team,
                    bookmaker, market_type,
                    line, home_or_over, away_or_under,
                    odds_as_of, captured_at
                ) VALUES (
                    ?,?,?,?,?,?,?,?,?,?,?,?,?
                )
            """, (
                eid,
                e["scheduled_at"],
                e["home_team"]["id"],
                e["away_team"]["id"],
                e["home_team"]["name"],
                e["away_team"]["name"],
                "sbobet",
                market,
                line, a, b,
                stamp,
                captured.isoformat()
            ))

            saved += cur.rowcount

            print(
                e["home_team"]["name"], "vs",
                e["away_team"]["name"],
                market, line, a, b
            )

        conn.commit()
        time.sleep(2)

    except Exception as exc:
        errors += 1
        print("ERROR:", eid, str(exc))

print("\n===== NBA ODDS =====")
print("Upcoming:", len(targets))
print("Matched:", matched)
print("New odds:", saved)
print("Errors:", errors)

for row in conn.execute("""
    SELECT market_type, COUNT(*)
    FROM odds_history
    GROUP BY market_type
"""):
    print(row)

conn.close()
