
import sqlite3
import pandas as pd

from football_predictor.config import DATABASE_PATH


def get_team_form(team_name, league=None, last_n=5):
    """
    Tinh phong do doi bong trong cac tran da ket thuc.
    Chi su dung tran co ket qua, khong tinh tran chua da.
    """

    query = """
        SELECT
            date,
            home_team,
            away_team,
            home_score,
            away_score
        FROM api_ninjas_fixtures
        WHERE status IN ('completed', 'final')
          AND home_score IS NOT NULL
          AND away_score IS NOT NULL
          AND (home_team = ? OR away_team = ?)
    """

    params = [team_name, team_name]

    if league:
        query += " AND league = ?"
        params.append(league)

    query += " ORDER BY date DESC LIMIT ?"
    params.append(last_n)

    with sqlite3.connect(DATABASE_PATH) as conn:
        df = pd.read_sql_query(query, conn, params=params)

    if df.empty:
        return {
            "team": team_name,
            "matches": 0,
            "wins": 0,
            "draws": 0,
            "losses": 0,
            "goals_for": 0,
            "goals_against": 0,
            "points": 0,
            "message": "Chua co du lieu tran da ket thuc"
        }

    wins = 0
    draws = 0
    losses = 0
    goals_for = 0
    goals_against = 0
    points = 0

    for _, match in df.iterrows():

        if match["home_team"] == team_name:
            scored = int(match["home_score"])
            conceded = int(match["away_score"])
        else:
            scored = int(match["away_score"])
            conceded = int(match["home_score"])

        goals_for += scored
        goals_against += conceded

        if scored > conceded:
            wins += 1
            points += 3
        elif scored == conceded:
            draws += 1
            points += 1
        else:
            losses += 1

    return {
        "team": team_name,
        "matches": len(df),
        "wins": wins,
        "draws": draws,
        "losses": losses,
        "goals_for": goals_for,
        "goals_against": goals_against,
        "points": points,
        "avg_goals_for": round(goals_for / len(df), 2),
        "avg_goals_against": round(goals_against / len(df), 2)
    }


if __name__ == "__main__":
    team = input("Nhap ten doi bong: ")

    result = get_team_form(team)

    print("\n===== PHONG DO DOI BONG =====")

    for key, value in result.items():
        print(f"{key}: {value}")
