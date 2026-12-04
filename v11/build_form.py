import sqlite3
import json
from collections import defaultdict
from datetime import datetime

DB = "v11/football_v11.db"

conn = sqlite3.connect(DB)
conn.row_factory = sqlite3.Row

conn.execute("""
CREATE TABLE IF NOT EXISTS team_form (
    match_id INTEGER NOT NULL,
    team_id INTEGER NOT NULL,
    history_count INTEGER,
    features TEXT NOT NULL,
    PRIMARY KEY(match_id, team_id)
)
""")

rows = conn.execute("""
    SELECT *
    FROM fixtures
    WHERE kickoff IS NOT NULL
    ORDER BY kickoff, match_id
""").fetchall()

history = defaultdict(list)

def summarize(matches):
    n = len(matches)

    if not n:
        return {
            "played": 0,
            "points_avg": None,
            "goals_for_avg": None,
            "goals_against_avg": None,
            "goal_diff_avg": None,
            "win_rate": None,
            "draw_rate": None,
            "loss_rate": None,
            "clean_sheet_rate": None,
            "failed_to_score_rate": None,
            "btts_rate": None,
            "over25_rate": None
        }

    wins = sum(m["gf"] > m["ga"] for m in matches)
    draws = sum(m["gf"] == m["ga"] for m in matches)
    losses = n - wins - draws

    gf = sum(m["gf"] for m in matches)
    ga = sum(m["ga"] for m in matches)

    return {
        "played": n,
        "points_avg": (wins * 3 + draws) / n,
        "goals_for_avg": gf / n,
        "goals_against_avg": ga / n,
        "goal_diff_avg": (gf - ga) / n,
        "win_rate": wins / n,
        "draw_rate": draws / n,
        "loss_rate": losses / n,
        "clean_sheet_rate": sum(
            m["ga"] == 0 for m in matches
        ) / n,
        "failed_to_score_rate": sum(
            m["gf"] == 0 for m in matches
        ) / n,
        "btts_rate": sum(
            m["gf"] > 0 and m["ga"] > 0
            for m in matches
        ) / n,
        "over25_rate": sum(
            m["gf"] + m["ga"] > 2
            for m in matches
        ) / n
    }

def dt(value):
    return datetime.fromisoformat(
        value.replace("Z", "+00:00")
    )

for m in rows:

    if (
        m["status"] != "Finished"
        or m["home_score"] is None
        or m["away_score"] is None
    ):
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
            "match_id": m["match_id"],
            "date": dt(m["kickoff"]),
            "opponent": opp,
            "league_id": m["league_id"],
            "gf": gf,
            "ga": ga,
            "venue": venue
        })

for h in history.values():
    h.sort(key=lambda x: x["date"])

count = 0
valid5 = 0
valid10 = 0

with conn:

    conn.execute("DELETE FROM team_form")

    for m in rows:

        kickoff = dt(m["kickoff"])
        counts = []

        for tid, venue in [
            (m["home_id"], "home"),
            (m["away_id"], "away")
        ]:

            past = [
                h for h in history[tid]
                if h["date"] < kickoff
                and h["match_id"] != m["match_id"]
            ]

            same_venue = [
                h for h in past
                if h["venue"] == venue
            ]

            same_league = [
                h for h in past
                if h["league_id"] == m["league_id"]
            ]

            features = {}

            for name, subset in [
                ("last3", past[-3:]),
                ("last5", past[-5:]),
                ("last10", past[-10:]),
                ("season", past),
                ("venue5", same_venue[-5:]),
                ("venue_season", same_venue),
                ("league_season", same_league)
            ]:
                for k, v in summarize(subset).items():
                    features[f"{name}_{k}"] = v

            features["rest_days"] = (
                (kickoff - past[-1]["date"])
                .total_seconds() / 86400
                if past else None
            )

            for days in [7, 14, 30]:
                features[f"matches_last{days}days"] = sum(
                    0 < (kickoff - h["date"])
                    .total_seconds() / 86400 <= days
                    for h in past
                )

            conn.execute("""
                INSERT INTO team_form
                VALUES (?, ?, ?, ?)
            """, (
                m["match_id"],
                tid,
                len(past),
                json.dumps(features, allow_nan=False)
            ))

            counts.append(len(past))
            count += 1

        valid5 += min(counts) >= 5
        valid10 += min(counts) >= 10

print("=== V11 TEAM FORM ===")
print("Tong tran:", len(rows))
print("So ban ghi phong do:", count)
print("Tran hai doi co >= 5 tran:", valid5)
print("Tran hai doi co >= 10 tran:", valid10)
print("So features:", len(features))
print("Integrity:", conn.execute(
    "PRAGMA integrity_check"
).fetchone()[0])

conn.close()
print("HOAN TAT V11 TEAM FORM")
