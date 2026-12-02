import sqlite3
import json
import math
import pandas as pd
from pathlib import Path

BASE = Path(__file__).resolve().parent
DB = BASE.parent / "data/football.db"
SHADOW = BASE / "data/shadow_window5.db"
REPORT = BASE / "data/window5_results.csv"


def settle(hg, ag, line, side, odds):
    gd = hg - ag

    if side == "AWAY":
        gd = -gd
        line = -line

    lo = math.floor(line * 2) / 2
    hi = math.ceil(line * 2) / 2

    def leg(h):
        x = gd + h
        if x > 0:
            return 1
        if x < 0:
            return -1
        return 0

    result = (leg(lo) + leg(hi)) / 2

    names = {
        1.0: "FULL_WIN",
        0.5: "HALF_WIN",
        0.0: "PUSH",
        -0.5: "HALF_LOSS",
        -1.0: "FULL_LOSS"
    }

    profit = (
        result * (odds - 1)
        if result > 0 else result
    )

    return names[result], profit


def self_test():
    cases = [
        (2, 0, -1.5, "HOME", "FULL_WIN"),
        (1, 0, -0.75, "HOME", "HALF_WIN"),
        (1, 0, -1.0, "HOME", "PUSH"),
        (1, 0, -1.25, "HOME", "HALF_LOSS"),
        (0, 1, -0.5, "HOME", "FULL_LOSS"),
        (1, 0, -1.25, "AWAY", "HALF_WIN"),
        (1, 0, -0.75, "AWAY", "HALF_LOSS"),
        (2, 0, -1.5, "AWAY", "FULL_LOSS"),
        (1, 1, 0.25, "HOME", "HALF_WIN"),
        (1, 1, 0.25, "AWAY", "HALF_LOSS")
    ]

    for hg, ag, line, side, expected in cases:
        result, profit = settle(
            hg, ag, line, side, 1.95
        )
        assert result == expected, (
            result, expected
        )

    print("SETTLEMENT SELF TEST: OK")
    print("TEST CASES:", len(cases))


def main():
    self_test()

    with sqlite3.connect(SHADOW) as c:
        predictions = pd.read_sql_query(
            "SELECT * FROM predictions", c
        )

    with sqlite3.connect(DB) as c:
        fixtures = pd.read_sql_query("""
            SELECT game_id, status,
                   home_score, away_score
            FROM api_ninjas_fixtures
        """, c)

    predictions["game_id"] = (
        predictions.game_id.astype(str)
    )
    fixtures["game_id"] = (
        fixtures.game_id.astype(str)
    )

    rows = predictions.merge(
        fixtures, on="game_id",
        how="left", validate="many_to_one"
    )

    reports = []

    for r in rows.itertuples(index=False):

        d = r._asdict()

        odds = (
            r.home_odds if r.side == "HOME"
            else r.away_odds
        )

        d["selected_odds"] = odds
        d["result"] = "PENDING"
        d["profit"] = None
        d["actual_win"] = None

        if (
            r.status in ("final", "completed")
            and pd.notna(r.home_score)
            and pd.notna(r.away_score)
        ):
            result, profit = settle(
                r.home_score,
                r.away_score,
                r.ah_line,
                r.side,
                odds
            )

            d["result"] = result
            d["profit"] = profit
            d["actual_win"] = int(
                result in ("FULL_WIN", "HALF_WIN")
            )

        reports.append(d)

    report = pd.DataFrame(reports)
    report.to_csv(REPORT, index=False)

    print("=" * 60)
    print("WINDOW5 SETTLEMENT")
    print("TOTAL SNAPSHOTS:", len(report))

    if report.empty:
        return

    print("UNIQUE MATCHES:", report.game_id.nunique())

    # Mot du bao dau tien cho moi tran
    unique = report.sort_values(
        ["captured_at", "predicted_at"]
    ).drop_duplicates("game_id", keep="first")

    settled = unique[unique.result != "PENDING"]

    print("SETTLED MATCHES:", len(settled))
    print("PENDING MATCHES:",
          len(unique)-len(settled))

    for r in unique.itertuples(index=False):
        print(
            f"{r.home_team} vs {r.away_team}"
            f" | {r.side}"
            f" | P={r.probability:.2%}"
            f" | EV={r.ev:+.2%}"
            f" | {r.result}"
        )

    if not settled.empty:
        print("=" * 60)
        print("ACCURACY:",
              f"{settled.actual_win.mean():.2%}")
        print("BRIER MODEL:",
              ((settled.probability -
                settled.actual_win)**2).mean())
        print("BRIER MARKET:",
              ((settled.market_probability -
                settled.actual_win)**2).mean())

        for threshold in [0, .01, .02, .03, .05]:
            group = settled[settled.ev > threshold]

            if group.empty:
                continue

            print(
                f"EV>{threshold:.0%}"
                f" | N={len(group)}"
                f" | WIN={group.actual_win.mean():.2%}"
                f" | ROI={group.profit.mean():+.2%}"
                f" | PROFIT={group.profit.sum():+.2f}u"
            )

    print("REPORT:", REPORT)
    print("NO MODEL CHANGED")
    print("NO FOOTBALL DB CHANGED")
    print("NO TELEGRAM SENT")


if __name__ == "__main__":
    main()
