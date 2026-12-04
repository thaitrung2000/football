import sqlite3
import json
from collections import defaultdict
from datetime import datetime, timedelta

conn = sqlite3.connect("v11/football_v11.db")
conn.row_factory = sqlite3.Row

STATS = {
    "xg": "Expected Goals",
    "xa": "Expected Assists",
    "big_chances": "Big Chances Created",
    "sot": "Shots on target",
    "shots_off": "Shots off target",
    "blocked_shots": "Blocked shots",
    "corners": "Corners",
    "possession": "Possession",
    "passes": "Total passes",
    "successful_passes": "Successful passes",
    "tackles": "Tackles",
    "interceptions": "Interceptions",
    "clearances": "Clearances",
    "saves": "Goalkeeper saves",
    "fouls": "Fouls",
    "yellow": "Yellow cards",
    "red": "Red cards"
}

conn.execute("""
CREATE TABLE IF NOT EXISTS team_performance (
    match_id INTEGER,
    team_id INTEGER,
    history_count INTEGER,
    stats_count INTEGER,
    features TEXT,
    PRIMARY KEY(match_id, team_id)
)
""")

def dt(s):
    return datetime.fromisoformat(
        s.replace("Z", "+00:00")
    )

def avg(values):
    valid = [v for v in values if v is not None]
    return sum(valid) / len(valid) if valid else None

def divide(a, b):
    if a is None or b is None or b <= 0:
        return None
    return a / b

def subtract(a, b):
    if a is None or b is None:
        return None
    return a - b

stats = defaultdict(dict)

for r in conn.execute("SELECT * FROM team_stats"):
    stats[(r["match_id"], r["team_id"])][
        r["stat_name"]
    ] = r["stat_value"]

rows = conn.execute("""
    SELECT *
    FROM fixtures
    WHERE season=2026
      AND kickoff IS NOT NULL
""").fetchall()

history = defaultdict(list)

def extract(mid, tid, opp, gf, ga):

    own = stats.get((mid, tid), {})
    other = stats.get((mid, opp), {})

    result = {}

    for key, name in STATS.items():
        result[key] = own.get(name)
        result[key + "_against"] = other.get(name)

    shot_parts = [
        result["sot"],
        result["shots_off"],
        result["blocked_shots"]
    ]

    result["shots"] = (
        sum(shot_parts)
        if all(v is not None for v in shot_parts)
        else None
    )

    result["shot_accuracy"] = divide(
        result["sot"], result["shots"]
    )

    result["goal_conversion"] = divide(
        gf, result["shots"]
    )

    result["xg_per_shot"] = divide(
        result["xg"], result["shots"]
    )

    result["finishing_efficiency"] = subtract(
        gf, result["xg"]
    )

    result["defensive_efficiency"] = subtract(
        result["xg_against"], ga
    )

    result["xg_diff"] = subtract(
        result["xg"], result["xg_against"]
    )

    result["corner_diff"] = subtract(
        result["corners"],
        result["corners_against"]
    )

    result["pass_accuracy"] = divide(
        result["successful_passes"],
        result["passes"]
    )

    return result

for m in rows:

    if m["status"] != "Finished":
        continue

    if m["home_score"] is None or m["away_score"] is None:
        continue

    for tid, opp, gf, ga, venue in [
        (
            m["home_id"], m["away_id"],
            m["home_score"], m["away_score"], "home"
        ),
        (
            m["away_id"], m["home_id"],
            m["away_score"], m["home_score"], "away"
        )
    ]:
        history[tid].append({
            "date": dt(m["kickoff"]),
            "venue": venue,
            "features": extract(
                m["match_id"], tid, opp, gf, ga
            )
        })

for h in history.values():
    h.sort(key=lambda x: x["date"])

keys = list(extract(0, 0, 0, 0, 0))

count = 0
valid3 = 0
valid5 = 0
valid10 = 0

with conn:

    conn.execute("DELETE FROM team_performance")

    for m in rows:

        cutoff = dt(m["kickoff"])
        coverage = []

        for tid, venue in [
            (m["home_id"], "home"),
            (m["away_id"], "away")
        ]:

            past = [
                h for h in history[tid]
                if h["date"] + timedelta(hours=3)
                <= cutoff
            ]

            venue_past = [
                h for h in past
                if h["venue"] == venue
            ]

            features = {}

            for label, subset in [
                ("last3", past[-3:]),
                ("last5", past[-5:]),
                ("last10", past[-10:]),
                ("season", past),
                ("venue5", venue_past[-5:])
            ]:

                for key in keys:

                    values = [
                        h["features"][key]
                        for h in subset
                    ]

                    features[f"{label}_{key}"] = avg(values)

                    features[f"{label}_{key}_n"] = sum(
                        v is not None for v in values
                    )

            n = sum(
                h["features"]["xg"] is not None
                and h["features"]["xg_against"] is not None
                for h in past
            )

            conn.execute("""
                INSERT INTO team_performance
                VALUES (?, ?, ?, ?, ?)
            """, (
                m["match_id"],
                tid,
                len(past),
                n,
                json.dumps(features, allow_nan=False)
            ))

            coverage.append(n)
            count += 1

        valid3 += min(coverage) >= 3
        valid5 += min(coverage) >= 5
        valid10 += min(coverage) >= 10

print("=== V11 TEAM PERFORMANCE ===")
print("Tong tran:", len(rows))
print("So ban ghi:", count)
print("Chi so goc:", len(keys))
print("So features:", len(features))
print("Hai doi co >= 3 tran xG:", valid3)
print("Hai doi co >= 5 tran xG:", valid5)
print("Hai doi co >= 10 tran xG:", valid10)

print("Integrity:", conn.execute(
    "PRAGMA integrity_check"
).fetchone()[0])

conn.close()
print("HOAN TAT V11 TEAM PERFORMANCE")
