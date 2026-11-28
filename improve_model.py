
import numpy as np
import pandas as pd

from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.utils.class_weight import compute_class_weight


def main():
    df = pd.read_csv("data/match_features.csv")

    features = [
        "home_played",
        "away_played",
        "home_form_points",
        "away_form_points",
        "home_goals_avg",
        "away_goals_avg",
        "home_conceded_avg",
        "away_conceded_avg"
    ]

    df = df.dropna(subset=features + ["result"])
    df = df.sort_values("date").reset_index(drop=True)

    X = df[features]
    y = df["result"]

    split = int(len(df) * 0.8)

    X_train = X.iloc[:split]
    X_test = X.iloc[split:]
    y_train = y.iloc[:split]
    y_test = y.iloc[split:]

    if y_train.nunique() < 3 or y_test.nunique() < 3:
        print("Khong du 3 nhom ket qua de danh gia.")
        return

    classes = np.array(sorted(y_train.unique()))

    weights = compute_class_weight(
        class_weight="balanced",
        classes=classes,
        y=y_train
    )

    class_weights = dict(zip(classes, weights))

    models = {
        "Random Forest": RandomForestClassifier(
            n_estimators=400,
            max_depth=8,
            min_samples_leaf=5,
            class_weight="balanced",
            random_state=42
        ),
        "Logistic Regression": make_pipeline(
            StandardScaler(),
            LogisticRegression(
                max_iter=2000,
                class_weight=class_weights
            )
        )
    }

    for name, model in models.items():
        print("\n" + "=" * 45)
        print(name)
        print("=" * 45)

        model.fit(X_train, y_train)
        predictions = model.predict(X_test)

        print(
            "Accuracy:",
            round(accuracy_score(y_test, predictions) * 100, 2),
            "%"
        )

        print(classification_report(
            y_test,
            predictions,
            labels=["H", "D", "A"],
            zero_division=0
        ))


if __name__ == "__main__":
    main()
