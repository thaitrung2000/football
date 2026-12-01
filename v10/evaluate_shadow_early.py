import sqlite3
import json
from pathlib import Path

import numpy as np
import pandas as pd

BASE = Path(__file__).resolve().parent
DB = BASE.parent / "data/football.db"
SHADOW_DB = BASE / "data/shadow_v10_early.db"

conn = sqlite3.connect(DB)

odds = pd.read_sql_query("""
    SELECT *
    FROM odds_history
    WHERE LOWER(bookmaker) = 'sbobet'
      AND market_type = 'asian_handicap'
""", conn)

conn.close()

odds["capture"] = pd.to_datetime(
    odds.captured_at,
    utc=True,
    format="mixed",
    errors="coerce"
)

conn = sqlite3.connect(SHADOW_DB)

records = [
    json.loads(r[0])
    for r in conn.execute(
        "SELECT payload FROM predictions"
    )
]

conn.close()

records.sort(key=lambda r: (
    pd.Timestamp(r["predicted_at"]),
    pd.Timestamp(r["captured_at"])
))

results = pd.read_csv(
    BASE / "data/shadow_v10_early_results.csv"
)

reports = []

NOW = pd.Timestamp.now(tz="UTC")

print("=" * 65)
print("V10 SHADOW PERFORMANCE")
print("=" * 65)

for threshold in [2, 3, 5]:

    seen = set()
    rows = []

    for r in records:

        if not r["thresholds"][str(threshold)]:
            continue

        if r["game_id"] in seen:
            continue

        kickoff = pd.Timestamp(r["kickoff"])
        predicted = pd.Timestamp(r["predicted_at"])
        captured = pd.Timestamp(r["captured_at"])

        if not captured <= predicted < kickoff:
            continue

        seen.add(r["game_id"])

        col = (
            "home_or_over"
            if r["best_side"] == "HOME"
            else "away_or_under"
        )

        initial = (
            r["home_odds"]
            if r["best_side"] == "HOME"
            else r["away_odds"]
        )

        candidates = odds[
            (odds.event_id == r["event_id"])
            & np.isclose(
                odds.line, r["line"],
                atol=1e-8, rtol=0
            )
            & (odds.capture > predicted)
            & (odds.capture < kickoff)
            & (odds.capture <= NOW)
            & (odds.odds_status == "open")
            & np.isfinite(odds[col])
            & (odds[col] > 1)
        ].sort_values(["capture", "id"])

        row = {
            "threshold": threshold,
            "game_id": r["game_id"],
            "home": r["home"],
            "away": r["away"],
            "side": r["best_side"],
            "line": r["line"],
            "initial_odds": initial,
            "last_odds": None,
            "last_capture": None,
            "minutes_to_kickoff": None,
            "clv_proxy": None,
            "clv_status": "NO_NEW_ODDS"
        }

        if not candidates.empty:

            last = candidates.iloc[-1]
            price = float(last[col])

            minutes = (
                kickoff - last.capture
            ).total_seconds() / 60

            row.update({
                "last_odds": price,
                "last_capture":
                    last.capture.isoformat(),
                "minutes_to_kickoff": minutes,
                "clv_proxy": initial / price - 1,
                "clv_status": (
                    "PROVISIONAL"
                    if NOW < kickoff
                    else "LAST_OBSERVED"
                )
            })

        rows.append(row)

    reports.extend(rows)

    settled = results[
        (results.threshold == threshold)
        & (results.result != "PENDING")
    ].copy()

    profit = settled.profit.sum()

    roi = (
        profit / len(settled)
        if len(settled) else None
    )

    if len(settled):

        settled["day"] = pd.to_datetime(
            settled.kickoff, utc=True
        ).dt.tz_convert(
            "Asia/Ho_Chi_Minh"
        ).dt.date

        daily = (
            settled.groupby("day")
            .profit.sum()
            .sort_index()
        )

        equity = np.r_[
            0.0, daily.cumsum().to_numpy()
        ]

        peak = np.maximum.accumulate(equity)

        drawdown = float(
            (peak - equity).max()
        )

    else:
        drawdown = 0.0

    final_clv = [
        r["clv_proxy"]
        for r in rows
        if r["clv_status"] == "LAST_OBSERVED"
    ]

    print("\n" + "-" * 65)
    print("EDGE:", threshold, "%")
    print("SIGNALS:", len(rows))
    print("SETTLED:", len(settled))
    print("PROFIT:", round(profit, 4), "u")
    print("ROI:",
          f"{roi:+.2%}"
          if roi is not None else "N/A")
    print("MAX DAILY DRAWDOWN:",
          round(drawdown, 4), "u")

    print("CLV SAMPLES:", len(final_clv))

    print("AVG CLV PROXY:",
          f"{np.mean(final_clv):+.2%}"
          if final_clv else "N/A")

    print("POSITIVE CLV:",
          f"{np.mean(np.array(final_clv)>0):.2%}"
          if final_clv else "N/A")

    for r in rows[-10:]:

        clv = r["clv_proxy"]

        print(
            r["home"], "vs", r["away"],
            "|", r["side"],
            "| CLV:",
            f"{clv:+.2%}"
            if clv is not None else "N/A",
            "|", r["clv_status"]
        )

if reports:

    output = BASE / "data/shadow_v10_early_clv.csv"

    pd.DataFrame(reports).to_csv(
        output, index=False
    )

    print("\nREPORT:", output)

print("\nKHONG SUA MODEL")
print("KHONG GUI TELEGRAM")
print("HOAN TAT V10 PERFORMANCE")
