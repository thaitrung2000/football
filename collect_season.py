
import requests

from football_predictor.api_ninjas import APINinjas
from sync_data import init_table, save_match


def main():
    print("=" * 50)
    print("THU THAP DU LIEU MUA GIAI 2026-2027")
    print("=" * 50)

    init_table()
    api = APINinjas()

    total_saved = 0

    for league_name, league_code in api.LEAGUES.items():
        print(f"\nDang thu thap: {league_name}")

        try:
            matches = api.get_all_season_matches(
                league=league_code,
                season=2026
            )

            saved = 0

            for match in matches:
                if not match.get("game_id"):
                    continue

                save_match(match, league_name)
                saved += 1

            total_saved += saved

            print(f"{league_name}: da luu {saved} tran")

        except requests.RequestException as error:
            print(f"Loi API {league_name}: {error}")

    print("\n" + "=" * 50)
    print("HOAN TAT THU THAP DU LIEU")
    print("Tong so tran da luu:", total_saved)
    print("=" * 50)


if __name__ == "__main__":
    main()
