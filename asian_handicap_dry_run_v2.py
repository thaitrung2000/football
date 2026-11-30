
import os
import re
import sqlite3
import unicodedata
from datetime import timedelta

import joblib
import numpy as np
import pandas as pd
from scipy.stats import poisson


# ============================================================
# CAU HINH
# ============================================================

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "data", "football.db")
MODEL_PATH = os.path.join(BASE_DIR, "models", "asian_handicap_model_v2.pkl")

BOOKMAKER = "sbobet"
TIME_TOLERANCE_MINUTES = 15
AH_THRESHOLD = 0.60

FEATURE_COLUMNS = [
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


# ============================================================
# DOC VA CHUAN HOA
# ============================================================

def normalize_team(name):
    if not name:
        return ""

    name = str(name).lower().strip()
    name = unicodedata.normalize("NFKD", name)
    name = "".join(
        c for c in name if not unicodedata.combining(c)
    )
    name = re.sub(r"[^a-z0-9 ]", " ", name)
    name = re.sub(r"\s+", " ", name).strip()

    return ALIASES.get(name, name)


def parse_datetime(value):
    if value is None:
        return pd.NaT

    return pd.to_datetime(value, utc=True, errors="coerce")


def match_datetime(match):
    value = match.get("start_time") or match.get("date")
    return parse_datetime(value)


# ============================================================
# TAO 16 FEATURES GIONG MODEL HUAN LUYEN
# ============================================================

def summarize(history):
    if not history:
        return {
            "played": 0,
            "form_points": 0.0,
            "goals_avg": 0.0,
            "conceded_avg": 0.0,
        }

    return {
        "played": len(history),
        "form_points": sum(x["points"] for x in history) / len(history),
        "goals_avg": sum(x["goals_for"] for x in history) / len(history),
        "conceded_avg": sum(x["goals_against"] for x in history) / len(history),
    }


def team_history(matches, team, before, venue=None, last_n=5):
    history = []

    for match in matches:
        if match["home_score"] is None or match["away_score"] is None:
            continue

        if venue == "home" and match["home_team"] != team:
            continue

        if venue == "away" and match["away_team"] != team:
            continue

        if venue is None and team not in (
            match["home_team"], match["away_team"]
        ):
            continue

        dt = match_datetime(match)

        if pd.isna(dt) or dt >= before:
            continue

        hs = int(match["home_score"])
        aws = int(match["away_score"])

        if match["home_team"] == team:
            gf, ga = hs, aws
        else:
            gf, ga = aws, hs

        points = 3 if gf > ga else 1 if gf == ga else 0

        history.append({
            "datetime": dt,
            "points": points,
            "goals_for": gf,
            "goals_against": ga,
        })

    history.sort(
        key=lambda item: item["datetime"],
        reverse=True
    )

    return history[:last_n]


def build_one_feature(match, all_matches):
    current_dt = match_datetime(match)

    if pd.isna(current_dt):
        return None

    home = match["home_team"]
    away = match["away_team"]

    home_all = summarize(
        team_history(all_matches, home, current_dt)
    )
    away_all = summarize(
        team_history(all_matches, away, current_dt)
    )
    home_at_home = summarize(
        team_history(all_matches, home, current_dt, venue="home")
    )
    away_away = summarize(
        team_history(all_matches, away, current_dt, venue="away")
    )

    return {
        "home_played": home_all["played"],
        "away_played": away_all["played"],
        "home_form_points": home_all["form_points"],
        "away_form_points": away_all["form_points"],
        "home_goals_avg": home_all["goals_avg"],
        "away_goals_avg": away_all["goals_avg"],
        "home_conceded_avg": home_all["conceded_avg"],
        "away_conceded_avg": away_all["conceded_avg"],
        "home_home_played": home_at_home["played"],
        "home_home_form_points": home_at_home["form_points"],
        "away_away_played": away_away["played"],
        "away_away_form_points": away_away["form_points"],
        "home_home_goals_avg": home_at_home["goals_avg"],
        "home_home_conceded_avg": home_at_home["conceded_avg"],
        "away_away_goals_avg": away_away["goals_avg"],
        "away_away_conceded_avg": away_away["conceded_avg"],
    }


# ============================================================
# XAC SUAT TY SO POISSON
# ============================================================

def score_probability_matrix(home_mean, away_mean, max_goals):
    goals = np.arange(max_goals + 1)

    home_probs = poisson.pmf(goals, home_mean)
    away_probs = poisson.pmf(goals, away_mean)

    matrix = np.outer(home_probs, away_probs)

    total = matrix.sum()

    if total <= 0:
        raise ValueError("Khong tinh duoc ma tran xac suat.")

    return matrix / total


# ============================================================
# XU LY KEO CHAP
# ============================================================

def split_handicap(line):
    """
    Keo quarter duoc tach thanh hai nua keo.
    Vi du:
      +0.25 -> 0.0 va +0.5
      -0.25 -> -0.5 va 0.0
      +0.75 -> +0.5 va +1.0
    """

    line = float(line)

    quarter = abs(line * 4 - round(line * 4)) < 1e-7

    if quarter:
        fraction = abs(line) % 1

        if abs(fraction - 0.25) < 1e-7 or abs(fraction - 0.75) < 1e-7:
            return [line - 0.25, line + 0.25]

    return [line]


def component_result(goal_difference, line):
    adjusted = goal_difference + line

    if adjusted > 1e-8:
        return "W"

    if adjusted < -1e-8:
        return "L"

    return "P"


def settlement_category(goal_difference, line):
    components = [
        component_result(goal_difference, part)
        for part in split_handicap(line)
    ]

    if len(components) == 1:
        return {
            "W": "full_win",
            "P": "push",
            "L": "full_loss",
        }[components[0]]

    result = "".join(components)

    if result == "WW":
        return "full_win"

    if result in ("WP", "PW"):
        return "half_win"

    if result == "PP":
        return "push"

    if result in ("LP", "PL"):
        return "half_loss"

    return "full_loss"


def handicap_probabilities(matrix, home_line, is_home):
    result = {
        "full_win": 0.0,
        "half_win": 0.0,
        "push": 0.0,
        "half_loss": 0.0,
        "full_loss": 0.0,
    }

    max_goals = matrix.shape[0] - 1

    for home_goals in range(max_goals + 1):
        for away_goals in range(max_goals + 1):
            probability = matrix[home_goals, away_goals]

            if is_home:
                goal_difference = home_goals - away_goals
                bet_line = home_line
            else:
                goal_difference = away_goals - home_goals
                bet_line = -home_line

            category = settlement_category(
                goal_difference,
                bet_line
            )

            result[category] += probability

    return result


def calculate_ev(probabilities, odds):
    if odds is None or not np.isfinite(odds) or odds <= 1:
        return None

    return (
        probabilities["full_win"] * (odds - 1)
        + probabilities["half_win"] * (odds - 1) / 2
        - probabilities["half_loss"] * 0.5
        - probabilities["full_loss"]
    )


# ============================================================
# GHEP ODDS VA FIXTURE
# ============================================================

def find_fixture(odd, fixtures):
    odd_home = normalize_team(odd["home_team"])
    odd_away = normalize_team(odd["away_team"])
    odd_dt = parse_datetime(odd["match_date"])

    if pd.isna(odd_dt):
        return None

    best = None
    best_difference = None

    for fixture in fixtures:
        if normalize_team(fixture["home_team"]) != odd_home:
            continue

        if normalize_team(fixture["away_team"]) != odd_away:
            continue

        fixture_dt = match_datetime(fixture)

        if pd.isna(fixture_dt):
            continue

        difference = abs(
            (fixture_dt - odd_dt).total_seconds()
        ) / 60

        if difference > TIME_TOLERANCE_MINUTES:
            continue

        if best_difference is None or difference < best_difference:
            best = fixture
            best_difference = difference

    return best


# ============================================================
# MAIN DRY RUN
# ============================================================

def main():
    print("=" * 65)
    print("ASIAN HANDICAP V2 - PROBABILITY DRY RUN")
    print("DRY RUN: ON")
    print("TELEGRAM: OFF")
    print("KHONG SUA BOT CHINH")
    print("=" * 65)

    if not os.path.exists(DB_PATH):
        raise FileNotFoundError(DB_PATH)

    if not os.path.exists(MODEL_PATH):
        raise FileNotFoundError(MODEL_PATH)

    print("\n1. Doc model...")
    model = joblib.load(MODEL_PATH)

    if model["features"] != FEATURE_COLUMNS:
        raise ValueError("Danh sach 16 features khong khop model.")

    max_goals = int(model.get("max_goals", 10))

    print("Model OK - 16 features")

    print("\n2. Doc SQLite...")
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row

    fixtures = [
        dict(row)
        for row in conn.execute("""
            SELECT game_id, date, start_time,
                   home_team, away_team,
                   home_score, away_score
            FROM api_ninjas_fixtures
        """).fetchall()
    ]

    odds_rows = [
        dict(row)
        for row in conn.execute("""
            SELECT *
            FROM odds_history
            WHERE LOWER(bookmaker) = ?
              AND LOWER(market_type) LIKE '%asian%'
              AND line IS NOT NULL
              AND home_or_over IS NOT NULL
              AND away_or_under IS NOT NULL
            ORDER BY captured_at DESC
        """, (BOOKMAKER,)).fetchall()
    ]

    conn.close()

    print("Fixtures:", len(fixtures))
    print("Odds AH SBOBET:", len(odds_rows))

    print("\n3. Ghép odds voi fixture...")

    matched = []

    for odd in odds_rows:
        fixture = find_fixture(odd, fixtures)

        if fixture is not None:
            matched.append((odd, fixture))

    print("So odds ghep duoc:", len(matched))
    print("So odds khong ghep:", len(odds_rows) - len(matched))

    print("\n4. Tinh xac suat AH V2...")
    print("-" * 65)

    success = 0
    skipped = 0

    for odd, fixture in matched:
        features = build_one_feature(fixture, fixtures)

        if features is None:
            skipped += 1
            continue

        X = pd.DataFrame(
            [[features[column] for column in FEATURE_COLUMNS]],
            columns=FEATURE_COLUMNS
        )

        home_mean = float(
            np.clip(model["home_model"].predict(X)[0], 1e-6, None)
        )
        away_mean = float(
            np.clip(model["away_model"].predict(X)[0], 1e-6, None)
        )

        matrix = score_probability_matrix(
            home_mean,
            away_mean,
            max_goals
        )

        line = float(odd["line"])
        home_odds = float(odd["home_or_over"])
        away_odds = float(odd["away_or_under"])

        home_probs = handicap_probabilities(
            matrix, line, True
        )
        away_probs = handicap_probabilities(
            matrix, line, False
        )

        home_ev = calculate_ev(home_probs, home_odds)
        away_ev = calculate_ev(away_probs, away_odds)

        home_win_or_half = (
            home_probs["full_win"] + home_probs["half_win"]
        )
        away_win_or_half = (
            away_probs["full_win"] + away_probs["half_win"]
        )

        print(
            f"\n{fixture['home_team']} - {fixture['away_team']}"
        )
        print(
            f"Ngay da: {fixture.get('date')} | "
            f"Bookmaker: {odd['bookmaker']}"
        )
        print(
            f"AH home line: {line:+.2f} | "
            f"Odds home: {home_odds:.2f} | "
            f"Odds away: {away_odds:.2f}"
        )
        print(
            f"Du doan ban thang: "
            f"{home_mean:.2f} - {away_mean:.2f}"
        )

        print(
            "HOME | "
            f"Win: {home_probs['full_win']:.1%} | "
            f"Half win: {home_probs['half_win']:.1%} | "
            f"Push: {home_probs['push']:.1%} | "
            f"Half loss: {home_probs['half_loss']:.1%} | "
            f"Loss: {home_probs['full_loss']:.1%}"
        )

        print(
            "AWAY | "
            f"Win: {away_probs['full_win']:.1%} | "
            f"Half win: {away_probs['half_win']:.1%} | "
            f"Push: {away_probs['push']:.1%} | "
            f"Half loss: {away_probs['half_loss']:.1%} | "
            f"Loss: {away_probs['full_loss']:.1%}"
        )

        print(
            f"HOME win/half-win: {home_win_or_half:.1%} | "
            f"EV: {home_ev:+.2%}"
        )
        print(
            f"AWAY win/half-win: {away_win_or_half:.1%} | "
            f"EV: {away_ev:+.2%}"
        )

        if home_win_or_half >= AH_THRESHOLD:
            print("HOME: DAT NGUONG XAC SUAT 60%")

        if away_win_or_half >= AH_THRESHOLD:
            print("AWAY: DAT NGUONG XAC SUAT 60%")

        success += 1

    print("\n" + "=" * 65)
    print("KET QUA DRY RUN")
    print("Odds ghep duoc:", len(matched))
    print("Da tinh xac suat:", success)
    print("Bo qua:", skipped)
    print("Telegram da gui: 0")
    print("Bot chinh da sua: KHONG")
    print("=" * 65)


if __name__ == "__main__":
    main()
