import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent / "data" / "football.db"

with sqlite3.connect(DB_PATH) as conn:

    for market in ("asian_handicap", "totals"):

        rows = conn.execute("""
            SELECT actual_result, profit
            FROM prediction_history
            WHERE market = ?
              AND status = 'settled'
        """, (market,)).fetchall()

        pending = conn.execute("""
            SELECT COUNT(*)
            FROM prediction_history
            WHERE market = ?
              AND status = 'pending'
        """, (market,)).fetchone()[0]

        n = len(rows)
        profit = sum(r[1] for r in rows)

        print("=" * 50)
        print("MARKET:", market)
        print("Tong tin hieu:", n + pending)
        print("Dang cho ket qua:", pending)
        print("Da co ket qua:", n)

        for category in (
            "full_win",
            "half_win",
            "push",
            "half_loss",
            "full_loss"
        ):
            print(category, sum(
                r[0] == category for r in rows
            ))

        print(f"Profit: {profit:+.3f} units")
        print(f"ROI: {profit/n:.2%}" if n else "ROI: N/A")

    print("=" * 50)
