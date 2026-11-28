
import os
import sqlite3
import requests
import joblib
import pandas as pd

from pathlib import Path
from dotenv import load_dotenv


# ==========================================
# CAU HINH
# ==========================================

BASE_DIR = Path(__file__).resolve().parent

DB_PATH = BASE_DIR / "data" / "football.db"
RESULT_MODEL_PATH = BASE_DIR / "models" / "result_model.pkl"
TOTAL_MODEL_PATH = BASE_DIR / "models" / "total_goals_model.pkl"

THRESHOLD = 0.60
LOOK_AHEAD_HOURS = 48

load_dotenv(BASE_DIR / ".env")

TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")


# ==========================================
# GUI TIN NHAN TELEGRAM
# ==========================================

def send_telegram(message):

    url = f"https://api.telegram.org/bot{TOKEN}/sendMessage"

    response = requests.post(
        url,
        data={
            "chat_id": CHAT_ID,
            "text": message
        },
        timeout=20
    )

    try:
        data = response.json()
    except ValueError:
        raise RuntimeError(
            f"Telegram tra ve phan hoi khong hop le: {response.text}"
        )

    if not response.ok or not data.get("ok"):
        raise RuntimeError(
            f"Telegram khong gui duoc tin nhan: {data}"
        )

    return True


# ==========================================
# TAO BANG LUU THONG BAO DA GUI
# ==========================================

