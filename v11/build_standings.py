import sqlite3
from collections import defaultdict
from datetime import datetime, timedelta

conn = sqlite3.connect("v11/football_v11.db")
conn.row_factory = sqlite3.Row

LEAGUES = {
    33973, 119924, 67162, 115669, 52695, 160772, 262041, 262892, 2486, 3337, 722432
}

conn.execute("""
CREATE TABLE IF NOT EXISTS standings (
    match_id INTEGER,
    team_id INTEGER,
    league_id INTEGER,
    rank INTEGER,
    played INTEGER,
    wins INTEGER,
    draws INTEGER,
    losses INTEGER,
    points INTEGER,
    goals_for INTEGER,
    goals_against INTEGER,
    goal_diff INTEGER,
    points_per_game REAL,
    gap_to_top INTEGER,
    league_size INTEGER,
    PRIMARY KEY(match_id, team_id)
)
""")

def dt(s):
    return datetime.fromisoformat(
        s.replace("Z", "+00:00")
    )

def empty():
    return {
        "played": 0,
        "wins": 0,
        "draws": 0,
        "losses": 0,
        "points": 0,
        "gf": 0,
        "ga": 0
    }

def update(t, gf, ga):
    t["played"] += 1
    t["gf"] += gf
    t["ga"] += ga

    if gf > ga:
        t["wins"] += 1
        t["points"] += 3
    elif gf == ga:
        t["draws"] += 1
        t["points"] += 1
    else:
        t["losses"] += 1

rows = conn.execute("""
    SELECT *
    FROM fixtures
    WHERE season=2026
      AND kickoff IS NOT NULL
      AND (
                round LIKE 'Regular Season%'
                OR (
                    league_id IN (2486, 3337, 722432)
                    AND round LIKE 'League Stage%'
                )
            )
    ORDER BY kickoff, match_id
""").fetchall()

groups = defaultdict(list)

for m in rows:
    if m["league_id"] in LEAGUES:
        groups[m["league_id"]].append(m)

count = 0

with conn:

    conn.execute("DELETE FROM standings")

    for lid, matches in groups.items():

        teams = {
            tid
            for m in matches
            for tid in (m["home_id"], m["away_id"])
        }

        finished = [
            m for m in matches
            if m["status"] == "Finished"
            and m["home_score"] is not None
            and m["away_score"] is not None
        ]

        for m in matches:

            table = {tid: empty() for tid in teams}

            cutoff = dt(m["kickoff"])

            for h in finished:

                # Conservative availability buffer
                if dt(h["kickoff"]) + timedelta(hours=3) > cutoff:
                    continue

                update(
                    table[h["home_id"]],
                    h["home_score"],
                    h["away_score"]
                )

                update(
                    table[h["away_id"]],
                    h["away_score"],
                    h["home_score"]
                )

            def ranking(t):
                return (
                    t["points"],
                    t["gf"] - t["ga"],
                    t["gf"]
                )

            top_points = max(
                t["points"] for t in table.values()
            )

            for tid in (m["home_id"], m["away_id"]):

                t = table[tid]

                rank = 1 + sum(
                    ranking(other) > ranking(t)
                    for other in table.values()
                )

                conn.execute("""
                    INSERT INTO standings VALUES (
                        ?,?,?,?,?,?,?,?,?,?,?,?,?,?,?
                    )
                """, (
                    m["match_id"],
                    tid,
                    lid,
                    rank if t["played"] else None,
                    t["played"],
                    t["wins"],
                    t["draws"],
                    t["losses"],
                    t["points"],
                    t["gf"],
                    t["ga"],
                    t["gf"] - t["ga"],
                    t["points"] / t["played"]
                    if t["played"] else None,
                    top_points - t["points"],
                    len(teams)
                ))

                count += 1

print("=== V11 STANDINGS ===")
print("So giai:", len(groups))
print("So ban ghi:", count)

for r in conn.execute("""
    SELECT f.league,
           COUNT(DISTINCT s.match_id),
           COUNT(*),
           MAX(s.league_size)
    FROM standings s
    JOIN fixtures f ON f.match_id=s.match_id
    GROUP BY f.league
"""):
    print(tuple(r))

print("\n=== KIEM TRA ===")

print("Loi diem:", conn.execute("""
    SELECT COUNT(*) FROM standings
    WHERE points != wins * 3 + draws
""").fetchone()[0])

print("Loi so tran:", conn.execute("""
    SELECT COUNT(*) FROM standings
    WHERE played != wins + draws + losses
""").fetchone()[0])

print("Loi hieu so:", conn.execute("""
    SELECT COUNT(*) FROM standings
    WHERE goal_diff != goals_for - goals_against
""").fetchone()[0])

print("Integrity:", conn.execute(
    "PRAGMA integrity_check"
).fetchone()[0])

conn.close()
print("HOAN TAT V11 STANDINGS")
