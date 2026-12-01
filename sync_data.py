
import sqlite3
import json

from football_predictor.config import DATABASE_PATH
from football_predictor.api_ninjas import APINinjas


def init_table():
    DATABASE_PATH.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with sqlite3.connect(DATABASE_PATH) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS api_ninjas_fixtures (
                game_id TEXT PRIMARY KEY,
                league TEXT,
                season INTEGER,
                date TEXT,
                start_time TEXT,
                status TEXT,
                home_team TEXT,
                away_team TEXT,
                home_score INTEGER,
                away_score INTEGER,
                venue TEXT,
                country TEXT,
                raw_json TEXT
            )
        """)


def save_match(match, league_name):
    home = match.get("home_team") or {}
    away = match.get("away_team") or {}
    venue = match.get("venue") or {}

    game_id = match.get("game_id")

    if not game_id:
        return

    status = str(match.get("status") or "").lower()
    hs = match.get("home_score")
    aws = match.get("away_score")

    if status == "completed":
        status = "final"

    valid_scores = (
        type(hs) is int
        and type(aws) is int
        and hs >= 0
        and aws >= 0
    )

    if not valid_scores:
        hs = None
        aws = None

    with sqlite3.connect(DATABASE_PATH) as conn:

        conn.execute("BEGIN IMMEDIATE")

        old = conn.execute("""
            SELECT status, home_score, away_score
            FROM api_ninjas_fixtures
            WHERE game_id = ?
        """, (game_id,)).fetchone()

        if old:
            old_status, old_hs, old_aws = old

            old_valid = (
                type(old_hs) is int
                and type(old_aws) is int
                and old_hs >= 0
                and old_aws >= 0
            )

            if old_status in ("final", "completed") and old_valid:
                if status != "final" or not valid_scores:
                    return

        conn.execute("""
            INSERT OR REPLACE INTO api_ninjas_fixtures (
                game_id, league, season, date, start_time,
                status, home_team, away_team,
                home_score, away_score, venue, country, raw_json
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            game_id,
            league_name,
            match.get("season"),
            match.get("date"),
            match.get("start_time"),
            status,
            home.get("name"),
            away.get("name"),
            hs,
            aws,
            venue.get("name"),
            venue.get("country"),
            json.dumps(match, ensure_ascii=False)
        ))


def main():
    print("KHOI DONG HE THONG LUU DU LIEU...")
    init_table()

    api = APINinjas()
    all_matches = api.get_all_leagues()

    total = 0

    for league_name, matches in all_matches.items():
        saved = 0

        for match in matches:
            if not match.get("game_id"):
                continue

            save_match(match, league_name)
            saved += 1

        print(f"{league_name}: da luu {saved} tran")
        total += saved

    print("\n==============================")
    print(f"TONG SO TRAN DA LUU: {total}")
    print("HOAN TAT LUU DU LIEU!")


if __name__ == "__main__":
    main()
