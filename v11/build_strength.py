import sqlite3
import json
import heapq
from collections import defaultdict
from datetime import datetime, timedelta

conn = sqlite3.connect("v11/football_v11.db")
conn.row_factory = sqlite3.Row

BASE_ELO = 1500.0
HOME_ADV = 60.0
K = 24.0

conn.execute("""
CREATE TABLE IF NOT EXISTS team_strength (
    match_id INTEGER NOT NULL,
    team_id INTEGER NOT NULL,
    elo REAL,
    opponent_elo REAL,
    elo_diff REAL,
    expected_score REAL,
    history_count INTEGER,
    features TEXT,
    PRIMARY KEY(match_id, team_id)
)
""")

def dt(s):
    return datetime.fromisoformat(
        s.replace("Z", "+00:00")
    )

def avg(values):
    return sum(values) / len(values) if values else None

rows = conn.execute("""
    SELECT *
    FROM fixtures
    WHERE season=2026
    AND kickoff IS NOT NULL
""").fetchall()

rows = sorted(
    rows,
    key=lambda m: (dt(m["kickoff"]), m["match_id"])
)

elo = defaultdict(lambda: BASE_ELO)
history = defaultdict(list)
pending = []

count = 0
finished = 0

def settle_until(cutoff):
    global finished

    while pending and pending[0][0] <= cutoff:

        _, mid, h, a, eh, ea, expected, actual = (
            heapq.heappop(pending)
        )

        change = K * (actual - expected)

        elo[h] += change
        elo[a] -= change

        history[h].append({
            "opponent_elo": ea,
            "actual": actual,
            "expected": expected,
            "change": change
        })

        history[a].append({
            "opponent_elo": eh,
            "actual": 1 - actual,
            "expected": 1 - expected,
            "change": -change
        })

        finished += 1

with conn:

    conn.execute("DELETE FROM team_strength")

    for m in rows:

        kickoff = dt(m["kickoff"])

        settle_until(kickoff)

        h = m["home_id"]
        a = m["away_id"]

        eh = elo[h]
        ea = elo[a]

        expected = 1 / (
            1 + 10 ** ((ea - eh - HOME_ADV) / 400)
        )

        for tid, own, opp, exp in [
            (h, eh, ea, expected),
            (a, ea, eh, 1 - expected)
        ]:

            features = {}

            for n in [3, 5, 10]:

                past = history[tid][-n:]

                features[f"last{n}_opponent_elo"] = avg([
                    x["opponent_elo"] for x in past
                ])

                features[f"last{n}_actual_score"] = avg([
                    x["actual"] for x in past
                ])

                features[f"last{n}_expected_score"] = avg([
                    x["expected"] for x in past
                ])

                features[f"last{n}_performance"] = avg([
                    x["actual"] - x["expected"]
                    for x in past
                ])

                features[f"last{n}_elo_change"] = avg([
                    x["change"] for x in past
                ])

            conn.execute("""
                INSERT INTO team_strength
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                m["match_id"],
                tid,
                own,
                opp,
                own - opp,
                exp,
                len(history[tid]),
                json.dumps(features, allow_nan=False)
            ))

            count += 1

        if (
            m["status"] == "Finished"
            and m["home_score"] is not None
            and m["away_score"] is not None
        ):

            hs = m["home_score"]
            aws = m["away_score"]

            actual = (
                1.0 if hs > aws
                else 0.5 if hs == aws
                else 0.0
            )

            heapq.heappush(pending, (
                kickoff + timedelta(hours=3),
                m["match_id"],
                h, a, eh, ea, expected, actual
            ))

    settle_until(datetime.max.replace(
        tzinfo=rows[0]["kickoff"] and dt(rows[0]["kickoff"]).tzinfo
    ))

print("=== V11 TEAM STRENGTH ===")
print("Tong tran:", len(rows))
print("So ban ghi:", count)
print("Tran cap nhat Elo:", finished)
print("So doi:", len(elo))
print("Elo min:", round(min(elo.values()), 2))
print("Elo max:", round(max(elo.values()), 2))
print("Elo trung binh:", round(avg(list(elo.values())), 2))

print("\n=== TOP 20 ELO ===")

for tid, rating in sorted(
    elo.items(),
    key=lambda x: x[1],
    reverse=True
)[:20]:

    name = conn.execute("""
        SELECT name FROM teams WHERE team_id=?
    """, (tid,)).fetchone()

    print(
        name[0] if name else tid,
        round(rating, 2),
        "| Matches:", len(history[tid])
    )

print("\nIntegrity:", conn.execute(
    "PRAGMA integrity_check"
).fetchone()[0])

conn.close()
print("HOAN TAT V11 TEAM STRENGTH")
