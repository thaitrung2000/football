import json
import re
import unicodedata
from pathlib import Path
from collections import defaultdict

BASE = Path(__file__).resolve().parent

def norm(s):
    s = str(s).lower().replace("ø", "o").replace("ł", "l")
    s = unicodedata.normalize("NFKD", s)
    s = s.encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", s)

h = json.loads(
    (BASE / "highlightly_teams.json").read_text(encoding="utf-8")
)

i = json.loads(
    (BASE / "isports_teams.json").read_text(encoding="utf-8")
)

manual = {
    "2980986": "22112",
    "279061": "472",
    "2494214": "1910",
    "2492512": "4513",
    "22754822": "7101",
    "2506128": "7089",
    "286720": "3159",
    "4084733": "6974",
    "1186227": "1317",
    "273955": "509",
    "3711144": "696",
    "635630": "65",
    "467983": "529",
    "483301": "2534",
    "486705": "9",
    "535212": "678",
    "430539": "152",
    "142901": "1078",
    "458622": "114",
    "955606": "1052",
    "2844826": "11672",
    "516490": "1229",
    "537765": "140",
    "538616": "14945",
    "626269": "156",
    "2895886": "1576",
    "2501022": "1912",
    "2493363": "2021",
    "339482": "231",
    "568401": "23131",
    "338631": "238",
    "346290": "247",
    "353949": "250",
    "80778": "251",
    "165878": "253",
    "565848": "2556",
    "3135017": "34203",
    "30569": "348",
    "2832061": "4038",
    "861996": "430",
    "185451": "459",
    "44185": "60",
    "509682": "612",
    "518192": "657",
    "210981": "70",
    "2499320": "7087",
    "468834": "716",
    "452665": "92",
}

mapping = {}
used = set()

for hid, iid in manual.items():
    if hid in h and iid in i:
        assert iid not in used
        mapping[hid] = iid
        used.add(iid)

hi = defaultdict(set)
ii = defaultdict(set)

for hid, name in h.items():
    hi[norm(name)].add(hid)

for iid, team in i.items():
    for name in team["names"]:
        ii[norm(name)].add(iid)

for hid, name in h.items():
    if hid in mapping:
        continue

    key = norm(name)
    candidates = ii.get(key, set())

    if len(hi[key]) != 1 or len(candidates) != 1:
        continue

    iid = next(iter(candidates))

    if iid in used:
        continue

    mapping[hid] = iid
    used.add(iid)

assert len(mapping) == len(set(mapping.values()))

(BASE / "team_id_mapping_candidates.json").write_text(
    json.dumps(mapping, indent=2, sort_keys=True),
    encoding="utf-8"
)

print("=== TEAM MAPPING AUDIT ===")
print("HIGHLIGHTLY:", len(h))
print("ISPORTS:", len(i))
print("MAPPING CANDIDATES:", len(mapping))
print("ISPORTS UNMAPPED:", len(i) - len(used))

print("\n=== UNMAPPED ISPORTS ===")
for iid, team in i.items():
    if iid not in used:
        print(iid, "|", " / ".join(team["names"]))

print("\nEXTRA API CALLS: 0")
print("TELEGRAM: OFF")
