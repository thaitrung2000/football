import os
import json
import sqlite3
import requests
import time
from pathlib import Path

BASE = "https://nba.highlightly.net"
HEADERS = {
    "x-rapidapi-key": os.environ["HIGHLIGHTLY_API_KEY"]
}

MAX_REQUESTS = 30
RESERVE_QUOTA = 30

path = Path("basketball/data")
rows = json.loads(
    (path / "fixtures.json").read_text(encoding="utf-8")
)

rows = [
    m for m in rows
    if m["league"] == "NBA"
    and m["season"] == 2027
    and m["homeTeam"]["id"] != 1495166
    and m["awayTeam"]["id"] != 1495166
]

conn = sqlite3.connect(path / "nba.db")

conn.execute("""
CREATE TABLE IF NOT EXISTS matches (
    match_id INTEGER PRIMARY KEY,
    date TEXT,
    season INTEGER,
    status TEXT,
    home_id INTEGER,
    away_id INTEGER,
    home_team TEXT,
    away_team TEXT,
    home_score INTEGER,
    away_score INTEGER,
    raw_json TEXT
)
""")

conn.execute("""
CREATE TABLE IF NOT EXISTS team_stats (
    match_id INTEGER,
    team_id INTEGER,
    side TEXT,
    stats_json TEXT,
    PRIMARY KEY (match_id, team_id)
)
""")

for m in rows:
    state = m["state"]
    score = state.get("score") or {}
    hs = score.get("homeTeam") or []
    aws = score.get("awayTeam") or []

    finished = state["description"] == "Finished"

    conn.execute("""
        INSERT OR REPLACE INTO matches
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        m["id"], m["date"], m["season"],
        state["description"],
        m["homeTeam"]["id"], m["awayTeam"]["id"],
        m["homeTeam"]["displayName"],
        m["awayTeam"]["displayName"],
        sum(hs) if finished and hs else None,
        sum(aws) if finished and aws else None,
        json.dumps(m)
    ))

conn.commit()

done = {
    r[0] for r in conn.execute("""
        SELECT match_id FROM team_stats
        GROUP BY match_id
        HAVING COUNT(*) = 2
    """)
}

finished = sorted(
    [m for m in rows
     if m["state"]["description"] == "Finished"],
    key=lambda m: m["date"]
)

used = 0
success = 0
errors = 0

finished = [
    m for m in finished
    if m["date"][:19] >= "2026-10-21T00:00:00"
]

for m in finished:
    mid = m["id"]

    if mid in done:
        continue

    if used >= MAX_REQUESTS:
        break

    quota = -1
    try:
        used += 1

        r = requests.get(
            f"{BASE}/matches/{mid}",
            headers=HEADERS,
            timeout=30
        )

        quota = int(r.headers.get(
            "x-ratelimit-requests-remaining", -1
        ))

        print(mid, "HTTP:", r.status_code,
              "Quota:", quota, flush=True)

        if r.status_code == 429:
            break

        r.raise_for_status()
        data = r.json()

        if isinstance(data, list):
            data = data[0]

        if data["id"] != mid:
            raise ValueError("Wrong match ID")

        stats = data["matchStatistics"]
        records = []

        for side in ("homeTeam", "awayTeam"):
            values = {
                x["name"]: x["value"]
                for x in stats[side]["statistics"]
            }

            required = {
                "Field Goals Attempted",
                "Field Goals Made",
                "Free Throws Attempted",
                "Offensive Rebounds",
                "Defensive Rebounds",
                "3PT Made",
                "Total Turnovers",
                "Free Throws Made"
            }

            if not required.issubset(values):
                raise ValueError("Missing statistics")

            records.append((
                mid,
                m[side]["id"],
                side,
                json.dumps(values)
            ))

        with conn:
            conn.executemany("""
                INSERT OR REPLACE INTO team_stats
                VALUES (?, ?, ?, ?)
            """, records)

        success += 1

        if 0 <= quota <= RESERVE_QUOTA:
            print("DUNG DE GIU QUOTA")
            break

        time.sleep(0.3)

    except Exception as e:
        errors += 1
        print("ERROR:", mid, str(e))
        if 0 <= quota <= RESERVE_QUOTA:
            print("DUNG DE GIU QUOTA")
            break

print("\n===== NBA STATS =====")
print("Fixtures:", len(rows))
print("Finished:", len(finished))
print("Requests:", used)
print("New success:", success)
print("Errors:", errors)
print("Stats rows:", conn.execute(
    "SELECT COUNT(*) FROM team_stats"
).fetchone()[0])
print("Complete matches:", conn.execute("""
    SELECT COUNT(*) FROM (
        SELECT match_id FROM team_stats
        GROUP BY match_id HAVING COUNT(*) = 2
    )
""").fetchone()[0])

conn.close()
