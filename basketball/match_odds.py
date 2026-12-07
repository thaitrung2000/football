import sqlite3
import re
from datetime import datetime

TEAMS = {
    1: ["Miami Heat", "M.Heat"],
    2: ["Boston Celtics", "B.Celtics"],
    3: ["Denver Nuggets", "D.Nuggets"],
    4: ["Los Angeles Lakers", "LA Lakers"],
    23: ["Atlanta Hawks", "A.Hawks"],
    24: ["Orlando Magic", "O.Magic"],
    25: ["Detroit Pistons", "D.Pistons"],
    26: ["New York Knicks", "N.Y.Knicks"],
    27: ["Chicago Bulls", "Chi.Bulls"],
    28: ["Houston Rockets", "H.Rockets"],
    30: ["LA Clippers", "L.A. Clippers",
         "Los Angeles Clippers"],
    31: ["Portland Trail Blazers", "Portland"],
    32: ["Sacramento Kings", "Sac.Kings"],
    33: ["Charlotte Hornets", "Hornets"],
    34: ["Toronto Raptors", "T.Raptors"],
    35: ["Cleveland Cavaliers", "Cle.Cavaliers"],
    36: ["Indiana Pacers", "In.Pacers"],
    37: ["San Antonio Spurs", "SA Spurs"],
    38: ["Oklahoma City Thunder", "Thunder"],
    39: ["Milwaukee Bucks", "M.Bucks"],
    40: ["Dallas Mavericks", "D.Mavericks"],
    41: ["Minnesota Timberwolves", "M.Timberwolves"],
    42: ["Memphis Grizzlies", "M.Grizzlies"],
    43: ["Golden State Warriors", "G.S.Warrior"],
    45: ["Utah Jazz"],
    46: ["Phoenix Suns", "P.Suns"],
    49: ["Brooklyn Nets"],
    50: ["Washington Wizards", "W.Wizards"],
    64: ["New Orleans Pelicans", "NO Pelicans"],
    71: ["Philadelphia 76ers", "Phi.76ers"]
}

def norm(name):
    return re.sub(r"[^a-z0-9]", "", name.lower())

aliases = {
    norm(name): tid
    for tid, names in TEAMS.items()
    for name in names
}

def dt(value):
    return datetime.fromisoformat(
        value.replace("Z", "+00:00")
    )

c = sqlite3.connect("basketball/data/nba.db")
c.row_factory = sqlite3.Row
fixtures = c.execute("SELECT * FROM matches").fetchall()
c.close()

o = sqlite3.connect("basketball/data/nba_odds.db")
o.row_factory = sqlite3.Row

o.execute("""
CREATE TABLE IF NOT EXISTS event_mapping (
    event_id TEXT PRIMARY KEY,
    match_id INTEGER UNIQUE,
    time_diff_minutes REAL
)
""")

events = o.execute("""
    SELECT DISTINCT event_id, home_team,
           away_team, match_date
    FROM odds_history
""").fetchall()

matched = 0
unmatched = 0

for e in events:
    h = aliases.get(norm(e["home_team"]))
    a = aliases.get(norm(e["away_team"]))

    if h is None or a is None:
        print("UNKNOWN TEAM:", e["home_team"],
              e["away_team"])
        unmatched += 1
        continue

    candidates = []

    for f in fixtures:
        if f["home_id"] != h or f["away_id"] != a:
            continue

        diff = abs(
            (dt(f["date"]) - dt(e["match_date"]))
            .total_seconds()
        ) / 60

        if diff <= 15:
            candidates.append((f, diff))

    if len(candidates) != 1:
        print("NO UNIQUE MATCH:", e["home_team"],
              e["away_team"], len(candidates))
        unmatched += 1
        continue

    f, diff = candidates[0]

    try:
        o.execute("""
            INSERT INTO event_mapping VALUES (?,?,?)
            ON CONFLICT(event_id) DO UPDATE SET
                match_id=excluded.match_id,
                time_diff_minutes=excluded.time_diff_minutes
        """, (e["event_id"], f["match_id"], diff))
    except sqlite3.IntegrityError:
        print("MAPPING CONFLICT:", e["event_id"])
        unmatched += 1
        continue

    matched += 1

    print("OK:", f["match_id"],
          f["home_team"], "vs", f["away_team"],
          "TIME DIFF:", diff)

o.commit()

print("\n===== NBA MAPPING =====")
print("Teams:", len(TEAMS))
print("Events:", len(events))
print("Matched:", matched)
print("Unmatched:", unmatched)

print("Matched odds:", o.execute("""
    SELECT COUNT(*)
    FROM odds_history h
    JOIN event_mapping m ON h.event_id=m.event_id
""").fetchone()[0])

o.close()