def init_alert_database():

    conn = sqlite3.connect(DB_PATH)

    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS telegram_alerts (
                game_id TEXT,
                market TEXT,
                outcome TEXT,
                created_at TEXT,
                PRIMARY KEY (game_id, market, outcome)
            )
        """)

        conn.commit()

    finally:
        conn.close()


# ==========================================
# LAY PHONG DO DOI BONG
# ==========================================

def get_team_form(matches, team, kickoff, venue="all", last_n=5):

    data = matches[
        (matches["home_team"] == team) |
        (matches["away_team"] == team)
    ].copy()

    data = data[
        data["match_datetime"] < kickoff
    ]

    if venue == "home":
        data = data[data["home_team"] == team]

    elif venue == "away":
        data = data[data["away_team"] == team]

    data = data.sort_values(
        "match_datetime",
        ascending=False
    ).head(last_n)

    points = []
    goals = []
    conceded = []

    for _, match in data.iterrows():

        if match["home_team"] == team:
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

    count = len(data)

    if count == 0:
        return {
            "played": 0,
            "form_points": 0,
            "goals_avg": 0,
            "conceded_avg": 0
        }

    return {
        "played": count,
        "form_points": sum(points) / count,
        "goals_avg": sum(goals) / count,
        "conceded_avg": sum(conceded) / count
    }


# ==========================================
# TAO 12 FEATURES
# ==========================================

def build_features(matches, home_team, away_team, kickoff):

    home = get_team_form(
        matches, home_team, kickoff
    )

    away = get_team_form(
        matches, away_team, kickoff
    )

    home_venue = get_team_form(
        matches, home_team, kickoff, "home"
    )

    away_venue = get_team_form(
        matches, away_team, kickoff, "away"
    )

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

    return features


# ==========================================
# DU DOAN H/D/A VA TAI/XIU
# ==========================================

def get_predictions(features, result_bundle, total_bundle):

    result_model = result_bundle["model"]
    total_model = total_bundle["model"]

    result_columns = result_bundle.get(
        "feature_names",
        result_bundle.get("features")
    )

    total_columns = total_bundle.get(
        "feature_names",
        total_bundle.get("features")
    )

    if result_columns is None or len(result_columns) == 0:
        raise ValueError("Khong tim thay features cua result model")

    if total_columns is None or len(total_columns) == 0:
        raise ValueError("Khong tim thay features cua total model")

    X_result = pd.DataFrame(
        [[features[col] for col in result_columns]],
        columns=result_columns
    )

    X_total = pd.DataFrame(
        [[features[col] for col in total_columns]],
        columns=total_columns
    )

    predictions = []

    # DU DOAN H/D/A

    result_probs = result_model.predict_proba(X_result)[0]

    encoder = result_bundle["encoder"]

    result_labels = encoder.inverse_transform(
        result_model.classes_.astype(int)
    )

    result_names = {
        "H": "Chu nha thang",
        "D": "Hoa",
        "A": "Doi khach thang"
    }

    for label, probability in zip(result_labels, result_probs):

        predictions.append({
            "market": "HDA",
            "outcome": str(label),
            "name": result_names.get(str(label), str(label)),
            "probability": float(probability)
        })

    # DU DOAN TAI/XIU 2.5

    total_probs = total_model.predict_proba(X_total)[0]

    for label, probability in zip(
        total_model.classes_,
        total_probs
    ):

        label_text = str(label).lower()

        if label_text in ("0", "xiu", "under", "false"):
            name = "Xiu 2.5"
            outcome = "XIU"

        elif label_text in ("1", "tai", "over", "true"):
            name = "Tai 2.5"
            outcome = "TAI"

        else:
            continue

        predictions.append({
            "market": "TAI_XIU_2.5",
            "outcome": outcome,
            "name": name,
            "probability": float(probability)
        })

    return predictions


# ==========================================
# QUET TRAN DAU VA GUI TELEGRAM
# ==========================================

def scan_matches(result_bundle, total_bundle):

    conn = sqlite3.connect(DB_PATH)

    try:

        matches = pd.read_sql_query("""
            SELECT *
            FROM api_ninjas_fixtures
            WHERE status = 'final'
            AND home_score IS NOT NULL
            AND away_score IS NOT NULL
        """, conn)

        fixtures = pd.read_sql_query("""
            SELECT *
            FROM api_ninjas_fixtures
            WHERE status = 'scheduled'
            AND start_time IS NOT NULL
        """, conn)

        now = pd.Timestamp.now(tz="UTC")

        end_time = now + pd.Timedelta(
            hours=LOOK_AHEAD_HOURS
        )

        matches["match_datetime"] = pd.to_datetime(
            matches["start_time"].fillna(matches["date"]),
            utc=True,
            errors="coerce"
        )

        fixtures["match_datetime"] = pd.to_datetime(
            fixtures["start_time"],
            utc=True,
            errors="coerce"
        )

        matches = matches.dropna(
            subset=["match_datetime"]
        )

        fixtures = fixtures.dropna(
            subset=["match_datetime"]
        )

        fixtures = fixtures[
            (fixtures["match_datetime"] > now) &
            (fixtures["match_datetime"] <= end_time)
        ]

        print(
            f"\nDang quet {len(fixtures)} tran trong "
            f"{LOOK_AHEAD_HOURS} gio toi..."
        )

        qualified_count = 0
        sent_count = 0

        for _, match in fixtures.iterrows():

            game_id = str(match["game_id"])
            home_team = match["home_team"]
            away_team = match["away_team"]
            kickoff = match["match_datetime"]

            try:

                features = build_features(
                    matches,
                    home_team,
                    away_team,
                    kickoff
                )

                all_predictions = get_predictions(
                    features,
                    result_bundle,
                    total_bundle
                )

                print(
                    f"\nKIEM TRA: {home_team} vs {away_team}"
                )

                for prediction in all_predictions:

                    print(
                        f"  {prediction['name']}: "
                        f"{prediction['probability'] * 100:.2f}%"
                    )

                predictions = [
                    p for p in all_predictions
                    if p["probability"] >= THRESHOLD
                ]

                if not predictions:
                    print("  Khong co du doan dat nguong 60%")
                    continue

                qualified_count += 1

                unsent = []

                for prediction in predictions:

                    exists = conn.execute("""
                        SELECT 1 FROM telegram_alerts
                        WHERE game_id = ?
                        AND market = ?
                        AND outcome = ?
                    """, (
                        game_id,
                        prediction["market"],
                        prediction["outcome"]
                    )).fetchone()

                    if exists:
                        print(
                            "  BO QUA DO DA GUI:",
                            prediction["name"]
                        )
                    else:
                        unsent.append(prediction)

                if not unsent:
                    continue

                local_time = kickoff.tz_convert(
                    "Asia/Ho_Chi_Minh"
                )

                message = (
                    "FOOTBALL PREDICTOR\n"
                    "====================\n\n"
                    f"Giai dau: {match['league']}\n"
                    f"Tran dau: {home_team} vs {away_team}\n"
                    f"Gio da: {local_time.strftime('%d/%m/%Y %H:%M')}\n\n"
                    "DU DOAN DAT NGUONG 60%:\n"
                )

                for prediction in unsent:

                    message += (
                        f"\n{prediction['name']}: "
                        f"{prediction['probability'] * 100:.2f}%"
                    )

                message += (
                    "\n\nLuu y: Xac suat mo hinh, "
                    "khong dam bao ket qua."
                )

                send_telegram(message)

                for prediction in unsent:

                    conn.execute("""
                        INSERT OR IGNORE INTO telegram_alerts
                        (game_id, market, outcome, created_at)
                        VALUES (?, ?, ?, ?)
                    """, (
                        game_id,
                        prediction["market"],
                        prediction["outcome"],
                        pd.Timestamp.now().isoformat()
                    ))

                conn.commit()

                sent_count += 1

                print(
                    "  DA GUI TELEGRAM:",
                    home_team,
                    "vs",
                    away_team
                )

            except Exception as error:

                print(
                    "Loi tran",
                    home_team,
                    "vs",
                    away_team,
                    ":",
                    error
                )

        print("\n========== TONG KET ==========")
        print("So tran dat nguong:", qualified_count)
        print("So tran da gui Telegram:", sent_count)
        print("==============================")

    finally:
        conn.close()


# ==========================================
# CHUONG TRINH CHINH
# ==========================================

def main():

    print("=" * 50)
    print("FOOTBALL TELEGRAM ALERT")
    print("=" * 50)

    if not TOKEN or not CHAT_ID:
        raise RuntimeError(
            "Thieu TELEGRAM_BOT_TOKEN hoac TELEGRAM_CHAT_ID"
        )

    if not DB_PATH.exists():
        raise FileNotFoundError(
            f"Khong tim thay database: {DB_PATH}"
        )

    if not RESULT_MODEL_PATH.exists():
        raise FileNotFoundError(
            f"Khong tim thay result model: {RESULT_MODEL_PATH}"
        )

    if not TOTAL_MODEL_PATH.exists():
        raise FileNotFoundError(
            f"Khong tim thay total model: {TOTAL_MODEL_PATH}"
        )

    result_bundle = joblib.load(RESULT_MODEL_PATH)
    total_bundle = joblib.load(TOTAL_MODEL_PATH)

    init_alert_database()

    print("\nBat dau quet:", pd.Timestamp.now())

    scan_matches(
        result_bundle,
        total_bundle
    )

    print("\nDa quet xong. Ket thuc chuong trinh.")


if __name__ == "__main__":
    main()
