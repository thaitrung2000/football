import math
import ast
import numpy as np
import pandas as pd
from scipy.stats import poisson
from pathlib import Path

BASE = Path(__file__).resolve().parent

# Tai su dung ham tinh toan cua backtest Basic
tree = ast.parse(
    (BASE / "backtest_basic.py").read_text(encoding="utf-8")
)

for node in tree.body:
    if isinstance(node, ast.FunctionDef):
        if node.name in ("payoff", "evaluate"):
            exec(compile(ast.Module(
                body=[node], type_ignores=[]
            ), "<basic>", "exec"))

d = pd.read_csv(BASE / "basic_matched.csv")
results = []

for _, m in d.iterrows():
    line = -float(m["raw_line"])
    hp = 1 + float(m["raw_home_odds"])
    ap = 1 + float(m["raw_away_odds"])

    if hp <= 1 or ap <= 1:
        continue

    options = []

    for side, price in [("HOME", hp), ("AWAY", ap)]:
        ev, win, loss, push = evaluate(
            m["pred_home_score"],
            m["pred_away_score"],
            line if side == "HOME" else -line, price, side
        )

        options.append({
            "match_id": m["match_id"],
            "kickoff": m["kickoff"],
            "league": m["league"],
            "home": m["home"],
            "away": m["away"],
            "side": side,
            "line": line if side == "HOME" else -line,
            "odds": price,
            "win_probability": win,
            "loss_probability": loss,
            "push_probability": push,
            "ev": ev,
        })

    best = max(options, key=lambda x: x["ev"])
    results.append(best)

out = pd.DataFrame(results)
out.to_csv(BASE / "basic_all_predictions.csv", index=False)

signals = out[
    (out["win_probability"] >= 0.60)
    & (out["ev"] > 0)
].sort_values("win_probability", ascending=False)

signals.to_csv(BASE / "basic_signals.csv", index=False)

print("=== V11 BASIC HANDICAP ===")
print("SO TRAN:", len(out))
print("SO TIN HIEU:", len(signals))
print(signals.round(4).to_string(index=False))
print("TELEGRAM: OFF")
