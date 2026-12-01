from collections import defaultdict
import numpy as np
import pandas as pd

d = pd.read_csv(
    "data/advanced_match_stats.csv"
)

d["date"] = pd.to_datetime(
    d.date
).dt.normalize()

d = d.sort_values("date")

history = defaultdict(list)

WINDOWS = [5, 10, 20]


def features(league, team, prefix):

    h = history[(league, team)]
    out = {}

    for n in WINDOWS:

        recent = h[-n:]

        if recent:

            a = np.array(recent, dtype=float)

            sf, sa, tf, ta, gf, ga = a.sum(axis=0)

            values = {
                "shot_accuracy":
                    (tf + 3.5)/(sf + 10),

                "goal_conversion":
                    (gf + 1)/(sf + 10),

                "sot_conversion":
                    (gf + 1)/(tf + 3),

                "def_accuracy":
                    (ta + 3.5)/(sa + 10),

                "def_conversion":
                    (ga + 1)/(sa + 10),

                "def_sot_conversion":
                    (ga + 1)/(ta + 3),

                "sot_difference":
                    (tf-ta)/len(recent),

                "shot_difference":
                    (sf-sa)/len(recent)
            }

        else:

            values = {
                k: np.nan for k in [
                    "shot_accuracy",
                    "goal_conversion",
                    "sot_conversion",
                    "def_accuracy",
                    "def_conversion",
                    "def_sot_conversion",
                    "sot_difference",
                    "shot_difference"
                ]
            }

        for k, v in values.items():
            out[f"{prefix}_{k}_{n}"] = v

    return out


reports = []

for date, games in d.groupby("date", sort=True):

    for r in games.itertuples(index=False):

        row = {
            "date": date,
            "season": r.season,
            "league": r.league,
            "home_team": r.home_team,
            "away_team": r.away_team
        }

        row.update(features(
            r.league, r.home_team, "home"
        ))

        row.update(features(
            r.league, r.away_team, "away"
        ))

        reports.append(row)

    for r in games.itertuples(index=False):

        if not r.stats_valid:
            continue

        if not np.isfinite([
            r.home_score, r.away_score
        ]).all():
            continue

        history[(r.league, r.home_team)].append([
            r.home_shots,
            r.away_shots,
            r.home_sot,
            r.away_sot,
            r.home_score,
            r.away_score
        ])

        history[(r.league, r.away_team)].append([
            r.away_shots,
            r.home_shots,
            r.away_sot,
            r.home_sot,
            r.away_score,
            r.home_score
        ])

out = pd.DataFrame(reports)

keys = [
    "date", "league",
    "home_team", "away_team"
]

assert not out.duplicated(keys).any()

cols = [
    c for c in out.columns
    if c not in keys + ["season"]
]

assert len(cols) == 48

out["efficiency_valid"] = (
    out[cols].notna().all(axis=1)
)

out.to_csv(
    "data/efficiency_features.csv",
    index=False
)

print("TONG TRAN:", len(out))
print("SO FEATURES:", len(cols))
print("SO COT:", len(out.columns))

print("\nTHEO MUA:")
print(out.groupby("season").agg(
    matches=("date", "size"),
    valid=("efficiency_valid", "sum")
))

print("\nTHONG KE:")
print(out[[
    "home_shot_accuracy_5",
    "home_goal_conversion_5",
    "home_sot_conversion_5",
    "home_def_conversion_5"
]].describe().round(4))

print("\nHOAN TAT EFFICIENCY FEATURES")
