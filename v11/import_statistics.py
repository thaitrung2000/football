import json
import sqlite3
import math
from pathlib import Path

ROOT = Path("v11/match_data")

conn = sqlite3.connect("v11/football_v11.db")
conn.execute("PRAGMA foreign_keys = ON")

errors = []

def load(path):
    return json.loads(path.read_text(encoding="utf-8"))

def number(value):
    if value is None:
        return None
    try:
        n = float(str(value).replace("%", "").strip())
        return n if math.isfinite(n) else None
    except (ValueError, TypeError):
        return None

def save_player(p):
    conn.execute("""
        INSERT INTO players VALUES (?, ?)
        ON CONFLICT(player_id)
        DO UPDATE SET name=excluded.name
    """, (p["id"], p.get("name")))

for folder in sorted(ROOT.iterdir()):

    if not folder.is_dir() or not folder.name.isdigit():
        continue

    mid = int(folder.name)

    fixture = conn.execute("""
        SELECT home_id, away_id, status
        FROM fixtures WHERE match_id=?
    """, (mid,)).fetchone()

    if not fixture or fixture[2] != "Finished":
        continue

    valid_teams = set(fixture[:2])

    for endpoint in ["matches", "lineups", "box-score"]:

        path = folder / f"{endpoint}.json"

        if not path.exists():
            continue

        try:
            data = load(path)

            with conn:

                if endpoint == "matches":

                    m = data[0] if isinstance(data, list) else data

                    assert m["id"] == mid
                    assert m["state"]["description"] == "Finished"

                    stats = m.get("statistics") or []

                    assert {t["team"]["id"] for t in stats} == valid_teams

                    conn.execute(
                        "DELETE FROM team_stats WHERE match_id=?",
                        (mid,)
                    )

                    for t in stats:
                        tid = t["team"]["id"]

                        for s in t["statistics"]:
                            conn.execute("""
                                INSERT OR REPLACE INTO team_stats
                                VALUES (?, ?, ?, ?)
                            """, (
                                mid, tid,
                                s["displayName"],
                                number(s.get("value"))
                            ))

                elif endpoint == "lineups":

                    assert {
                        data[k]["id"]
                        for k in ("homeTeam", "awayTeam")
                    } == valid_teams

                    conn.execute(
                        "DELETE FROM lineups WHERE match_id=?",
                        (mid,)
                    )

                    for key in ("homeTeam", "awayTeam"):

                        t = data[key]
                        tid = t["id"]

                        starters = [
                            p
                            for row in t["initialLineup"]
                            for p in row
                        ]

                        assert len({p["id"] for p in starters}) == 11

                        for group, starter in [
                            (starters, 1),
                            (t.get("substitutes") or [], 0)
                        ]:
                            for p in group:

                                save_player(p)

                                conn.execute("""
                                    INSERT OR IGNORE INTO lineups
                                    VALUES (?, ?, ?, ?, ?, ?)
                                """, (
                                    mid, tid, p["id"],
                                    t.get("formation"),
                                    p.get("position"),
                                    starter
                                ))

                elif endpoint == "box-score":

                    assert {
                        t["team"]["id"] for t in data
                    } == valid_teams

                    conn.execute(
                        "DELETE FROM player_stats WHERE match_id=?",
                        (mid,)
                    )

                    for t in data:

                        tid = t["team"]["id"]

                        for p in t["players"]:

                            save_player(p)

                            conn.execute("""
                                INSERT OR REPLACE INTO player_stats
                                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                            """, (
                                mid, tid, p["id"],
                                p.get("position"),
                                p.get("minutesPlayed"),
                                number(p.get("matchRating")),
                                p.get("isSubstitute"),
                                json.dumps(
                                    p.get("statistics"),
                                    ensure_ascii=False
                                )
                            ))

        except Exception as e:
            errors.append((mid, endpoint, repr(e)))

print("\n=== V11 STATISTICS ===")

for table in [
    "fixtures",
    "teams",
    "team_stats",
    "players",
    "lineups",
    "player_stats"
]:
    count = conn.execute(
        f"SELECT COUNT(*) FROM {table}"
    ).fetchone()[0]

    print(table, ":", count)

print("\n=== DATA COVERAGE ===")

for stat in [
    "Expected Goals",
    "Corners",
    "Shots on target",
    "Possession",
    "Big Chances Created"
]:
    n = conn.execute("""
        SELECT COUNT(DISTINCT match_id)
        FROM team_stats
        WHERE stat_name=?
        AND stat_value IS NOT NULL
    """, (stat,)).fetchone()[0]

    print(stat, ":", n)

for table in ["team_stats", "lineups", "player_stats"]:
    n = conn.execute(
        f"SELECT COUNT(DISTINCT match_id) FROM {table}"
    ).fetchone()[0]

    print("So tran co", table, ":", n)

print("\n=== KIEM TRA ===")
print("So loi:", len(errors))

for e in errors:
    print(e)

print("Integrity:", conn.execute(
    "PRAGMA integrity_check"
).fetchone()[0])

print("Foreign key errors:", len(
    conn.execute("PRAGMA foreign_key_check").fetchall()
))

conn.close()
print("HOAN TAT IMPORT V11")
