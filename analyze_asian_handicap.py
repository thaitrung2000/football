
import sqlite3
from collections import defaultdict

DB_PATH = "data/football.db"

BOOKMAKER_PRIORITY = {
    "sbobet": 1,
    "crown": 2,
    "hkjc": 3,
}

MIN_ODDS = 1.90


def main():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row

    rows = conn.execute("""
        SELECT
            league,
            event_id,
            home_team,
            away_team,
            bookmaker,
            line,
            home_or_over,
            away_or_under,
            captured_at
        FROM odds_history
        WHERE market_type = 'asian_handicap'
          AND odds_status = 'open'
          AND home_or_over >= ?
          AND away_or_under >= ?
        ORDER BY captured_at DESC
    """, (MIN_ODDS, MIN_ODDS)).fetchall()

    conn.close()

    if not rows:
        print("Khong co du lieu Asian Handicap dat dieu kien.")
        return

    matches = defaultdict(list)

    for row in rows:
        key = (
            row["event_id"],
            row["line"],
            row["captured_at"],
        )
        matches[key].append(row)

    print("=" * 75)
    print("PHAN TICH ASIAN HANDICAP")
    print("Dieu kien: ca hai cua odds >= 1.90")
    print("=" * 75)

    total = 0

    for key, quotes in matches.items():
        quotes.sort(
            key=lambda x: BOOKMAKER_PRIORITY.get(
                x["bookmaker"], 99
            )
        )

        first = quotes[0]

        print("\n-------------------------------------------")
        print(
            f'{first["home_team"]} - {first["away_team"]}'
        )
        print("Giai:", first["league"])
        print("Muc chap:", first["line"])

        for quote in quotes:
            print(
                f'{quote["bookmaker"].upper():8} | '
                f'Chu: {quote["home_or_over"]:.2f} | '
                f'Khach: {quote["away_or_under"]:.2f}'
            )

        best_home = max(
            quotes, key=lambda x: x["home_or_over"]
        )
        best_away = max(
            quotes, key=lambda x: x["away_or_under"]
        )

        print(
            "Odds chu cao nhat:",
            best_home["bookmaker"].upper(),
            f'{best_home["home_or_over"]:.2f}'
        )
        print(
            "Odds khach cao nhat:",
            best_away["bookmaker"].upper(),
            f'{best_away["away_or_under"]:.2f}'
        )

        total += 1

    print("\n===========================================")
    print("Tong so nhom keo dat dieu kien:", total)
    print("===========================================")


if __name__ == "__main__":
    main()
