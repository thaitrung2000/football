import sqlite3
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.linear_model import PoissonRegressor
from sklearn.metrics import mean_absolute_error, mean_poisson_deviance

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "data" / "football.db"
MODEL_PATH = BASE_DIR / "models" / "asian_handicap_model_v2.pkl"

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


def match_datetime(match):
    value = match.get("start_time") or match.get("date")
    return pd.to_datetime(value, utc=True, errors="coerce")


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
        if venue is None and team not in (match["home_team"], match["away_team"]):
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

    history.sort(key=lambda item: item["datetime"], reverse=True)
    return history[:last_n]


def build_features(matches):
    rows = []

    for index, match in enumerate(matches, start=1):
        current_dt = match_datetime(match)
        if pd.isna(current_dt):
            continue

        home = match["home_team"]
        away = match["away_team"]

        home_all = summarize(team_history(matches, home, current_dt))
        away_all = summarize(team_history(matches, away, current_dt))
        home_at_home = summarize(team_history(matches, home, current_dt, venue="home"))
        away_away = summarize(team_history(matches, away, current_dt, venue="away"))

        rows.append({
            "game_id": match["game_id"],
            "date": match.get("date"),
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
        })

        if index % 500 == 0:
            print("Da tao features:", index, "/", len(matches))

    return pd.DataFrame(rows)


def main():
    if not DB_PATH.exists():
        raise FileNotFoundError(f"Khong tim thay database: {DB_PATH}")

    print("1. Doc fixtures tu SQLite...")
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    matches = [
        dict(row)
        for row in conn.execute("""
            SELECT game_id, date, start_time, home_team, away_team,
                   home_score, away_score
            FROM api_ninjas_fixtures
        """).fetchall()
    ]

    scores = pd.read_sql_query("""
        SELECT game_id, home_score, away_score
        FROM api_ninjas_fixtures
        WHERE home_score IS NOT NULL
          AND away_score IS NOT NULL
    """, conn)
    conn.close()

    print("Tong fixtures:", len(matches))
    print("2. Tao bo 16 features (khong sua match_features.csv)...")
    feature_df = build_features(matches)

    print("3. Ghep ty so bang game_id...")
    df = feature_df.merge(scores, on="game_id", how="inner")
    df["home_score"] = pd.to_numeric(df["home_score"], errors="coerce")
    df["away_score"] = pd.to_numeric(df["away_score"], errors="coerce")
    df = df.dropna(subset=FEATURE_COLUMNS + ["home_score", "away_score"])
    df = df.sort_values(["date", "game_id"]).reset_index(drop=True)

    if len(df) < 20:
        raise ValueError(
            f"Chi co {len(df)} tran hop le; dung lai de tranh tao model qua it du lieu."
        )

    X = df[FEATURE_COLUMNS].replace([np.inf, -np.inf], np.nan).fillna(0)
    y_home = df["home_score"].astype(float)
    y_away = df["away_score"].astype(float)

    split_index = int(len(df) * 0.8)
    if split_index <= 0 or split_index >= len(df):
        raise ValueError("Khong du du lieu de chia train/test 80/20.")

    X_train, X_test = X.iloc[:split_index], X.iloc[split_index:]
    yh_train, yh_test = y_home.iloc[:split_index], y_home.iloc[split_index:]
    ya_train, ya_test = y_away.iloc[:split_index], y_away.iloc[split_index:]

    print("4. Huan luyen hai PoissonRegressor...")
    home_model = PoissonRegressor(alpha=1.0, max_iter=1000)
    away_model = PoissonRegressor(alpha=1.0, max_iter=1000)
    home_model.fit(X_train, yh_train)
    away_model.fit(X_train, ya_train)

    pred_home = np.clip(home_model.predict(X_test), 1e-9, None)
    pred_away = np.clip(away_model.predict(X_test), 1e-9, None)

    print("\n===== KET QUA AH V2 (MO HINH BAN THANG) =====")
    print("Tong tran:", len(df))
    print("Train:", len(X_train))
    print("Test:", len(X_test))
    print("Home MAE:", round(mean_absolute_error(yh_test, pred_home), 4))
    print("Away MAE:", round(mean_absolute_error(ya_test, pred_away), 4))
    print("Home Poisson deviance:", round(mean_poisson_deviance(yh_test, pred_home), 4))
    print("Away Poisson deviance:", round(mean_poisson_deviance(ya_test, pred_away), 4))

    bundle = {
        "home_model": home_model,
        "away_model": away_model,
        "features": FEATURE_COLUMNS,
        "max_goals": 10,
        "description": "Asian Handicap V2 - two PoissonRegressor goal models, 16 features",
    }

    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(bundle, MODEL_PATH)

    # Verify the saved artifact can be loaded and has the expected bundle structure.
    check = joblib.load(MODEL_PATH)
    assert check["features"] == FEATURE_COLUMNS
    assert "home_model" in check and "away_model" in check

    print("\nDa luu va kiem tra model:", MODEL_PATH)
    print("So features:", len(check["features"]))
    print("HOAN TAT!")


if __name__ == "__main__":
    main()
