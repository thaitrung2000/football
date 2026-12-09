import json
from pathlib import Path

BASE = Path(__file__).resolve().parent

LEAGUES = {
    1639: 33973,
    1437: 115669,
    1134: 119924,
    188: 67162,
    13722: 160772,
    12923: 262041,
    15476: 262892,
    1112: 52695,
    13014: 2486,
    13115: 3337,
    178128: 722432,
}

path = BASE / "isports_teams.json"

teams = json.loads(
    path.read_text(encoding="utf-8")
) if path.exists() else {}

before = len(teams)

fixtures = json.loads(
    (BASE / "basic_fixtures.json").read_text(
        encoding="utf-8"
    )
)

for f in fixtures:
    league = int(f["leagueId"])

    if league not in LEAGUES:
        continue

    for side in ("home", "away"):
        tid = str(f.get(side + "Id") or "").strip()
        name = str(f.get(side + "Name") or "").strip()

        if not tid or tid == "0" or not name:
            continue

        item = teams.setdefault(tid, {
            "id": tid,
            "names": [],
            "leagues": []
        })

        if name not in item["names"]:
            item["names"].append(name)

        if league not in item["leagues"]:
            item["leagues"].append(league)

path.write_text(
    json.dumps(teams, ensure_ascii=False, indent=2,
               sort_keys=True),
    encoding="utf-8"
)

print("=== ISPORTS TEAM INVENTORY ===")
print("TEAMS BEFORE:", before)
print("NEW TEAMS:", len(teams) - before)
print("TOTAL TEAMS:", len(teams))

for league in LEAGUES:
    count = sum(
        league in t["leagues"]
        for t in teams.values()
    )
    print("LEAGUE:", league, "TEAMS:", count)

print("EXTRA API CALLS: 0")
print("TELEGRAM: OFF")
