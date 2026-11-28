
import sqlite3
import joblib
import pandas as pd
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "data" / "football.db"
RESULT_MODEL_PATH = BASE_DIR / "models" / "result_model.pkl"
TOTAL_MODEL_PATH = BASE_DIR / "models" / "total_goals_model.pkl"


def get_team_form(conn, team_name, venue="all", last_n=5):
    query = """
        SELECT
            home_team,
            away_team,
            home_score,
            away_score,
            date,
            start_time
        FROM api_ninjas_fixtures
        WHERE (home_team = ? OR away_team = ?)
          AND home_score IS NOT NULL
          AND away_score IS NOT NULL
    """

    matches = pd.read_sql_query(
        query, conn, params=(team_name, team_name)
    )

    if matches.empty:
        return {
            "played": 0,
            "form_points": 0,
            "goals_avg": 0,
            "conceded_avg": 0
        }

    matches["match_datetime"] = pd.to_datetime(
        matches["start_time"].fillna(matches["date"]),
        utc=True,
        errors="coerce"
    )

    matches = matches.dropna(subset=["match_datetime"])

    if venue == "home":
        matches = matches[matches["home_team"] == team_name]
    elif venue == "away":
        matches = matches[matches["away_team"] == team_name]

    matches = matches.sort_values(
        "match_datetime", ascending=False
    ).head(last_n)

    if matches.empty:
        return {
            "played": 0,
            "form_points": 0,
            "goals_avg": 0,
            "conceded_avg": 0
        }

    points = []
    goals = []
    conceded = []

    for _, match in matches.iterrows():
        if match["home_team"] == team_name:
            scored = int(match["home_score"])
            received = int(match["away_score"])
        else:
            scored = int(match["away_score"])
            received = int(match["home_score"])

        goals.append(scored)
        conceded.append(received)

        if scored > received:
            points.append(3)
        elif scored == received:
            points.append(1)
        else:
            points.append(0)

    return {
        "played": len(matches),
        "form_points": sum(points) / len(points),
        "goals_avg": sum(goals) / len(goals),
        "conceded_avg": sum(conceded) / len(conceded)
    }


