import os
import re
import sqlite3
import unicodedata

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

BOOKMAKER_PRIORITY = {
    "sbobet": 1,
    "crown": 2,
    "hkjc": 3,
}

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


# ============================================================
# CHUAN HOA TEN DOI
# ============================================================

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
    if not name:
        return ""

    name = str(name).lower().strip()

    name = unicodedata.normalize("NFKD", name)
    name = "".join(
        c for c in name
        if not unicodedata.combining(c)
    )

    name = re.sub(r"[^a-z0-9 ]", " ", name)
    name = re.sub(r"\s+", " ", name).strip()

    return ALIASES.get(name, name)


def parse_datetime(value):
    if value is None:
        return pd.NaT

    return pd.to_datetime(
        value,
        utc=True,
        errors="coerce"
    )


def match_datetime(match):
    value = match.get("start_time") or match.get("date")
    return parse_datetime(value)


# ============================================================
# TAO 16 FEATURES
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
        "form_points": sum(
            x["points"] for x in history
        ) / len(history),

        "goals_avg": sum(
            x["goals_for"] for x in history
        ) / len(history),

        "conceded_avg": sum(
            x["goals_against"] for x in history
        ) / len(history),
    }


def team_history(
    matches,
    team,
    before,
    venue=None,
    last_n=5
):

    history = []

    for match in matches:

        if (
            match["home_score"] is None
            or match["away_score"] is None
        ):
            continue

        if (
            venue == "home"
            and match["home_team"] != team
        ):
            continue

        if (
            venue == "away"
            and match["away_team"] != team
        ):
            continue

        if (
            venue is None
            and team not in (
                match["home_team"],
                match["away_team"],
            )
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

        points = (
            3 if gf > ga
            else 1 if gf == ga
            else 0
        )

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
        team_history(
            all_matches,
            home,
            current_dt
        )
    )

    away_all = summarize(
        team_history(
            all_matches,
            away,
            current_dt
        )
    )

    home_at_home = summarize(
        team_history(
            all_matches,
            home,
            current_dt,
            venue="home"
        )
    )

    away_away = summarize(
        team_history(
            all_matches,
            away,
            current_dt,
            venue="away"
        )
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
# POISSON
# ============================================================

def score_probability_matrix(
    home_mean,
    away_mean,
    max_goals
):

    goals = np.arange(max_goals + 1)

    home_probs = poisson.pmf(
        goals,
        home_mean
    )

    away_probs = poisson.pmf(
        goals,
        away_mean
    )

    matrix = np.outer(
        home_probs,
        away_probs
    )

    total = matrix.sum()

    if total <= 0:
        raise ValueError(
            "Khong tinh duoc ma tran xac suat."
        )

    return matrix / total


# ============================================================
# ASIAN HANDICAP
# ============================================================

def split_handicap(line):

    line = float(line)

    quarter = (
        abs(line * 4 - round(line * 4))
        < 1e-7
    )

    if quarter:

        fraction = abs(line) % 1

        if (
            abs(fraction - 0.25) < 1e-7
            or
            abs(fraction - 0.75) < 1e-7
        ):
            return [
                line - 0.25,
                line + 0.25
            ]

    return [line]


def component_result(
    goal_difference,
    line
):

    adjusted = goal_difference + line

    if adjusted > 1e-8:
        return "W"

    if adjusted < -1e-8:
        return "L"

    return "P"


def settlement_category(
    goal_difference,
    line
):

    components = [
        component_result(
            goal_difference,
            part
        )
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


def handicap_probabilities(
    matrix,
    home_line,
    is_home
):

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

            probability = matrix[
                home_goals,
                away_goals
            ]

            if is_home:

                goal_difference = (
                    home_goals - away_goals
                )

                bet_line = home_line

            else:

                goal_difference = (
                    away_goals - home_goals
                )

                bet_line = -home_line

            category = settlement_category(
                goal_difference,
                bet_line
            )

            result[category] += probability

    return result


def calculate_ev(
    probabilities,
    odds
):

    if (
        odds is None
        or not np.isfinite(odds)
        or odds <= 1
    ):
        return None

    return (
        probabilities["full_win"]
        * (odds - 1)

        + probabilities["half_win"]
        * (odds - 1) / 2

        - probabilities["half_loss"] * 0.5

        - probabilities["full_loss"]
    )


# ============================================================
# GHEP ODDS VOI FIXTURE
# ============================================================

def find_fixture(
    odd,
    fixtures
):

    odd_home = normalize_team(
        odd["home_team"]
    )

    odd_away = normalize_team(
        odd["away_team"]
    )

    odd_dt = parse_datetime(
        odd["match_date"]
    )

    if pd.isna(odd_dt):
        return None

    best = None
    best_difference = None

    for fixture in fixtures:

        if (
            normalize_team(
                fixture["home_team"]
            )
            != odd_home
        ):
            continue

        if (
            normalize_team(
                fixture["away_team"]
            )
            != odd_away
        ):
            continue

        fixture_dt = match_datetime(
            fixture
        )

        if pd.isna(fixture_dt):
            continue

        difference = abs(
            (
                fixture_dt - odd_dt
            ).total_seconds()
        ) / 60

        if difference > TIME_TOLERANCE_MINUTES:
            continue

        if (
            best_difference is None
            or difference < best_difference
        ):
            best = fixture
            best_difference = difference

    return best


# ============================================================
# CHON KEO TOT NHAT
# ============================================================

def choose_best_bet(
    home_ev,
    away_ev,
    home_probability,
    away_probability
):

    candidates = []

    if (
        home_ev is not None
        and home_ev > 0
        and home_probability >= AH_THRESHOLD
    ):
        candidates.append({
            "side": "HOME",
            "probability": home_probability,
            "ev": home_ev,
        })

    if (
        away_ev is not None
        and away_ev > 0
        and away_probability >= AH_THRESHOLD
    ):
        candidates.append({
            "side": "AWAY",
            "probability": away_probability,
            "ev": away_ev,
        })

    if not candidates:
        return None

    return max(
        candidates,
        key=lambda item: item["ev"]
    )


# ============================================================
# DRY RUN
# ============================================================

def main():

    print("=" * 65)
    print("ASIAN HANDICAP V2 - ALERT DRY RUN")
    print("TELEGRAM: OFF")
    print("=" * 65)

    if not os.path.exists(DB_PATH):
        raise FileNotFoundError(DB_PATH)

    if not os.path.exists(MODEL_PATH):
        raise FileNotFoundError(MODEL_PATH)

    model = joblib.load(
        MODEL_PATH
    )

    if model["features"] != FEATURE_COLUMNS:
        raise ValueError(
            "Danh sach 16 features khong khop model."
        )

    max_goals = int(
        model.get("max_goals", 10)
    )

    conn = sqlite3.connect(
        DB_PATH
    )

    conn.row_factory = sqlite3.Row

    try:

        fixtures = [
            dict(row)
            for row in conn.execute("""
                SELECT
                    game_id,
                    date,
                    start_time,
                    home_team,
                    away_team,
                    home_score,
                    away_score,
                    status
                FROM api_ninjas_fixtures
            """).fetchall()
        ]

        odds_rows = [
            dict(row)
            for row in conn.execute("""
                SELECT *
                FROM odds_history
                WHERE LOWER(market_type) = 'asian_handicap'
                  AND LOWER(bookmaker) = 'sbobet'
                  AND LOWER(odds_status) = 'open'
                  AND home_or_over > 1
                  AND away_or_under > 1
                  AND line IS NOT NULL
                  AND home_or_over IS NOT NULL
                  AND away_or_under IS NOT NULL
                ORDER BY captured_at DESC
            """).fetchall()
        ]

    finally:
        conn.close()

    print(
        "Fixtures:",
        len(fixtures)
    )

    print(
        "Odds AH:",
        len(odds_rows)
    )

    # --------------------------------------------------------
    # CHI GIU ODDS CUA TRAN CHUA DAU
    # --------------------------------------------------------

    now = pd.Timestamp.now(
        tz="UTC"
    )

    upcoming = []

    for odd in odds_rows:

        captured = pd.to_datetime(
            odd["captured_at"], utc=True, errors="coerce"
        )

        if pd.isna(captured):
            continue

        if captured > now:
            continue

        if now - captured > pd.Timedelta(hours=3):
            continue


        fixture = find_fixture(
            odd,
            fixtures
        )

        if fixture is None:
            continue

        kickoff = match_datetime(
            fixture
        )

        if pd.isna(kickoff):
            continue

        if kickoff <= now:
            continue

        if fixture.get("status") != "scheduled":
            continue

        vn_today = now.tz_convert("Asia/Ho_Chi_Minh").date()
        vn_match = kickoff.tz_convert("Asia/Ho_Chi_Minh").date()

        if not (
            vn_today <= vn_match
            <= vn_today + pd.Timedelta(days=1)
        ):
            continue

        upcoming.append(
            (odd, fixture)
        )

    print(
        "Odds AH tran sap da:",
        len(upcoming)
    )

    if not upcoming:

        print(
            "\nKHONG CO TRAN SAP DAU "
            "CO ODDS AH DE KIEM TRA."
        )

        return

    # --------------------------------------------------------
    # LOAI TRUNG TRAN + LINE + BOOKMAKER
    # --------------------------------------------------------

    seen = set()

    selected_odds = []

    for odd, fixture in upcoming:

        if str(odd["bookmaker"]).strip().lower() != "sbobet":
            continue

        key = (
            str(fixture["game_id"]),
            float(odd["line"]),
            str(odd["bookmaker"]).lower()
        )

        if key in seen:
            continue

        seen.add(key)

        selected_odds.append(
            (odd, fixture)
        )

    # --------------------------------------------------------
    # TINH TOAN
    # --------------------------------------------------------


    main_lines = {}

    for odd, fixture in selected_odds:

        game_id = str(fixture["game_id"])
        captured = pd.to_datetime(
            odd["captured_at"], utc=True, errors="coerce"
        )

        if pd.isna(captured):
            continue

        balance = abs(
            float(odd["home_or_over"])
            - float(odd["away_or_under"])
        )

        current = main_lines.get(game_id)

        if (
            current is None
            or captured > current[0]
            or (
                captured == current[0]
                and balance < current[1]
            )
        ):
            main_lines[game_id] = (
                captured, balance, odd, fixture
            )

    selected_odds = [
        (item[2], item[3])
        for item in main_lines.values()
    ]

    print("SO TRAN MAIN LINE SBOBET:", len(selected_odds))

    results = []

    for odd, fixture in selected_odds:

        features = build_one_feature(
            fixture,
            fixtures
        )

        if features is None:
            continue

        X = pd.DataFrame(
            [[
                features[column]
                for column in FEATURE_COLUMNS
            ]],
            columns=FEATURE_COLUMNS
        )

        home_mean = float(
            np.clip(
                model["home_model"].predict(X)[0],
                1e-6,
                None
            )
        )

        away_mean = float(
            np.clip(
                model["away_model"].predict(X)[0],
                1e-6,
                None
            )
        )

        matrix = score_probability_matrix(
            home_mean,
            away_mean,
            max_goals
        )

        line = float(
            odd["line"]
        )

        home_odds = float(
            odd["home_or_over"]
        )

        away_odds = float(
            odd["away_or_under"]
        )

        home_probs = handicap_probabilities(
            matrix,
            line,
            True
        )

        away_probs = handicap_probabilities(
            matrix,
            line,
            False
        )

        home_ev = calculate_ev(
            home_probs,
            home_odds
        )

        away_ev = calculate_ev(
            away_probs,
            away_odds
        )

        home_probability = (
            home_probs["full_win"]
            + home_probs["half_win"]
        )

        away_probability = (
            away_probs["full_win"]
            + away_probs["half_win"]
        )

        best = choose_best_bet(
            home_ev,
            away_ev,
            home_probability,
            away_probability
        )

        print("\n" + "-" * 65)

        print(
            f"{fixture['home_team']} "
            f"vs "
            f"{fixture['away_team']}"
        )

        print(
            f"Kickoff: {fixture['start_time']}"
        )

        print(
            f"Bookmaker: {odd['bookmaker']}"
        )

        print(
            f"AH line: {line:+.2f}"
        )

        print(
            f"Odds HOME/AWAY: "
            f"{home_odds:.2f} / {away_odds:.2f}"
        )

        print(
            f"Goals model: "
            f"{home_mean:.2f} - {away_mean:.2f}"
        )

        print(
            f"HOME: "
            f"{home_probability:.2%} | "
            f"EV {home_ev:+.2%}"
        )

        print(
            f"AWAY: "
            f"{away_probability:.2%} | "
            f"EV {away_ev:+.2%}"
        )

        if best:

            print(
                f">>> DAT DIEU KIEN: "
                f"{best['side']} | "
                f"{best['probability']:.2%} | "
                f"EV {best['ev']:+.2%}"
            )

            from prediction_tracker import save_prediction

            saved = save_prediction(
                fixture,
                odd,
                best,
                "asian_handicap",
                home_mean,
                away_mean
            )

            if saved:
                print("DA LUU TIN HIEU MO PHONG")
            else:
                print("TIN HIEU DA TON TAI")

            results.append({
                "fixture": fixture,
                "odd": odd,
                "bet": best,
            })

        else:

            print(
                ">>> KHONG DAT DIEU KIEN"
            )

    print("\n" + "=" * 65)
    print(
        "SO KEO DAT DIEU KIEN:",
        len(results)
    )
    print(
        "TELEGRAM DA GUI: 0"
    )
    print("=" * 65)


if __name__ == "__main__":
    main()