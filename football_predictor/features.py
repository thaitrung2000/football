
import pandas as pd


def calculate_team_form(matches, team_name, last_n=5, before_date=None):
    """
    Tinh phong do N tran gan nhat cua mot doi.
    Chi su dung cac tran da ket thuc truoc before_date.
    """

    team_matches = []

    for match in matches:
        home = match["home_team"]
        away = match["away_team"]

        if home != team_name and away != team_name:
            continue

        if match["home_goals"] is None or match["away_goals"] is None:
            continue

        match_date = pd.to_datetime(match["date"])

        if before_date is not None:
            if match_date >= pd.to_datetime(before_date):
                continue

        if home == team_name:
            goals_for = int(match["home_goals"])
            goals_against = int(match["away_goals"])
            venue = "home"
        else:
            goals_for = int(match["away_goals"])
            goals_against = int(match["home_goals"])
            venue = "away"

        if goals_for > goals_against:
            points = 3
        elif goals_for == goals_against:
            points = 1
        else:
            points = 0

        team_matches.append({
            "date": match_date,
            "goals_for": goals_for,
            "goals_against": goals_against,
            "points": points,
            "venue": venue
        })

    columns = [
        "goals_for", "goals_against", "points"
    ]

    if not team_matches:
        return {
            "matches": 0,
            "form_points": 0,
            "avg_scored": 0,
            "avg_conceded": 0,
            "home_form_points": 0,
            "away_form_points": 0
        }

    df = pd.DataFrame(team_matches)
    df = df.sort_values("date").tail(last_n)

    home_df = df[df["venue"] == "home"]
    away_df = df[df["venue"] == "away"]

    return {
        "matches": len(df),
        "form_points": round(df["points"].mean(), 2),
        "avg_scored": round(df["goals_for"].mean(), 2),
        "avg_conceded": round(df["goals_against"].mean(), 2),
        "home_form_points": round(home_df["points"].mean(), 2) if len(home_df) else 0,
        "away_form_points": round(away_df["points"].mean(), 2) if len(away_df) else 0
    }
