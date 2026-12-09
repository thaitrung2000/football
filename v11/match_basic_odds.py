import json
import re
import unicodedata
import pandas as pd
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

ALIASES = {
    "al zlfe": "al zulfi",
    "al wehda club": "al wehda",
    "al jndal": "al jandal",
    "al najma ksa": "al najma",
    "al adalh": "al adalah",

    "paris st germain": "paris saint germain",
    "deportivo alaves": "alaves",
    "tsg hoffenheim": "hoffenheim",
    "brighton hove albion": "brighton",
    "brighton and hove albion": "brighton",
    "nottingham forest": "nottingham forest",
    "rc lens": "lens",
    "le havre ac": "le havre",
    "celta vigo": "celta de vigo",
    "celta": "celta de vigo",

    "bayern munchen": "bayern munich",
    "hamburg": "hamburger sv",
    "leeds united": "leeds",
    "ipswich town": "ipswich",
    "coventry city": "coventry",
    "inter milan": "inter",
    "internazionale": "inter",
    "psg": "paris saint germain",
    "aj auxerre": "auxerre",
    "afc bournemouth": "bournemouth",
    "koln": "cologne",
}

ALIASES.update({'al okhdood': 'al akhdoud', 'al anwar sa': 'al anwar', 'al jndal': 'al jandal', 'al najma ksa': 'al najma', 'al tai': 'al taee', 'al wehda club': 'al wehda', 'al zlfe': 'al zulfi', 'al adalh': 'al adalah', 'al rbeea jeddah': 'jeddah club'})

def norm(s):
    s = unicodedata.normalize("NFKD", str(s))
    s = s.encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[^a-z0-9 ]", " ", s)
    s = re.sub(r"\b(fc|sc|cf|afc|1899|fsv|tsg|rc|ac|rcd)\b", "", s)
    s = " ".join(s.split())
    return ALIASES.get(s, s)

TEAM_MAPPING = json.loads(
    (BASE / "team_id_mapping_candidates.json").read_text(
        encoding="utf-8"
    )
)

assert len(TEAM_MAPPING) == len(set(TEAM_MAPPING.values()))

def team_matches(m, f, side):
    hid = str(m[side + "_id"])
    iid = str(f[side + "Id"])

    if hid in TEAM_MAPPING:
        return TEAM_MAPPING[hid] == iid

    return norm(f[side + "Name"]) == norm(m[side])

pred = pd.read_csv(BASE / "basic_prematch.csv")
fixtures = json.loads(
    (BASE / "basic_fixtures.json").read_text(encoding="utf-8")
)
odds = json.loads(
    (BASE / "basic_odds.json").read_text(encoding="utf-8")
)

odds_map = {}

for raw in odds:
    x = raw.split(",")
    if len(x) == 13 and x[1] == "31":
        odds_map.setdefault(x[0], []).append(x)

results = []
now = pd.Timestamp.now(tz="UTC")

for _, m in pred.iterrows():
    kickoff = pd.to_datetime(m["kickoff"], utc=True)

    if kickoff <= now:
        continue

    candidates = []

    for f in fixtures:
        if LEAGUES.get(int(f["leagueId"])) != int(m["league_id"]):
            continue

        if not team_matches(m, f, "home"):
            continue

        if not team_matches(m, f, "away"):
            continue

        t = pd.to_datetime(
            int(f["matchTime"]), unit="s", utc=True
        )

        if abs((t - kickoff).total_seconds()) > 1800:
            continue

        candidates.append(f)

    if len(candidates) != 1:
        print("KHONG GHEP:", m["home"], "-", m["away"])
        print("EXPECTED:", m["home"], "-", m["away"])
        print("NORMALIZED:", norm(m["home"]), "-", norm(m["away"]))
        print("LEAGUE:", m["league_id"])
        print("KICKOFF:", kickoff)
        print("EXACT CANDIDATES:", len(candidates))

        for ff in fixtures:
            tt = pd.to_datetime(
                int(ff["matchTime"]), unit="s", utc=True
            )

            delta = abs((tt - kickoff).total_seconds())

            same_league = (
                LEAGUES.get(int(ff["leagueId"]))
                == int(m["league_id"])
            )

            same_home = norm(ff["homeName"]) == norm(m["home"])
            same_away = norm(ff["awayName"]) == norm(m["away"])

            if delta <= 86400 and (
                same_league or same_home or same_away
            ):
                print(
                    "ISPORTS:", ff["homeName"],
                    "-", ff["awayName"],
                    "| NORM:", norm(ff["homeName"]),
                    "-", norm(ff["awayName"]),
                    "| LEAGUE:", ff["leagueId"],
                    "| TIME_DIFF_MIN:", round(delta / 60, 1),
                    "| ODDS:", len(
                        odds_map.get(str(ff["matchId"]), [])
                    )
                )
        continue

    f = candidates[0]
    mid = str(f["matchId"])
    quotes = odds_map.get(mid, [])

    if len(quotes) != 1:
        print("THIEU HOAC TRUNG ODDS:", m["home"], "-", m["away"])
        print("MATCH ID:", mid)
        print("ODDS COUNT:", len(quotes))
        print("RAW QUOTES:", quotes)

        continue

    x = quotes[0]

    if x[8].lower() != "false":
        continue

    if x[11].lower() != "false":
        continue

    if x[12] not in ("1", "2"):
        continue

    if pd.to_datetime(int(f["matchTime"]), unit="s", utc=True) <= now:
        continue


    row = m.to_dict()
    row.update({
        "isports_id": mid,
        "raw_line": float(x[5]),
        "raw_home_odds": float(x[6]),
        "raw_away_odds": float(x[7]),
        "raw_flags": ",".join(x[8:]),
        "raw_odds": ",".join(x),
    })

    results.append(row)

out = pd.DataFrame(results)
out.to_csv(BASE / "basic_matched.csv", index=False)

print("\n=== V11 SBOBET MATCHING ===")
print("PREDICTIONS:", len(pred))
print("MATCHED:", len(out))

if not out.empty:
    print(out[[
        "home", "away", "raw_line",
        "raw_home_odds", "raw_away_odds",
        "raw_flags"
    ]].to_string(index=False))

print("TELEGRAM: OFF")
