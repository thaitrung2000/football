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
        AND status = 'Finished'
        AND home_score IS NOT NULL
        AND away_score IS NOT NULL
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

odds = pd.read_csv(BASE / "ah_settled.csv")
odds["kickoff"] = pd.to_datetime(odds["kickoff"], utc=True)
odds = odds.sort_values("kickoff")

odds = odds[
    (odds["bookmaker"].str.lower() == "sbobet")
    & (odds["odds_type"] == "opening")
].drop_duplicates("v11_id")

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

results = []

print("=== V11 BASIC WALK FORWARD ===")
print("TRAINING DATA:", len(df))
print("TEST MATCHES:", len(odds))
print("FEATURES:", len(cols))

for _, o in odds.iterrows():

    train = df[
        df["kickoff"] <= o["kickoff"] - pd.Timedelta(hours=3)
    ]

    test = df[df["match_id"] == o["v11_id"]]

    if len(train) < 100 or len(test) != 1:
        print("SKIP:", o["home"], o["away"])
        continue

    predictions = []

    for target in ("home_score", "away_score"):
        model = make_pipeline(
            SimpleImputer(strategy="median"),
            StandardScaler(),
            PoissonRegressor(alpha=0.1, max_iter=1000)
        )

        model.fit(train[cols], train[target])
        predictions.append(
            float(model.predict(test[cols])[0])
        )

    hg, ag = predictions
    line = float(o["handicap_home"])

    he = evaluate(
        hg, ag, line, o["home_odds"], "HOME"
    )

    ae = evaluate(
        hg, ag, -line, o["away_odds"], "AWAY"
    )

    side = "HOME" if he[0] >= ae[0] else "AWAY"
    ev, win, loss, push = he if side == "HOME" else ae

    prefix = side.lower()
    profit = float(o[prefix + "_profit"])
    result = o[prefix + "_result"]

    results.append({
        "kickoff": o["kickoff"],
        "home": o["home"],
        "away": o["away"],
        "score": f'{o["home_score"]}-{o["away_score"]}',
        "pred_home_goals": hg,
        "pred_away_goals": ag,
        "side": side,
        "line": line if side == "HOME" else -line,
        "odds": o[prefix + "_odds"],
        "win_probability": win,
        "loss_probability": loss,
        "push_probability": push,
        "ev": ev,
        "result": result,
        "profit": profit,
        "train_matches": len(train)
    })

    print(
        o["home"], "-", o["away"],
        "|", side,
        "| WIN:", round(win * 100, 2),
        "| EV:", round(ev * 100, 2),
        "|", result
    )

r = pd.DataFrame(results)

if r.empty:
    raise SystemExit("NO VALID PREDICTIONS")

r.to_csv(BASE / "basic_backtest.csv", index=False)

def report(name, x):
    n = len(x)

    print("\n===", name, "===")
    print("TOTAL:", n)

    if not n:
        return

    print(x["result"].value_counts().to_string())
    print("WIN RATE:", round((x["profit"] > 0).mean()*100, 2))
    print("LOSS RATE:", round((x["profit"] < 0).mean()*100, 2))
    print("PROFIT:", round(x["profit"].sum(), 3))
    print("ROI:", round(x["profit"].mean()*100, 2))

report("ALL PREDICTIONS", r)

for threshold in (0, 0.02, 0.03, 0.05):
    report(
        f"EV >= {threshold*100:.0f}%",
        r[r["ev"] >= threshold]
    )

for threshold in (0.60, 0.65, 0.70, 0.75, 0.80):
    report(
        f"WIN PROB >= {threshold*100:.0f}%",
        r[
            (r["win_probability"] >= threshold)
            & (r["ev"] > 0)
        ]
    )

print("\nREPORT: v11/basic_backtest.csv")
print("KHONG SUA V10")
print("KHONG GUI TELEGRAM")
