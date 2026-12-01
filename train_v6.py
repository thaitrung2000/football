import pandas as pd
import numpy as np
import joblib

from pathlib import Path
from sklearn.linear_model import PoissonRegressor
from sklearn.ensemble import RandomForestRegressor
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
from sklearn.metrics import mean_absolute_error, mean_poisson_deviance

df = pd.read_csv("data/features_v6.csv")
df["date"] = pd.to_datetime(df["date"])
df = df.sort_values("date").reset_index(drop=True)

exclude = [
    "date", "league", "season",
    "home_team", "away_team",
    "home_score", "away_score",
    "source", "home_id", "away_id"
]

features = [c for c in df.columns if c not in exclude]
assert len(features) == 85

def make_model(name):
    if name == "poisson":
        return make_pipeline(
            StandardScaler(),
            PoissonRegressor(alpha=0.1, max_iter=1000)
        )

    if name == "random_forest":
        return RandomForestRegressor(
            n_estimators=250,
            max_depth=8,
            min_samples_leaf=20,
            random_state=42,
            n_jobs=-1
        )

    return HistGradientBoostingRegressor(
        loss="poisson",
        max_iter=200,
        learning_rate=0.05,
        max_leaf_nodes=15,
        min_samples_leaf=30,
        l2_regularization=2.0,
        random_state=42
    )

test = df[df.season == 2026].copy()
periods = test.date.dt.to_period("M").unique()

reports = []

for name in ["poisson", "random_forest", "gradient_boosting"]:

    print("\n" + "=" * 60, flush=True)
    print("MODEL:", name, flush=True)

    predictions = []

    for period in periods:

        start = period.start_time
        train = df[df.date < start]
        valid = test[test.date.dt.to_period("M") == period]

        if train.empty or valid.empty:
            continue

        home = make_model(name)
        away = make_model(name)

        home.fit(train[features], train.home_score)
        away.fit(train[features], train.away_score)

        result = valid[[
            "date", "league", "home_team", "away_team",
            "home_score", "away_score"
        ]].copy()

        result["model"] = name
        result["pred_home"] = np.clip(
            home.predict(valid[features]), 0.05, None
        )
        result["pred_away"] = np.clip(
            away.predict(valid[features]), 0.05, None
        )

        predictions.append(result)

        print(
            period,
            "| Train:", len(train),
            "| Test:", len(valid),
            flush=True
        )

    p = pd.concat(predictions, ignore_index=True)
    reports.append(p)

    print("TEST MATCHES:", len(p))
    print("HOME MAE:", round(mean_absolute_error(
        p.home_score, p.pred_home), 5))
    print("AWAY MAE:", round(mean_absolute_error(
        p.away_score, p.pred_away), 5))
    print("HOME DEVIANCE:", round(mean_poisson_deviance(
        p.home_score, p.pred_home), 5))
    print("AWAY DEVIANCE:", round(mean_poisson_deviance(
        p.away_score, p.pred_away), 5))
    print("TOTAL MAE:", round(mean_absolute_error(
        p.home_score + p.away_score,
        p.pred_home + p.pred_away), 5))
    print("GOAL DIFF MAE:", round(mean_absolute_error(
        p.home_score - p.away_score,
        p.pred_home - p.pred_away), 5))

    home = make_model(name)
    away = make_model(name)

    home.fit(df[features], df.home_score)
    away.fit(df[features], df.away_score)

    Path("models").mkdir(exist_ok=True)

    joblib.dump({
        "home_model": home,
        "away_model": away,
        "features": features,
        "max_goals": 15,
        "algorithm": name,
    }, f"models/v6_{name}.pkl")

pd.concat(reports, ignore_index=True).to_csv(
    "data/v6_walkforward.csv", index=False
)

print("\nHOAN TAT HUAN LUYEN V6")
