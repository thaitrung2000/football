import pandas as pd
import numpy as np
from scipy.stats import poisson, skellam
from sklearn.metrics import brier_score_loss, log_loss

d = pd.read_csv("data/v6_walkforward.csv")
rows = []

for name, g in d.groupby("model"):

    h = g.pred_home.to_numpy()
    a = g.pred_away.to_numpy()

    diff = (g.home_score - g.away_score).to_numpy()
    total = (g.home_score + g.away_score).to_numpy()

    for line in [-1.5, -0.5, 0.5, 1.5]:

        p = skellam.sf(-line, h, a)
        y = (diff + line > 0).astype(int)
        p = np.clip(p, 1e-8, 1-1e-8)

        rows.append({
            "Model": name,
            "Market": "AH",
            "Line": line,
            "Brier": brier_score_loss(y, p),
            "LogLoss": log_loss(y, p, labels=[0, 1])
        })

    for line in [1.5, 2.5, 3.5, 4.5]:

        p = poisson.sf(line, h + a)
        y = (total > line).astype(int)
        p = np.clip(p, 1e-8, 1-1e-8)

        rows.append({
            "Model": name,
            "Market": "TOTALS",
            "Line": line,
            "Brier": brier_score_loss(y, p),
            "LogLoss": log_loss(y, p, labels=[0, 1])
        })

r = pd.DataFrame(rows)

r.to_csv("data/v6_probability_report.csv", index=False)

print("=" * 65)
print("V6 - PROBABILITY EVALUATION")
print("=" * 65)

for market in ["AH", "TOTALS"]:
    print("\nMARKET:", market)

    summary = (
        r[r.Market == market]
        .groupby("Model")[["Brier", "LogLoss"]]
        .mean()
        .sort_values("LogLoss")
    )

    print(summary.round(6).to_string())

print("\nHOAN TAT KIEM DINH")
