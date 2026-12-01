import sqlite3
import pandas as pd
import numpy as np

from shadow_mode_v5 import (
    norm_team,
    match_dt,
    dt_utc,
    poisson_distributions,
    outcome_probs,
    ev_of,
    settle,
)

THRESHOLD = 0.60

pred = pd.read_csv("data/v6_walkforward.csv")
pred["date"] = pd.to_datetime(pred["date"]).dt.date

pred["home_key"] = pred.home_team.map(norm_team)
pred["away_key"] = pred.away_team.map(norm_team)

with sqlite3.connect("data/football.db") as c:
    fixtures = pd.read_sql_query("""
        SELECT *
        FROM api_ninjas_fixtures
        WHERE status = 'final'
          AND typeof(home_score) = 'integer'
          AND typeof(away_score) = 'integer'
    """, c)

    odds = pd.read_sql_query("""
        SELECT *
        FROM odds_history
        WHERE LOWER(bookmaker) = 'sbobet'
          AND LOWER(odds_status) = 'open'
          AND market_type IN ('asian_handicap', 'totals')
          AND line IS NOT NULL
          AND home_or_over > 1
          AND away_or_under > 1
    """, c)

lookup = {}

for f in fixtures.to_dict("records"):
    kickoff = match_dt(f)

    if pd.isna(kickoff):
        continue

    key = (
        norm_team(f["home_team"]),
        norm_team(f["away_team"])
    )

    lookup.setdefault(key, []).append((f, kickoff))

groups = {}

for o in odds.to_dict("records"):
    key = (
        norm_team(o["home_team"]),
        norm_team(o["away_team"])
    )

    kickoff_odds = dt_utc(o["match_date"])
    cap = dt_utc(o["captured_at"])

    if pd.isna(kickoff_odds) or pd.isna(cap):
        continue

    candidates = [
        (f, k) for f, k in lookup.get(key, [])
        if abs((k-kickoff_odds).total_seconds()) <= 900
        and cap < k
    ]

    if not candidates:
        continue

    f, kickoff = min(
        candidates,
        key=lambda x: abs(
            (x[1]-kickoff_odds).total_seconds()
        )
    )

    group = (f["game_id"], o["market_type"])

    groups.setdefault(group, []).append(
        (o, f, kickoff, cap)
    )

rows = []
missing = 0

for items in groups.values():

    latest = max(x[3] for x in items)

    o, f, kickoff, cap = min(
        [x for x in items if x[3] == latest],
        key=lambda x: abs(
            float(x[0]["home_or_over"])
            - float(x[0]["away_or_under"])
        )
    )

    date = pd.Timestamp(f["date"]).date()

    p = pred[
        (pred.date == date)
        & (pred.league == f["league"])
        & (pred.home_key == norm_team(f["home_team"]))
        & (pred.away_key == norm_team(f["away_team"]))
    ]

    if p.empty:
        missing += 1
        continue

    market = o["market_type"]
    line = float(o["line"])

    hg = int(f["home_score"])
    ag = int(f["away_score"])

    for _, r in p.iterrows():

        d = poisson_distributions(
            r.pred_home, r.pred_away
        )

        if market == "asian_handicap":
            values, probs = d[1], d[2]
            actual = hg - ag
            names = ["HOME", "AWAY"]
        else:
            values, probs = d[3], d[4]
            actual = hg + ag
            names = ["OVER", "UNDER"]

        candidates = []

        for side, price in [
            (0, float(o["home_or_over"])),
            (1, float(o["away_or_under"]))
        ]:
            cats = outcome_probs(
                values, probs, line, market, side
            )

            win = cats["full_win"] + cats["half_win"]
            ev = ev_of(cats, price)

            if win >= THRESHOLD and ev > 0:
                candidates.append(
                    (ev, win, side, price)
                )

        if not candidates:
            continue

        ev, win, side, price = max(candidates)

        result = settle(actual, line, market, side)

        profit = (
            result * (price - 1)
            if result > 0 else result
        )

        rows.append({
            "model": r.model,
            "market": market,
            "date": date,
            "home": f["home_team"],
            "away": f["away_team"],
            "line": line,
            "side": names[side],
            "odds": price,
            "probability": win,
            "ev": ev,
            "score": f"{hg}-{ag}",
            "result": result,
            "profit": profit
        })

print("MAINLINES MATCHED:", len(groups))
print("MAINLINES MISSING OOS:", missing)

report = pd.DataFrame(rows, columns=[
    "model", "market", "date", "home", "away",
    "line", "side", "odds", "probability", "ev",
    "score", "result", "profit"
])

report.to_csv("data/v6_backtest.csv", index=False)

if report.empty:
    print("KHONG CO TIN HIEU DAT DIEU KIEN")
else:
    for (model, market), g in report.groupby(
        ["model", "market"]
    ):
        print("\n", model, "|", market)
        print("SO KEO:", len(g))
        print("THANG:", (g.result > 0).sum())
        print("HOA:", (g.result == 0).sum())
        print("THUA:", (g.result < 0).sum())
        print("WIN RATE:", round(
            (g.result > 0).mean()*100, 2
        ), "%")
        print("PROFIT:", round(g.profit.sum(), 4))
        print("ROI:", round(
            g.profit.mean()*100, 2
        ), "%")

    print("\nCHI TIET:")
    print(report.round(4).to_string(index=False))

print("\nHOAN TAT BACKTEST V6")
