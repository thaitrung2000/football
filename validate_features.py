import pandas as pd

FILE = "data/match_features.csv"


def main():
    df = pd.read_csv(FILE)

    print("=" * 45)
    print("KIEM TRA DU LIEU HUAN LUYEN")
    print("=" * 45)

    print("Tong so dong:", len(df))
    print("So cot:", len(df.columns))

    print("\nDu lieu thieu:")
    print(df.isnull().sum())

    print("\nSo tran theo giai:")
    print(df["league"].value_counts())

    print("\nThong ke phong do:")
    print(df[[
        "home_form_points",
        "away_form_points",
        "home_goals_avg",
        "away_goals_avg"
    ]].describe())

    print("\nHoan tat kiem tra!")


if __name__ == "__main__":
    main()