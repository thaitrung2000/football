import json
from pathlib import Path
from collections import Counter

ROOT = Path("v11/match_data")
counts = Counter()
total = 0

def load(folder, name):
    f = folder / f"{name}.json"
    if not f.exists():
        return None
    return json.loads(f.read_text(encoding="utf-8"))

for folder in sorted(ROOT.iterdir()):
    if not folder.is_dir():
        continue

    fixture = load(folder, "fixture")
    match = load(folder, "matches")
    lineup = load(folder, "lineups")
    players = load(folder, "box-score")

    if not fixture:
        continue

    total += 1

    if isinstance(match, list):
        match = match[0] if match else {}

    match = match or {}
    lineup = lineup or {}

    stats = {}

    for team in match.get("statistics", []):
        tid = team.get("team", {}).get("id")
        stats[tid] = {
            s["displayName"]: s.get("value")
            for s in team.get("statistics", [])
        }

    hid = fixture["homeTeam"]["id"]
    aid = fixture["awayTeam"]["id"]

    h = stats.get(hid, {})
    a = stats.get(aid, {})

    def both(key):
        return h.get(key) is not None and a.get(key) is not None

    def valid_lineup(side):
        rows = lineup.get(side, {}).get("initialLineup", [])
        return sum(len(row) for row in rows) == 11

    player_groups = players if isinstance(players, list) else []

    player_ids = {
        g.get("team", {}).get("id")
        for g in player_groups
        if g.get("players")
    }

    all_players = [
        p for g in player_groups
        for p in g.get("players", [])
        if (p.get("minutesPlayed") or 0) > 0
    ]

    checks = {
        "TEAM_STATS": bool(h and a),
        "XG": both("Expected Goals"),
        "CORNERS": both("Corners"),
        "SHOTS": all(both(k) for k in [
            "Shots on target",
            "Shots off target",
            "Blocked shots"
        ]),
        "POSSESSION": both("Possession"),
        "LINEUP": (
            valid_lineup("homeTeam")
            and valid_lineup("awayTeam")
        ),
        "FORMATION": all(
            lineup.get(side, {}).get("formation")
            for side in ["homeTeam", "awayTeam"]
        ),
        "PLAYER_STATS": hid in player_ids and aid in player_ids,
        "PLAYER_RATING": bool(all_players) and all(
            p.get("matchRating") is not None
            for p in all_players
        )
    }

    print("\n", fixture["league"]["name"])
    print(fixture["homeTeam"]["name"], "vs",
          fixture["awayTeam"]["name"])

    for key, ok in checks.items():
        counts[key] += int(bool(ok))
        print(key, ":", "OK" if ok else "THIEU")

    print("XG:", h.get("Expected Goals"),
          "-", a.get("Expected Goals"))

    print("CORNERS:", h.get("Corners"),
          "-", a.get("Corners"))

    print("PLAYERS:", len(all_players))

print("\n==============================")
print("TONG KET CHAT LUONG V11")
print("SO TRAN:", total)

for key, n in counts.items():
    print(f"{key}: {n}/{total} ({100*n/total:.1f}%)")

print("QUOTA TIEU TON: 0")
print("==============================")
