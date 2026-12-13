import sqlite3
import json
import math
import numpy as np
import pandas as pd

from pathlib import Path
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import PoissonRegressor
from sklearn.pipeline import make_pipeline
from scipy.stats import poisson

BASE = Path(__file__).resolve().parent

c = sqlite3.connect(BASE / "football_v11.db")
c.row_factory = sqlite3.Row

LEAGUES = (33973, 119924, 67162, 115669, 52695, 160772, 262041, 262892, 2486, 3337, 722432)

fixtures = [
    dict(r) for r in c.execute("""
        SELECT * FROM fixtures
        WHERE season = 2026
        AND status IN ('Finished', 'Not started')
    """)
    if r["league_id"] in LEAGUES
]

form = {
    (r["match_id"], r["team_id"]): dict(r)
    for r in c.execute("SELECT * FROM team_form")
}

strength = {
    (r["match_id"], r["team_id"]): dict(r)
    for r in c.execute("SELECT * FROM team_strength")
}

standings = {
    (r["match_id"], r["team_id"]): dict(r)
    for r in c.execute("SELECT * FROM standings")
}

c.close()

def features(m):
    result = {}

    for side in ("home", "away"):
        key = (m["match_id"], m[side + "_id"])

        f = form.get(key)
        e = strength.get(key)
        s = standings.get(key)

        if not f or not e or not s:
            return None

        if f["history_count"] < 5:
            return None

        if s["played"] < 5:
            return None

        data = json.loads(f["features"])

        for window in (
            "last3", "last5", "last10",
            "season", "venue5"
        ):
            for stat in (
                "points_avg",
                "goals_for_avg",
                "goals_against_avg",
                "goal_diff_avg",
                "win_rate"
            ):
                name = window + "_" + stat
                result[side + "_" + name] = data.get(name)

        for name in ("elo", "elo_diff", "expected_score"):
            result[side + "_" + name] = e[name]

        for name in (
            "rank", "points_per_game",
            "goal_diff", "gap_to_top"
        ):
            result[side + "_" + name] = s[name]

    return result

records = []

for m in fixtures:
    f = features(m)

    if f is None:
        continue

    records.append({
        "match_id": m["match_id"],
        "kickoff": m["kickoff"],
        "home_score": m["home_score"],
        "away_score": m["away_score"],
        **f
    })

df = pd.DataFrame(records)
df["kickoff"] = pd.to_datetime(df["kickoff"], utc=True)
df = df.sort_values("kickoff")

cols = [
    x for x in df.columns
    if x not in (
        "match_id", "kickoff",
        "home_score", "away_score"
    )
]

def payoff(diff, line, price):
    low = math.floor(line * 2) / 2
    high = math.ceil(line * 2) / 2

    def part(h):
        value = diff + h
        if value > 0:
            return price - 1
        if value < 0:
            return -1
        return 0

    return (part(low) + part(high)) / 2

def evaluate(hg, ag, line, price, side):
    ev = 0.0
    win = 0.0
    loss = 0.0
    push = 0.0

    hp = poisson.pmf(np.arange(21), hg)
    ap = poisson.pmf(np.arange(21), ag)

    hp /= hp.sum()
    ap /= ap.sum()

    for h in range(21):
        for a in range(21):
            p = hp[h] * ap[a]
            diff = h - a if side == "HOME" else a - h
            profit = payoff(diff, line, price)

            ev += p * profit

            if profit > 0:
                win += p
            elif profit < 0:
                loss += p
            else:
                push += p

    return ev, win, loss, push


now = pd.Timestamp.now(tz="UTC")

train = df[
    (df["kickoff"] <= now - pd.Timedelta(hours=3))
    & df["home_score"].notna()
    & df["away_score"].notna()
]

test = df[
    (df["kickoff"] > now)
    & (df["kickoff"] <= now + pd.Timedelta(hours=48))
].copy()

print("=== V11 BASIC PREMATCH ===")
print("TRAIN MATCHES:", len(train))
print("UPCOMING MATCHES:", len(test))
print("FEATURES:", len(cols))

assert len(train) >= 100

if not test.empty:
    for target in ("home_score", "away_score"):
        model = make_pipeline(
            SimpleImputer(strategy="median"),
            StandardScaler(),
            PoissonRegressor(alpha=0.1, max_iter=1000)
        )
        model.fit(train[cols], train[target])
        test["pred_" + target] = model.predict(test[cols])
else:
    test["pred_home_score"] = []
    test["pred_away_score"] = []

c = sqlite3.connect(BASE / "football_v11.db")

names = pd.read_sql_query("""
    SELECT f.match_id, f.league, f.league_id,
           f.home_id AS home_id,
           f.away_id AS away_id,
           h.name AS home, a.name AS away
    FROM fixtures f
    JOIN teams h ON h.team_id=f.home_id
    JOIN teams a ON a.team_id=f.away_id
""", c)

c.close()

out = test.merge(names, on="match_id")

# Exclude UEFA club competitions from upcoming predictions
out = out[~out["league_id"].isin(
    [2486, 3337, 722432]
)].copy()

out = out[[
    "match_id", "league_id", "league",
    "kickoff", "home", "away", "home_id", "away_id",
    "pred_home_score", "pred_away_score"
]]

out.to_csv(BASE / "basic_prematch.csv", index=False)

print(out.round(3).to_string(index=False))
print("REPORT: v11/basic_prematch.csv")
print("TELEGRAM: OFF")
