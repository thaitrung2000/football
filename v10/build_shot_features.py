from collections import defaultdict
import numpy as np
import pandas as pd

d = pd.read_csv("data/advanced_match_stats.csv")

d["date"] = pd.to_datetime(d.date).dt.normalize()
d = d.sort_values("date")

history = defaultdict(list)

WINDOWS = [5, 10, 20]

STATS = [
    "shots_for",
    "shots_against",
    "sot_for",
    "sot_against"
]

def features(league, team, prefix):

    h = history[(league, team)]
    out = {}

    for n in WINDOWS:

        recent = h[-n:]

        out[f"{prefix}_played_{n}"] = len(recent)

        for stat in STATS:

            out[f"{prefix}_{stat}_{n}"] = (
                np.mean([r[stat] for r in recent])
                if recent else np.nan
            )

    return out


reports = []

for date, games in d.groupby("date", sort=True):

    # Tao features truoc khi cap nhat ket qua
    for r in games.itertuples(index=False):

        row = {
            "date": date,
            "season": r.season,
            "league": r.league,
            "home_team": r.home_team,
            "away_team": r.away_team,
            "home_score": r.home_score,
            "away_score": r.away_score
        }

        row.update(features(
            r.league, r.home_team, "home"
        ))

        row.update(features(
            r.league, r.away_team, "away"
        ))

        reports.append(row)

    # Chi cap nhat sau khi tao xong features
    # cho tat ca tran trong ngay
    for r in games.itertuples(index=False):

        if not r.stats_valid:
            continue

        history[(r.league, r.home_team)].append({
            "shots_for": r.home_shots,
            "shots_against": r.away_shots,
            "sot_for": r.home_sot,
            "sot_against": r.away_sot
        })

        history[(r.league, r.away_team)].append({
            "shots_for": r.away_shots,
            "shots_against": r.home_shots,
            "sot_for": r.away_sot,
            "sot_against": r.home_sot
        })

out = pd.DataFrame(reports)

keys = [
    "date", "league",
    "home_team", "away_team"
]

assert not out.duplicated(keys).any()

out["history_valid"] = (
    (out.home_played_5 >= 5)
    & (out.away_played_5 >= 5)
)

out.to_csv(
    "data/shot_features.csv",
    index=False
)

print("TONG TRAN:", len(out))
print("SO COT:", len(out.columns))

print("\nTHEO MUA:")
print(out.groupby("season").agg(
    matches=("date", "size"),
    valid=("history_valid", "sum")
))

print("\nTHONG KE FEATURES:")

cols = [
    "home_shots_for_5",
    "away_shots_for_5",
    "home_sot_for_5",
    "away_sot_for_5"
]

print(out[cols].describe().round(3))

print("\nHOAN TAT SHOT FEATURES")
