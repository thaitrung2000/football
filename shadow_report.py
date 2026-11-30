import sqlite3
from pathlib import Path
import pandas as pd
import numpy as np

BASE = Path(__file__).resolve().parent
MAIN_DB = BASE / "data" / "football.db"
SHADOW_DB = BASE / "data" / "shadow.db"

def split_line(line):
    q = round(float(line) * 4)
    if abs(float(line) * 4 - q) < 1e-7 and q % 2:
        return [float(line) - 0.25, float(line) + 0.25]
    return [float(line)]

def component(value, line, market, side):
    if market == "asian_handicap":
        adjusted = value + line if side in ("HOME",) else -value - line
    else:
        adjusted = value - line if side == "OVER" else line - value
    if adjusted > 1e-8:
        return 1.0
    if adjusted < -1e-8:
        return -1.0
    return 0.0

def settlement(value, line, market, side):
    parts = [component(value, x, market, side) for x in split_line(line)]
    return sum(parts) / len(parts)

def profit(result, odds):
    if result > 0:
        return result * (odds - 1)
    return result

def label(result):
    return {
        1.0: "FULL WIN",
        0.5: "HALF WIN",
        0.0: "PUSH",
        -0.5: "HALF LOSS",
        -1.0: "FULL LOSS",
    }[result]

def main():
    if not SHADOW_DB.exists():
        raise FileNotFoundError(SHADOW_DB)
    if not MAIN_DB.exists():
        raise FileNotFoundError(MAIN_DB)

    src = sqlite3.connect(MAIN_DB)
    fixtures = pd.read_sql_query("""
        SELECT game_id, status, home_score, away_score
        FROM api_ninjas_fixtures
    """, src)
    src.close()

    con = sqlite3.connect(SHADOW_DB)
    con.row_factory = sqlite3.Row

    pending = con.execute("""
        SELECT * FROM shadow_predictions
        WHERE status='PENDING'
    """).fetchall()

    fixture_map = {
        str(r["game_id"]): r
        for r in fixtures.to_dict("records")
    }

    updated = 0
    for row in pending:
        f = fixture_map.get(str(row["game_id"]))
        if not f or str(f["status"]).lower() != "final":
            continue
        if pd.isna(f["home_score"]) or pd.isna(f["away_score"]):
            continue

        hs, aws = int(f["home_score"]), int(f["away_score"])
        market = row["market_type"]
        actual = hs - aws if market == "asian_handicap" else hs + aws
        result = settlement(
            actual, float(row["line"]), market, row["selected_side"]
        )
        p = profit(result, float(row["selected_odds"]))

        con.execute("""
            UPDATE shadow_predictions
            SET status='SETTLED', actual_result=?, profit=?, settled_at=?
            WHERE id=?
        """, (label(result), p, pd.Timestamp.now(tz="UTC").isoformat(), row["id"]))
        updated += 1

    con.commit()

    all_rows = con.execute("""
        SELECT * FROM shadow_predictions
        ORDER BY kickoff, market_type, model
    """).fetchall()

    df = pd.DataFrame([dict(r) for r in all_rows])
    print("DA DOI CHIEU THEM:", updated)
    print("TONG SO BAN GHI:", len(df))

    if df.empty:
        print("Chua co du lieu shadow.")
        con.close()
        return

    print("\n===== TONG QUAN =====")
    print(df.groupby(["model", "market_type", "status"]).size().to_string())

    settled = df[
        (df["status"] == "SETTLED")
        & df["profit"].notna()
    ].copy()

    print("\n===== HIEU SUAT CAC TIN HIEU DA SETTLE =====")
    if settled.empty:
        print("Chua co tin hieu nao ket thuc.")
    else:
        for (model, market), d in settled.groupby(["model", "market_type"]):
            n = len(d)
            total_profit = float(d["profit"].sum())
            roi = total_profit / n * 100 if n else 0
            win_rate = d["actual_result"].isin(["FULL WIN", "HALF WIN"]).mean() * 100
            print(f"\n{model} | {market}")
            print("SO KEO:", n)
            print(d["actual_result"].value_counts().to_string())
            print("WIN RATE:", round(win_rate, 2), "%")
            print("PROFIT:", round(total_profit, 4), "units")
            print("ROI:", round(roi, 2), "%")
            if d["win_probability"].notna().all():
                y = d["actual_result"].isin(["FULL WIN", "HALF WIN"]).astype(float)
                brier = np.mean((d["win_probability"].astype(float) - y) ** 2)
                print("BRIER:", round(float(brier), 5))
            print("MEAN EV:", round(float(d["ev"].mean()), 4))

    df.to_csv(BASE / "shadow_report.csv", index=False)
    print("\nCSV:", BASE / "shadow_report.csv")
    print("SHADOW DB:", SHADOW_DB)
    con.close()

if __name__ == "__main__":
    main()
