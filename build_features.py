
import sqlite3
import pandas as pd

from football_predictor.config import DATABASE_PATH, BASE_DIR


def parse_datetime(match):
    value = match.get("start_time") or match.get("date")
    return pd.to_datetime(value, utc=True, errors="coerce")


def get_team_form(matches, team_name, before_datetime, last_n=5):
    history = []

    for match in matches:
        if team_name not in (match["home_team"], match["away_team"]):
            continue

        if match["home_score"] is None or match["away_score"] is None:
            continue

        match_datetime = parse_datetime(match)

        if pd.isna(match_datetime) or match_datetime >= before_datetime:
            continue

        home_score = int(match["home_score"])
        away_score = int(match["away_score"])

        if match["home_team"] == team_name:
            goals_for = home_score
            goals_against = away_score
        else:
            goals_for = away_score
            goals_against = home_score

        if goals_for > goals_against:
            points = 3
        elif goals_for == goals_against:
            points = 1
        else:
            points = 0

        history.append({
            "datetime": match_datetime,
            "points": points,
            "goals_for": goals_for,
            "goals_against": goals_against
        })

    history.sort(key=lambda x: x["datetime"], reverse=True)
    history = history[:last_n]

    if not history:
        return {
            "played": 0,
            "form_points": 0.0,
            "goals_avg": 0.0,
            "conceded_avg": 0.0
        }

    return {
        "played": len(history),
        "form_points": sum(x["points"] for x in history) / len(history),
        "goals_avg": sum(x["goals_for"] for x in history) / len(history),
        "conceded_avg": sum(x["goals_against"] for x in history) / len(history)
    }


def get_venue_form(matches, team_name, before_datetime, venue, last_n=5):
    history = []

    for match in matches:
        if match["home_score"] is None or match["away_score"] is None:
            continue

        match_datetime = parse_datetime(match)

        if pd.isna(match_datetime) or match_datetime >= before_datetime:
            continue

        # Chi lay tran dung voi vai tro san nha hoac san khach
        if venue == "home" and match["home_team"] != team_name:
            continue

        if venue == "away" and match["away_team"] != team_name:
            continue

        home_score = int(match["home_score"])
        away_score = int(match["away_score"])

        if venue == "home":
            goals_for = home_score
            goals_against = away_score
        else:
            goals_for = away_score
            goals_against = home_score

        if goals_for > goals_against:
            points = 3
        elif goals_for == goals_against:
            points = 1
        else:
            points = 0

        history.append({
            "datetime": match_datetime,
            "points": points
        })

    history.sort(key=lambda x: x["datetime"], reverse=True)
    history = history[:last_n]

    if not history:
        return {
            "played": 0,
            "form_points": 0.0
        }

    return {
        "played": len(history),
        "form_points": sum(x["points"] for x in history) / len(history)
    }


def main():
    print("Dang doc du lieu SQLite...")

    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row

    matches = [
        dict(row) for row in conn.execute("""
            SELECT *
            FROM api_ninjas_fixtures
        """).fetchall()
    ]

    conn.close()

    print("Tong so tran:", len(matches))

    features = []

    for index, match in enumerate(matches):
        match_datetime = parse_datetime(match)

        if pd.isna(match_datetime):
            continue

        home_team = match["home_team"]
        away_team = match["away_team"]

        # Phong do 5 tran gan nhat, bat ke san dau
        home_form = get_team_form(
            matches, home_team, match_datetime
        )

        away_form = get_team_form(
            matches, away_team, match_datetime
        )

        # Phong do rieng tren san nha va san khach
        home_venue = get_venue_form(
            matches, home_team, match_datetime, "home"
        )

        away_venue = get_venue_form(
            matches, away_team, match_datetime, "away"
        )

        result = None

        if match["home_score"] is not None and match["away_score"] is not None:
            home_score = int(match["home_score"])
            away_score = int(match["away_score"])

            if home_score > away_score:
                result = "H"
            elif home_score < away_score:
                result = "A"
            else:
                result = "D"

        features.append({
            "game_id": match["game_id"],
            "league": match["league"],
            "date": match["date"],
            "home_team": home_team,
            "away_team": away_team,

            "home_played": home_form["played"],
            "away_played": away_form["played"],
            "home_form_points": home_form["form_points"],
            "away_form_points": away_form["form_points"],
            "home_goals_avg": home_form["goals_avg"],
            "away_goals_avg": away_form["goals_avg"],
            "home_conceded_avg": home_form["conceded_avg"],
            "away_conceded_avg": away_form["conceded_avg"],

            "home_home_played": home_venue["played"],
            "home_home_form_points": home_venue["form_points"],
            "away_away_played": away_venue["played"],
            "away_away_form_points": away_venue["form_points"],

            "result": result
        })

        if (index + 1) % 500 == 0:
            print("Da xu ly:", index + 1, "/", len(matches))

    df = pd.DataFrame(features)

    output_path = BASE_DIR / "data" / "match_features.csv"
    df.to_csv(output_path, index=False, encoding="utf-8-sig")

    print("\nTHONG KE PHONG DO SAN NHA / SAN KHACH:")
    print(df[[
        "home_home_played",
        "home_home_form_points",
        "away_away_played",
        "away_away_form_points"
    ]].describe())

    print("\nHOAN TAT TAO DU LIEU!")
    print("Tong so tran:", len(df))
    print("Tran co ket qua:", df["result"].notna().sum())
    print("Tran chua co ket qua:", df["result"].isna().sum())
    print("File:", output_path)


if __name__ == "__main__":
    main()
