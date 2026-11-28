import sqlite3
import pandas as pd

from football_predictor.config import DATABASE_PATH


def main():
    conn = sqlite3.connect(DATABASE_PATH)

    query = """
        SELECT
            league,
            season,
            date,
            home_team,
            away_team,
            home_score,
            away_score,
            status
        FROM api_ninjas_fixtures
        WHERE status = 'final'
          AND home_score IS NOT NULL
          AND away_score IS NOT NULL
          AND home_team IS NOT NULL
          AND away_team IS NOT NULL
    """

    df = pd.read_sql_query(query, conn)
    conn.close()

    if df.empty:
        print("Chua co du lieu tran da ket thuc.")
        return

    df["goal_difference"] = (
        df["home_score"] - df["away_score"]
    )

    df["total_goals"] = (
        df["home_score"] + df["away_score"]
    )

    df["result"] = df.apply(
        lambda row: (
            "H" if row["home_score"] > row["away_score"]
            else "A" if row["home_score"] < row["away_score"]
            else "D"
        ),
        axis=1
    )

    output_file = "data/finished_matches.csv"
    df.to_csv(output_file, index=False, encoding="utf-8-sig")

    print("DA TAO DU LIEU TRAN DA KET THUC")
    print("So tran:", len(df))
    print("File:", output_file)
    print("\nThong ke ket qua:")
    print(df["result"].value_counts())


if __name__ == "__main__":
    main()