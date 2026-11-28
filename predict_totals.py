
import sqlite3
import joblib
import pandas as pd

from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "data" / "football.db"
MODEL_PATH = BASE_DIR / "models" / "total_goals_model.pkl"


def get_team_form(conn, team_name, venue="all", last_n=5):
    if venue == "home":
        condition = "home_team = ?"
    elif venue == "away":
        condition = "away_team = ?"
    else:
        condition = "(home_team = ? OR away_team = ?)"

    if venue == "all":
        params = (team_name, team_name)
    else:
        params = (team_name,)

    query = f"""
        SELECT start_time, date, home_team, away_team,
               home_score, away_score
        FROM api_ninjas_fixtures
        WHERE {condition}
          AND home_score IS NOT NULL
          AND away_score IS NOT NULL
        ORDER BY COALESCE(start_time, date) DESC
    """

    matches = pd.read_sql_query(query, conn, params=params)

    matches = matches.head(last_n)

    points = []
    goals_scored = []
    goals_conceded = []

    for _, match in matches.iterrows():
        home_goals = int(match["home_score"])
        away_goals = int(match["away_score"])

        if match["home_team"].lower() == team_name.lower():
            scored = home_goals
            conceded = away_goals
        else:
            scored = away_goals
            conceded = home_goals

        if scored > conceded:
            point = 3
        elif scored == conceded:
            point = 1
        else:
            point = 0

        points.append(point)
        goals_scored.append(scored)
        goals_conceded.append(conceded)

    played = len(matches)

    if played == 0:
        return {
            "played": 0,
            "form_points": 0,
            "goals_avg": 0,
            "conceded_avg": 0
        }

    return {
        "played": played,
        "form_points": sum(points) / played,
        "goals_avg": sum(goals_scored) / played,
        "conceded_avg": sum(goals_conceded) / played
    }


def main():
    if not MODEL_PATH.exists():
        print("Khong tim thay mo hinh. Hay chay train_totals_model.py truoc.")
        return

    bundle = joblib.load(MODEL_PATH)
    model = bundle["model"]
    feature_names = bundle["feature_names"]
    classes = bundle["classes"]

    home_team = input("Nhap ten doi chu nha: ").strip()
    away_team = input("Nhap ten doi khach: ").strip()

    if not home_team or not away_team:
        print("Ten doi bong khong duoc de trong.")
        return

    conn = sqlite3.connect(DB_PATH)

    home_form = get_team_form(conn, home_team, "all")
    away_form = get_team_form(conn, away_team, "all")

    home_venue = get_team_form(conn, home_team, "home")
    away_venue = get_team_form(conn, away_team, "away")

    conn.close()

    features = {
        "home_played": home_form["played"],
        "away_played": away_form["played"],
        "home_form_points": home_form["form_points"],
        "away_form_points": away_form["form_points"],
        "home_goals_avg": home_form["goals_avg"],
        "away_goals_avg": away_form["goals_avg"],
        "home_conceded_avg": home_form["conceded_avg"],
        "away_conceded_avg": away_form["conceded_avg"],
        "home_home_played": home_venue["played"],
        "home_home_form_points": home_venue["form_points"],
        "away_away_played": away_venue["played"],
        "away_away_form_points": away_venue["form_points"]
    }

    X = pd.DataFrame([features])[feature_names]

    probabilities = model.predict_proba(X)[0]

    prob_xiu = 0
    prob_tai = 0

    for class_value, probability in zip(classes, probabilities):
        if int(class_value) == 0:
            prob_xiu = probability * 100
        elif int(class_value) == 1:
            prob_tai = probability * 100

    print("\n======================================")
    print("DU DOAN TAI/XIU 2.5")
    print(home_team, "vs", away_team)
    print("======================================")

    print(f"Tai 2.5: {prob_tai:.2f}%")
    print(f"Xiu 2.5: {prob_xiu:.2f}%")

    if prob_tai > prob_xiu:
        print("\nDu doan cao nhat: TAI 2.5")
    elif prob_xiu > prob_tai:
        print("\nDu doan cao nhat: XIU 2.5")
    else:
        print("\nHai lua chon co xac suat bang nhau.")

    print("\nPhong do 5 tran gan nhat:")
    print("Chu nha:", home_form)
    print("Doi khach:", away_form)

    print("\nPhong do san nha:")
    print(home_venue)

    print("\nPhong do san khach:")
    print(away_venue)


if __name__ == "__main__":
    main()
