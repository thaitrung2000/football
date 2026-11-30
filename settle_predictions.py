import sqlite3
from pathlib import Path
from asian_handicap_alert import settlement_category

DB_PATH = Path(__file__).resolve().parent / "data" / "football.db"


def main():

    with sqlite3.connect(DB_PATH) as conn:

        conn.row_factory = sqlite3.Row

        rows = conn.execute("""
            SELECT p.*,
                   f.home_score AS final_home,
                   f.away_score AS final_away
            FROM prediction_history p
            JOIN api_ninjas_fixtures f
              ON p.game_id = f.game_id
            WHERE p.status = 'pending'
              AND f.status = 'final'
              AND f.home_score IS NOT NULL
              AND f.away_score IS NOT NULL
        """).fetchall()

        count = 0

        for r in rows:

            h = int(r["final_home"])
            a = int(r["final_away"])
            line = float(r["line"])
            odds = float(r["odds"])

            if r["market"] == "asian_handicap":

                if r["side"] == "HOME":
                    actual = settlement_category(h-a, line)
                elif r["side"] == "AWAY":
                    actual = settlement_category(a-h, -line)
                else:
                    continue

            elif r["market"] == "totals":

                if r["side"] == "OVER":
                    actual = settlement_category(h+a, -line)
                elif r["side"] == "UNDER":
                    actual = settlement_category(-(h+a), line)
                else:
                    continue

            else:
                continue

            profit = {
                "full_win": odds - 1,
                "half_win": (odds - 1) / 2,
                "push": 0,
                "half_loss": -0.5,
                "full_loss": -1,
            }[actual]

            conn.execute("""
                UPDATE prediction_history
                SET status = 'settled',
                    home_score = ?,
                    away_score = ?,
                    actual_result = ?,
                    profit = ?,
                    settled_at = CURRENT_TIMESTAMP
                WHERE id = ?
                  AND status = 'pending'
            """, (h, a, actual, profit, r["id"]))

            count += 1

            print(
                r["home_team"], "-", r["away_team"],
                f"{h}-{a}",
                r["market"],
                r["side"],
                actual,
                f"{profit:+.3f} units"
            )

        print("SO TIN HIEU DA CAP NHAT:", count)


if __name__ == "__main__":
    main()