def build_features(conn, home_team, away_team):
    home = get_team_form(conn, home_team, "all")
    away = get_team_form(conn, away_team, "all")

    home_venue = get_team_form(conn, home_team, "home")
    away_venue = get_team_form(conn, away_team, "away")

    features = {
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

    return features, home, away, home_venue, away_venue


def main():
    print("=" * 55)
    print("       DU DOAN BONG DA - RESULT + TAI/XIU")
    print("=" * 55)

    if not DB_PATH.exists():
        print("KHONG TIM THAY DATABASE:", DB_PATH)
        return

    if not RESULT_MODEL_PATH.exists():
        print("KHONG TIM THAY RESULT MODEL:", RESULT_MODEL_PATH)
        return

    if not TOTAL_MODEL_PATH.exists():
        print("KHONG TIM THAY TOTAL MODEL:", TOTAL_MODEL_PATH)
        return

    result_bundle = joblib.load(RESULT_MODEL_PATH)
    total_bundle = joblib.load(TOTAL_MODEL_PATH)

    result_model = result_bundle["model"]
    total_model = total_bundle["model"]

    # Model ket qua H/D/A
    result_columns = result_bundle.get(
        "feature_names",
        result_bundle.get("features")
    )

    if result_columns is None:
        print("Khong tim thay danh sach features cua result model.")
        return

    # Model Tai/Xiu
    total_columns = total_bundle.get(
        "feature_names",
        total_bundle.get("features")
    )

    if total_columns is None:
        print("Khong tim thay danh sach features cua total model.")
        return

    encoder = result_bundle.get("encoder")

    home_team = input("\nNhap ten doi chu nha: ").strip()
    away_team = input("Nhap ten doi khach: ").strip()

    if not home_team or not away_team:
        print("Ban chua nhap du ten hai doi.")
        return

    conn = sqlite3.connect(DB_PATH)

    try:
        features, home, away, home_venue, away_venue = build_features(
            conn, home_team, away_team
        )
    except Exception as error:
        print("Loi khi doc du lieu:", error)
        conn.close()
        return

    conn.close()

    if home["played"] == 0:
        print("Khong tim thay lich su thi dau cua doi chu nha:", home_team)
        return

    if away["played"] == 0:
        print("Khong tim thay lich su thi dau cua doi khach:", away_team)
        return

    # Tao du lieu dau vao cho hai model
    X_result = pd.DataFrame(
        [[features[col] for col in result_columns]],
        columns=result_columns
    )

    X_total = pd.DataFrame(
        [[features[col] for col in total_columns]],
        columns=total_columns
    )

    # Du doan H/D/A
    result_probabilities = result_model.predict_proba(X_result)[0]

    if encoder is not None:
        result_labels = encoder.inverse_transform(
            result_model.classes_.astype(int)
        )
    else:
        result_labels = result_model.classes_

    result_names = {
        "H": "Chu nha thang",
        "D": "Hoa",
        "A": "Doi khach thang"
    }

    # Du doan Tai/Xiu
    total_probabilities = total_model.predict_proba(X_total)[0]

    total_classes = total_bundle.get(
        "classes",
        total_model.classes_
    )

    print("\n" + "=" * 55)
    print("TRAN DAU:", home_team, "vs", away_team)
    print("=" * 55)

    print("\n1. DU DOAN KET QUA H/D/A")

    result_scores = {}

    for label, probability in zip(
        result_labels, result_probabilities
    ):
        label = str(label)
        result_scores[label] = probability * 100
        print(
            f"{result_names.get(label, label)}: "
            f"{probability * 100:.2f}%"
        )

    if result_scores:
        best_result = max(result_scores, key=result_scores.get)
        print(
            "Du doan cao nhat:",
            result_names.get(best_result, best_result)
        )

    print("\n2. DU DOAN TAI/XIU 2.5")

    total_scores = {}

    for label, probability in zip(
        total_classes, total_probabilities
    ):
        label = str(label)

        if label in ("0", "Xiu"):
            name = "Xiu 2.5"
        elif label in ("1", "Tai"):
            name = "Tai 2.5"
        else:
            name = label

        total_scores[name] = probability * 100
        print(f"{name}: {probability * 100:.2f}%")

    if total_scores:
        best_total = max(total_scores, key=total_scores.get)
        print("Du doan cao nhat:", best_total)

    print("\n3. PHONG DO 5 TRAN GAN NHAT")

    print(
        f"{home_team}: da {home['played']} tran, "
        f"{home['form_points']:.2f} diem/tran, "
        f"ghi {home['goals_avg']:.2f} ban/tran, "
        f"thung {home['conceded_avg']:.2f} ban/tran"
    )

    print(
        f"{away_team}: da {away['played']} tran, "
        f"{away['form_points']:.2f} diem/tran, "
        f"ghi {away['goals_avg']:.2f} ban/tran, "
        f"thung {away['conceded_avg']:.2f} ban/tran"
    )

    print("\n4. PHONG DO SAN NHA / SAN KHACH")

    print(
        f"{home_team} san nha: "
        f"{home_venue['played']} tran, "
        f"{home_venue['form_points']:.2f} diem/tran"
    )

    print(
        f"{away_team} san khach: "
        f"{away_venue['played']} tran, "
        f"{away_venue['form_points']:.2f} diem/tran"
    )

    print("\n" + "=" * 55)
    print("LUU Y: Day la xac suat tu mo hinh, khong dam bao ket qua.")
    print("Mo hinh hien tai con yeu, chua nen dung de cuoc tien.")
    print("=" * 55)


if __name__ == "__main__":
    main()
