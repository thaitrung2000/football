import json
import re
import sqlite3
import unicodedata
from pathlib import Path
from collections import defaultdict

BASE = Path(__file__).resolve().parent

LEAGUES = {
    1639:33973,
    1437:115669,
    1134:119924,
    188:67162,
    13722:160772,
    12923:262041,
    15476:262892,
    1112:52695,
    13014:2486,
    13115:3337,
    178128:722432,
}

def norm(s):
    s = str(s).lower().replace("ø","o").replace("ł","l")
    s = unicodedata.normalize("NFKD", s)
    s = s.encode("ascii","ignore").decode()
    return re.sub(r"[^a-z0-9]", "", s)

path = BASE / "team_id_mapping_candidates.json"

mapping = json.loads(path.read_text(encoding="utf-8"))

i = json.loads(
    (BASE / "isports_teams.json").read_text(encoding="utf-8")
)

membership = defaultdict(set)
names = {}

c = sqlite3.connect(BASE / "football_v11.db")

for league, hid, aid, home, away in c.execute("""
    SELECT f.league_id, f.home_id, f.away_id,
           h.name, a.name
    FROM fixtures f
    JOIN teams h ON h.team_id=f.home_id
    JOIN teams a ON a.team_id=f.away_id
    WHERE f.season=2026
"""):
    if int(league) not in LEAGUES.values():
        continue
    for tid, name in ((hid,home),(aid,away)):
        tid = str(tid)
        membership[tid].add(int(league))
        names[tid] = name

c.close()

before = len(mapping)
used = set(mapping.values())

assert len(used) == before, "DUPLICATE MAPPING"

hi = defaultdict(set)
ii = defaultdict(set)

for hid, name in names.items():
    hi[norm(name)].add(hid)

for iid, team in i.items():
    for name in team["names"]:
        ii[norm(name)].add(iid)

for hid, name in names.items():
    if hid in mapping:
        continue

    key = norm(name)
    if not key:
        continue

    candidates = ii.get(key,set())

    if len(hi[key]) != 1 or len(candidates) != 1:
        continue

    iid = next(iter(candidates))

    if iid in used:
        continue

    expected = {
        LEAGUES[x]
        for x in i[iid]["leagues"]
        if x in LEAGUES
    }

    if not expected or not expected.issubset(membership[hid]):
        continue

    mapping[hid] = iid
    used.add(iid)

    print("NEW MAPPING:",hid,iid,name)

assert len(mapping) == len(set(mapping.values()))

if len(mapping) != before:
    temp = path.with_suffix(".tmp")
    temp.write_text(
        json.dumps(mapping,indent=2,sort_keys=True),
        encoding="utf-8"
    )
    temp.replace(path)

print("=== AUTO TEAM MAPPING ===")
print("HIGHLIGHTLY:",len(names))
print("ISPORTS:",len(i))
print("OLD MAPPING:",before)
print("NEW MAPPING:",len(mapping)-before)
print("TOTAL MAPPING:",len(mapping))
print("DUPLICATE IDs: 0")

unmapped = set(i) - used

print("ISPORTS UNMAPPED:",len(unmapped))

for iid in sorted(unmapped):
    print("NEED REVIEW:",iid,i[iid]["names"])

print("EXTRA API CALLS: 0")
print("TELEGRAM: OFF")
