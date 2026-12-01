import pandas as pd
import numpy as np
from collections import defaultdict

df = pd.read_csv("data/dataset_v6.csv")
df["date"] = pd.to_datetime(df["date"])
df = df.sort_values("date")

history = defaultdict(list)
elo = defaultdict(lambda: 1500.0)
output = []

def features(team, date, venue, prefix):
    h = history[team]
    result = {}

    def summarize(rows, name):
        n = len(rows)
        result[name + "_played"] = n
        result[name + "_gf"] = np.mean([r["gf"] for r in rows]) if n else 1.4
        result[name + "_ga"] = np.mean([r["ga"] for r in rows]) if n else 1.4
        result[name + "_points"] = np.mean([r["points"] for r in rows]) if n else 1.0
        result[name + "_win"] = np.mean([r["gf"] > r["ga"] for r in rows]) if n else 0.33
        result[name + "_draw"] = np.mean([r["gf"] == r["ga"] for r in rows]) if n else 0.33
        result[name + "_loss"] = np.mean([r["gf"] < r["ga"] for r in rows]) if n else 0.34
        result[name + "_gf_std"] = np.std([r["gf"] for r in rows]) if n else 1.0
        result[name + "_ga_std"] = np.std([r["ga"] for r in rows]) if n else 1.0
        result[name + "_opp_elo"] = np.mean([r["opp_elo"] for r in rows]) if n else 1500

    for n in [5, 10, 20]:
        summarize(h[-n:], f"last{n}")

    venue_history = [r for r in h if r["venue"] == venue]
    summarize(venue_history[-10:], "venue10")

    result["elo"] = elo[team]
    result["rest_days"] = min(30, (date - h[-1]["date"]).days) if h else 7

    return {prefix + "_" + k: v for k, v in result.items()}

for date, games in df.groupby("date", sort=True):

    # Generate features before updating any result of this day.
    for _, r in games.iterrows():
        home = r.home_id
        away = r.away_id

        row = r.to_dict()
        row.update(features(home, date, "home", "home"))
        row.update(features(away, date, "away", "away"))
        row["elo_diff"] = elo[home] - elo[away]

        output.append(row)

    # Update history only after all daily features are generated.
    changes = defaultdict(float)

    for _, r in games.iterrows():
        home = r.home_id
        away = r.away_id
        hg = int(r.home_score)
        ag = int(r.away_score)

        eh = elo[home]
        ea = elo[away]

        expected = 1 / (1 + 10 ** ((ea - eh - 60) / 400))
        actual = 1 if hg > ag else 0.5 if hg == ag else 0

        delta = 20 * (actual - expected)
        changes[home] += delta
        changes[away] -= delta

        history[home].append({
            "date": date,
            "gf": hg,
            "ga": ag,
            "points": 3 if hg > ag else 1 if hg == ag else 0,
            "venue": "home",
            "opp_elo": ea,
        })

        history[away].append({
            "date": date,
            "gf": ag,
            "ga": hg,
            "points": 3 if ag > hg else 1 if ag == hg else 0,
            "venue": "away",
            "opp_elo": eh,
        })

    for team, delta in changes.items():
        elo[team] += delta

out = pd.DataFrame(output)
out.to_csv("data/features_v6.csv", index=False)

feature_cols = [
    c for c in out.columns
    if c not in df.columns
]

print("TONG SO TRAN:", len(out))
print("SO FEATURES:", len(feature_cols))
print("DU LIEU THIEU:", out[feature_cols].isna().sum().sum())
print("SO DOI CO ELO:", len(elo))
print("DA TAO: data/features_v6.csv")
