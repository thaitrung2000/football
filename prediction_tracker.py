import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent / "data" / "football.db"


def save_prediction(fixture, odd, bet, market, hg, ag):

    with sqlite3.connect(DB_PATH) as conn:

        cursor = conn.execute("""
            INSERT INTO prediction_history (
                game_id,
                league,
                home_team,
                away_team,
                kickoff,
                market,
                bookmaker,
                line,
                side,
                odds,
                probability,
                ev,
                predicted_home_goals,
                predicted_away_goals,
                captured_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(game_id, market) DO NOTHING
        """, (
            fixture["game_id"],
            odd.get("league"),
            fixture["home_team"],
            fixture["away_team"],
            fixture["start_time"],
            market,
            odd["bookmaker"],
            float(odd["line"]),
            bet["side"],
            float(
                odd["home_or_over"]
                if bet["side"] in ("HOME", "OVER")
                else odd["away_or_under"]
            ),
            float(bet["probability"]),
            float(bet["ev"]),
            float(hg),
            float(ag),
            odd["captured_at"],
        ))

        return cursor.rowcount == 1
