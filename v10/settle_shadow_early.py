import sqlite3
import json
from pathlib import Path

import numpy as np
import pandas as pd

BASE = Path(__file__).resolve().parent
DB = BASE.parent / "data/football.db"
SHADOW_DB = BASE / "data/shadow_v10_early.db"

THRESHOLDS = [2, 3, 5]


def settle(home_score, away_score, line, side):

    q = int(round(line * 4))

    assert abs(line * 4 - q) < 1e-8

    if q % 2:
        lines = [(q-1)/4, (q+1)/4]
    else:
        lines = [q/4]

    sign = 1 if side == "HOME" else -1

    return float(np.mean([
        np.sign(
            sign * (home_score-away_score+h)
        )
        for h in lines
    ]))


# Kiem tra quy tac Asian Handicap
assert settle(1, 1, -0.25, "AWAY") == 0.5
assert settle(1, 1, -0.25, "HOME") == -0.5
assert settle(2, 1, -0.25, "AWAY") == -1
assert settle(0, 1, -0.25, "AWAY") == 1
assert settle(1, 1, 0, "HOME") == 0
assert settle(2, 1, -1, "HOME") == 0
assert settle(2, 1, -0.75, "HOME") == 0.5

LABELS = {
    1.0: "FULL_WIN",
    0.5: "HALF_WIN",
    0.0: "PUSH",
    -0.5: "HALF_LOSS",
    -1.0: "FULL_LOSS"
}

conn = sqlite3.connect(DB)

fixtures = pd.read_sql_query("""
    SELECT game_id, status,
           home_score, away_score
    FROM api_ninjas_fixtures
""", conn)

conn.close()

assert not fixtures.game_id.duplicated().any()

fixtures = fixtures.set_index("game_id")

conn = sqlite3.connect(SHADOW_DB)

records = [
    json.loads(r[0])
    for r in conn.execute("""
        SELECT payload FROM predictions
    """)
]

conn.close()

records.sort(
    key=lambda r: (
        pd.Timestamp(r["predicted_at"]),
        pd.Timestamp(r["captured_at"])
    )
)

reports = []

print("=" * 65)
print("V10 SHADOW SETTLEMENT")
print("SETTLEMENT SELF TEST: OK")
print("TOTAL SNAPSHOTS:", len(records))
print("=" * 65)

for threshold in THRESHOLDS:

    seen = set()
    rows = []

    for r in records:

        if not r["thresholds"][str(threshold)]:
            continue

        game_id = r["game_id"]

        if game_id in seen:
            continue

        if not (
            pd.Timestamp(r["captured_at"])
            <= pd.Timestamp(r["predicted_at"])
            < pd.Timestamp(r["kickoff"])
        ):
            continue

        seen.add(game_id)

        side = r["best_side"]

        odds = (
            r["home_odds"]
            if side == "HOME"
            else r["away_odds"]
        )

        row = {
            "threshold": threshold,
            "game_id": game_id,
            "league": r["league"],
            "home": r["home"],
            "away": r["away"],
            "kickoff": r["kickoff"],
            "predicted_at": r["predicted_at"],
            "captured_at": r["captured_at"],
            "side": side,
            "line": r["line"],
            "selected_line": (
                r["line"] if side == "HOME"
                else -r["line"]
            ),
            "odds": odds,
            "edge": r["best_edge"],
            "result": "PENDING",
            "score": None,
            "profit": None
        }

        if game_id in fixtures.index:

            f = fixtures.loc[game_id]

            if (
                f.status == "final"
                and pd.notna(f.home_score)
                and pd.notna(f.away_score)
                and f.home_score >= 0
                and f.away_score >= 0
            ):

                hs = int(f.home_score)
                aws = int(f.away_score)

                result = settle(
                    hs, aws,
                    r["line"], side
                )

                profit = (
                    result * (odds-1)
                    if result > 0
                    else result
                )

                row["result"] = LABELS[result]
                row["score"] = f"{hs}-{aws}"
                row["profit"] = profit

        rows.append(row)

    reports.extend(rows)

    finished = [
        r for r in rows
        if r["result"] != "PENDING"
    ]

    profit = sum(r["profit"] for r in finished)

    roi = (
        profit / len(finished) * 100
        if finished else None
    )

    print("\n" + "-" * 65)
    print("EDGE THRESHOLD:", threshold, "%")
    print("TOTAL SIGNALS:", len(rows))
    print("SETTLED:", len(finished))
    print("PENDING:", len(rows)-len(finished))

    for label in LABELS.values():
        print(label + ":",
              sum(r["result"] == label
                  for r in finished))

    print("PROFIT:", round(profit, 4), "u")

    print("ROI:",
          f"{roi:+.2f}%"
          if roi is not None else "N/A")

    for r in rows[-10:]:
        print(
            r["home"], "vs", r["away"],
            r["side"], r["selected_line"],
            "@", r["odds"],
            r["result"],
            r["score"] or ""
        )

if reports:

    output = BASE / "data/shadow_v10_early_results.csv"

    pd.DataFrame(reports).to_csv(
        output, index=False
    )

    print("\nREPORT:", output)

print("\nKHONG SUA MODEL")
print("KHONG GUI TELEGRAM")
print("HOAN TAT V10 SETTLEMENT")
