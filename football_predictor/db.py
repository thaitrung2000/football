import sqlite3

from football_predictor.config import DATABASE_PATH


def get_connection():
    DATABASE_PATH.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    return sqlite3.connect(DATABASE_PATH)


def init_database():
    with get_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS fixtures (
                fixture_id INTEGER PRIMARY KEY,
                league TEXT,
                season INTEGER,
                date TEXT,
                home_team TEXT,
                away_team TEXT,
                home_goals INTEGER,
                away_goals INTEGER,
                status TEXT
            )
        """)

        conn.commit()


def save_fixture(data):
    with get_connection() as conn:
        conn.execute("""
            INSERT OR REPLACE INTO fixtures (
                fixture_id, league, season, date,
                home_team, away_team,
                home_goals, away_goals, status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            data["fixture_id"],
            data["league"],
            data["season"],
            data["date"],
            data["home_team"],
            data["away_team"],
            data.get("home_goals"),
            data.get("away_goals"),
            data["status"]
        ))

        conn.commit()


if __name__ == "__main__":
    init_database()
    print("Database da duoc tao thanh cong!")