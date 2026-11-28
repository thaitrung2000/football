import math


def poisson_probability(goals, expected_goals):
    if expected_goals <= 0:
        return 1.0 if goals == 0 else 0.0

    return (
        math.exp(-expected_goals)
        * expected_goals ** goals
        / math.factorial(goals)
    )


def predict_match(home_xg, away_xg, max_goals=8):
    home_win = 0
    draw = 0
    away_win = 0
    scores = []

    for home_goals in range(max_goals + 1):
        p_home = poisson_probability(
            home_goals, home_xg
        )

        for away_goals in range(max_goals + 1):
            p_away = poisson_probability(
                away_goals, away_xg
            )

            probability = p_home * p_away

            scores.append((
                home_goals,
                away_goals,
                probability
            ))

            if home_goals > away_goals:
                home_win += probability
            elif home_goals == away_goals:
                draw += probability
            else:
                away_win += probability

    scores.sort(key=lambda item: item[2], reverse=True)

    return {
        "home_win": round(home_win * 100, 2),
        "draw": round(draw * 100, 2),
        "away_win": round(away_win * 100, 2),
        "top_scores": scores[:5]
    }


if __name__ == "__main__":
    result = predict_match(1.6, 1.1)

    print("Xac suat thang:", result["home_win"], "%")
    print("Xac suat hoa:", result["draw"], "%")
    print("Xac suat khach thang:", result["away_win"], "%")

    print("\n5 ty so co kha nang cao:")
    for home, away, probability in result["top_scores"]:
        print(
            f"{home}-{away}: {probability * 100:.2f}%"
        )