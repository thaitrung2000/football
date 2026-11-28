
import sqlite3
import pandas as pd
import joblib

from pathlib import Path
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, classification_report

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "data" / "football.db"
FEATURES_PATH = BASE_DIR / "data" / "match_features.csv"
MODEL_PATH = BASE_DIR / "models" / "total_goals_model.pkl"

# 1. Nap du lieu dac trung
features = pd.read_csv(FEATURES_PATH)

# 2. Lay ty so tu SQLite
conn = sqlite3.connect(DB_PATH)

scores = pd.read_sql_query("""
    SELECT game_id, home_score, away_score
    FROM api_ninjas_fixtures
    WHERE home_score IS NOT NULL
      AND away_score IS NOT NULL
""", conn)

conn.close()

# 3. Ket hop dac trung va ty so
df = features.merge(scores, on="game_id", how="inner")

df["home_score"] = pd.to_numeric(df["home_score"], errors="coerce")
df["away_score"] = pd.to_numeric(df["away_score"], errors="coerce")
df = df.dropna(subset=["home_score", "away_score"])

# 4. Tao nhan Tai/Xiu 2.5
df["total_goals"] = df["home_score"] + df["away_score"]
df["over_2_5"] = (df["total_goals"] >= 3).astype(int)

# 5. Cac dac trung dau vao
feature_columns = [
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
    "away_away_form_points"
]

df = df.dropna(subset=feature_columns)
df = df.sort_values(["date", "game_id"]).reset_index(drop=True)

X = df[feature_columns]
y = df["over_2_5"]

# 6. Chia du lieu theo thoi gian: 80% train, 20% test
split_index = int(len(df) * 0.8)

X_train = X.iloc[:split_index]
X_test = X.iloc[split_index:]
y_train = y.iloc[:split_index]
y_test = y.iloc[split_index:]

# 7. Huan luyen mo hinh
model = RandomForestClassifier(
    n_estimators=300,
    max_depth=8,
    min_samples_leaf=5,
    class_weight="balanced",
    random_state=42,
    n_jobs=-1
)

model.fit(X_train, y_train)

# 8. Danh gia
predictions = model.predict(X_test)

print("\n===== KET QUA HUAN LUYEN TAI/XIU 2.5 =====")
print("Tong so tran:", len(df))
print("So tran huan luyen:", len(X_train))
print("So tran kiem tra:", len(X_test))
print("So tran Tai:", int(y.sum()))
print("So tran Xiu:", int((y == 0).sum()))

print("\nAccuracy:", round(accuracy_score(y_test, predictions) * 100, 2), "%")

print("\nBao cao chi tiet:")
print(classification_report(
    y_test,
    predictions,
    labels=[0, 1],
    target_names=["Xiu", "Tai"],
    zero_division=0
))

# 9. Luu mo hinh
bundle = {
    "model": model,
    "feature_names": feature_columns,
    "classes": model.classes_.tolist()
}

joblib.dump(bundle, MODEL_PATH)

print("\nDa luu mo hinh:", MODEL_PATH)
print("HOAN TAT!")
