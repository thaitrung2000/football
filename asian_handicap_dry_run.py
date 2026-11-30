
#!/usr/bin/env python3
# ASIAN HANDICAP V2 - SAFE DRY RUN
# Khong gui Telegram, khong sua telegram_alert.py.

from pathlib import Path
import sqlite3
import re
import sys

import joblib
import numpy as np
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "data" / "football.db"
MODEL_PATH = BASE_DIR / "models" / "asian_handicap_model_v2.pkl"

BOOKMAKER = "sbobet"
TIME_TOLERANCE_MINUTES = 15
AH_THRESHOLD = 0.60

FEATURES = [
    "home_played",
    "away_played",
    "home_form_points",
    "away_form_points",
    "home_goals_avg",
    "away_goals_avg",
    "home_conceded_avg",
    "away_conceded_avg",
    "home_home_played",
    "home_home_form_points",
    "away_away_played",
    "away_away_form_points",
    "home_home_goals_avg",
    "home_home_conceded_avg",
    "away_away_goals_avg",
    "away_away_conceded_avg",
]

ALIASES = {
    "rc deportivo de la coruna": "la coruna",
    "deportivo la coruna": "la coruna",
    "as monaco": "monaco",
    "tsg hoffenheim": "hoffenheim",
    "as roma": "roma",
    "brighton & hove albion": "brighton",
    "newcastle united": "newcastle",
    "tottenham hotspur": "tottenham",
    "aj auxerre": "auxerre",
    "sc freiburg": "freiburg",
    "afc bournemouth": "bournemouth",
    "stade rennais": "stade rennes",
}


def normalize_team(name):
    name = str(name or "").lower().strip()
    name = re.sub(r"[^a-z0-9 ]+", " ", name)
    name = re.sub(r"\s+", " ", name).strip()
    name = ALIASES.get(name, name)
    name = re.sub(r"^(afc|fc|sc|aj)\s+", "", name)
    return name


def fixture_time(row):
    date_value = str(row.get("date") or "")
    start_value = str(row.get("start_time") or "")

    if "T" in start_value:
        return pd.to_datetime(
            start_value, utc=True, errors="coerce"
        )

    if "T" in date_value:
        return pd.to_datetime(
            date_value, utc=True, errors="coerce"
        )

    return pd.to_datetime(
        date_value + " " + start_value,
        utc=True,
        errors="coerce",
    )


def load_database():
    conn = sqlite3.connect(DB_PATH)

    fixtures = pd.read_sql_query(
        """
        SELECT game_id, league, date, start_time,
               home_team, away_team,
               home_score, away_score
        FROM api_ninjas_fixtures
        """,
        conn,
    )

    odds = pd.read_sql_query(
        """
        SELECT event_id, league, match_date,
               home_team, away_team,
               bookmaker, market_type,
               line, home_or_over, away_or_under,
               odds_status, captured_at
        FROM odds_history
        WHERE LOWER(market_type) = 'asian_handicap'
          AND LOWER(bookmaker) = ?
          AND LOWER(COALESCE(odds_status,'')) = 'open'
        """,
        conn,
        params=(BOOKMAKER,),
    )

    conn.close()
    return fixtures, odds


def main():

    print("=" * 55)
    print("       ASIAN HANDICAP V2 - DRY RUN")
    print("=" * 55)

    print("DRY RUN: ON")
    print("TELEGRAM: OFF")
    print("KHONG SUA BOT CHINH")

    if not DB_PATH.exists():
        print("LOI: Khong tim thay football.db")
        return 1

    if not MODEL_PATH.exists():
        print("LOI: Khong tim thay asian_handicap_model_v2.pkl")
        print("Hay chay train_asian_handicap_model.py truoc.")
        return 1

    try:
        model = joblib.load(MODEL_PATH)
    except Exception as e:
        print("LOI DOC MODEL:", e)
        return 1

    model_features = model.get("features", FEATURES)

    if len(model_features) != 16:
        print("LOI: Model khong co 16 features")
        return 1

    try:
        fixtures, odds = load_database()
    except Exception as e:
        print("LOI DATABASE:", e)
        return 1

    print("So fixtures:", len(fixtures))
    print("So odds AH SBOBET:", len(odds))
    print("So features model:", len(model_features))

    if fixtures.empty or odds.empty:
        print("Khong co du lieu de kiem tra.")
        return 0

    fixtures["date_dt"] = pd.to_datetime(
        fixtures.apply(fixture_time, axis=1),
        utc=True,
        errors="coerce",
    )

    fixtures["home_norm"] = fixtures["home_team"].map(
        normalize_team
    )

    fixtures["away_norm"] = fixtures["away_team"].map(
        normalize_team
    )

    odds["match_dt"] = pd.to_datetime(
        odds["match_date"],
        utc=True,
        errors="coerce",
    )

    odds["captured_dt"] = pd.to_datetime(
        odds["captured_at"],
        utc=True,
        errors="coerce",
    )

    odds["home_norm"] = odds["home_team"].map(
        normalize_team
    )

    odds["away_norm"] = odds["away_team"].map(
        normalize_team
    )

    odds["line"] = pd.to_numeric(
        odds["line"], errors="coerce"
    )

    odds = odds.dropna(
        subset=["match_dt", "captured_dt", "line"]
    )

    # Chi lay snapshot moi nhat cua tung event va line.
    odds = odds.sort_values("captured_dt")

    odds = odds.drop_duplicates(
        subset=["event_id", "line", "bookmaker", "market_type"],
        keep="last",
    )

    matched = 0
    unmatched = 0

    print("-" * 55)

    for _, odd in odds.iterrows():

        candidates = fixtures[
            (fixtures["home_norm"] == odd["home_norm"])
            &
            (fixtures["away_norm"] == odd["away_norm"])
        ].copy()

        if candidates.empty:
            unmatched += 1
            print(
                "KHONG GHEP DUOC:",
                odd["home_team"],
                "-",
                odd["away_team"],
            )
            continue

        candidates["time_gap"] = (
            candidates["date_dt"] - odd["match_dt"]
        ).abs().dt.total_seconds() / 60

        candidates = candidates[
            candidates["time_gap"] <= TIME_TOLERANCE_MINUTES
        ]

        if candidates.empty:
            unmatched += 1
            print(
                "LECH GIO:",
                odd["home_team"],
                "-",
                odd["away_team"],
            )
            continue

        matched += 1

        fixture = candidates.sort_values(
            "time_gap"
        ).iloc[0]

        print()
        print(
            fixture["home_team"],
            "vs",
            fixture["away_team"],
        )

        print("AH line:", odd["line"])
        print("Odds home:", odd["home_or_over"])
        print("Odds away:", odd["away_or_under"])
        print("Kickoff:", fixture["date_dt"])

    print()
    print("=" * 55)
    print("TONG KET")
    print("=" * 55)

    print("Tong odds kiem tra:", len(odds))
    print("So tran ghep duoc:", matched)
    print("So tran khong ghep duoc:", unmatched)

    print()
    print("CHUA TINH XAC SUAT AH.")
    print("Can xac minh quy uoc dau handicap cua API.")
    print("Telegram da gui: 0")

    print("=" * 55)

    return 0


if __name__ == "__main__":
    sys.exit(main())
