
import joblib
import pandas as pd
import sqlite3

from football_predictor.config import DATABASE_PATH, MODELS_DIR


def get_team_form(conn, team_name, venue="all", last_n=5):
    query = """
        SELECT start_time, date, home_team, away_team,
               home_score, away_score
        FROM api_ninjas_fixtures
        WHERE (home_team = ? OR away_team = ?)
          AND home_score IS NOT NULL
          AND away_score IS NOT NULL
        ORDER BY start_time DESC, date DESC
    """

    rows = conn.execute(query, (team_name, team_name)).fetchall()

    history = []

    for row in rows:
        start_time, date, home, away, hs, aws = row

        # Loc tran theo san dau
        if venue == "home" and home != team_name:
            continue

        if venue == "away" and away != team_name:
            continue

        if home == team_name:
            gf, ga = int(hs), int(aws)
        else:
            gf, ga = int(aws), int(hs)

        if gf > ga:
            points = 3
        elif gf == ga:
            points = 1
        else:
            points = 0

        history.append((points, gf, ga))

        if len(history) >= last_n:
            break

    if not history:
        return {
            "played": 0,
            "form_points": 0.0,
            "goals_avg": 0.0,
            "conceded_avg": 0.0
        }

    return {
        "played": len(history),
        "form_points": sum(x[0] for x in history) / len(history),
        "goals_avg": sum(x[1] for x in history) / len(history),
        "conceded_avg": sum(x[2] for x in history) / len(history)
    }


def predict(home_team, away_team):
    package = joblib.load(MODELS_DIR / "result_model.pkl")

    model = package["model"]
    encoder = package["encoder"]
    feature_names = package["features"]

    conn = sqlite3.connect(DATABASE_PATH)

    try:
        # Phong do 5 tran gan nhat
        home = get_team_form(conn, home_team, "all")
        away = get_team_form(conn, away_team, "all")

        # Phong do rieng san nha va san khach
        home_venue = get_team_form(conn, home_team, "home")
        away_venue = get_team_form(conn, away_team, "away")

    finally:
        conn.close()

    if home["played"] == 0:
        print("Canh bao: Khong tim thay lich su thi dau cua doi chu nha.")

    if away["played"] == 0:
        print("Canh bao: Khong tim thay lich su thi dau cua doi khach.")

    data = {
        "home_played": home["played"],
        "away_played": away["played"],
        "home_form_points": home["form_points"],
        "away_form_points": away["form_points"],
        "home_goals_avg": home["goals_avg"],
        "away_goals_avg": away["goals_avg"],
        "home_conceded_avg": home["conceded_avg"],
        "away_conceded_avg": away["conceded_avg"],

        "home_home_played": home_venue["played"],
        "home_home_form_points": home_venue["form_points"],
        "away_away_played": away_venue["played"],
        "away_away_form_points": away_venue["form_points"]
    }

    X = pd.DataFrame([data], columns=feature_names)

    probabilities = model.predict_proba(X)[0]

    results = {}

    for class_id, probability in zip(model.classes_, probabilities):
        label = encoder.inverse_transform([class_id])[0]
        results[label] = probability * 100

    print("\n========== DU DOAN TRAN DAU ==========")
    print("Chu nha:", home_team)
    print("Doi khach:", away_team)

    print(f"\nChu nha thang (H): {results.get('H', 0):.2f}%")
    print(f"Hoa (D):          {results.get('D', 0):.2f}%")
    print(f"Doi khach thang (A): {results.get('A', 0):.2f}%")

    best = max(results, key=results.get)

    names = {
        "H": "Chu nha thang",
        "D": "Hoa",
        "A": "Doi khach thang"
    }

    print("\nDu doan cao nhat:", names[best])
    print("======================================")

    print("\nPhong do 5 tran gan nhat:")
    print("Chu nha:", home)
    print("Doi khach:", away)

    print("\nPhong do san nha:")
    print(home_venue)

    print("\nPhong do san khach:")
    print(away_venue)


if __name__ == "__main__":
    print("CHUONG TRINH DU DOAN BONG DA")

    home_team = input("Nhap ten doi chu nha: ").strip()
    away_team = input("Nhap ten doi khach: ").strip()

    if home_team and away_team:
        predict(home_team, away_team)
    else:
        print("Ban chua nhap du ten hai doi.")
