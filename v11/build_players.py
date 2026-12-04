import sqlite3
import json
import math
from collections import defaultdict
from datetime import datetime, timedelta

conn = sqlite3.connect("v11/football_v11.db")
conn.row_factory = sqlite3.Row

conn.execute("""
CREATE TABLE IF NOT EXISTS team_players (
    match_id INTEGER,
    team_id INTEGER,
    lineup_history INTEGER,
    player_history INTEGER,
    features TEXT,
    PRIMARY KEY(match_id, team_id)
)
""")

def dt(s):
    return datetime.fromisoformat(
        s.replace("Z", "+00:00")
    )

def num(v):
    if v is None:
        return None
    try:
        x = float(str(v).replace("%", "").strip())
        return x if math.isfinite(x) else None
    except (ValueError, TypeError):
        return None

def avg(values):
    values = [v for v in values if v is not None]
    return sum(values) / len(values) if values else None

def total(values):
    values = [v for v in values if v is not None]
    return sum(values) if values else None

players = defaultdict(list)
lineups = defaultdict(list)

for r in conn.execute("SELECT * FROM player_stats"):

    p = dict(r)
    p["stats"] = json.loads(p["raw_stats"] or "{}") or {}

    players[(r["match_id"], r["team_id"])].append(p)

for r in conn.execute("""
    SELECT * FROM lineups
    WHERE is_starter=1
"""):
    lineups[(r["match_id"], r["team_id"])].append(dict(r))

rows = conn.execute("""
    SELECT *
    FROM fixtures
    WHERE season=2026
    AND kickoff IS NOT NULL
""").fetchall()

history = defaultdict(list)

for m in rows:

    if m["status"] != "Finished":
        continue

    for tid in (m["home_id"], m["away_id"]):

        key = (m["match_id"], tid)

        history[tid].append({
            "date": dt(m["kickoff"]),
            "players": players.get(key, []),
            "lineup": lineups.get(key, [])
        })

for h in history.values():
    h.sort(key=lambda x: x["date"])

STAT_KEYS = [
    "expectedGoals",
    "expectedAssists",
    "goalsScored",
    "assists",
    "shotsTotal",
    "shotsOnTarget",
    "passesKey",
    "passesSuccessful",
    "tacklesTotal",
    "interceptionsTotal",
    "duelsWon",
    "duelsLost",
    "dribblesSuccessful",
    "goalsSaved",
    "cardsYellow",
    "cardsRed"
]

POSITIONS = [
    "Goalkeeper",
    "Defender",
    "Midfielder",
    "Forward"
]

def played_players(h):
    return [
        p for p in h["players"]
        if (num(p["minutes"]) or 0) > 0
    ]

def summarize(subset):

    f = {}

    active = [
        p
        for h in subset
        for p in played_players(h)
    ]

    f["rating_avg"] = avg([
        num(p["rating"]) for p in active
    ])

    f["rating_coverage"] = sum(
        num(p["rating"]) is not None for p in active
    )

    for pos in POSITIONS:

        group = [
            p for p in active
            if p["position"] == pos
        ]

        f[pos.lower() + "_rating"] = avg([
            num(p["rating"]) for p in group
        ])

    for key in STAT_KEYS:

        values = []

        for h in subset:

            ps = played_players(h)

            values.append(total([
                num(p["stats"].get(key))
                for p in ps
            ]))

        f[key + "_avg"] = avg(values)

        f[key + "_coverage"] = sum(
            v is not None for v in values
        )

    f["goalkeeper_prevented"] = avg([
        num(p["stats"].get("expectedGoalsPrevented"))
        for p in active
        if p["position"] == "Goalkeeper"
    ])

    return f

count = 0
valid1 = 0
valid3 = 0
valid5 = 0

with conn:

    conn.execute("DELETE FROM team_players")

    for m in rows:

        cutoff = dt(m["kickoff"])
        coverage = []

        for tid in (m["home_id"], m["away_id"]):

            past = [
                h for h in history[tid]
                if h["date"] + timedelta(hours=3)
                <= cutoff
            ]

            f = {}

            for label, subset in [
                ("last1", past[-1:]),
                ("last3", past[-3:]),
                ("last5", past[-5:]),
                ("season", past)
            ]:

                for k, v in summarize(subset).items():
                    f[f"{label}_{k}"] = v

            latest = past[-1] if past else {}

            previous = past[-2] if len(past) >= 2 else {}

            xi1 = {
                p["player_id"]
                for p in latest.get("lineup", [])
            }

            xi2 = {
                p["player_id"]
                for p in previous.get("lineup", [])
            }

            f["previous_lineup_valid"] = int(len(xi1) == 11)

            f["lineup_retained"] = (
                len(xi1 & xi2)
                if len(xi1) == len(xi2) == 11
                else None
            )

            f["lineup_changes"] = (
                11 - len(xi1 & xi2)
                if len(xi1) == len(xi2) == 11
                else None
            )

            formations1 = {
                p["formation"]
                for p in latest.get("lineup", [])
                if p["formation"]
            }

            formations2 = {
                p["formation"]
                for p in previous.get("lineup", [])
                if p["formation"]
            }

            f["formation_changed"] = (
                int(formations1 != formations2)
                if len(formations1) == len(formations2) == 1
                else None
            )

            for days in [7, 14, 30]:

                recent = [
                    h for h in past
                    if (cutoff - h["date"]).total_seconds()
                    <= days * 86400
                ]

                workloads = []

                if len(xi1) == 11 and recent:

                    for pid in xi1:

                        minutes = []

                        for h in recent:

                            ps = played_players(h)

                            if not ps:
                                minutes = []
                                break

                            found = [
                                num(p["minutes"])
                                for p in ps
                                if p["player_id"] == pid
                            ]

                            minutes.append(
                                sum(v for v in found if v is not None)
                            )

                        if len(minutes) == len(recent):
                            workloads.append(sum(minutes))

                f[f"starter_minutes_{days}d"] = (
                    avg(workloads)
                    if len(workloads) == 11
                    else None
                )

            lineup_count = sum(
                len(h["lineup"]) == 11
                for h in past
            )

            player_count = sum(
                bool(played_players(h))
                for h in past
            )

            conn.execute("""
                INSERT INTO team_players
                VALUES (?, ?, ?, ?, ?)
            """, (
                m["match_id"],
                tid,
                lineup_count,
                player_count,
                json.dumps(f, allow_nan=False)
            ))

            coverage.append(player_count)
            count += 1

        valid1 += min(coverage) >= 1
        valid3 += min(coverage) >= 3
        valid5 += min(coverage) >= 5

print("=== V11 TEAM PLAYERS ===")
print("Tong tran:", len(rows))
print("So ban ghi:", count)
print("So features:", len(f))
print("Hai doi co >= 1 tran player:", valid1)
print("Hai doi co >= 3 tran player:", valid3)
print("Hai doi co >= 5 tran player:", valid5)

print("Integrity:", conn.execute(
    "PRAGMA integrity_check"
).fetchone()[0])

conn.close()
print("HOAN TAT V11 TEAM PLAYERS")
