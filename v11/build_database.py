import sqlite3
import json
import re
from pathlib import Path

ROOT = Path("v11")
DB = ROOT / "football_v11.db"

conn = sqlite3.connect(DB)
conn.execute("PRAGMA foreign_keys = ON")

conn.executescript("""
CREATE TABLE IF NOT EXISTS teams (
    team_id INTEGER PRIMARY KEY,
    name TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS fixtures (
    match_id INTEGER PRIMARY KEY,
    league_id INTEGER NOT NULL,
    league TEXT,
    season INTEGER CHECK(season = 2026),
    round TEXT,
    kickoff TEXT,
    status TEXT,
    home_id INTEGER REFERENCES teams(team_id),
    away_id INTEGER REFERENCES teams(team_id),
    home_score INTEGER,
    away_score INTEGER,
    raw_json TEXT
);

CREATE TABLE IF NOT EXISTS team_stats (
    match_id INTEGER REFERENCES fixtures(match_id),
    team_id INTEGER REFERENCES teams(team_id),
    stat_name TEXT,
    stat_value REAL,
    PRIMARY KEY(match_id, team_id, stat_name)
);

CREATE TABLE IF NOT EXISTS players (
    player_id INTEGER PRIMARY KEY,
    name TEXT
);

CREATE TABLE IF NOT EXISTS lineups (
    match_id INTEGER REFERENCES fixtures(match_id),
    team_id INTEGER REFERENCES teams(team_id),
    player_id INTEGER REFERENCES players(player_id),
    formation TEXT,
    position TEXT,
    is_starter INTEGER,
    PRIMARY KEY(match_id, team_id, player_id)
);

CREATE TABLE IF NOT EXISTS player_stats (
    match_id INTEGER REFERENCES fixtures(match_id),
    team_id INTEGER REFERENCES teams(team_id),
    player_id INTEGER REFERENCES players(player_id),
    position TEXT,
    minutes INTEGER,
    rating REAL,
    is_substitute INTEGER,
    raw_stats TEXT,
    PRIMARY KEY(match_id, team_id, player_id)
);

CREATE INDEX IF NOT EXISTS idx_fixture_date
ON fixtures(kickoff);

CREATE INDEX IF NOT EXISTS idx_fixture_home
ON fixtures(home_id, kickoff);

CREATE INDEX IF NOT EXISTS idx_fixture_away
ON fixtures(away_id, kickoff);
""")

matches = {}

paths = sorted(
    (ROOT / "fixtures").glob("*.json"),
    key=lambda p: (
        not p.stem.endswith("_partial"),
        p.name
    )
)

for path in paths:
    rows = json.loads(path.read_text(encoding="utf-8"))

    for m in rows:
        if m.get("league", {}).get("season") != 2026:
            continue

        old = matches.get(m["id"])

        if old:
            if (
                old.get("state", {}).get("description") == "Finished"
                and m.get("state", {}).get("description") != "Finished"
            ):
                continue

        matches[m["id"]] = m

invalid_scores = 0

with conn:
    for mid, m in matches.items():

        home = m["homeTeam"]
        away = m["awayTeam"]
        league = m["league"]
        state = m.get("state", {})
        status = state.get("description")

        for team in (home, away):
            conn.execute("""
                INSERT INTO teams VALUES (?, ?)
                ON CONFLICT(team_id)
                DO UPDATE SET name=excluded.name
            """, (team["id"], team["name"]))

        hs = None
        aws = None

        if status == "Finished":
            score = (state.get("score") or {}).get("current")
            result = re.fullmatch(
                r"\s*(\d+)\s*-\s*(\d+)\s*",
                str(score)
            )

            if result:
                hs, aws = map(int, result.groups())
            else:
                invalid_scores += 1

        conn.execute("""
            INSERT INTO fixtures VALUES (
                ?,?,?,?,?,?,?,?,?,?,?,?
            )
            ON CONFLICT(match_id) DO UPDATE SET
                league_id=excluded.league_id,
                league=excluded.league,
                season=excluded.season,
                round=excluded.round,
                kickoff=excluded.kickoff,
                status=excluded.status,
                home_id=excluded.home_id,
                away_id=excluded.away_id,
                home_score=excluded.home_score,
                away_score=excluded.away_score,
                raw_json=excluded.raw_json
        """, (
            mid,
            league["id"],
            league["name"],
            league["season"],
            m.get("round"),
            m.get("date"),
            status,
            home["id"],
            away["id"],
            hs,
            aws,
            json.dumps(m, ensure_ascii=False)
        ))

print("\n=== V11 DATABASE ===")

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

print("\n=== THEO GIAI DAU ===")

for row in conn.execute("""
    SELECT league,
           COUNT(*),
           SUM(CASE WHEN status='Finished'
                    THEN 1 ELSE 0 END)
    FROM fixtures
    GROUP BY league
"""):
    print(row)

print("\n=== KIEM TRA ===")
print("Tran loi ty so:", invalid_scores)
print("Integrity:", conn.execute(
    "PRAGMA integrity_check"
).fetchone()[0])

print("Foreign key errors:", len(
    conn.execute("PRAGMA foreign_key_check").fetchall()
))

conn.close()

print("Database:", DB)
print("HOAN TAT V11 DATABASE")
