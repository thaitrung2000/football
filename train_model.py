
import pandas as pd
import joblib

from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, classification_report
from sklearn.preprocessing import LabelEncoder


def main():
    print("Dang doc du lieu...")

    df = pd.read_csv("data/match_features.csv")

    feature_columns = [
        "home_played",
        "away_played",
        "home_form_points",
        "away_form_points",
        "home_goals_avg",
        "away_goals_avg",
        "home_conceded_avg",
        "away_conceded_avg",

        # Du lieu san nha va san khach
        "home_home_played",
        "home_home_form_points",
        "away_away_played",
        "away_away_form_points"
    ]

    df = df.dropna(subset=feature_columns + ["result"])

    # Sap xep theo thoi gian
    df = df.sort_values(["date", "game_id"]).reset_index(drop=True)

    X = df[feature_columns].copy()
    y = df["result"]

    encoder = LabelEncoder()
    y_encoded = encoder.fit_transform(y)

    split_index = int(len(df) * 0.8)

    X_train = X.iloc[:split_index]
    X_test = X.iloc[split_index:]

    y_train = y_encoded[:split_index]
    y_test = y_encoded[split_index:]

    if len(set(y_train)) < 3 or len(set(y_test)) < 3:
        print("Du lieu chua du de danh gia ca 3 ket qua.")
        return

    print("So dac trung:", len(feature_columns))
    print("Cac dac trung:", feature_columns)

    model = RandomForestClassifier(
        n_estimators=300,
        max_depth=8,
        min_samples_leaf=5,
        class_weight="balanced",
        random_state=42,
        n_jobs=-1
    )

    print("\nDang huan luyen mo hinh...")
    model.fit(X_train, y_train)

    predictions = model.predict(X_test)

    accuracy = accuracy_score(y_test, predictions) * 100

    print("\nKET QUA HUAN LUYEN")
    print("-" * 40)
    print("So tran huan luyen:", len(X_train))
    print("So tran kiem tra:", len(X_test))
    print("Accuracy:", round(accuracy, 2), "%")

    print("\nBao cao:")
    print(classification_report(
        y_test,
        predictions,
        labels=range(len(encoder.classes_)),
        target_names=encoder.classes_,
        zero_division=0
    ))

    joblib.dump({
        "model": model,
        "encoder": encoder,
        "features": feature_columns
    }, "models/result_model.pkl")

    print("\nDa luu model: models/result_model.pkl")


if __name__ == "__main__":
    main()
